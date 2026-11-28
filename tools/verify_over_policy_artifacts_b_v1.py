"""Independent assertions over existing frozen C records; never fit or rank.

`aggregate` reopens the retained B reporting view. `rows` consumes the existing
C complete-result schema with raw_grades and case_ids, privately/data-locally.
This is an accounting/settlement witness, not the common evaluator, model-fit
reproduction, proof of source timing, or a new Over selection policy.
"""
from __future__ import annotations
import argparse, collections, datetime, gzip, hashlib, io, json, math, pathlib, time
from decimal import Decimal

TARGETS={'rec','pass_td'}
def digest(b):return hashlib.sha256(b).hexdigest()
def canonical(v):return json.dumps(v,sort_keys=True,separators=(',',':'),allow_nan=False).encode()
def nz(v):return 0 if v is None else v
def summary(rows):
    out={}
    for side in ('OVER','UNDER','COMBINED'):
        rr=[r for r in rows if r.get('selected_side') in (('OVER','UNDER') if side=='COMBINED' else (side,))]
        w=sum(r['status']=='WIN'for r in rr);l=sum(r['status']=='LOSS'for r in rr)
        out[side]={'selected':len(rr),'wins':w,'losses':l,'decided':w+l,'rate':w/(w+l)if w+l else None}
    out['selected_missing_actual']=sum(r.get('actual')is None and r.get('selected_side')in ('OVER','UNDER')for r in rows)
    out['statuses']=dict(collections.Counter(r['status']for r in rows))
    return out
def assertions():
    checks=[]
    def check(ok,label):
        checks.append(label)
        if not ok:raise ValueError(label)
    return checks,check
def sides(record,label,check):
    for side in ('OVER','UNDER','COMBINED'):
        r=record[side];w,l,n=nz(r.get('wins')),nz(r.get('losses')),r['decided']
        check(w+l==n,label+'/'+side+'/denominator')
        check(r['rate']is None if not n else math.isclose(r['rate'],w/n,abs_tol=1e-12),label+'/'+side+'/rate')
        if 'selected'in r:check(r['selected']>=n,label+'/'+side+'/selected')
    for k in ('wins','losses','decided','selected'):
        if k in record['COMBINED']:check(nz(record['OVER'].get(k))+nz(record['UNDER'].get(k))==nz(record['COMBINED'].get(k)),label+'/sum/'+k)
def aggregate(v):
    checks,check=assertions();out=[]
    for p in v['products']:
        if p['identity']['category']not in TARGETS:continue
        a=p['aggregate'];label=p['identity']['method'];sides(a,label,check)
        for k in ('available','unavailable','selected_unknown','native','fallback','abstentions'):
            if k in a:check(sum(r.get(k,0)for r in p['weekly'])==a[k],label+'/weeks/'+k)
        for side in ('OVER','UNDER','COMBINED'):
            for k in ('wins','losses','decided','selected'):check(sum(nz(r[side].get(k))for r in p['weekly'])==nz(a[side].get(k)),label+'/weeks/'+side+'/'+k)
        for selection in p['own_selection']:
            s=selection['own_selected_summary'];sides(s,label+'/selection',check)
            check(sum(x['selected']for x in selection['batches'])==s['COMBINED']['selected'],label+'/batch/selected')
            check(sum(x['unknown']for x in selection['batches'])==s['selected_unknown'],label+'/batch/unknown')
            for b in selection['batches']:check(b['capacity']==math.floor(selection['fraction']*b['eligible']) and b['selected']<=b['capacity'],label+'/capacity')
        for pair in p['own_matched_capacity']:
            aa=pair['candidate_own_matched_capacity'];bb=pair['control_own_matched_capacity'];sides(aa,label+'/owncapacityA',check);sides(bb,label+'/owncapacityB',check)
            check(aa['COMBINED']['selected']==bb['COMBINED']['selected'],label+'/matchedcapacity/equal')
        for pair in p['paired_controls']:
            check(pair['primary_wins']-pair['control_wins']==pair['win_difference'],label+'/paired/difference')
        over=a['OVER'];missing=over['selected']-over['decided']
        out.append({'method':label,'category':p['identity']['category'],'product':p['identity']['product'],'actual_decided_weeks':p['actual_decided_weeks'],'OVER':over,'UNDER':a['UNDER'],'COMBINED':a['COMBINED'],'eligible':a['eligible'],'available':a['available'],'unavailable':a['unavailable'],'selected_unknown':a['selected_unknown'],'abstentions':a['abstentions'],'native':a['native'],'fallback':a['fallback'],'weekly':p['weekly'],'numerical':a['numerical'],'probability':a['probability'],'reported_combined_uncertainty':a['uncertainty'],'own_over_interval':'NOT_RETAINED_OR_RECOMPUTED_HERE','over_undecided':missing,'over_all_selected_sensitivity':{'worst':over['wins']/over['selected']if over['selected']and not a['pushes']and not a['voids']else None,'best':(over['wins']+missing)/over['selected']if over['selected']and not a['pushes']and not a['voids']else None},'own_selection_policies_checked':len(p['own_selection']),'matched_capacity_pairs_checked':len(p['own_matched_capacity'])})
    check(len(out)==6,'six retained nominees')
    return {'state':'PASS_AGGREGATE_ARITHMETIC_ONLY','assertions':len(checks),'products':out,'raw_identical_over_settlement':'UNVERIFIED_NO_RAW_MEMBERSHIP_IN_AGGREGATE','new_focused_policy':'NOT_THIS_RETAINED_TWO_SIDED_VIEW'}
def row_audit(v):
    checks,check=assertions();raw=v.get('raw_grades');check(isinstance(raw,list)and bool(raw),'ACTUAL_RAW_GRADE_WITNESS_REQUIRED')
    groups=collections.defaultdict(dict);case_identity={};canonical_identity={};bets=collections.defaultdict(list);grade_checks=0
    for r in raw:
        if r['category']not in TARGETS:continue
        key=(r['method'],r['category']);cid=r['case_id'];check(cid not in groups[key],'DUPLICATE_METHOD_CASE');groups[key][cid]=r
        identity=tuple(r[k]for k in ('canonical_case_key','category','season','week','game_id','player_id','venue','line','position','outcome_version','actual'))
        check(cid not in case_identity or case_identity[cid]==identity,'SAME_CASE_OUTCOME_CONTRACT_REQUIRED');case_identity[cid]=identity
        ck=(r['canonical_case_key'],r['outcome_version']);check(ck not in canonical_identity or canonical_identity[ck]==identity,'CANONICAL_IDENTITY_ALIAS_CONFLICT');canonical_identity[ck]=identity
        check(type(r['line'])in (int,float)and math.isfinite(r['line']),'INVALID_EXACT_LINE')
        check(r['actual']is None or(type(r['actual'])in (int,float)and math.isfinite(r['actual'])),'INVALID_OUTCOME_NOT_ZERO_FILLED')
        check(r['available']or r.get('selected_side')not in ('OVER','UNDER'),'UNAVAILABLE_NOT_A_BET')
        if r['status']in ('WIN','LOSS','PUSH'):
            check(r.get('actual')is not None and r.get('selected_side')in ('OVER','UNDER'),'DECIDED_WITHOUT_ACTUAL_OR_SIDE')
            y=Decimal(str(r['actual']));line=Decimal(str(r['line']));check(y.is_finite()and line.is_finite(),'NONFINITE_OUTCOME_OR_LINE')
            expected='PUSH'if y==line else 'WIN'if ((y>line)==(r['selected_side']=='OVER'))else'LOSS'
            check(r['status']==expected,'INDEPENDENT_STATISTICAL_CROSSING_GRADE');grade_checks+=1
        if r.get('selected_side')=='OVER':bets[(r['canonical_case_key'],r['outcome_version'])].append(r)
    check(bool(groups)and any(m not in ('W0','W1','ALWAYS_OVER','ALWAYS_UNDER')for m,c in groups),'FOCUSED_CANDIDATE_ROWS_REQUIRED')
    identical_pairs=0
    for rr in bets.values():
        statuses={r['status']for r in rr};check(len(statuses)==1,'IDENTICAL_OVER_BETS_SETTLEMENT_DISCORDANCE');identical_pairs+=len(rr)*(len(rr)-1)//2
    def comparisons(rows,cat):
        out=[]
        for control in ('W0','W1'):
            lookup=groups.get((control,cat),{});states=collections.Counter();same=collections.Counter();pair=collections.Counter()
            for a in rows:
                b=lookup.get(a['case_id'])
                if b is None:states['ROW_MISSING']+=1;continue
                sk='UNAVAILABLE'if not b['available']else 'ABSTAIN'if b.get('selected_side')not in ('OVER','UNDER')else b['selected_side']
                states[sk+':'+b['status']]+=1
                if b.get('selected_side')=='OVER':same[a['status']]+=1;check(a['status']==b['status'],'SAME_SELECTED_OVER_SETTLEMENT')
                if a['status']in ('WIN','LOSS')and b['status']in ('WIN','LOSS'):
                    pair['common_decided']+=1;pair['candidate_wins']+=a['status']=='WIN';pair['baseline_wins']+=b['status']=='WIN'
            check(sum(states.values())==len(rows),'BASELINE_ABSTAIN_UNKNOWN_UNAVAILABLE_CONSERVATION')
            out.append({'control':control,'candidate_selected_over':len(rows),'baseline_all_states':dict(states),'identical_over_settlement':dict(same),'identical_over_decided':same['WIN']+same['LOSS'],'identical_over_win_difference':0 if same else None,'direction_on_candidate_pool':{'common_decided':pair['common_decided'],'candidate_wins':pair['candidate_wins'],'baseline_wins':pair['baseline_wins']},'scope':'Baseline own directions retain abstentions; direction delta is not an edge on identical Over bets.'})
        return out
    own=[];weekly=[]
    for (method,cat),lookup in sorted(groups.items()):
        if method in ('W0','W1','ALWAYS_OVER','ALWAYS_UNDER'):continue
        rr=list(lookup.values());selected=[r for r in rr if r.get('selected_side')=='OVER'];own.append({'method':method,'category':cat,'full_board':len(rr),'available':sum(r['available']for r in rr),'unavailable':sum(not r['available']for r in rr),'abstained':sum(r['available']and r.get('selected_side')not in ('OVER','UNDER')for r in rr),'own':summary(rr),'baseline_comparisons':comparisons(selected,cat)})
        for week in sorted({r['week']for r in rr}):weekly.append({'method':method,'category':cat,'week':week,'own':summary([r for r in rr if r['week']==week])})
    lists={};selection=[]
    for p in v.get('own_selection_policies',[]):
        if p['category']not in TARGETS:continue
        check('case_ids'in p,'PRIVATE_SAVED_LIST_MEMBERSHIP_REQUIRED');lookup=groups[p['method'],p['category']];ids=p['case_ids'];check(len(ids)==len(set(ids))and set(ids)<=set(lookup),'SAVED_LIST_IDENTITY')
        rr=[lookup[x]for x in ids];check(all(r['available']and r.get('selected_side')in ('OVER','UNDER')for r in rr),'SAVED_LIST_CONTAINS_UNAVAILABLE_OR_ABSTAIN');actual=summary(rr);expected=p['own_selected_summary']
        for side in ('OVER','UNDER','COMBINED'):
            for k in ('selected','wins','losses','decided'):check(actual[side][k]==nz(expected[side].get(k)),'OWN_LIST_COUNT_'+side+'_'+k)
        lists[p['method'],p['category'],p['fraction']]=rr
        selection.append({'method':p['method'],'category':p['category'],'fraction':p['fraction'],'own':actual,'canonical_list_SHA256':digest(canonical(sorted(r['canonical_case_key']for r in rr))),'over_only_list':all(r.get('selected_side')=='OVER'for r in rr),'baseline_on_own_over':comparisons([r for r in rr if r.get('selected_side')=='OVER'],p['category'])})
    capacity=[]
    for (method,cat,fraction),rr in sorted(lists.items()):
        if method in ('W0','W1','ALWAYS_OVER','ALWAYS_UNDER'):continue
        for control in ('W0','W1'):
            ref=lists.get((control,cat,fraction))
            if ref is None:capacity.append({'method':method,'control':control,'state':'BASELINE_OWN_LIST_MISSING'});continue
            # Preserve provided frozen order; do not filter Overs/re-rank to invent a policy.
            aa=[];bb=[]
            for batch in sorted({r['game_origin_key']for r in rr+ref}):
                a=[r for r in rr if r['game_origin_key']==batch];b=[r for r in ref if r['game_origin_key']==batch];k=min(len(a),len(b));aa+=a[:k];bb+=b[:k]
            check(len(aa)==len(bb),'MATCHED_CAPACITY_CONSERVATION')
            capacity.append({'method':method,'control':control,'category':cat,'fraction':fraction,'candidate_own':summary(aa),'baseline_own':summary(bb),'scope':'Saved own lists at equal per-origin capacity; not identical bets, and no newly filtered Over-only policy.'})
    controls={'W0','W1','ALWAYS_OVER','ALWAYS_UNDER'}
    candidate_lists=[p for p in selection if p['method']not in controls]
    missing_lists=[{'method':method,'category':cat}for(method,cat),lookup in sorted(groups.items())if method not in controls and any(r['available']for r in lookup.values())and not any(p['method']==method and p['category']==cat for p in candidate_lists)]
    complete=bool(identical_pairs)and bool(candidate_lists)and not missing_lists and all(x.get('state')!='BASELINE_OWN_LIST_MISSING'for x in capacity)and all((ctrl,cat)in groups for method,cat in groups for ctrl in ('W0','W1'))
    return {'state':'PASS_SCOPED_RAW_ACCOUNTING_AND_IDENTICAL_OVER_SETTLEMENT'if complete else'PARTIAL_SCOPED_CHECKS_MISSING_PAIRS_LISTS_OR_BASELINES','assertions':len(checks),'input_declared_scope':v.get('scope','NOT_SUPPLIED'),'independent_statistical_grade_checks':grade_checks,'identical_over_method_pairs_checked':identical_pairs,'full_board':own,'weekly':weekly,'own_saved_lists':selection,'matched_capacity_own_lists':capacity,'available_candidates_missing_own_lists':missing_lists,'frozen_policy_coverage':'Only supplied lists checked; completeness against the actual frozen policy roster requires separate admission.','limits':['No independently authenticated offers/source clocks/training or fitting','Canonical cases do not independently prove identical original forecast horizons; preserve declared diagnostic strata','Frozen eligibility/ranking/filter/capacity rule and source provenance require separate admission; this tool never creates a selector','Uncertainty endpoints not resampled; no confidence or production-policy qualification','Statistical crossing checked independently only on declared decided/push rows; canonical void/hold contracts are not re-created','Saved membership identities/counts checked; ranking-rule reproduction not performed']}
def main():
    ap=argparse.ArgumentParser(description=__doc__);ap.add_argument('--kind',choices=('aggregate','rows'),required=True);ap.add_argument('--input',type=pathlib.Path,required=True);ap.add_argument('--expected-sha256',required=True);ap.add_argument('--output',type=pathlib.Path,required=True);ap.add_argument('--executor',default='UNBOUND');ap.add_argument('--account',default='UNBOUND');a=ap.parse_args();start=time.process_time()
    if a.kind=='rows'and 'UNBOUND'in (a.executor,a.account):raise ValueError('REGISTERED_EXECUTOR_ACCOUNT_REQUIRED')
    if a.input.resolve()==a.output.resolve():raise ValueError('NEVER_OVERWRITE_INPUT')
    if a.kind=='rows'and a.output.exists():raise FileExistsError('PRESERVE_EXISTING_RECEIPT_USE_VERSIONED_OUTPUT')
    if a.input.stat().st_size>8*1024*1024:raise ValueError('INPUT_SIZE_LIMIT')
    body=a.input.read_bytes()
    if len(body)>8*1024*1024 or digest(body)!=a.expected_sha256:raise ValueError('INPUT_SIZE_OR_IMMUTABLE_COMMITMENT')
    data=gzip.GzipFile(fileobj=io.BytesIO(body)).read(32*1024*1024+1)if body[:2]==b'\x1f\x8b'else body
    if len(data)>32*1024*1024:raise ValueError('DECODED_BODY_LIMIT')
    v=json.loads(data);report=(aggregate(v)if a.kind=='aggregate'else row_audit(v));report.update(id='B-OVER-ARTIFACT-INDEPENDENT-CHECK-v1',UTC=datetime.datetime.now(datetime.timezone.utc).isoformat(),input_SHA256=digest(body),input_bytes=len(body),mode=a.kind,executor=a.executor,account=a.account,CPU_seconds=time.process_time()-start,new_fits=0,new_forecasts=0,new_canonical_grades=0,execution_scope='Read-only existing result assertions; code author B. Owner-local execution by C is distinct from B independently inspecting private rows.')
    a.output.write_bytes(canonical(report)+b'\n');print(json.dumps({k:report[k]for k in ('state','assertions','mode','CPU_seconds')}))
if __name__=='__main__':main()
