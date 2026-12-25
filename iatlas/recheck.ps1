#requires -Version 7.0
# Read the public study dictionaries and clinical tables. Only aggregate counts
# leave memory. Run from PowerShell 7.2+ without verbose or transcript logging.
$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
$base = 'https://www.cbioportal.org/api/studies'
$keys = @(
    'mel_iatlas_riaz_nivolumab_2017','mel_iatlas_hugo_ucla_2016',
    'rcc_iatlas_immotion150_2018','mel_iatlas_liu_2019',
    'brca_iatlas_anders_2022','blca_iatlas_imvigor210_2017',
    'ccrcc_iatlas_choueiri_2016','gbm_iatlas_prins_2019',
    'paad_iatlas_prince_2022','mel_iatlas_gide_2019'
)
function Measure-Study([string]$study) {
    $attributes = Invoke-RestMethod -Uri "$base/$study/clinical-attributes" -TimeoutSec 60
    $patients = @{}
    $samples = @{}
    $owners = @{}
    $entries = 0
    foreach ($kind in 'PATIENT','SAMPLE') {
        $rows = Invoke-RestMethod -Uri "$base/$study/clinical-data?clinicalDataType=$kind" -TimeoutSec 60
        foreach ($row in $rows) {
            $entries++
            if ($row.studyId -cne $study -or !$row.patientId) {throw 'Unexpected study or missing patient key'}
            if ($kind -eq 'PATIENT') {
                $key = $row.patientId
                $units = $patients
            } else {
                $key = $row.sampleId
                if (!$key -or ($owners.ContainsKey($key) -and $owners[$key] -cne $row.patientId)) {throw 'Invalid specimen link'}
                $owners[$key] = $row.patientId
                $units = $samples
            }
            if (!$units.ContainsKey($key)) {$units[$key] = @{}}
            $field = $row.clinicalAttributeId
            if ($units[$key].ContainsKey($field)) {throw 'Repeated unit and clinical field'}
            $units[$key][$field] = ([string]$row.value).Trim().ToUpperInvariant()
        }
    }
    $a = [ordered]@{
        study=$study; fields=$attributes.Count; entries=$entries
        patients=$patients.Count; samples=$samples.Count; repeat_patients=0
        os_living=0; os_deceased=0; paired_status=0; pfs_deceased=0; pfs_living=0
        os_living_pfs_deceased=0; pfs_progressed=0; pfs_not_progressed=0
        pd_true_pfs1=0; pd_false_pfs0=0; pd_true_pfs0=0; pd_false_pfs1=0
        pfs_longer_than_os=0; pfs_longer_by_over_one_month=0
        assessed_patients=0; responding_patients=0; assessed_samples=0; responding_samples=0
        sd_patients=0; sd_samples=0; sd_nonresponder_benefit_no_pd=0
        pre=0; on=0; has_sample_type=('SAMPLE_TYPE' -in $attributes.clinicalAttributeId)
        both_positive=0; one_positive=0; sample_type_absent=0; bladder_with_metastasis_label=0
    }
    $sd = @{}
    $byOwner = @{}
    foreach ($id in $samples.Keys) {
        $owner = $owners[$id]
        if (!$patients.ContainsKey($owner)) {throw 'Missing linked patient'}
        $byOwner[$owner] = 1 + [int]$byOwner[$owner]
        $p = $patients[$owner]
        $s = $samples[$id]
        if ($s.SAMPLE_TREATMENT -eq 'PRE') {$a.pre++}
        if ($s.SAMPLE_TREATMENT -eq 'ON') {$a.on++}
        if ($p.RESPONDER -in 'TRUE','FALSE') {$a.assessed_samples++}
        if ($p.RESPONDER -eq 'TRUE') {$a.responding_samples++}
        if ($s.RESPONSE -eq 'STABLE DISEASE') {
            $a.sd_samples++
            $sd[$owner] = 1
            if ($p.RESPONDER -eq 'FALSE' -and $p.CLINICAL_BENEFIT -eq 'TRUE' -and $p.PROGRESSION -eq 'FALSE') {
                $a.sd_nonresponder_benefit_no_pd++
            }
        }
        if ($a.has_sample_type) {
            $m = $s.SAMPLE_TYPE -eq 'METASTASIS'
            $d = $s.METASTASIZED -eq 'TRUE'
            if ($m -and $d) {$a.both_positive++}
            if ($m -xor $d) {$a.one_positive++}
            if (!$s.SAMPLE_TYPE) {$a.sample_type_absent++}
            if ($m -and $s.BIOPSY_SITE -eq 'BLADDER') {$a.bladder_with_metastasis_label++}
        }
    }
    $a.sd_patients = $sd.Count
    foreach ($id in $patients.Keys) {
        $p = $patients[$id]
        if ($byOwner[$id] -ne [int]$p.SAMPLE_COUNT) {throw 'Sample count mismatch'}
        if ($byOwner[$id] -gt 1) {$a.repeat_patients++}
        if ($p.RESPONDER -in 'TRUE','FALSE') {$a.assessed_patients++}
        if ($p.RESPONDER -eq 'TRUE') {$a.responding_patients++}
        if ($p.OS_STATUS -eq '0:LIVING') {$a.os_living++}
        if ($p.OS_STATUS -eq '1:DECEASED') {$a.os_deceased++}
        if ($p.PFS_STATUS -eq '1:DECEASED') {$a.pfs_deceased++}
        if ($p.PFS_STATUS -eq '0:LIVING') {$a.pfs_living++}
        if ($p.PFS_STATUS -eq '1:PROGRESSED') {$a.pfs_progressed++}
        if ($p.PFS_STATUS -in '0:NOT_PROGRESSED','0:NOT PROGRESSED') {$a.pfs_not_progressed++}
        if (!$p.PFS_STATUS -or !$p.OS_STATUS) {continue}
        $a.paired_status++
        if ($p.OS_STATUS -eq '0:LIVING' -and $p.PFS_STATUS -eq '1:DECEASED') {$a.os_living_pfs_deceased++}
        if (!$p.OS_MONTHS -or !$p.PFS_MONTHS) {continue}
        $delta = [decimal]::Parse($p.PFS_MONTHS,[cultureinfo]::InvariantCulture) - [decimal]::Parse($p.OS_MONTHS,[cultureinfo]::InvariantCulture)
        if ($delta -gt 0) {$a.pfs_longer_than_os++}
        if ($delta -gt 1) {$a.pfs_longer_by_over_one_month++}
        if ($p.PROGRESSION -in 'TRUE','FALSE' -and $p.PFS_STATUS -match '^[01]:') {
            $pair = 'pd_' + $p.PROGRESSION.ToLowerInvariant() + '_pfs' + $p.PFS_STATUS[0]
            $a[$pair]++
        }
    }
    [pscustomobject]$a
}
$results = foreach ($study in $keys) {Measure-Study $study}
$results | ConvertTo-Json -Depth 4
