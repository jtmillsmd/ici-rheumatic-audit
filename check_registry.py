"""Offline audit of trial inclusion and term-level adverse-event exports.

Use Python 3 with the standard library. The manifest records the discovery query.
Design and presence of results can be checked locally. The registry's condition
and intervention search index cannot be reconstructed from these fields. Flags
describe source features. Validation errors stop the check with a nonzero exit.
"""
import argparse
from collections import Counter
import csv
import hashlib
import json
from pathlib import Path
import re
import sys


ROOT = Path(__file__).resolve().parent
SECTIONS = ("seriousEvents", "otherEvents")
EVENT_KEY = ("nct", "section", "event_index", "group_id")


def require(ok, context):
    if not ok:
        raise ValueError(context)


def normalize(text):
    return " ".join(text.lower().split())


def cell(value):
    return "" if value is None else str(value)


def table(name, required):
    with (ROOT / name).open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream)
        fields = reader.fieldnames or []
        require(len(set(fields)) == len(fields), f"{name} duplicate column")
        missing = sorted(set(required) - set(fields))
        require(not missing, f"{name} missing columns {missing}")
        for row in reader:
            require(None not in row and None not in row.values(), f"{name} malformed line {reader.line_num}")
            yield row


def check_table(rows, expected, keys, name):
    seen = set()
    for row in rows:
        k = tuple(row[field] for field in keys)
        require(k not in seen, f"{name} duplicate row {k}")
        require(k in expected, f"{name} unexpected row {k}")
        seen.add(k)
        for field, value in expected[k].items():
            require(row[field] == cell(value), f"{name} {k} mismatch in {field}")
    absent = expected.keys() - seen
    if absent:
        raise ValueError(f"{name} missing {len(absent)} rows, first {min(absent)}")


def check_counts(affected, risk, events, context):
    require(type(risk) is int and risk >= 0, f"{context} invalid denominator")
    if affected is not None:
        require(type(affected) is int and 0 <= affected <= risk, f"{context} invalid affected count")
    if events is not None:
        require(type(events) is int and events >= (affected or 0), f"{context} invalid event count")


def inspect_events(nct, ae, terms, counts, flags):
    """Yield rows keyed by source position. Repeated labels remain separate."""
    groups = {group["id"]: group for group in ae["eventGroups"]}
    require(groups and len(groups) == len(ae["eventGroups"]), f"{nct} invalid event group IDs")
    counts["event_groups"] += len(groups)
    for section in SECTIONS:
        prefix = section[:-len("Events")]
        rows = ae.get(section, [])
        counts[section] += len(rows)
        for gid, group in groups.items():
            total = group[prefix + "NumAffected"]
            check_counts(total, group[prefix + "NumAtRisk"], None, (nct, section, gid))
            if not rows:
                require(total in (None, 0), f"{nct} {section} positive group count without events")
        if not rows:
            flags["absent_" + section] += 1
        labels = Counter(normalize(event["term"]) for event in rows)
        if any(n > 1 for n in labels.values()):
            flags["trials_with_repeated_labels_" + section] += 1
        flags["matched_extra_listings_" + section] += sum(
            n - 1 for label, n in labels.items() if label in terms)
        group_ids = Counter(groups.keys())
        for index, event in enumerate(rows):
            term = event["term"]
            label = normalize(term)
            context = (nct, section, index)
            stats = event["stats"]
            require(Counter(x["groupId"] for x in stats) == group_ids,
                    f"{context} missing, unknown or duplicate group statistic")
            if label in terms:
                counts["matched_" + section] += 1
                if not any(stat.get("numAffected", 0) for stat in stats):
                    flags["matched_listings_no_positive_count"] += 1
            for stat_index, stat in enumerate(stats):
                gid = stat["groupId"]
                group = groups[gid]
                affected, risk, events = stat.get("numAffected"), stat["numAtRisk"], stat.get("numEvents")
                check_counts(affected, risk, events, context + (gid,))
                if affected is not None and risk == group[prefix + "NumAtRisk"]:
                    require(affected <= group[prefix + "NumAffected"],
                            f"{context} {gid} affected count exceeds group total")
                counts["group_statistics"] += 1
                for subset in (("all_", "matched_") if label in terms else ("all_",)):
                    if affected is None:
                        flags[subset + "missing_affected"] += 1
                        if risk > 0:
                            flags[subset + "missing_affected_positive_denominator"] += 1
                    if risk == 0:
                        flags[subset + "zero_at_risk"] += 1
                    if risk != group[prefix + "NumAtRisk"]:
                        flags[subset + "denominator_differs_from_group"] += 1
                if label in terms:
                    family, scope = terms[label]
                    counts["matched_statistics"] += 1
                    yield (nct, section, str(index), gid), dict(
                        term=term, family=family, scope=scope, stat_index=stat_index,
                        vocabulary=event.get("sourceVocabulary"), organ_system=event.get("organSystem"),
                        threshold_pct=ae["frequencyThreshold"] if section == "otherEvents" else None,
                        group_title=group["title"], group_n=group[prefix + "NumAtRisk"],
                        affected=affected, at_risk=risk, events=events)


def positive(row):
    return row["affected"] is not None and row["affected"] > 0


def trial_fields(protocol, ae, matched):
    hits = [(key[1], row) for key, row in matched.items() if positive(row)]
    specific = {section for section, row in hits if row["scope"] == "specific"}
    return dict(
        phase="/".join(protocol["designModule"]["phases"]),
        status=protocol["statusModule"]["overallStatus"],
        groups=len(ae["eventGroups"]), threshold=ae["frequencyThreshold"],
        serious_listed=len(ae.get("seriousEvents", [])), other_listed=len(ae.get("otherEvents", [])),
        any_target=int(bool(hits)), any_specific=int(bool(specific)),
        serious_specific=int("seriousEvents" in specific), other_specific=int("otherEvents" in specific),
        families=" | ".join(sorted({row["family"] for _, row in hits})))


def family_fields(trials, events):
    """Count trials by set union and intersection across the two event tables."""
    pure = {nct for (nct,), trial in trials.items() if trial["phase"] == "PHASE3"}
    categories = {"ALL", "specific", "broad", "symptom"} | {r["family"] for r in events.values()}
    output = {}
    for category in categories:
        serious, other = [
            {k[0] for k, r in events.items() if k[1] == section and positive(r)
             and category in ("ALL", r["family"], r["scope"])} for section in SECTIONS]
        union = serious | other
        output[(category,)] = dict(any_section=len(union), serious=len(serious), other=len(other),
                                   both=len(serious & other), phase3_only=len(union & pure))
    return output


def five_percent(trials, events, flags):
    """Inspect each specific other-event listing in trials declaring a 5% cutoff."""
    eligible = {n for (n,), r in trials.items() if float(r["threshold"]) == 5}
    details = {}
    for (nct, section, index, gid), row in events.items():
        if nct not in eligible or section != "otherEvents" or row["scope"] != "specific":
            continue
        result = details.setdefault((nct, index), dict(
            nct=nct, event_index=int(index), term=row["term"], groups_positive_n=0,
            groups_zero_n=0, groups_missing_n=0, missing_affected=0, groups_at_or_above_5pct=[]))
        n, affected = row["at_risk"], row["affected"]
        result["missing_affected"] += affected is None
        if n is None:
            result["groups_missing_n"] += 1
        elif n == 0:
            result["groups_zero_n"] += 1
        else:
            result["groups_positive_n"] += 1
            if affected is not None and 100 * affected >= 5 * n:
                result["groups_at_or_above_5pct"].append(dict(group_id=gid, affected=affected, n=n))
    for item in details.values():
        if not item["groups_at_or_above_5pct"]:
            flags["specific_other_no_observed_group_at_threshold"] += 1
    return dict(threshold_pct=5, trials=len(eligible), trials_listing_specific_other=len({k[0] for k in details}),
                listings=list(details.values()))


def audit(source_only):
    manifest = json.loads((ROOT / "snapshot.json").read_bytes())
    ids = manifest["ids"]
    require(len(ids) == manifest["total"] and ids, "Incorrect manifest size")
    require(set(ids) == {p.stem for p in (ROOT / "ct").glob("NCT*.json")}, "Source file set differs from manifest")
    terms = {}
    for row in table("terms.csv", ("term", "family", "scope")):
        key = normalize(row["term"])
        require(key and key not in terms and row["family"] and row["scope"], f"Invalid dictionary row {key}")
        terms[key] = (row["family"], row["scope"])
    require(terms, "Empty dictionary")
    counts, flags = Counter(dictionary_terms=len(terms)), Counter()
    trials, events = {}, {}
    for nct, sha256 in ids.items():
        require(re.fullmatch(r"NCT[0-9]{8}", nct), "Invalid registry identifier")
        study = json.loads((ROOT / "ct" / (nct + ".json")).read_bytes())
        canonical = json.dumps(study, sort_keys=True, separators=(",", ":")).encode()
        require(hashlib.sha256(canonical).hexdigest() == sha256, f"{nct} source digest mismatch")
        protocol = study["protocolSection"]
        require(protocol["identificationModule"]["nctId"] == nct, f"{nct} identity mismatch")
        design = protocol["designModule"]
        require(design["studyType"] == "INTERVENTIONAL" and
                design["designInfo"]["allocation"] == "RANDOMIZED" and
                "PHASE3" in design["phases"] and study.get("resultsSection"),
                f"{nct} study design or results mismatch")
        counts["trials"] += 1
        counts["mixed_phase"] += len(design["phases"]) > 1
        ae = study["resultsSection"]["adverseEventsModule"]
        matched = dict(inspect_events(nct, ae, terms, counts, flags))
        trials[(nct,)] = trial_fields(protocol, ae, matched)
        counts["trials_with_matches"] += bool(matched)
        counts["trials_with_specific_matches"] += any(r["scope"] == "specific" for r in matched.values())
        events.update(matched)
    if not source_only:
        for name, expected, keys in (("trials.csv", trials, ("nct",)),
                                     ("registry_events.csv", events, EVENT_KEY),
                                     ("family_counts.csv", family_fields(trials, events), ("category",))):
            cols = keys + tuple(next(iter(expected.values()), {}))
            check_table(table(name, cols), expected, keys, name)
    threshold = five_percent(trials, events, flags)
    return dict(checked="sources only" if source_only else "sources and CSVs", counts=counts,
                flags=flags, threshold_check=threshold)


def self_test():
    def rejects(function, *args):
        try:
            function(*args)
        except ValueError:
            return
        raise AssertionError("Expected a validation failure")

    group = dict(id="G", title="Test group", seriousNumAffected=2, seriousNumAtRisk=4,
                 otherNumAffected=0, otherNumAtRisk=4)
    stat = dict(groupId="G", numAtRisk=3, numAffected=1, numEvents=2)
    entry = dict(term="  Example   Term  ", stats=[stat])
    ae = dict(eventGroups=[group], seriousEvents=[entry, entry, dict(entry, term="Example term X")])
    flags = Counter()
    rows = dict(inspect_events("T", ae, {"example term": ("F", "S")}, Counter(), flags))
    require(len(rows) == 2 and flags["matched_denominator_differs_from_group"] == 2,
            "Term or denominator self-test failed")
    row = rows[("T", "seriousEvents", "1", "G")]
    require(row["at_risk"] == 3 and row["group_n"] == 4, "Wrong denominator")
    expected = {("1",): dict(affected=None)}
    correct = dict(id="1", affected="")
    check_table([correct], expected, ("id",), "test")
    for bad in ([], [correct, correct], [dict(correct, affected="0")]):
        rejects(check_table, bad, expected, ("id",), "test")
    rejects(check_counts, 2, 1, 2, "test")
    rejects(check_counts, 2, 4, 1, "test")
    example = {("T", "otherEvents", "0", str(i)): dict(
        scope="specific", term="Example", at_risk=n, affected=a)
        for i, (a, n) in enumerate([(1, 20), (1, 21), (None, 0)])}
    result = five_percent({("T",): dict(threshold="5")}, example, Counter())["listings"][0]
    require(result["groups_at_or_above_5pct"] == [dict(group_id="0", affected=1, n=20)]
            and result["groups_zero_n"] == result["missing_affected"] == 1,
            "Threshold boundary self-test failed")
    stat["groupId"] = "missing"
    rejects(dict, inspect_events("T", ae, {}, Counter(), Counter()))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--source-only", action="store_true", help="Skip CSV output comparisons")
    modes.add_argument("--self-test", action="store_true", help="Run only the synthetic checks")
    args = parser.parse_args()
    try:
        self_test()
        if args.self_test:
            print("Self-tests passed")
        else:
            print(json.dumps(audit(args.source_only), indent=2, sort_keys=True))
    except OSError as exc:
        sys.exit(f"ERROR {Path(exc.filename).name} {exc.strerror}")
    except (ValueError, KeyError, csv.Error) as exc:
        sys.exit(f"ERROR {exc}")
