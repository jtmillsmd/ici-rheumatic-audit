"""Reversible, lexical screen of accessible full reports. No quotes leave the local working files."""
from match import *
from supplements import make_matcher,fold
from collections import defaultdict
import hashlib
matcher,lex=make_matcher(Path("terms.csv"))
def matches(s):
    return [lex[m.group()] for m in matcher.finditer(fold(s))]
def blocks(root):
    body=root.find("body")
    for index,t in enumerate(list(body.iter("table-wrap"))+root.findall("floats-group//table-wrap")):
        name=tx(t.find("label")) or t.get('id') or 'table '+str(index+1)
        caption=tx(t.find("caption"))
        for i,tr in enumerate(t.iter("tr")):
            cells=[tx(n) for n in tr if n.tag in ("td","th")]
            if cells:
                yield 'table',name,i,' | '.join(cells),caption
        for i,f in enumerate(t.iter("table-wrap-foot")):
            yield 'footnote',name,i,tx(f),caption
    for i,p in enumerate(body.iter("p")):
        if any(n.tag in ("table-wrap","fig","supplementary-material","caption") for n in p.iterancestors()):continue
        section=' / '.join(reversed([tx(n.find("title")) for n in p.iterancestors() if n.tag=="sec" and n.find("title") is not None]))
        clean=compact("".join(p.xpath(".//text()[not(ancestor::table-wrap or ancestor::fig or ancestor::supplementary-material or ancestor::caption)]")))
        yield 'body',section[:140],i,clean,''
def scan():
    info=[];hits=[];examples=[];timing=[]
    seen={}
    for link in rows('article_targets.csv'):
        n,pm,pmc=keys0=(link['nct'],link['pmid'],link['pmcid'])
        rec=dict(nct=n,pmid=pm,pmcid=pmc)
        if pmc not in seen:
            root=xml_root(pmc)
            assert root is not None and pm in [tx(e) for e in root.findall("front/article-meta/article-id") if e.get('pub-id-type')=='pmid'],(pmc,pm)
            d=hashlib.sha256(Path('xml',pmc+'.xml').read_bytes()).hexdigest()
            seen[pmc]=list(blocks(root)),d
        content,d=seen[pmc]
        info.append(dict(**rec,xml_sha256=d))
        for kind,label,i,txt,caption in content:
            found=matches(txt)
            if kind=='body' and has(r'data cut.?off|follow.up (?:duration|time)|safety population|as.treated population|safety (?:analysis|analyses) (?:set|included)|safety was (?:evaluated|assessed)|adverse events were (?:monitored|collected|recorded|summarized|reported|evaluated|graded)|data cutoff',txt):
                timing.append(dict(**rec,section=label,index=i,context=txt[:1200]))
            for term in {a['term']:a for a in found}.values():
                # Never treat detection as evidence of a matched count.
                hit=dict(**rec,location=kind,locator=(label if kind!='body' else 'body')[:50],index=i,**term)
                hits.append(hit)
                examples.append(dict(**hit,heading=label,caption=caption[:200],context=txt[:2000]))
    write("article_hashes.csv",info)
    write("main_mentions.csv",hits)
    write("local_examples.csv",examples);write("local_timing.csv",timing)
    print(len(info),len(hits),Counter(r['location'] for r in hits),len(timing))
if __name__=='__main__':scan()
