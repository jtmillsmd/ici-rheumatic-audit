"""Rebuild the registry-to-publication visibility audit from frozen, traceable extracts. No network."""
from pathlib import Path
import csv,json,collections,hashlib,statistics
from extract import rows,write,norm
from collections import defaultdict,Counter
def pk(r):return r['nct'],r['pmid']
def tf(r):return r['nct'],r['family']
def uniq(items,k='nct'):return {r[k] for r in items}
def subset(items,cond):return [r for r in items if cond(r)]
def define():
    studies=rows("trials.csv"); reg=rows("registry_events.csv");refs=rows('publication_links.csv')
    lex={r['term']:r for r in rows('terms.csv')}
    scope={r['family']:r['scope'] for r in lex.values()}
    assert len(studies)==len(uniq(studies))==294
    assert set(json.loads(Path('snapshot.json').read_bytes())['ids'])==uniq(studies)
    decisions=rows('review_decisions.csv')
    q={pk(r) for r in decisions if r['decision']=='include'}
    assert {pk(r) for r in decisions}=={pk(r) for r in rows('article_targets.csv')}
    assert not any(pm=='32926507' for n,pm in q)
    docs=[r for r in refs if pk(r) in q]
    assert len(docs)==len(q)
    main=subset(rows('main_mentions.csv'),lambda r:pk(r) in q)
    sup=rows('supplement_review.csv')
    assert all(pk(r) in q for r in sup)
    idx=[r for r in rows('supplement_index.csv') if pk(r) in q]
    screen=[r for r in idx if r['status']=='screened']
    assert len({(i['nct'],i['pmid'],i['file'],i['member'],i['locator'],i['occurrence'],i['term']) for i in sup})==len(sup)
    assert len(sup)==sum(int(r['hits'] or 0) for r in screen)
    assert all(pk(r) in set(map(pk,screen)) for r in sup)
    assert all(r['decision'] in ('safety_result','other','explicit_zero','interim_alert','unclear') for r in sup)
    kept=[r for r in sup if r["decision"] in ('safety_result','explicit_zero')]
    other=[r for r in sup if r['decision'] not in ('safety_result','explicit_zero')]
    R=[r for r in reg if int(r['affected'] or '0')>0]
    for r in reg:
        assert r['nct'] in uniq(studies) and r['family']==lex[norm(r['term'])]['family']
        if r['affected']:assert int(r['affected'])<=int(r['at_risk'])
    valid=uniq(docs)
    screened=uniq(screen)
    observed=set(map(tf,R))
    serious={tf(r) for r in R if r['section']=='seriousEvents'}
    nons={tf(r) for r in R if r['section']=='otherEvents'}
    pub=set(map(tf,main))
    app=set(map(tf,kept))
    found=pub|app
    assert serious|nons==observed
    def make_counts(cohort,name):
        counts=[]
        for family in ["specific","broad","symptom"]+sorted(scope):
            def filt(items):
                return {n for n,f in items if n in cohort and (family==f or family==scope[f])}
            u=filt(observed); sr=filt(serious); ot=filt(nons); paper=filt(pub); extra=filt(app)
            match={n for n,f in observed & found if (n in cohort) and (family==f or family==scope[f])}
            counts.append(dict(cohort=name,eligible_trials=len(cohort),family=family,
                registry=len(u),serious=len(sr),nonserious=len(ot),article=len(paper),appendix=len(extra),either_publication=len(paper|extra),
                same_family_both=len(match),registry_and_article=len(u&paper),registry_and_either=len(u&(paper|extra)),
                registry_only=len(u-(paper|extra)),publication_only=len((paper|extra)-u),neither=len(cohort-u-paper-extra),
                incremental_appendix=len(extra-paper)))
        return counts
    pure={r['nct'] for r in studies if r['phase']=='PHASE3'}
    strata=Counter(r['threshold'] for r in studies)
    visible=make_counts(valid,'matched')+make_counts(screened,'with_text_supplement')+make_counts(valid&pure,'matched_phase3_only')
    write('visibility.csv',visible)
    def sorted_text(xs):return ' | '.join(sorted(set(xs)))
    def mset(items,n):return sorted_text([f for m,f in items if n==m])
    evidence=[];index=[]
    for study in studies:
        n=study['nct']; d=[r for r in docs if r['nct']==n]; refs_n=[r for r in refs if r['nct']==n]
        stage=('matched' if d else 'reviewed_no_eligible_report' if n in uniq(decisions) else 'full_text_not_eligible_for_review'
            if any(r['xml']=='1' for r in refs_n) else 'linked_without_accessible_xml' if refs_n else 'no_pubmed_link_found')
        index.append(dict(nct=n,acronym=study['acronym'],condition=study['condition'],drugs=study['drugs'],phase=study['phase'],
            nonserious_threshold_pct=study['threshold'],stage=stage,links=len(refs_n),xml=sum(int(r['xml']) for r in refs_n),reviews=sum(r['nct']==n for r in decisions),
            matched=len(d),pmids=sorted_text([r['pmid'] for r in d]),supplement_screened=int(n in screened),
            registry_specific=mset({(a,f)for a,f in observed if scope[f]=='specific'},n),
            serious_terms=mset(serious,n),other_terms=mset(nons,n),main_terms=mset(pub,n) if d else 'UNASSESSED',
            supplement_terms=mset(app,n) if n in screened else 'UNASSESSED',
            same_family=mset(observed&found,n) if d else 'UNASSESSED',
            registry_only=mset(observed-found,n) if d else 'UNASSESSED',
            publication_only=mset(found-observed,n) if d else 'UNASSESSED',source=study['source']))
        if not d:continue
        for f in sorted(scope):
            k=n,f
            if k not in observed|found:continue
            pm=[r['pmid'] for r in main if tf(r)==k]
            ap=[r['pmid'] for r in kept if tf(r)==k]
            state='both' if k in observed & found else 'registry_only' if k in observed else 'publication_only'
            evidence.append(dict(nct=n,family=f,scope=scope[f],visibility=state,serious=int(k in serious),other=int(k in nons),
                main_pmids=sorted_text(pm),supplement_pmids=sorted_text(ap),supplement_screened=int(n in screened),
                positive_registry_terms=sorted_text([r['term'] for r in R if tf(r)==k]),
                publication_terms=sorted_text([r['term'] for r in main+kept if tf(r)==k]),
                note='Publication visibility can include composites, fatal events or explicit zeros. No count equivalence implied.'))
    write('trial_index.csv',index);write("trial_family_evidence.csv",evidence)
    wt=[]
    for r in reg:
        if r['scope']!='specific' or r['threshold_pct']!='5':continue
        n=int(r['at_risk'] or 0)
        pos=int(r['affected'] or '0')
        if n and pos*100>=5*n:
            wt.append({k:r[k] for k in ['nct','term','group_id','group_title','affected','at_risk','source']})
    write('small_groups.csv',wt)
    strata_table=[]
    for threshold in sorted(strata,key=float):
        sub={r['nct'] for r in studies if r['threshold']==threshold}
        strata_table.append(dict(threshold_pct=int(threshold),trials=len(sub),serious_specific=len({n for n,f in serious if n in sub and scope[f]=='specific'}),
                              other_specific=len({n for n,f in nons if n in sub and scope[f]=='specific'})))
    write('thresholds.csv',strata_table)
    major={k for k in observed if k[0] in valid and scope[k[1]]=='specific'}
    def filekey(r):return r['pmid'],r['file'],r['member']
    summary=dict(total=len(studies),groups=sum(int(r['groups']) for r in studies),phase=Counter(r['phase'] for r in studies),trials_with_terms=len(uniq(R)),
        term_rows=len({(r['nct'],r['section'],r['event_index']) for r in reg}),group_stats=len(reg),missing_counts=sum(r['affected']=='' for r in reg),
        stage=Counter(i['stage'] for i in index),candidate_pairs=len(refs),candidate_pmids=len(uniq(refs,'pmid')),linked_trials=len(uniq(refs)),
        distinct_xml=len({r['pmid'] for r in refs if r['xml']=='1'}),trials_xml=len({r['nct'] for r in refs if r['xml']=='1'}),
        review_pairs=len(decisions),decisions=Counter(r['decision'] for r in decisions),qualified_reports=len(uniq(docs,'pmid')),qualified_pairs=len(q),
        matched_trials=len(valid),supplement_trials=len(screened),supplement_reports=len(uniq(screen,'pmid')),supplement_files=len(set(map(filekey,screen))),
        main_hits=Counter(r['location'] for r in main),supp_hits=Counter(r['decision'] for r in sup),supp_flags=Counter(r['status'] for r in idx),
        specific_trial_families=len(major),specific_also_in_publication=len(major&found),specific_main_only_search=len(major&pub),
        specific_registry_only=len(major-found),specific_supplement_added=len((major&app)-pub),
        extra_specific_publication=len({(n,f)for n,f in found-observed if scope[f]=='specific'}),
        thresholds=strata_table)
    summary["matched_primary"]=[r for r in visible if r["cohort"]=="matched" and r["family"]=="specific"][0]
    return summary
if __name__=='__main__':
    data=define()
    Path("summary.json").write_bytes((json.dumps(data,indent=2,allow_nan=False)+'\n').encode())
    print(json.dumps(data))
