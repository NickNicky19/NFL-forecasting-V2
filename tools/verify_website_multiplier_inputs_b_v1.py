"""Reproduce the fixed W12 zero-only sensitivity from admitted retained bodies.

Read-only arithmetic, not source admission, original-time replay or accuracy.
No network, fitting, selection or production mutation. Private trace stays out
of this repository. Review and bind all inputs before invoking under an account.
"""
import argparse,copy,datetime,hashlib,importlib.util,json,pathlib,statistics,sys,time,collections

def run(args):
    repo=pathlib.Path(__file__).resolve().parents[1]
    if repo in args.private_trace.resolve().parents:
        raise ValueError("PROTECTED_TRACE_MUST_USE_APPROVED_PRIVATE_ROUTE")
    if args.private_trace.exists() or (args.output/'ZERO_ONLY_REPRODUCTION_V1.json').exists():
        raise ValueError("PRESERVE_ORIGINAL_RESULTS_USE_NEW_VERSIONED_OUTPUT")
    for name,expected in [('pull__scoring.py','90a9d201581b20c4e757912ce7dbf4941a6a90784d721c80367341511c652a2d'),('pull__matchup.py','eaf627730041060ad16dd9930accfe54a54cf5fb49bb42d18680b5c572ddd7a5')]:
        if hashlib.sha256((args.code/name).read_bytes()).hexdigest()!=expected:
            raise ValueError("PINNED_PRODUCTION_CODE_REQUIRED")
    I=args.inputs; H=args.code; O=args.output; O.mkdir(parents=True,exist_ok=True); cpu=time.process_time(); wall=time.monotonic()
    def loadcode(name,path):
     s=importlib.util.spec_from_file_location(name,path);m=importlib.util.module_from_spec(s);sys.modules[name]=m;s.loader.exec_module(m);return m
    sc=loadcode('scoring',H/'pull__scoring.py');mx=loadcode('b_pinned_matchup',H/'pull__matchup.py')
    week=json.loads((I/'week.json').read_text());assert week['season']==2026 and week['week']==12
    before={w:json.loads((I/f'stats_2026_{w:02}.json').read_text())for w in range(1,12)};after=copy.deepcopy(before);index=json.loads(args.verified_index.read_text());assert hashlib.sha256(args.verified_index.read_bytes()).hexdigest()=='89d755d633f6d3e939b997c2ee7cf638c56be8f3f2ad263e0506d3fce58c1164'
    zeros=[c for c in index['cases']if c['verified_value']==0];assert len(zeros)==48
    coverage=collections.Counter();overlay=[]
    for c in zeros:
     w=c['week'];pid=c['player_id'];entry=after[w].get(pid)
     if entry is None:coverage['source_player_week_absent']+=1;continue
     if entry['team']!=c['team']or entry['opp']!=c['opponent']:
      coverage['identity_conflict']+=1;continue
     value=sc.stat_value('pass_int',entry['stats'])
     if value is not None:coverage['already_known_zero'if value==0 else'conflict_nonzero']+=1;continue
     entry['stats']['pass_int']=0;coverage['supplemented_explicit_zero']+=1;overlay.append((w,pid))
    positions={str(p['id']):p['pos']for p in week['players']};ma=mx.Matchups(before,positions);mb=mx.Matchups(after,positions)
    def target(weeks,pid):
     vals=[sc.stat_value('pass_int',weeks[w][pid]['stats'])for w in sorted(weeks)if pid in weeks[w]and mx.played(weeks[w][pid])];known=[x for x in vals if x is not None];return dict(played=len(vals),known=len(known),unknown=len(vals)-len(known),mean=statistics.mean(known)if known else None)
    def trace(weeks,model,opp,pos,key,mean):
     lo,hi=(.5*mean,2*mean)if mean else(sc.CATEGORIES[key]['min_pick']or .5,float('inf'));included=[];excluded=collections.Counter()
     for pid,i in model.faced.get((opp,pos),[]):
      gl=model.games[pid];vals=[sc.stat_value(key,s)for o,s in gl];others=[v for j,v in enumerate(vals)if j!=i and v is not None]
      if len(gl)<2:excluded['fewer_than_two_played']+=1;continue
      if vals[i]is None:excluded['unknown_matchup_actual']+=1;continue
      if not others:excluded['no_known_other_game']+=1;continue
      avg=(sum(vals)-vals[i])/(len(vals)-1)if all(v is not None for v in vals)else sum(others)/len(others)
      if avg<=0:excluded['nonpositive_other_mean']+=1;continue
      if not lo<=avg<=hi:excluded['outside_fixed_similarity']+=1;continue
      included.append(dict(player_id=pid,game_index=i,actual=vals[i],expected=avg,other_known=len(others)))
     did=sum(x['actual']for x in included);expected=sum(x['expected']for x in included);n=len(included);raw=did/expected if expected>0 and n else None;weight=n/(n+8);factor=round(min(max(1+(raw-1)*weight,.75),1.25),3)if raw is not None else 1.0
     assert model.factor(opp,pos,key,mean)==(factor,n)
     return dict(factor=factor,n=n,actual_total=did,expected_total=expected,raw_ratio=raw,shrink_weight=weight,known_target_mean=mean,included=included,excluded=dict(excluded))
    rows=[]
    for p in week['players']:
     prop=next((x for x in p.get('props',[])if x['key']=='pass_int'),None)
     if prop is None:continue
     pid=str(p['id']);a=target(before,pid);b=target(after,pid);ta=trace(before,ma,p['opp'],p['pos'],'pass_int',a['mean']);tb=trace(after,mb,p['opp'],p['pos'],'pass_int',b['mean']);basea=prop['proj']if prop['source']=='model'else a['mean'];baseb=prop['proj']if prop['source']=='model'else b['mean']
     rows.append(dict(player_id=pid,name=p['name'],opp=p['opp'],source=prop['source'],before=a,after=b,factor_before=ta['factor'],factor_after=tb['factor'],n_before=ta['n'],n_after=tb['n'],base_before=basea,base_after=baseb,forecast_before=round(basea*ta['factor'],2)if basea is not None else None,forecast_after=round(baseb*tb['factor'],2)if baseb is not None else None,published_factor=prop['mf'],published_n=prop['mf_n'],trace_before=ta,trace_after=tb))
    import openpyxl
    wb=args.workbook;book=openpyxl.load_workbook(wb,read_only=True,data_only=True);sheet=list(book['Verified INT zeros'].values);claims=[r for r in sheet[9:]if r[0]and isinstance(r[2],(int,float))];lookup={(r[0],r[1]):r for r in claims};mismatch=[]
    for r in rows:
     c=lookup.get((r['name'],r['opp']))
     if not c:mismatch.append(dict(player=r['name'],issue='ROW_NOT_IN_WORKBOOK'));continue
     for k,i in [('factor_before',9),('factor_after',10),('n_before',12),('n_after',13)]:
      if r[k]!=c[i]:mismatch.append(dict(player=r['name'],field=k,actual=r[k],workbook=c[i]))
    changed=[r for r in rows if r['factor_before']!=r['factor_after']];strata={s:dict(rows=sum(r['source']==s for r in rows),changed=sum(r['source']==s for r in changed))for s in sorted({r['source']for r in rows})}
    private=args.private_trace;private.write_text(json.dumps(rows,indent=2)+'\n')
    summary=dict(id='B-VERIFIED-INT-ZERO-ONLY-COUNTERFACTUAL-ARITHMETIC-v1',UTC=datetime.datetime.now(datetime.timezone.utc).isoformat(),website_commit='ab10cbe2dd3e1d3dbd20fb6d54e45902a1e5cd6f',workbook_SHA256=hashlib.sha256(wb.read_bytes()).hexdigest(),inputs='Pinned W1-11 native cache, published W12 840-player roster proxy, exact partial48 verified zeros; no later membership fix, new roster fetch, model fit, source refresh or forecast issuance.',rows=len(rows),zero_overlay=dict(coverage),changed_factors=len(changed),source_strata=strata,workbook_claim_rows=len(claims),workbook_reproduction='PASS_EXACT_FACTORS_AND_SAMPLE_COUNTS'if not mismatch else'FAIL_UNDER_NAMED_FIXED_INPUT_POLICY',mismatches=mismatch,forecast_changes=sum(r['forecast_before']!=r['forecast_after']for r in rows),private_trace=dict(bytes=private.stat().st_size,SHA256=hashlib.sha256(private.read_bytes()).hexdigest(),public=False),source_time_scope='Current-vintage W12 counterfactual. November grading observations are not backdated W4-9 features. No original-time cohort/input snapshot qualification.',dispositions=dict(technical='Existing grading isolation intact; new history view not implemented in pinned main.',sensitivity='Independent actual-cache and pinned Matchups arithmetic; source/membership limitations retained.',original_time='NOT_ESTABLISHED',predictive_superiority='NOT_TESTED'),CPU_seconds=time.process_time()-cpu,controlled_wall_seconds=time.monotonic()-wall)
    (O/'ZERO_ONLY_REPRODUCTION_V1.json').write_text(json.dumps(summary,indent=2)+'\n');print(json.dumps({k:summary[k]for k in ['rows','zero_overlay','changed_factors','source_strata','workbook_reproduction','mismatches','forecast_changes','CPU_seconds','controlled_wall_seconds']}))

if __name__=='__main__':
    ap=argparse.ArgumentParser(description=__doc__)
    for name in ('inputs','code','verified-index','workbook','private-trace','output'):
        ap.add_argument('--'+name,type=pathlib.Path,required=True)
    run(ap.parse_args())
