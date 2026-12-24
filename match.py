"""Screen publication candidates, preserve each link and require explicit registration evidence for concordance checks."""
from literature import catalog,links,read,Path,E,re,Counter
from extract import rows,write
from functools import lru_cache
def compact(t):return ' '.join(t.split())
def tx(n):
    if n is None:return ""
    return compact(''.join(n.itertext()))
def xml_root(pmc):
    path=Path('xml/'+pmc+'.xml')
    if not pmc or not path.exists():return None
    return E.fromstring(path.read_bytes(),parser=E.XMLParser(resolve_entities=False,no_network=True))
@lru_cache(None)
def docinfo(pmc):
    root=xml_root(pmc)
    if root is None:return '','',''
    front=tx(root.find('front/article-meta/abstract'))
    tree=root.find('body')
    tabs=tree.findall('.//table-wrap')+root.findall('floats-group//table-wrap')
    valid=tx(tree)+' '+' '.join(tx(t) for t in root.findall('floats-group//table-wrap'))
    return front,valid,' '.join(tx(t) for t in tabs)
def ncts(text):return set(re.findall(r'\bNCT[\s:.-]*(\d{8})\b',text.upper()))
def has(s,t):return bool(re.search(s,t,re.I))
def candidates():
    data=catalog()
    mapping=links(data)
    out=[];lr=[]
    context={r['nct']:r for r in rows('local_context.csv')}
    for (n,pm),origin in sorted(mapping.items()):
        p=data.get(pm,{})
        pmc=p.get('pmcid','')
        title=compact(p.get('title',''))
        abst=compact(p.get("abstractText",""))
        ab,body,tables=docinfo(pmc)
        keys=ncts(' '.join([title,abst,ab,body]))
        n_match=n[3:] in keys
        pubtypes=p.get('pubTypeList',{}).get('pubType',[])
        trial=any(i in pubtypes for i in ("Randomized Controlled Trial","Clinical Trial, Phase III")) or has(r'phase (?:3|iii)\b|randomi[sz](?:ed|ation)',title+' '+abst)
        safety=has(r'adverse (?:events?|reactions?|effects?)|treatment[- ]related|toxicit(?:y|ies)|safety (?:data|population|analysis|outcomes)',body)
        safety_tab=has(r'adverse (?:events?|reactions?|effects?)|treatment[- ]related|toxicit(?:y|ies)|arthralgia|myalgia|myositis|vasculitis',tables)
        screen='no_open_xml' if not body else 'id_unconfirmed' if not n_match else 'multiple_ids' if len(keys)>1 else 'no_trial_signal' if not trial else 'no_body_safety_signal' if not safety else 'inspect'
        scope=re.search(r'protocol|design and rationale|rationale and design|review|case report|meta.analysis|post.hoc|cost.effectiveness|quality.of.life|patient.reported|subgroup|exploratory|subpopulation|economic evaluation|biomarker|subanalysis|sub.analysis|pooled|post hoc|exposure.response',title,re.I)
        rec=dict(nct=n,pmid=pm,pmcid=pmc,oa=p.get('isOpenAccess',''),author_manuscript=p.get('authMan',''),year=p.get("pubYear",""),origin=origin,has_abstract=int(bool(abst)),xml=int(bool(body)),nct_in_text=int(n_match),n_ids=len(keys),trial_signal=int(trial),safety_text=int(safety),safety_table=int(safety_tab),screen=screen,pubmed='https://pubmed.ncbi.nlm.nih.gov/'+pm+'/',doi=p.get('doi',''))
        out.append(rec)
        lr.append(dict(**rec,title=title,marker=scope.group(0) if scope else '',trial_title=context[n]['title']))
    write('publication_links.csv',out)
    write('local_titles.csv',lr)
    target=[a for a in out if a['xml'] and a['nct_in_text'] and a['safety_text'] and a['trial_signal']]
    if target:write('article_targets.csv',target)
    print(len(data),len(out),Counter(a["screen"] for a in out),'targets',len(target))
    for s in ['xml','nct_in_text','safety_table','has_abstract']:
        print(s,len(set(a['nct'] for a in out if a[s])))
if __name__=='__main__':candidates()
