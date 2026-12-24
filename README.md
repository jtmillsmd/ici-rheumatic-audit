# Rheumatic adverse event reporting in 294 checkpoint inhibitor trials

**An exploratory comparison of ClinicalTrials.gov and accessible trial publications**  
Registry data processed 22 December 2026 · Analysis 24 December 2026 · AI-assisted research, pending independent clinical review

[Download the complete audit (ZIP)](https://github.com/jtmillsmd/ici-rheumatic-audit/archive/refs/heads/main.zip) · [Trial index](trial_index.csv) · [Evidence by trial and family](trial_family_evidence.csv) · [Methods and data dictionary](METHODS.md)

Extract the ZIP and open [REPORT.html](REPORT.html) locally to search all trials and inspect event groups. Run `python reproduce.py` to check file integrity and regenerate the analysis from the included data without network access.

## Question

**Are rheumatologic adverse events being underreported in published cancer immunotherapy trials?**

Differences in scope and access prevent us from estimating underreporting directly. We asked how often a reader can find a named rheumatic diagnosis family in accessible trial publications when the registry shows a positive count for that family. We also examined how registry reporting thresholds affect which events appear.

An [earlier comparison of immunotherapy safety reporting](https://pubmed.ncbi.nlm.nih.gov/33225901/) highlighted difficulties reconciling safety results across sources. This study focuses on seven rheumatic diagnosis families, including myositis and vasculitis. It provides a public-source trail down to individual registry groups and article locations. Readers can examine both directions of the comparison.

## Main findings

**The sources were complementary.** Out of 294 randomized cancer trials with posted results, we could compare 92 with eligible full-text reports. Among these, 55 trials had a positive registry count for at least one named family. They contributed 94 unique trial–family pairs, because a trial can contribute more than one family. Main articles named the same family for 10 pairs. Supplements added four pairs, bringing the total to **14/94 (14.9%)** across 10 trials. We also found 10 pairs in the publications without a positive registry count for that family. These include an explicit zero.

A registry hit means at least one group had a positive affected-participant count. A publication hit means an eligible safety result named the condition, including some composite labels, deaths, subgroup results and explicit zeros. Overlap does not establish agreement on patient identity, frequency or attribution. This is a comparison of what a reader could find in the material examined. It cannot establish an omission rate.

| Diagnosis family | Positive registry trials | Trials with publication results | Both | Registry only | Publication only |
|---|---:|---:|---:|---:|---:|
| Myositis | 46 | 14 | 10 | 36 | 4 |
| Vasculitis | 16 | 2 | 2 | 14 | 0 |
| Named inflammatory arthritis | 11 | 4 | 1 | 10 | 3 |
| Sarcoidosis | 8 | 2 | 1 | 7 | 1 |
| Polymyalgia rheumatica | 7 | 2 | 0 | 7 | 2 |
| Connective tissue disease | 4 | 0 | 0 | 4 | 0 |
| Sjögren or sicca syndrome | 2 | 0 | 0 | 2 | 0 |
| **Trial–family pairs** | **94** | **24** | **14** | **80** | **10** |

Each row counts unique trials in the matched set of 92. The total row counts pairs. “Only” is conditional on our sources and definitions. Seventeen of the 92 trials had at least one family in a publication result. For 12 trials both sources contained some named family, with a same-family match for 10 of those 12.

### Myositis and polymyalgia rheumatica

Among the 46 matched trials with a positive myositis-family count, 44 had a serious listing. Eight trials had a corresponding result in the main article and two more in supplements. Restricting to trials with some machine-readable supplemental material gave 4/18 in that subgroup. Restricting to trials registered solely as phase III gave 10/44.

Polymyalgia rheumatica appeared in seven matched registry records and two other trials' publications. The publication results used distinct reporting frames. [One table](https://pubmed.ncbi.nlm.nih.gov/33721560/) concerned treatment-related events in an atezolizumab arm. [Another report](https://pubmed.ncbi.nlm.nih.gov/39282897/) listed an event more than 100 days after the last dose in supplementary Table S14. This illustrates why checking treatment attribution and follow-up matters.

### The role of small event groups

In all 294 registry records, 163 had a positive count for at least one of the seven families. Of these, 160 had a serious listing and nine a nonserious listing, with six in both sections.

| Nonserious frequency threshold | Trials | Serious section with a positive family | Nonserious section with a positive family |
|---|---:|---:|---:|
| 0% | 14 | 3 | 4 |
| 2% | 1 | 1 | 1 |
| 3% | 2 | 1 | 0 |
| 5% | 277 | 155 | 4 |

The [registry definitions](https://clinicaltrials.gov/policy/results-definitions) apply the frequency threshold to other, nonserious events by group. In each of the four trials with a positive nonserious family at a 5% threshold, **only one group reached 5%, with a single affected participant in a group of 9–13**. See [all four groups](small_groups.csv).

For example, [KEYNOTE-966](https://clinicaltrials.gov/study/NCT04003636?tab=results) lists nonserious vasculitis in 2/529 and 1/534 participants in the first-course groups. Only the second-course group, with 1/10, crossed 5%. A review limited to the principal arms could miss why this term appeared. Threshold groups differ in size and trial design. These observations do not identify a causal effect of the reporting rule.

### Why matching a count takes more work

In [KEYNOTE-789, Table 3](https://pmc.ncbi.nlm.nih.gov/articles/PMC11608596/), any-grade myositis was reported in 2/245 versus 1/246, with 2 versus 0 at grades 3–5. The [registry serious-event counts](https://clinicaltrials.gov/study/NCT03515837?tab=results) in those groups were also 2 versus 0. A separate crossover group had 0/50. Severity grade and regulatory seriousness measure different things, even when the numbers happen to match.

[KEYNOTE-045, Table 2](https://pubmed.ncbi.nlm.nih.gov/31050707/) reported treatment-related arthralgia in 9/266 versus 17/255 participants with a 2017 cutoff. The [registry](https://clinicaltrials.gov/study/NCT02256436?tab=results) listed 30/266 versus 31/255 in its first-course nonserious event section with a later cutoff. Those figures address different questions. The [table audit](table_review.csv) records population, timing, scope and interpretation for each of 59 table and footnote hits across the full dictionary.

## Methods in brief

We searched ClinicalTrials.gov for randomized interventional neoplasm studies with a phase III designation, posted results and one or more of seven checkpoint inhibitors. Thirteen also carried a phase II designation. A fixed dictionary of 74 labels separated the seven named families from broader labels such as unspecified arthritis and symptoms such as arthralgia. We used any positive affected count across all groups, including controls, small cohorts and retreatment. We retained missing cells and avoided summing patients across terms or groups.

Registry references and a Europe PMC search yielded 1,056 candidate links to 925 PubMed records across 248 trials. Of 352 trial–article pairs evaluated in context, 116 met the comparison criteria, 231 were excluded and five were set aside as uncertain. We examined main article text and tables for the 116 included reports and could screen 93 supplemental files or archive members covering 44 reports from 42 trials.

**Why 202 trials remain unassessed**  

| Last step reached | Trials |
|---|---:|
| No PubMed link found by the specified searches | 46 |
| Link found, no accessible article XML | 62 |
| XML available, no report passed the initial screen | 22 |
| Context reviewed, no report included | 72 |
| Eligible full text compared | 92 |
| **Total** | **294** |

The separate [abstract screen](candidate_text_hits.csv) identified two further myositis leads in trials outside the eligible full-text set ([PMID 39798578](https://pubmed.ncbi.nlm.nih.gov/39798578/) and [PMID 41698381](https://pubmed.ncbi.nlm.nih.gov/41698381/)). We kept these outside the main comparison. Lack of accessible XML cannot establish that a result was unpublished.

## Robustness and interpretation

A separate implementation reconstructed 377 trial–family rows across all scopes, 51 summary rows and 25 summary fields from the coded extracts. An additional AI-assisted source check covered all 24 publication-visible pairs for the named families. Exact matching of exported terms after case folding preserved the 14 overlaps. Excluding myositis/rhabdomyolysis composite mentions and explicit zeros left 13/94. Also excluding a fatal event with concurrent myositis and myocarditis left 12/94. The [sensitivity calculations](sensitivity.json) test coded labels. They do not adjudicate clinical diagnoses.

The analysis is descriptive and exploratory. The registry search was restricted to seven drugs, and the label set was chosen after inspecting the available terminology. An AI system performed extraction, eligibility assessment and contextual review. There was no independent human or clinician adjudication. Availability of articles and supplements is selective. Search and transcription errors, reclassifications, unexamined images, differences in follow-up, attribution, counted populations and thresholds all limit interpretation. Some reports or event groups cover subsets. The sample cannot support estimates of incidence, comparative toxicity, missed cases, sponsor conduct or clinical risk.

**Practical use.** Before pooling rare events, retrieve both the registry and report, map each safety group to its treatment period, and check the event definition, analysis population, cutoff and reporting threshold. The [decision log](review_decisions.csv) and [group extract](registry_events.csv) allow reviewers to challenge the mapping. For corrections, identify the NCT number, PMID and source table or group, with public aggregate data only.

## Sources and attribution

Source data from [ClinicalTrials.gov](https://clinicaltrials.gov/), U.S. National Library of Medicine, processed on 22 December 2026 (API data timestamp `2026-12-22T10:00:05`) and retrieved 24 December 2026. We selected and reorganized fields, normalized terms, linked publications and calculated summary counts. See [terms of use](https://clinicaltrials.gov/about-site/terms-conditions). The records are maintained by their submitters and may change.

Literature metadata and XML were accessed through [Europe PMC](https://europepmc.org/), [PubMed](https://pubmed.ncbi.nlm.nih.gov/) and [NIH NLM NCBI PubMed Central Article Datasets on AWS](https://registry.opendata.aws/ncbi-pmc/) on 24 December 2026. Source articles and supplements retain their respective rights. The distribution contains derived data, identifiers, links, original annotations and code. No raw full texts or supplemental documents are included. No source provider or trial sponsor endorses this independent work. No warranty is made as to accuracy or completeness.
