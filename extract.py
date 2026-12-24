"""Extract posted group statistics without collapsing symptoms, event sections, or safety populations."""
from pathlib import Path
import os,csv,json,re,collections
from registry import digest
os.chdir(Path(__file__).resolve().parent)
def read(p):return json.loads(Path(p).read_bytes())
def rows(p):
    with open(p,encoding='utf-8-sig',newline='') as f:return list(csv.DictReader(f))
def write(p,items,cols=None):
    with open(p,'w',encoding='utf8',newline='') as f:
        w=csv.DictWriter(f,fieldnames=cols or list(items[0]),lineterminator='\n')
        w.writeheader();w.writerows(items)
def norm(s):return ' '.join(s.lower().split())
def druglist(p):
    text=' '.join(i['name']+' '+' '.join(i.get('otherNames',[])) for i in p['armsInterventionsModule'].get('interventions',[])).lower()
    a=['pembrolizumab','nivolumab','atezolizumab','ipilimumab','durvalumab','avelumab','cemiplimab']
    ans=[x for x in a if x in text]
    if not ans:
        if re.search('medi[ -]?4736',text):ans=['durvalumab']
        elif re.search('bms[ -]?936558|ono[ -]?4538',text):ans=['nivolumab']
    return ' | '.join(ans)
def main():
    terms={r['term']:r for r in rows("terms.csv")}
    out=[];trials=[];windows=[]
    for n,sha in read("snapshot.json")["ids"].items():
        st=read('ct/'+n+'.json')
        assert digest(st)==sha
        p=st['protocolSection'];m=p['identificationModule'];s=p['statusModule']
        a=st['resultsSection']['adverseEventsModule'];gs={g['id']:g for g in a['eventGroups']}
        drug=druglist(p)
        assert m['nctId']==n and drug,(n,drug)
        positive=set()
        for section,prefix in [('seriousEvents','serious'),('otherEvents','other')]:
            for j,e in enumerate(a.get(section,[])):
                term=norm(e['term'])
                if term not in terms:continue
                label=terms[term]
                for k,v in enumerate(e.get('stats',[])):
                    g=gs[v['groupId']]
                    if (v.get('numAffected') or 0)>0:positive.add((section,label['family'],label['scope']))
                    out.append(dict(nct=n,section=section,event_index=j,stat_index=k,group_id=g['id'],group_title=g['title'],
                        term=e['term'],family=label['family'],scope=label['scope'],affected=v.get("numAffected"),at_risk=v.get("numAtRisk"),
                        events=v.get("numEvents"),group_n=g.get(prefix+'NumAtRisk'),vocabulary=e.get('sourceVocabulary'),
                        organ_system=e.get("organSystem"),threshold_pct=a.get('frequencyThreshold') if prefix=='other' else '',
                        source=f"https://clinicaltrials.gov/study/{n}?tab=results"))
        d=p['designModule']
        trials.append(dict(nct=n,phase='/'.join(d['phases']),status=s.get('overallStatus'),drugs=drug,groups=len(gs),
            serious_listed=len(a.get('seriousEvents',[])),other_listed=len(a.get('otherEvents',[])),threshold=a.get('frequencyThreshold'),
            serious_specific=int(any(x[0]=='seriousEvents' and x[2]=='specific' for x in positive)),
            other_specific=int(any(x[0]=='otherEvents' and x[2]=='specific' for x in positive)),
            any_specific=int(any(x[2]=='specific' for x in positive)),any_target=int(bool(positive)),
            families=' | '.join(sorted({x[1] for x in positive})),first_results=s.get('resultsFirstPostDateStruct',{}).get("date"),
            updated=s.get('lastUpdatePostDateStruct',{}).get("date"),source="https://clinicaltrials.gov/study/"+n+"?tab=results",
            acronym=m.get('acronym'),condition=' | '.join(p['conditionsModule'].get('conditions',[]))))
        windows.append(dict(nct=n,title=m.get("briefTitle"),acronym=m.get('acronym'),official=m.get("officialTitle"),timeframe=a.get("timeFrame"),description=a.get("description"),
            condition='; '.join(p['conditionsModule'].get('conditions',[])),groups=' | '.join(g.get("title","") for g in a["eventGroups"])))
    write('trials.csv',trials);write('registry_events.csv',out);write('local_context.csv',windows)
    data=[]
    for f in ['ALL','specific','broad','symptom']+sorted(set(r['family'] for r in out)):
        def count(section=None,phase=None):
            return len({r['nct'] for r in out if (f=='ALL' or r['family']==f or r['scope']==f) and
                (r['affected'] or 0)>0 and (not section or r['section']==section) and (not phase or r['nct'] in phase)})
        pure={r['nct'] for r in trials if r["phase"]=="PHASE3"}
        data.append(dict(category=f,any_section=count(),serious=count('seriousEvents'),other=count('otherEvents'),both=count("seriousEvents")+count("otherEvents")-count(),phase3_only=count(phase=pure)))
    write("family_counts.csv",data)
    print("Trials",len(trials),"Event group records",len(out))
if __name__=='__main__':main()
