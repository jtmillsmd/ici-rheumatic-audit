"""Fetch de-identified study-level fields, not people or study documents."""
from pathlib import Path
import json,urllib.request as u,urllib.parse as p,datetime,time,hashlib
D=Path(__file__).resolve().parent
BASE="https://clinicaltrials.gov/api/v2/"
CRITERIA={"query.intr":"pembrolizumab OR nivolumab OR atezolizumab OR ipilimumab OR durvalumab OR avelumab OR cemiplimab","query.cond":"Neoplasms","query.term":"AREA[StudyType]INTERVENTIONAL AND AREA[DesignAllocation]RANDOMIZED AND AREA[Phase]PHASE3 AND AREA[HasResults]true"}
FIELDS="IdentificationModule,StatusModule,ConditionsModule,DesignModule,ArmsInterventionsModule,ReferencesModule,AdverseEventsModule,ParticipantFlowModule"
def get(url):
    for i in range(4):
        try:
            req=u.Request(url,headers={"User-Agent":"Oncology reporting audit/1.0","Accept":"application/json","Accept-Encoding":"gzip"})
            with u.urlopen(req,timeout=90) as f:
                b=f.read()
                if f.headers.get('Content-Encoding')=='gzip':
                    import gzip
                    b=gzip.decompress(b)
                return json.loads(b)
        except u.HTTPError as e:
            if e.code==400:raise ValueError(e.read(500))
            if i==3:raise
        except Exception:
            if i==3:raise
        time.sleep(3*(i+1))
def digest(d):return hashlib.sha256(json.dumps(d,sort_keys=True,separators=(',',':')).encode()).hexdigest()
def save(path,obj):path.write_bytes((json.dumps(obj,ensure_ascii=False,indent=1)+'\n').encode())
def fetch():
    start=datetime.datetime.now(datetime.timezone.utc).isoformat()
    version=get(BASE+"version")
    print("Version",version,flush=True)
    params=dict(CRITERIA,fields=FIELDS,countTotal="true",pageSize=40)
    folder=D/'ct';folder.mkdir(exist_ok=True)
    seen={}
    while True:
        pg=get(BASE+"studies?"+p.urlencode(params))
        if not seen:total=pg['totalCount']
        for study in pg['studies']:
            nid=study['protocolSection']['identificationModule']['nctId']
            assert nid not in seen
            seen[nid]=digest(study)
            save(folder/(nid+'.json'),study)
        print(len(seen),pg.get("totalCount"),flush=True)
        if not pg.get('nextPageToken'):break
        params['pageToken']=pg["nextPageToken"]
        time.sleep(.5)
    assert len(seen)==total
    save(D/'snapshot.json',dict(source=BASE,query=CRITERIA,fields=FIELDS,retrieved=start,version=version,total=len(seen),ids=dict(sorted(seen.items()))))
if __name__=="__main__":fetch()
