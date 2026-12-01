"""Immutable B weekly expected-case freeze and typed-output export adapter.

No source collection, model fitting/loading, ranking, grading or scheduling.
Existing registered inference runners supply their exact typed outputs. A cycle
without the actual common cutoff, model/source bodies or execution account fails
closed. Local fsync is not server persistence or independent verification.
"""
from __future__ import annotations
import argparse, datetime as dt, hashlib, json, math, os
from pathlib import Path

VERSION = 'B-WEEKLY-TYPED-EXPORT-v1'
TARGETS = ('pass_yd','pass_td','pass_cmp','pass_att','pass_int','rush_yd',
           'rush_att','rec','rec_yd','rush_rec_yd','anytime_td','nick-chart-ppr-v1')
PRODUCTS = {'MEAN_POINT','LOWER_MEDIAN_POINT','ABSOLUTE_LOSS_POINT','COUNT_LAW','EVENT_PROBABILITY'}
def stamp(s):
    d=dt.datetime.fromisoformat(s.replace('Z','+00:00'))
    if d.tzinfo is None: raise ValueError('Timezone required')
    return d.timestamp()
def canonical(v): return json.dumps(v,sort_keys=True,separators=(',',':'),allow_nan=False).encode()
def digest(b): return hashlib.sha256(b).hexdigest()
def payload(artifacts, key):
    item=artifacts.get(key,{})
    return item.get('payload',{}) if isinstance(item,dict) else {}
def common_origin_admitted(freeze, reg, row, artifacts):
    a=payload(artifacts,freeze.get('common_origin_admission_SHA256'))
    return (a.get('schema')=='B_COMMON_ORIGIN_ADMISSION_v1' and a.get('state')=='ADMITTED'
            and a.get('owner')in ('C','WEBSITE') and a.get('cycle_id')==freeze['cycle_id']
            and a.get('common_cutoff_UTC')==freeze['common_cutoff_UTC']
            and a.get('issue_deadline_UTC')==freeze['issue_deadline_UTC']
            and row.get('native_horizon_id')==reg.get('native_horizon_id')
            and row.get('native_horizon_id')in a.get('compatible_native_horizon_ids',[])
            and row.get('conditioning_id')in a.get('compatible_conditioning_ids',[])
            and (not row.get('adapter_SHA256') or
                 (row['adapter_SHA256'] in artifacts and
                  row['adapter_SHA256'] in a.get('compatible_adapter_SHA256',[]))))
def law_admitted(row, reg, artifacts):
    a=payload(artifacts,row.get('law_validator_receipt_SHA256'))
    return (a.get('schema')=='B_TYPED_LAW_CHECK_v1' and a.get('state')=='PASS'
            and all(a.get(k)==row[k]for k in ('case_id','category','product','model_SHA256','query_SHA256'))
            and a.get('law_SHA256')==digest(canonical(row['value']))
            and a.get('validator_code_SHA256')in artifacts
            and a.get('validator_code_SHA256')in reg.get('allowed_law_validator_code_SHA256',[])
            and all(a.get('checks',{}).get(k)=='PASS'for k in ('finite','support','mass','cdf')))
def validate_offer(offer, q, freeze, artifacts):
    required=('case_id','game_id','player_id','category','book','period','line','sides','observed_UTC','offer_version','offer_body_SHA256')
    expected=q.get('offer_contract')
    if not isinstance(offer,dict)or not isinstance(expected,dict)or any(k not in offer for k in required):raise ValueError('Frozen exact offer required')
    if type(offer['line'])not in (int,float)or not math.isfinite(offer['line']):raise ValueError('Finite exact offer line required')
    allowed={'OVER'}if q['category']=='anytime_td'else{'OVER','UNDER'}
    if not isinstance(offer['sides'],list)or not offer['sides']or len(set(offer['sides']))!=len(offer['sides'])or not set(offer['sides'])<=allowed:raise ValueError('Invalid offered sides')
    if offer['period']not in ('FULL_GAME','FULL_GAME_INCLUDING_OT'):raise ValueError('Incompatible offer period')
    if any(offer[k]!=q[k]for k in ('case_id','game_id','player_id','category')):raise ValueError('Offer case identity mismatch')
    if any(offer[k]!=expected.get(k)for k in required):raise ValueError('Offer differs from frozen contract')
    if stamp(offer['observed_UTC'])>stamp(freeze['common_cutoff_UTC']):raise ValueError('Later offer cannot become original pick')
    b=payload(artifacts,offer['offer_body_SHA256'])
    if b.get('schema')!='B_ADMITTED_EXACT_OFFER_v1'or b.get('state')!='ADMITTED'or any(b.get(k)!=offer[k]for k in required if k!='offer_body_SHA256'):raise ValueError('Actual reopened offer body does not bind contract')
def clock(): return dt.datetime.now(dt.timezone.utc).isoformat()
def body(path, expected):
    p=Path(path)
    if p.stat().st_size>32*1024*1024: raise ValueError('Artifact byte limit')
    b=p.read_bytes()
    if len(b)>32*1024*1024 or digest(b)!=expected: raise ValueError('Artifact bytes/hash')
    return b
def freeze_cycle(cycle, roster, at):
    """Called before the registered issuance deadline, with no target outcomes."""
    for k in ('cycle_id','execution_account','common_contract_reference','independent_reviewer'):
        if not cycle.get(k): raise ValueError('Missing '+k)
    if cycle['independent_reviewer'] in ('B','SELF'): raise ValueError('Separate reviewer required')
    if not stamp(at)<stamp(cycle['issue_deadline_UTC']): raise ValueError('Deadline already closed')
    if stamp(cycle['common_cutoff_UTC'])>stamp(cycle['issue_deadline_UTC']): raise ValueError('Cutoff/deadline')
    ids=set(); registered={r['candidate_id']:r for r in roster['nominees']}
    for q in cycle['expected_cases']:
        if q['case_id'] in ids: raise ValueError('Duplicate expected case')
        ids.add(q['case_id'])
        if any(q.get(k)is not None for k in ('actual','outcome','target_game_workload')): raise ValueError('Outcome in query')
        for k in ('game_id','player_id','position','season','week','candidate_id','category','product','kickoff_UTC'):
            if q.get(k)is None: raise ValueError('Missing expected identity '+k)
        r=registered.get(q['candidate_id'])
        if not r or not r.get('supported',True) or q['category']!=r['category'] or q['product']!=r['product']: raise ValueError('Unregistered or unsupported product')
        if q['position'] not in r['roles']: raise ValueError('Role outside frozen scope')
        if not stamp(cycle['issue_deadline_UTC'])<stamp(q['kickoff_UTC']): raise ValueError('Not pregame')
    return dict(cycle,adapter=VERSION,roster_SHA256=digest(canonical(roster)),expected_cases_SHA256=digest(canonical(cycle['expected_cases'])),expected_recorded_UTC=at)
def assemble_cycle(freeze, roster, rows, artifacts, at):
    """Export existing original inference values; missing expected rows survive."""
    if freeze['roster_SHA256']!=digest(canonical(roster)): raise ValueError('Roster changed')
    if freeze['expected_cases_SHA256']!=digest(canonical(freeze['expected_cases'])): raise ValueError('Expected cases changed')
    registered={r['candidate_id']:r for r in roster['nominees']};actual={}
    for r in rows:
        if any(k in r for k in ('actual','outcome','target_game_workload')):raise ValueError('Outcome fields in inference row')
        if r['case_id'] in actual: raise ValueError('Duplicate output')
        actual[r['case_id']]=r
    expected={q['case_id'] for q in freeze['expected_cases']}
    if set(actual)-expected: raise ValueError('Unregistered output case')
    out=[]
    for q in freeze['expected_cases']:
        r=actual.get(q['case_id']);x=dict(q,status='NO_PACKET_ROW',value=None,attribution='UNAVAILABLE')
        if r is None: out.append(x);continue
        for k in ('candidate_id','category','product','game_id','player_id','position','season','week','kickoff_UTC'):
            if r[k]!=q[k]: raise ValueError('Output identity changed '+k)
        if r.get('status') in ('UNAVAILABLE','FAILED','STALE','INCOMPATIBLE_INPUT'):
            if r.get('value')is not None: raise ValueError('Unavailable has value')
            x.update(status=r['status'],reason=r.get('reason'),attribution='UNAVAILABLE');out.append(x);continue
        for k in ('model_SHA256','query_SHA256','source_SHA256','code_SHA256','history_policy_id','information_cutoff_UTC','generated_UTC','input_availability','expiry_UTC'):
            if not r.get(k): raise ValueError('Missing output binding '+k)
        reg=registered[q['candidate_id']]
        if r.get('procedure_id')!=reg['procedure_id']or r['history_policy_id']!=reg['history_policy_id']: raise ValueError('Recipe/history contract changed')
        if not reg.get('conditioning_id')or r.get('conditioning_id')!=reg['conditioning_id']:raise ValueError('Target conditioning changed')
        if not reg.get('native_horizon_id')or r.get('native_horizon_id')!=reg['native_horizon_id']:raise ValueError('Native horizon changed')
        if r['code_SHA256']not in reg['code_SHA256']: raise ValueError('Unregistered code')
        for k in ('model_SHA256','query_SHA256','source_SHA256','code_SHA256'):
            if r[k]not in artifacts: raise ValueError('Unreopened required body '+k)
        if stamp(r['information_cutoff_UTC'])>stamp(freeze['common_cutoff_UTC']): primary=False
        else: primary=r['input_availability']=='AUTHENTICATED_PRE_CUTOFF'
        limits=[]
        if not common_origin_admitted(freeze,reg,r,artifacts):primary=False;limits.append('SHADOW_NATIVE_HORIZON_UNADMITTED')
        if stamp(r['generated_UTC'])>stamp(at): raise ValueError('Future generation clock')
        if stamp(r['generated_UTC'])<stamp(r['information_cutoff_UTC']): raise ValueError('Generated before consumed inputs')
        value=r.get('value')
        if q['product'] in ('MEAN_POINT','LOWER_MEDIAN_POINT','ABSOLUTE_LOSS_POINT','EVENT_PROBABILITY'):
            if type(value)not in (int,float) or not math.isfinite(value): raise ValueError('Typed finite scalar required')
            if q['product']=='EVENT_PROBABILITY'and not 0<=value<=1: raise ValueError('Probability support')
        elif q['product']=='COUNT_LAW':
            if not isinstance(value,dict):raise ValueError('Typed law representation required')
            if not law_admitted(r,reg,artifacts):primary=False;limits.append('UNQUALIFIED_LAW')
        else: raise ValueError('Unsupported product')
        attribution=r.get('attribution')
        if attribution not in ('NATIVE','PRIOR_ONLY','FALLBACK'): raise ValueError('Missing native/fallback attribution')
        if attribution=='FALLBACK'and not r.get('fallback_procedure_id'): raise ValueError('Unbound fallback')
        if attribution=='FALLBACK'and r['fallback_procedure_id']not in reg.get('allowed_fallback_procedure_ids',[]):primary=False;limits.append('SHADOW_UNADMITTED_FALLBACK')
        expires=r['expiry_UTC']
        if stamp(expires)>stamp(q['kickoff_UTC']): raise ValueError('Expiry exceeds kickoff')
        state='PENDING_SERVER_PROOF_COMMON_ORIGIN_CANDIDATE'if primary else (limits[0]if limits else'SHADOW_SOURCE_ORIGIN_UNQUALIFIED')
        if stamp(at)>stamp(freeze['issue_deadline_UTC']): state='LATE_ORIGIN_SHADOW'
        if stamp(at)>=stamp(expires): state='EXPIRED_NOT_CURRENT'
        offer=r.get('offer')
        if offer is None and r.get('selected_side')is not None: raise ValueError('Forecast-only has no offered selected side')
        if offer is not None:
            validate_offer(offer,q,freeze,artifacts)
            if r.get('selected_side')is not None and r['selected_side']not in offer['sides']: raise ValueError('Selected side not offered')
        x.update(r,status=state,qualification_limits=limits,expiry_UTC=expires,actual=None,selection_state='FORECAST_ONLY'if offer is None else 'OFFER_BOUND_NO_NEW_SELECTOR')
        out.append(x)
    return dict(id=VERSION,cycle_id=freeze['cycle_id'],issued_UTC=at,expected_cases=len(out),roster_SHA256=freeze['roster_SHA256'],freeze_SHA256=digest(canonical(freeze)),records=out,review='B_SELF_CHECK_ONLY',independent_reviewer=freeze['independent_reviewer'],server_persistence='PENDING_ACTUAL_SERVER_PROOF',primary_activation=False)
def immutable(path, value):
    p=Path(path);p.parent.mkdir(parents=True,exist_ok=True)
    with p.open('xb')as f:f.write(canonical(value)+b'\n');f.flush();os.fsync(f.fileno())
    return dict(bytes=p.stat().st_size,SHA256=digest(p.read_bytes()),local_reopened_UTC=clock(),server_proof=False)
def read_json(path):
    p=Path(path)
    if p.stat().st_size>32*1024*1024: raise ValueError('JSON input byte limit')
    return json.loads(p.read_text())
def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('action',choices=('prepare','assemble'));p.add_argument('--roster',required=True);p.add_argument('--cycle',required=True);p.add_argument('--output',required=True);p.add_argument('--rows');p.add_argument('--artifacts');a=p.parse_args()
    roster=read_json(a.roster);cycle=read_json(a.cycle);at=clock()
    if a.action=='prepare': result=freeze_cycle(cycle,roster,at)
    else:
        if not a.rows or not a.artifacts:p.error('assemble requires existing rows and artifact manifest')
        manifest=read_json(a.artifacts);checked={}
        if len(manifest)>64:raise ValueError('Artifact operation limit')
        for x in manifest:
            b=body(x['local_path'],x['SHA256']);item=dict(bytes=len(b))
            if x.get('kind')in ('common_origin_admission','law_check','exact_offer'):item['payload']=json.loads(b)
            checked[x['SHA256']]=item
        result=assemble_cycle(cycle,roster,read_json(a.rows),checked,clock())
    print(json.dumps(immutable(a.output,result)))
if __name__=='__main__':main()
