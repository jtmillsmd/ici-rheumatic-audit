"""Generate a standalone HTML audit with trial-level evidence. Standard library only."""
from pathlib import Path
from collections import defaultdict
from html import escape as esc
import json
from extract import rows
from verify_publication import verify

names = dict(myositis='Myositis', vasculitis='Vasculitis', arthritis='Named inflammatory arthritis',
             sarcoid='Sarcoidosis', pmr='Polymyalgia rheumatica', connective_tissue='Connective tissue disease',
             sjogren='Sjögren / sicca')
stages = dict(matched='Matched full text',no_pubmed_link_found='No PubMed link found',
              linked_without_accessible_xml='No accessible XML',full_text_not_eligible_for_review='Did not pass text screen',
              reviewed_no_eligible_report='No eligible report after review')
def split(t):
    return t.split(' | ') if t and t!='UNASSESSED' else []
def pmids(t):
    return ' · '.join(f'<a href="https://pubmed.ncbi.nlm.nih.gov/{s}/">{s}</a>' for s in split(t))
def titles(keys):
    return ', '.join(names[k] for k in names if k in keys)
def badge(label,cl=''):
    return f'<span class="badge {cl}">{esc(label)}</span>'
def cards():
    pos=defaultdict(list)
    for r in rows('registry_events.csv'):
        if r['scope']=='specific' and int(r['affected'] or 0)>0:
            sec='Serious' if r['section']=='seriousEvents' else 'Other'
            group=esc(r['group_title'])
            pos[r['nct']].append(f'<li><b>{esc(r["term"])}</b> · {sec} · {r["affected"]}/{r["at_risk"]} · {r["group_id"]} {group}</li>')
    pubs=defaultdict(list)
    for r in rows('trial_family_evidence.csv'):
        if r['scope']=='specific' and r['publication_terms']:
            a=pmids(r['main_pmids']);b=pmids(r['supplement_pmids'])
            pubs[r['nct']].append('<li><b>'+esc(r['publication_terms'].replace(' | ', ', '))+'</b>'+
               (' · Article '+a if a else '')+(' · Supplement '+b if b else '')+'</li>')
    listing=[]
    for t in sorted(rows('trial_index.csv'),key=lambda t:(-len(set(split(t['same_family'])) & names.keys()),t['stage']!='matched',t['nct'])):
        n=t['nct']; a=esc(t['acronym']); s=t['stage']; trial=s=='matched'
        reg=set(split(t['registry_specific']))
        pub=(set(split(t['main_terms']))|set(split(t['supplement_terms']))) & names.keys()
        overlap=reg&pub
        label=(badge('Same family in both','yes') if overlap else badge('Matched report','look')) if trial else badge('Unassessed')
        flags=[s]
        if reg:flags.append('registry')
        if trial and reg-pub:flags.append('regonly')
        if pub-reg:flags.append('pubonly')
        if overlap:flags.append('both')
        if int(t['supplement_screened']):flags.append('extra')
        if n in {'NCT03631199','NCT03829319','NCT04003636','NCT04340193'}:flags.append('tiny')
        if not trial:flags.append('none')
        text=' '.join([n,t['acronym'],t['condition'],t['drugs'],t['pmids'],titles(reg|pub),' '.join(sorted(reg|pub))])
        c=esc(t['condition'].replace(' | ', ' · ')); d=esc(t['drugs'].replace(' | ', ' + '))
        p='III' if t['phase']=='PHASE3' else 'II/III'
        study=f'<a href="{esc(t["source"])}">ClinicalTrials.gov results ↗</a>'
        evidence=''.join(pos[n]); pubdata=''.join(pubs[n])
        showreg=titles(reg) or 'No positive listing found'
        showpub=(titles(pub) or 'No term found') if trial else 'Unassessed'
        if trial:
            included=('PubMed '+pmids(t['pmids'])+'<br>'+('Supplement text screened' if int(t['supplement_screened']) else 'No supplement text screened'))
            included+=('<ul>'+pubdata+'</ul>' if pubdata else '<p>No target diagnosis family detected in the material screened.</p>')
        else:
            included=f'<b>{stages[s]}.</b> We did not assess publication visibility for this trial.'
        listing.append(f'''<details class="trial" data-q="{esc(text.lower())}" data-flags="{' '.join(flags)}" data-families="{' '.join(sorted(reg|pub))}" data-registry="{' '.join(sorted(reg))}" data-both="{' '.join(sorted(overlap))}" data-regonly="{' '.join(sorted(reg-pub)) if trial else ''}" data-pubonly="{' '.join(sorted(pub-reg))}">
<summary><span class="trialname">{n} {a}</span>{label}<span class="drugs">{d} · Phase {p}</span>
<span class="diag"><b>Registry</b> {showreg}</span><span class="diag"><b>Publication</b> {showpub}</span></summary>
<div class="open"><p>{c}</p><div class="grid"><div><h4>{study}</h4>Nonserious threshold {t["nonserious_threshold_pct"]}%
{'<ul>'+evidence+'</ul>' if evidence else '<p>No positive group count found for these seven families.</p>'}</div>
<div><h4>{t['matched']} eligible report{'s' if t['matched']!='1' else ''} · {t['links']} candidate link{'s' if t['links']!='1' else ''}</h4>{included}</div></div></div></details>''')
    return '\n'.join(listing)
def chart():
    a={r['family']:r for r in rows('visibility.csv') if r['cohort']=='matched'}
    out=[]
    for f in names:
        r=a[f]; vals=[int(r[k]) for k in ('same_family_both','registry_only','publication_only')]
        bars=''.join(f'<i class="{c}" style="width:{v*2}%"></i>' for c,v in zip(('hit','reg','pub'),vals))
        out.append(f'<tr><th scope="row">{names[f]}</th><td class="plot"><div class="bar">{bars}</div></td><td><b>{vals[0]}</b></td><td>{vals[1]}</td><td>{vals[2]}</td><td>{r["registry"]}</td></tr>')
    return ''.join(out)
def build():
    v=verify()
    Path('sensitivity.json').write_bytes((json.dumps(v,indent=2,sort_keys=True)+'\n').encode())
    s=json.loads(Path('summary.json').read_bytes())
    assert (s['total'],v['matched_trials'],v['primary']['in_either'],s['specific_trial_families'])==(294,92,14,94)
    options=''.join(f'<option value="{f}">{t}</option>' for f,t in names.items())
    html=Path('layout.html').read_text(encoding='utf8').replace('%%ROWS%%',chart()).replace('%%FAMILIES%%',options).replace('%%TRIALS%%',cards())
    Path('REPORT.html').write_bytes(html.encode())
if __name__=='__main__':build()
