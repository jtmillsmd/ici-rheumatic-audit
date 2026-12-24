"""Broad exploratory screen. Metadata linked by PMID only. Preserve no source abstracts."""
from screen import matches
from literature import catalog
from extract import rows,write
def run():
    metadata=catalog()
    audit=[];whitelist={r["nct"] for r in rows("review_decisions.csv") if r['decision']=='include'}
    for r in rows('publication_links.csv'):
        m=metadata.get(r["pmid"],{})
        spans=dict(title=m.get("title",""),abstract=m.get("abstractText",""))
        for part,text in spans.items():
            for term in {s['term']:s for s in matches(text)}.values():
                audit.append(dict(nct=r['nct'],pmid=r["pmid"],location=part,**term,matched_trial=int(r['nct'] in whitelist),pubmed=r['pubmed']))
    write("candidate_text_hits.csv",audit)
    print("All candidate links",len(audit),len({a["nct"] for a in audit}))
    print("Without main match",len({a["nct"] for a in audit if not a["matched_trial"]}))
    specific={(a['nct'],a['pmid'],a['family']) for a in audit if not a['matched_trial'] and a['scope']=='specific'}
    print("Specific terms at unmatched trials",len(specific))
    for n,p,f in sorted(specific):print(n,p,f,metadata[p].get('title','')[:68])
if __name__=='__main__':run()
