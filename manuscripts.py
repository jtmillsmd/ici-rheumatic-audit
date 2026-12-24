"""Obtain only XML exposed by the PMC public cloud distribution (includes author manuscripts)."""
from literature import *
def pmc(pmc):
    dest=Path("xml")/(pmc+'.xml')
    if dest.exists():return "cached"
    for v in ('1','2'):
        try:
            data=get(f"https://pmc-oa-opendata.s3.amazonaws.com/{pmc}.{v}/{pmc}.{v}.xml",20)
            doc=E.fromstring(data,parser=E.XMLParser(resolve_entities=False,no_network=True))
            if doc.find("body") is None or pmc[3:] not in [a.text.replace("PMC","") for a in doc.findall("front/article-meta/article-id") if a.text]:continue
            dest.write_bytes(data)
            return 'public'
        except Exception:pass
    return 'unavailable'
if __name__=="__main__":
    Path("xml").mkdir(exist_ok=True)
    seen=set()
    for z in range(int(sys.argv[1]) if len(sys.argv)>1 else 1):
        data=catalog()
        targets=sorted(set(i["pmcid"] for i in data.values() if i.get('pmcid') and (i.get('authMan')=='Y' or i.get('isOpenAccess')=='Y'))-seen)
        seen.update(targets)
        if targets:
            with C.ThreadPoolExecutor(max_workers=5) as pool:
                print(z,len(data),len(targets),Counter(pool.map(pmc,targets)),flush=True)
        if len(sys.argv)>1 and z+1<int(sys.argv[1]):time.sleep(12)
