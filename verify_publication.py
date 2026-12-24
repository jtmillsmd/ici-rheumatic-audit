"""Check cross-source visibility offline from the distributed CSV extracts.

Run python verify_publication.py with Python 3.9+. This checks aggregation and
linkage, not the initial eligibility judgments, parsing, or clinical coding.
The sensitivity analyses compare the exported labels, not raw article strings.
"""
import csv
import json
from collections import Counter, defaultdict
from pathlib import Path
import sys


ROOT = Path(__file__).resolve().parent
PAIR = ("nct", "pmid")
FILE = PAIR + ("file", "member")


def check(ok, message):
    if not ok:
        raise ValueError(message)


def keyed(name, fields):
    result = {}
    with (ROOT / (name + ".csv")).open(encoding="utf-8-sig", newline="") as f:
        for row in csv.DictReader(f):
            key = tuple(row[field] for field in fields)
            check(key not in result, f"{name} duplicate key {key}")
            result[key] = row
    return result


def compare(name, actual, expected):
    """Match all independently reconstructed fields, allowing annotation columns."""
    check(set(actual) == set(expected), f"{name} key differences {sorted(set(actual) ^ set(expected))[:5]}")
    for key, fields in expected.items():
        for field, value in fields.items():
            given = actual[key].get(field)
            if isinstance(value, set):
                values = given.split(" | ") if given else []
                equal = sorted(values) == sorted(value)
            else:
                equal = given == str(value)
            check(equal, f"{name} {key} {field} mismatch")


def trial_ids(keys):
    return {k[0] for k in keys}


def visibility(cohorts, scopes, serious, other, main, appendix):
    result = {}
    for cohort, trials in cohorts.items():
        for category in sorted(scopes.keys() | set(scopes.values())):
            def select(keys):
                return {(n, f) for n, f in keys if n in trials and category in (f, scopes[f])}

            s, o, m, a = map(select, (serious, other, main, appendix))
            registry = trial_ids(s | o)
            publication = trial_ids(m | a)
            result[(cohort, category)] = dict(
                cohort=cohort, family=category, eligible_trials=len(trials),
                registry=len(registry), serious=len(trial_ids(s)), nonserious=len(trial_ids(o)),
                article=len(trial_ids(m)), appendix=len(trial_ids(a)), either_publication=len(publication),
                same_family_both=len(trial_ids((s | o) & (m | a))),
                registry_and_article=len(registry & trial_ids(m)),
                registry_and_either=len(registry & publication),
                registry_only=len(registry - publication), publication_only=len(publication - registry),
                neither=len(trials - registry - publication),
                incremental_appendix=len(trial_ids(a) - trial_ids(m)))
    return result


# Each is explicitly a combined myositis/rhabdomyolysis label in the review.
# These are keyed by source, PMID, locator and position to preserve individual
# term rows appearing on the same page. The alert is outside the primary result.
COMBINED = {
    ("body", "37845511", "Results / Safety", "24", "myositis"),
    ("supplement", "37845511", "p. 10", "1", "myositis"),
    ("supplement", "38716626", "p. 7", "1", "myositis"),
}
JOINT_FATALITY = {
    ("body", "41109920", "Results / Exposure and safety", "10", "immune-mediated myositis"),
    ("table", "41109920", "Table 2", "0", "immune-mediated myositis"),
}


def agreement(registry, main, appendix, screened):
    both = registry & (main | appendix)
    muscle = {k for k in registry if k[1] == "myositis"}
    subset = {k for k in muscle if k[0] in screened}
    return dict(registry_families=len(registry), in_main=len(registry & main),
                supplement_added=len(both - main), in_either=len(both),
                myositis_registry=len(muscle), myositis_in_either=len(muscle & both),
                myositis_registry_screened=len(subset), myositis_in_either_screened=len(subset & both))


def verify():
    dictionary = keyed("terms", ("term",))
    terms = {t.casefold(): r["family"] for (t,), r in dictionary.items()}
    scopes = {r["family"]: r["scope"] for r in dictionary.values()}
    check(len(terms) == len(dictionary), "Case-insensitive dictionary collision")
    check(all(scopes[r["family"]] == r["scope"] for r in dictionary.values()), "Ambiguous family scope")

    decisions = keyed("review_decisions", PAIR)
    included = {k for k, r in decisions.items() if r["decision"] == "include"}
    matched = trial_ids(included)
    trials = {n: r for (n,), r in keyed("trials", ("nct",)).items()}
    check(matched <= trials.keys(), "Review trial outside registry cohort")
    files = {k: v for k, v in keyed("supplement_index", FILE).items() if k[:2] in included}
    check({k[:2] for k in files} == included, "Supplement index coverage")
    screened = {k for k, v in files.items() if v["status"] == "screened"}
    cohorts = dict(matched=matched, with_text_supplement=trial_ids(screened),
                   matched_phase3_only={n for n in matched if trials[n]["phase"] == "PHASE3"})

    def family_key(row):
        family = terms[row["term"].casefold()]
        check(row.get("family", family) == family, "Family mismatch for " + row["term"])
        check(row.get("scope", scopes[family]) == scopes[family], "Scope mismatch for " + row["term"])
        return row["nct"], family

    events = keyed("registry_events", ("nct", "section", "event_index", "group_id"))
    sections = {"seriousEvents": set(), "otherEvents": set()}
    registry = defaultdict(set)
    positive_trials = set()
    for row in events.values():
        key = family_key(row)
        if row["affected"] and int(row["affected"]) > 0:
            positive_trials.add(key[0])
            if key[0] in matched:
                sections[row["section"]].add(key)
                registry[key].add(row["term"])
    serious = sections["seriousEvents"]
    other = sections["otherEvents"]

    body = keyed("narrative_review", PAIR + ("section", "index", "term"))
    tables = keyed("table_review", PAIR + ("locator", "index", "term"))
    supplements = keyed("supplement_review", FILE + ("locator", "occurrence", "term"))
    hits = Counter(k[:4] for k in supplements)
    check(set(hits) <= screened, "Review hit outside screened files")
    check(all(hits[k] == int(files[k]["hits"]) for k in screened), "Supplement hit count mismatch")
    main, appendix, publication = defaultdict(set), defaultdict(set), defaultdict(set)
    mentions = []
    for source, rows in (("body", body), ("table", tables), ("supplement", supplements)):
        for k, row in rows.items():
            check(k[:2] in included, f"Non-included report in {source} {k[:2]}")
            key = family_key(row)
            decision = row.get("decision", "safety_result")
            if decision in ("other", "interim_alert", "unclear"):
                continue
            check(decision in ("safety_result", "explicit_zero"), f"Unknown decision {decision}")
            dest = appendix if source == "supplement" else main
            dest[key].add(row["pmid"])
            publication[key].add(row["term"])
            ref = (source, row["pmid"], row.get("section", row.get("locator")),
                   row.get("index", row.get("occurrence")), row["term"])
            mentions.append((key, ref, decision))
    check((COMBINED | JOINT_FATALITY) <= {ref for _, ref, _ in mentions}, "Sensitivity labels changed")

    evidence = {}
    for key in registry.keys() | publication.keys():
        status = "both" if key in registry and key in publication else (
            "registry_only" if key in registry else "publication_only")
        evidence[key] = dict(scope=scopes[key[1]], visibility=status, serious=int(key in serious),
                             other=int(key in other), main_pmids=main.get(key, set()),
                             supplement_pmids=appendix.get(key, set()),
                             supplement_screened=int(key[0] in cohorts["with_text_supplement"]),
                             positive_registry_terms=registry.get(key, set()),
                             publication_terms=publication.get(key, set()))
    compare("trial_family_evidence", keyed("trial_family_evidence", ("nct", "family")), evidence)
    totals = visibility(cohorts, scopes, serious, other, main, appendix)
    compare("visibility", keyed("visibility", ("cohort", "family")), totals)

    specific = {k for k in registry if scopes[k[1]] == "specific"}
    visible = {k for k in publication if scopes[k[1]] == "specific"}
    primary = agreement(specific, set(main), set(appendix), trial_ids(screened))
    checks = dict(
        total=len(trials), groups=sum(int(r["groups"]) for r in trials.values()),
        phase=Counter(r["phase"] for r in trials.values()), trials_with_terms=len(positive_trials),
        term_rows=len({k[:3] for k in events}), group_stats=len(events),
        missing_counts=sum(not r["affected"] for r in events.values()),
        review_pairs=len(decisions), decisions=Counter(r["decision"] for r in decisions.values()),
        qualified_reports=len({k[1] for k in included}), qualified_pairs=len(included),
        matched_trials=len(matched), supplement_trials=len(trial_ids(screened)),
        supplement_reports=len({k[1] for k in screened}), supplement_files=len(screened),
        supp_flags=Counter(r["status"] for r in files.values()),
        supp_hits=Counter(r["decision"] for r in supplements.values()),
        main_hits=dict(body=len(body), footnote=sum(r["index"] == "0" for r in tables.values()),
                       table=sum(r["index"] != "0" for r in tables.values())),
        specific_trial_families=len(specific), specific_also_in_publication=len(specific & visible),
        specific_main_only_search=len(specific & main.keys()), specific_registry_only=len(specific - visible),
        specific_supplement_added=len((specific & visible) - main.keys()),
        extra_specific_publication=len(visible - specific), matched_primary=totals["matched", "specific"])
    summary = json.loads((ROOT / "summary.json").read_bytes())
    for field, value in checks.items():
        check(summary.get(field) == value, f"summary.json mismatch in {field}")

    # Keep trial-family denominators unchanged. Require at least one identical
    # exported term within the same trial after case folding only.
    def exact(exclude, drop_zeros):
        found_main, found_supp = set(), set()
        for key, ref, decision in mentions:
            if key not in specific or ref in exclude or (drop_zeros and decision == "explicit_zero"):
                continue
            if ref[-1].casefold() in {term.casefold() for term in registry[key]}:
                (found_supp if ref[0] == "supplement" else found_main).add(key)
        return agreement(specific, found_main, found_supp, trial_ids(screened))

    pmr = totals["matched", "pmr"]
    return dict(matched_trials=len(matched), reports=checks["qualified_reports"],
                screened_trials=checks["supplement_trials"], verified_evidence_rows=len(evidence),
                verified_visibility_rows=len(totals), verified_summary_fields=len(checks),
                pmr=dict(registry=pmr["registry"], publication=pmr["either_publication"],
                         overlap=pmr["same_family_both"]),
                primary=primary, exact_labels=exact(set(), False),
                exact_without_composites_or_zeros=exact(COMBINED, True),
                exact_also_without_joint_fatality=exact(COMBINED | JOINT_FATALITY, True))


if __name__ == "__main__":
    try:
        print(json.dumps(verify(), indent=2, sort_keys=True))
    except OSError as exc:
        sys.exit(f"ERROR reading {Path(exc.filename).name}")
    except (KeyError, ValueError, csv.Error) as exc:
        sys.exit(f"ERROR {exc}")
