# Interpreting clinical outcomes in ten iAtlas cohorts

**Independent, AI-assisted audit of the public cBioPortal release · 24 December 2026, Eastern time**

The [study catalog](https://www.cbioportal.org/api/studies) contained ten public IDs with `_iatlas_`. We checked 351 study-specific clinical fields and 33,774 recorded entries across 1,049 within-study patient records and 1,127 specimens. People may appear in more than one study. This companion analysis is separate from the trial-reporting audit on the default branch.

**Use the overall survival field for vital status. Confirm how each cohort defines progression, censoring and the start of follow-up before estimating survival.** Counts below describe the harmonized release. The comparisons do not establish errors in the original clinical trials or justify changing any individual record.

[Aggregate results for all ten cohorts](check.json) · [Reproduction script](recheck.ps1) · [Methods and attribution](#reproduction)

## Survival labels

Two cohorts display `0:Living` and `1:Deceased` in `PFS_STATUS`. These status labels could cause readers to confuse progression-free survival (PFS) with overall survival (OS).

| Study | Paired OS and PFS statuses | PFS labeled deceased | OS living with PFS labeled deceased |
|---|---:|---:|---:|
| [Choueiri, kidney cancer](https://www.cbioportal.org/study/summary?id=ccrcc_iatlas_choueiri_2016) | 16 of 16 | 13 | 8 |
| [Cloughesy and Prins, glioblastoma](https://www.cbioportal.org/study/summary?id=gbm_iatlas_prins_2019) | 29 of 30 | 28 | 7 |

The [kidney cancer](https://pmc.ncbi.nlm.nih.gov/articles/PMC5106340/) and [glioblastoma](https://pmc.ncbi.nlm.nih.gov/articles/PMC6408961/) methods both count progression or death. Progression while alive can explain the 15 pairs. For glioblastoma, also reconcile registration in the paper with treatment start in the [dictionary](https://www.cbioportal.org/api/studies/gbm_iatlas_prins_2019/clinical-attributes).

In the [Liu dictionary](https://www.cbioportal.org/api/studies/mel_iatlas_liu_2019/clinical-attributes), the PFS status description ends at death, while PFS time ends at documented progression. The status field contains 87 progressed and 35 not-progressed labels. The [paper](https://pmc.ncbi.nlm.nih.gov/articles/PMC6898788/) censors cases without documented progression at the last known progression-free date. Check that the imported event and time use the same rule.

## PRINCE

The [pancreatic cancer release](https://www.cbioportal.org/study/summary?id=paad_iatlas_prince_2022) contains **53 living, 20 deceased and one missing** OS status. [Padrón et al.](https://pmc.ncbi.nlm.nih.gov/articles/PMC9205784/) reported 78 deaths in the 105-person efficacy population at the 24 March 2021 cutoff. A subset of that population could contain at most 27 people without a recorded death **if the cutoff and coding match**. The 53 living labels exceed that conditional bound by 26.

In the [public iAtlas PRINCE transformation](https://github.com/CRI-iAtlas/iatlasManifests/blob/017c523cf2b6c1d783900f58fc6c08801eb39a61/R/features_to_samples_prince.R#L23-L61), OS is 1 when the last-known-alive date for censored participants is present. PFI_1 is 1 when the PFS censoring date is missing. [cBioPortal](https://docs.cbioportal.org/user-guide/faq/) uses OS status 1 for deceased. The script may represent a different release or have an intermediate recode. Confirm the source population, freeze date, missing-date semantics and event mapping before using the survival data.

## Gide

In [75 melanoma patient records](https://www.cbioportal.org/study/summary?id=mel_iatlas_gide_2019), the `PROGRESSION` flag for a progressive-disease response and the leading digit of `PFS_STATUS` agreed in all 75 paired comparisons. There were 24 true/1 pairs and 51 false/0 pairs. A patient can initially respond or have stable disease and progress later. Exact agreement alone cannot establish how the source flag was derived.

The [paper](https://doi.org/10.1016/j.ccell.2019.01.003) describes 120 patients overall. The narrower [Table 1 population of 105](https://www.whba1990.org/uploads/4/0/1/1/4011882/karagiannis_gide_et_al._2019_cancer_cell.pdf#page=4) had 14 patients with stable disease, including eight durable responders. The other six progressed by six months. The portal has 11 patients with stable disease.

**Conditional check.** If the 75 belong to the Table 1 cohort and classifications and follow-up match, at least three of those 11 would have progressed. Counting every progressive-disease response as a PFS event would then imply at least 24 + 3 = 27 events, versus 24 flagged. [Modified RECIST wording](https://www.cbioportal.org/api/studies/mel_iatlas_gide_2019/clinical-attributes) and uncertain cohort overlap limit that comparison. Separately, one PFS time exceeded OS by at most a month. Check timing precision, start dates and censoring.

## Specimen origin

Across all four studies listing `SAMPLE_TYPE`, the set of specimens labeled metastasis coincided with those marked `METASTASIZED = TRUE`.

| Cohort | Both positive | Only one positive | Missing sample type | Specimens |
|---|---:|---:|---:|---:|
| [IMvigor210](https://www.cbioportal.org/study/summary?id=blca_iatlas_imvigor210_2017) | 325 | 0 | 22 | 347 |
| [Liu](https://www.cbioportal.org/study/summary?id=mel_iatlas_liu_2019) | 112 | 0 | 10 | 122 |
| [IMmotion150](https://www.cbioportal.org/study/summary?id=rcc_iatlas_immotion150_2018) | 263 | 0 | 0 | 263 |
| [Anders](https://www.cbioportal.org/study/summary?id=brca_iatlas_anders_2022) | 31 | 0 | 0 | 31 |

The last two cohorts have no variation in these indicators. In IMvigor210, 176 specimens with bladder as the biopsy site carry the metastasis label, reproducing the observation in [Datahub issue 2409](https://github.com/cBioPortal/datahub/issues/2409). [Balar et al.](https://pmc.ncbi.nlm.nih.gov/articles/PMC5568632/) describe both primary and metastatic tissue in cohort 1. A biopsy location, a disease-stage flag or a missing entry alone cannot establish lesion origin. Confirm the source specimen annotation.

## Response and denominators

- **Stable disease.** All 270 stable-disease specimens from 247 within-study patients linked to a false `RESPONDER`, true `CLINICAL_BENEFIT` and false `PROGRESSION`. The harmonized flags lack the duration criteria in the [Anders](https://pmc.ncbi.nlm.nih.gov/articles/PMC8819787/) clinical benefit definition and the [PRINCE](https://pmc.ncbi.nlm.nih.gov/articles/PMC9205784/) disease control definition.
- **Repeated specimens.** Riaz, PRINCE and Gide included 43, 19 and 16 patients with multiple samples. Counting each annotated PRINCE patient once gives 31/66 responders (46.97%). Repeating those responses once per linked specimen gives 38/85 (44.71%), a shift of −2.26 percentage points. This measures the effect of weighting, with no inference about treatment efficacy.
- **Timing.** The [Hugo study description](https://www.cbioportal.org/api/studies/mel_iatlas_hugo_ucla_2016) describes pretreatment tumors. `SAMPLE_TREATMENT` has 26 PRE and one ON. The [paper](https://pmc.ncbi.nlm.nih.gov/articles/PMC4808437/) includes early on-treatment tissue. Check collection dates for baseline analyses.

## Reproduction

Run `pwsh -NoProfile -File ./recheck.ps1` with PowerShell 7.2 or later. The script reads the public study dictionaries and patient and sample clinical endpoints, joins within study in memory and emits only aggregate JSON. It uses no account or restricted datasets. Compare the output with [the frozen counts](check.json). Future releases or API pagination changes may yield different results.

- Status tallies count recorded text after case normalization. A zero tally can also indicate that the field is absent. Verify field availability in the study dictionary. For the response and PFS comparison, require both times, both statuses and a recorded boolean progressive-disease flag. The script checks the first PFS digit without assigning clinical meaning to it.
- For weight comparisons, `assessed` means a recorded true or false responder flag. For specimen type, the script counts each positive flag, treating missing entries as lacking a positive indication. A missing value remains unknown.
- A separate implementation reproduced all counts used in this report. Neither source-to-portal mappings nor patient outcomes have been independently adjudicated by a clinician. The public tables and questions contain no individual records.

Credit to the original investigators, the [Cancer Research Institute iAtlas](https://cri-iatlas.org/about/) and [cBioPortal](https://www.cbioportal.org/). The derived aggregate database is available under [ODbL 1.0](https://opendatacommons.org/licenses/odbl/1-0/). Linked articles, datasets and upstream code retain their own terms.
