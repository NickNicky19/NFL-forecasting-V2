"""B's deterministic review of delivered W12 rows, never a forecast backtest.

Foreign outcomes/eligibility are accepted as supplied for this arithmetic scope.
Full original offer clocks, independent outcomes, selector inputs and source
admission need their own review. No rows are emitted by this report tool.
"""
from __future__ import annotations
import argparse,collections,datetime,gzip,hashlib,json,math,random,resource,statistics,time
from pathlib import Path
from nfl_v2.multiplier_strength_review import factor_at_strength,forecast_at_strength
NUMERIC=('pass_yd','pass_td','pass_cmp','pass_att','pass_int','rush_yd','rush_att','rec','rec_yd','rush_rec_yd')

def load(path):
 b=path.read_bytes();return json.loads(gzip.decompress(b) if path.suffix=='.gz' else b)
def number(x):return type(x) in (int,float) and math.isfinite(x)
def nk(r):return tuple(r[k] for k in ('game_id','player_id','category'))
def ok(r):return tuple(r[k] for k in ('game_id','player_id','category','line_from','line'))
def offered(r):return r.get('line_from') in ('dk','sleeper') and number(r.get('line'))
def decision(r,margin=0):
 if not offered(r):return None
 return 'over' if r['prediction']-r['line']>margin else 'under' if r['prediction']-r['line'] < -margin else None
def settle(side,r):
 if side is None:return 'abstain'
 if r['participation']=='dnp':return 'dnp'
 if r['participation']!='played' or not number(r['outcome']):return 'unresolved'
 if r['outcome']==r['line']:return 'push'
 return 'hit' if (r['outcome']>r['line'])==(side=='over') else 'miss'
def tally(rows):
 c=collections.Counter(rows);n=c['hit']+c['miss']
 return dict(wins=c['hit'],losses=c['miss'],decided=n,rate=c['hit']/n if n else None,pushes=c['push'],unknown=c['unresolved'],dnp=c['dnp'])
def metrics(rows):
 e=[r['prediction']-r['outcome'] for r in rows if number(r['outcome'])];n=len(e)
 return dict(decided=n,MAE=statistics.mean(map(abs,e)) if n else None,MSE=statistics.mean(x*x for x in e) if n else None,RMSE=math.sqrt(statistics.mean(x*x for x in e)) if n else None,bias=statistics.mean(e) if n else None)
def bootstrap(groups):
 if len(groups)<2:return dict(lower=None,upper=None)
 rng=random.Random(20261201);keys=sorted(groups);samples=[]
 for _ in range(1000):
  xs=[x for k in rng.choices(keys,k=len(keys)) for x in groups[k]];samples.append(statistics.mean(xs))
 samples.sort();return dict(lower=samples[24],upper=samples[974])
def compare(expected,actual,path,errors,checks):
 if isinstance(actual,dict):
  for k,v in actual.items():
   if k not in expected:errors.append(dict(path=path+'/'+k,reason='DECLARED_FIELD_MISSING'))
   else:compare(expected[k],v,path+'/'+k,errors,checks)
 elif number(actual) and number(expected):
  checks[0]+=1
  if not math.isclose(actual,expected,rel_tol=1e-12,abs_tol=1e-12):errors.append(dict(path=path,expected=expected,actual=actual))
 else:
  checks[0]+=1
  if expected!=actual:errors.append(dict(path=path,expected=expected,actual=actual))

def review(folder,lean=None):
 start=time.monotonic();cpu=time.process_time();folder=Path(folder)
 results=load(folder/'W12_STRENGTH_RESULTS_V1.json');grades=load(folder/'W12_CASE_GRADES_V1.json.gz');variants=load(folder/'FORECAST_VARIANTS_W12_V1.json');control=load(folder/'CORRECTED_CONTROL_W12_V2.json.gz')
 failures=[];checks=[0];arms={};keys={};numeric={};pair={};scope=[]
 props={(p['game_id'],p['id'],r['key']):r for p in control['players'] for r in p.get('props',[]) if r['key'] in NUMERIC}
 arithmetic=0
 for a,rows in variants['arms'].items():
  for r in rows:
   p=props[nk(r)];checks[0]+=4
   if (r['exact_base'],r['control_factor'],r['original_control_point'])!=(p['forecast_base'],p['mf'],p['adj']):failures.append(dict(arm=a,reason='REOPENED_CONTROL_POINT_BINDING'))
   if r['factor']!=factor_at_strength(p['mf'],float(a)) or r['point']!=forecast_at_strength(p['forecast_base'],p['mf'],float(a)):failures.append(dict(arm=a,reason='STRENGTH_ARITHMETIC'))
   arithmetic+=1
 for a,rows in grades.items():
  idx={nk(r):r for r in rows};keys[a]=idx
  if len(idx)!=len(rows):failures.append(dict(arm=a,reason='DUPLICATE_NUMERIC_PLAYER_GAME_CATEGORY'))
  if a in variants['arms']:
   vi={nk(r):r for r in variants['arms'][a]}
   for k,r in idx.items():
    checks[0]+=1
    if vi[k]['point']!=r['prediction']:failures.append(dict(arm=a,reason='GRADING_CHANGED_FROZEN_PREDICTION'))
  bycat={};bystrata={};status=collections.Counter();gradechecks=0
  for r in rows:
   if offered(r):
    side=decision(r);grade=settle(side,r);checks[0]+=2;gradechecks+=1
    if side!=r.get('strict_direction') or grade!=r.get('strict_grade'):failures.append(dict(arm=a,reason='STRICT_DIRECTION_OR_SETTLEMENT'))
    if lean:
     side=decision(r,lean[r['category']]);grade=settle(side,r);checks[0]+=2
     if side!=r.get('margin_direction') or grade!=r.get('ordinary_margin_grade'):failures.append(dict(arm=a,reason='MARGIN_DIRECTION_OR_SETTLEMENT'))
   status[r.get('strict_grade','NO_REAL_OFFER')]+=1
  for cat in NUMERIC:
   rr=[r for r in rows if r['category']==cat];n=metrics(rr);numeric.setdefault(a,{})[cat]=n
   eligible=sum(k[2]==cat for k in props) if a=='raw_provider' else len(rr)
   cover=dict(eligible_forecasts=eligible,available_forecasts=len(rr),decided_numerical=n['decided'],unknown_numerical_outcomes=len(rr)-n['decided'],actual_offer_available=sum(offered(r) for r in rr),internal_or_missing_offer=sum(not offered(r) for r in rr))
   if eligible>len(rr):cover['unavailable_forecasts']=eligible-len(rr)
   own={}
   for product,sfield,gfield in [('strict','strict_direction','strict_grade'),('ordinary_margin','margin_direction','ordinary_margin_grade')]:
    cover[product+'_selected']=sum(offered(r) and r.get(sfield) in ('over','under') for r in rr)
    abst=sum(offered(r) and r.get(sfield) is None for r in rr)
    if abst:cover[product+'_abstentions']=abst
    own[product]={side:tally(r[gfield] for r in rr if offered(r) and r.get(sfield)==side) for side in ('over','under')}
    own[product]['combined']=tally(r[gfield] for r in rr if offered(r) and r.get(sfield) in ('over','under'))
   bycat[cat]=dict(coverage=cover,numerical=n,own_sides=own)
   compare(results['views'][a]['categories'][cat],bycat[cat],a+'/'+cat,failures,checks)
  for source in ('model','average'):
   rr=[r for r in rows if r.get('point_source')==source]
   bystrata[source]=dict(available=len(rr),known=sum(number(r['outcome']) for r in rr),unknown=sum(not number(r['outcome']) for r in rr),categories={cat:dict(available=sum(r['category']==cat for r in rr),known=sum(r['category']==cat and number(r['outcome']) for r in rr),numerical=metrics([r for r in rr if r['category']==cat])) for cat in NUMERIC})
   if source in results['strata'][a]:
    compare(results['strata'][a][source]['available'],len(rr),a+'/strata/'+source+'/available',failures,checks)
    for cat in NUMERIC:
     sr=[r for r in rr if r['category']==cat]
     if not sr and cat not in results['strata'][a][source]['categories']:continue
     compare(results['strata'][a][source]['categories'][cat]['numerical'],metrics(sr),a+'/strata/'+source+'/'+cat+'/numerical',failures,checks)
     for side in ('over','under'):
      t=tally(r['strict_grade'] for r in sr if offered(r) and r.get('strict_direction')==side)
      compare(results['strata'][a][source]['categories'][cat]['strict'][side],t,a+'/strata/'+source+'/'+cat+'/strict/'+side,failures,checks)
  arms[a]=dict(rows=len(rows),unique_player_game_categories=len(idx),games=len({r['game_id'] for r in rows}),participation=dict(collections.Counter(r['participation'] for r in rows)),strict_states=dict(status),base_sources=dict(collections.Counter(str(r.get('base_source')) for r in rows)),categories=bycat,strata=bystrata,strict_rows_regraded=gradechecks)
 # Independently reproduce 60 declared paired numeric/direction contrasts, retaining side changes.
 for a in ('0','0.5'):
  pair[a]={}
  for cat in NUMERIC:
   rr=[r for r in grades[a] if r['category']==cat];cc=[r for r in grades['1'] if r['category']==cat];left={nk(r):r for r in cc if number(r['outcome'])};right={nk(r):r for r in rr if number(r['outcome'])};groups=collections.defaultdict(list)
   for k in sorted(left.keys()&right.keys()):
    l,r=left[k],right[k];assert l['outcome']==r['outcome'];groups[k[0]].append(abs(r['prediction']-r['outcome'])-abs(l['prediction']-l['outcome']))
   vals=[x for vs in groups.values() for x in vs]
   p=dict(MAE=dict(paired_cases=len(vals),games=len(groups),difference_candidate_minus_control=statistics.mean(vals) if vals else None,**bootstrap(groups)))
   compare(results['paired'][a][cat]['MAE'],p['MAE'],a+'/'+cat+'/paired_MAE',failures,checks)
   for product,sfield in [('strict','strict_direction'),('ordinary_margin','margin_direction')]:
    lm={ok(r):r for r in cc if offered(r)};rm={ok(r):r for r in rr if offered(r)};groups=collections.defaultdict(list);dis=ca=co=0;baseline=collections.Counter()
    for k in sorted(lm.keys()&rm.keys()):
     l,r=lm[k],rm[k];lv,rv=l.get(product+'_grade'),r.get(product+'_grade')
     if r.get(sfield) in ('over','under'):baseline['candidate_selected']+=1;baseline['control_'+str(lv)]+=1
     if lv not in ('hit','miss') or rv not in ('hit','miss'):continue
     assert l['outcome']==r['outcome'];dis+=l.get(sfield)!=r.get(sfield);ca+=lv=='miss' and rv=='hit';co+=lv=='hit' and rv=='miss';groups[k[0]].append(int(rv=='hit')-int(lv=='hit'))
    vals=[x for vs in groups.values() for x in vs];z=dict(paired_decided=len(vals),games=len(groups),side_disagreements=dis,control_only_correct=co,candidate_only_correct=ca,accuracy_difference_candidate_minus_control=statistics.mean(vals) if vals else None,**bootstrap(groups));p[product]=z;p[product+'_candidate_selected_control_states']=dict(baseline)
    compare(results['paired'][a][cat][product],z,a+'/'+cat+'/paired_'+product,failures,checks)
   pair[a][cat]=p
 # Selection arithmetic only; root separately replays selector against full board.
 policies={};bet_registry={};identical=0;candidate_pools={}
 for a,v in results['policies'].items():
  policies[a]={};idx={ok(r):r for r in grades[a] if offered(r)}
  for side,s in v['own_top12'].items():
   states=[];records=s['picks'];seen=set();baseline=collections.Counter()
   for p in records:
    k=(p['game_id'],p['player_id'],p['key'],p['line_from'],p['line']);r=idx[k];assert k not in seen;seen.add(k);got=settle(side,r);states.append(got);checks[0]+=3
    if p['result']!=got or p['actual']!=r['outcome'] or p['decision_projection']!=r['prediction']:failures.append(dict(arm=a,side=side,reason='SELECTED_LEG_VALUE_OR_GRADE'))
    bk=k+(side,);record=(r['outcome'],r['participation'],got)
    if bk in bet_registry:
     identical+=1
     if bet_registry[bk]!=record:failures.append(dict(arm=a,side=side,reason='IDENTICAL_BET_SETTLEMENT_MISMATCH'))
    else:bet_registry[bk]=record
    for target in ('1','published_reference'):
     cr={ok(x):x for x in grades[target] if offered(x)}.get(k)
     baseline[target+'_availability_'+str(cr is not None)]+=1
     baseline[target+'_strict_'+str(cr.get('strict_direction') if cr else 'unavailable')]+=1
     baseline[target+'_margin_'+str(cr.get('margin_direction') if cr else 'unavailable')]+=1
   t=tally(states);declared=dict(wins=s['hit'],losses=s['miss'],decided=s['n_decided'],pushes=s['push'],unknown=s['unresolved'],dnp=s['dnp'])
   compare(declared,{k:t[k] for k in declared},a+'/own_top12/'+side,failures,checks)
   rank=v['replay']['ranking']['picks'][side];checks[0]+=1
   if [(x['game_id'],x['player_id'],x['key'],x['line_from'],x['line']) for x in rank]!=[(x['game_id'],x['player_id'],x['key'],x['line_from'],x['line']) for x in records]:failures.append(dict(arm=a,side=side,reason='OWN_LIST_DIFFERS_RETAINED_RANKING'))
   policies[a][side]=dict(selected=len(records),**t,control_states_on_candidate_list=dict(baseline))
  fs=v['firstsix'];legs=fs['leg_grades'];states=[]
  prefix=v['replay']['ranking']['picks']['under'][:6]
  if fs['ordered_legs']!=prefix:failures.append(dict(arm=a,reason='FIRST_SIX_NOT_UNDER_PREFIX'))
  for p in legs:
   k=(p['game_id'],p['player_id'],p['key'],p['line_from'],p['line']);states.append(settle('under',idx[k]))
  declared=fs['tally'];t=tally(states);compare(dict(wins=declared['hit'],losses=declared['miss'],decided=declared['n_decided'],pushes=declared['push'],unknown=declared['unresolved'],dnp=declared['dnp']),{k:t[k] for k in ('wins','losses','decided','pushes','unknown','dnp')},a+'/firstsix',failures,checks)
  policies[a]['firstsix']=dict(selected=len(legs),**t,ticket_status='ALL_SIX_STATISTICAL_HITS' if len(legs)==6 and all(x=='hit' for x in states) else 'NOT_ALL_SIX_KNOWN_HITS',venue_verified=False)
 selection_overlap={}
 for a in ('0','0.5'):
  selection_overlap[a]={}
  for side in ('over','under'):
   p1=results['policies']['1']['own_top12'][side]['picks'];pa=results['policies'][a]['own_top12'][side]['picks']
   ident=lambda p:(p['game_id'],p['player_id'],p['key'],p['line_from'],p['line'],p['direction'])
   left={ident(p) for p in p1};right={ident(p) for p in pa}
   selection_overlap[a][side]=dict(common=len(left&right),candidate_only=len(right-left),control_only=len(left-right),candidate_selected=len(right),control_selected=len(left))
 raw=keys['raw_provider'];overlap=sum(raw[k]['prediction']==keys['0'][k]['prediction'] for k in raw)
 return dict(id='B-W12-DELIVERED-ROWS-INDEPENDENT-REVIEW-v1',UTC=datetime.datetime.now(datetime.timezone.utc).isoformat(),Website_revision='6894e30222fd6523c31a4bcc726deadd91375fb3',scope='B independently opened and calculated public delivered W12 rows; no forecast/model fit or target-source authentication. New W1-12 package remains missing.',weeks=[12],counterfactual_origin=results['counterfactual_decision_at'],evidence_tier=results['evidence_tier'],disposition='PASS_CHECKED_ARITHMETIC' if not failures else 'FAIL_SPECIFIC_DERIVED_RECORDS',scalar_checks=checks[0],failures=failures,arithmetic_rows=arithmetic,margin_thresholds_independently_supplied=bool(lean),arms=arms,paired=pair,policies=policies,selection_list_overlap=selection_overlap,identical_bet_repeated_occurrences_checked=identical,raw_provider=dict(rows=len(raw),alpha0_exact_overlap=overlap),limitations=['Only W12 numeric rows and single pre-slate policy lists delivered; no W1-11 replay or full-week sequential evidence.','Keys preserve game/player/category/line_from/line without arm or side. Season/week/origin global only; market/period/quote snapshot clocks not encoded in case records. This is a bounded diagnostic join, not fully authenticated offered-opportunity identity.','Rows accept supplied outcomes and participation; independent qualified outcome-source review belongs to root. Missing is never filled zero.','Own-list settlement/order agrees retained ranking, not independent fullboard selector replay; root has separate selector task.','1000-draw fixed-seed game-cluster intervals reproduced on observed cases; one week cannot reproduce week-level sensitivity or resolve nonrandom missingness.', 'Raw-provider full-system eligible cohort is1671 with293unavailable; delivered raw rows1378are the available subset, not the full eligible denominator.','No probability, calibration, fit reproduction, predictive-superiority or primary-release claim.'],cost=dict(CPU_seconds=time.process_time()-cpu,wall_seconds=time.monotonic()-start,peak_RSS_bytes=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss*1024,new_source_GETs=0,new_fits=0,new_forecasts=0,scope='This measured report worker only; earlier exploratory shell/preparation overhead not fully metered.'))

def main():
 ap=argparse.ArgumentParser();ap.add_argument('--inputs',type=Path,required=True);ap.add_argument('--output',type=Path,required=True);ap.add_argument('--lean-json',type=Path);args=ap.parse_args();o=review(args.inputs,load(args.lean_json) if args.lean_json else None);args.output.parent.mkdir(parents=True,exist_ok=True);args.output.write_text(json.dumps(o,indent=2,allow_nan=False)+'\n');print(json.dumps(dict(disposition=o['disposition'],checks=o['scalar_checks'],failures=len(o['failures']),arithmetic_rows=o['arithmetic_rows'],cost=o['cost'])))
if __name__=='__main__':main()
