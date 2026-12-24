"""Candidate search via Europe PMC. Research cache only, never redistribute abstracts or articles."""
from pathlib import Path
import os, json,time,urllib.parse as U,urllib.request as R,sys,concurrent.futures as C,re,hashlib
from collections import Counter
from lxml import etree as E
os.chdir(Path(__file__).resolve().parent)
def read(p):return json.loads(Path(p).read_bytes())
def save(p,d):Path(p).write_bytes(json.dumps(d,ensure_ascii=False).encode())
def get(url,timeout=40):
    req=R.Request(url,headers={"User-Agent":"ICI reporting audit/1.0","Accept-Encoding":"gzip"})
    with R.urlopen(req,timeout=timeout) as f:
        b=f.read(30000000)
        if f.headers.get('Content-Encoding')=='gzip':
            import gzip
            b=gzip.decompress(b)
        return b
def iter_refs():
    for n in read("snapshot.json")['ids']:
        for item in read("ct/"+n+".json")['protocolSection'].get('referencesModule',{}).get('references',[]):
            if item["type"] in ("RESULT","DERIVED"):yield n,item
def tasks():
    ids=sorted(set(a['pmid'] for n,a in iter_refs() if a.get('pmid')))
    for kind,arr,k in [('pm',ids,35),('nct',list(read("snapshot.json")['ids']),15)]:
        for j in range(0,len(arr),k):
            sub=arr[j:j+k]
            q=('(EXT_ID:('+' OR '.join(sub)+') AND SRC:MED)' if kind=='pm' else '(TITLE_ABS:('+' OR '.join(sub)+') AND SRC:MED)')
            yield kind+str(j//k).zfill(3),q
def meta(t):
    label,q=t
    dest=Path('cache')/(label+'.json')
    if dest.exists():return
    for attempt in range(3):
        try:
            url='https://www.ebi.ac.uk/europepmc/webservices/rest/search?'+U.urlencode(dict(query=q,resultType='core',format='json',pageSize=1000))
            response=json.loads(get(url))
            assert len(response['resultList']['result'])==response['hitCount']
            save(dest,response);print(label,response['hitCount'],flush=True)
            return
        except Exception as e:
            if attempt==2:print(label,'ERROR',str(e)[:120],flush=True)
            time.sleep(2*(attempt+1))
def catalog():
    pages={}
    for label,q in tasks():
        dest=Path("cache")/(label+".json")
        if not dest.exists():continue
        for p in read(dest)["resultList"]["result"]:
            if p.get("pmid"):pages[p["pmid"]]=p
    return pages
def links(pages):
    links={}
    ids=set(read("snapshot.json")['ids'])
    for n,r in iter_refs():
        if r.get('pmid'):links[n,r["pmid"]]=r["type"]
    for pm,item in pages.items():
        for n in set(re.findall(r'NCT\d{8}',(item.get("abstractText","")+" "+item.get('title','')).upper())) & ids:
            links.setdefault((n,pm),'TITLE_ABS')
    return links
def xml(pmc):
    dest=Path("xml")/(pmc+".xml")
    if dest.exists():return "cached"
    for u in [f"https://www.ebi.ac.uk/europepmc/webservices/rest/{pmc}/fullTextXML",f"https://pmc-oa-opendata.s3.amazonaws.com/{pmc}.1/{pmc}.1.xml",f"https://pmc-oa-opendata.s3.amazonaws.com/{pmc}.2/{pmc}.2.xml"]:
        try:
            data=get(u,35)
            doc=E.fromstring(data,parser=E.XMLParser(resolve_entities=False,no_network=True))
            if doc.find('body') is None or pmc[3:] not in [a.text.replace("PMC","") for a in doc.findall('front/article-meta/article-id') if a.text]:continue
            dest.write_bytes(data)
            return "epmc" if 'ebi.' in u else "pmc_oa"
        except Exception:pass
    return "absent"
def run():
    Path('cache').mkdir(exist_ok=True);Path('xml').mkdir(exist_ok=True)
    with C.ThreadPoolExecutor(max_workers=3) as ex:
        list(ex.map(meta,list(tasks())[:2] if "test" in sys.argv else tasks()))
        data=catalog()
        targets=sorted(set(i['pmcid'] for i in data.values() if i.get('pmcid') and i.get('isOpenAccess')=='Y'))
        print('records',len(data),'pairs',len(links(data)),'oa',len(targets),'pmcs',sum(bool(a.get('pmcid')) for a in data.values()),flush=True)
        if "test" in sys.argv:return
        ctr=Counter()
        for j,k in enumerate(ex.map(xml,targets)):
            ctr[k]+=1
            if j%25==24:print(j+1,ctr,flush=True)
        print(ctr)
if __name__=='__main__':run()
