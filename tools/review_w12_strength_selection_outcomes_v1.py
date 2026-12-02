"""B review of delivered W12 selector/outcome records; no forecasting/backtest.

Inputs must be previously reopened Website bodies. This recomputes one declared
pre-slate policy from its full saved board and compares its original lists. It
cannot authenticate missing raw source, quote clocks, historical membership or
original issuance, and cannot establish a full-week sequential policy.
"""
from __future__ import annotations
import argparse,ast,collections,copy,datetime,hashlib,importlib.util,json,gzip,math,resource,time
from pathlib import Path

def load(p):
 b=Path(p).read_bytes();return json.loads(gzip.decompress(b)if str(p).endswith('.gz')else b)
def finite(x):return type(x)in(int,float)and math.isfinite(x)
def canonical(x):return json.dumps(x,sort_keys=True,separators=(',',':'),ensure_ascii=False,allow_nan=False).encode()
def identity(x):return x['game_id'],x.get('player_id',x.get('id')),x.get('key',x.get('category'))
def policy_from_code(path):
 tree=ast.parse(Path(path).read_text())
 return next(ast.literal_eval(x.value)for x in tree.body if isinstance(x,ast.Assign)and any(isinstance(y,ast.Name)and y.id=='POLICY'for y in x.targets))
def select(board,policy,decision):
 games={x['id']:x for x in board['games']};out={'over':[],'under':[]};pool={'over':[],'under':[]};eligible_players=0
 when=datetime.datetime.fromisoformat(decision.replace('Z','+00:00'))
 for p in board['players']:
  g=games[p['game_id']];kick=datetime.datetime.fromisoformat(g['kickoff'].replace('Z','+00:00'))
  if g.get('state')!='pre'or kick<=when:continue
  minimum=policy['minimum_projected_ppr'].get(p.get('pos'))
  if not(minimum is not None and p.get('injury')not in policy['unavailable']and finite(p.get('games_this_season'))and p['games_this_season']>=policy['minimum_games']and finite(p.get('snap_share'))and p['snap_share']>=policy['minimum_snap_share']and finite(p.get('proj_ppr'))and p['proj_ppr']>=minimum):continue
  eligible_players+=1;best={}
  for prop in p.get('props',[]):
   cat=policy['categories'].get(prop['key']);line=prop.get('line');v=prop.get('adj')
   if cat is None or prop.get('line_from')not in('dk','sleeper')or not finite(line)or not finite(v):continue
   if type(prop.get('over'))is not int or type(prop.get('n'))is not int or not 0<=prop['over']<=prop['n']:continue
   if line<cat['minimum_line']or not policy['projection_line_ratio'][0]<=v/line<=policy['projection_line_ratio'][1]:continue
   gap=v-line;score=gap/cat['scale']
   if abs(gap)<=cat['lean']or abs(score)<policy['minimum_score']:continue
   side='over'if gap>0 else'under';item=dict(game_id=p['game_id'],player_id=p['id'],key=prop['key'],direction=side,line=line,line_from=prop['line_from'],adj=v,score=score)
   order=lambda x:(-abs(x['score']),x['game_id'],x['player_id'],x['key'])
   if side not in best or order(item)<order(best[side]):best[side]=item
  for side,item in best.items():pool[side].append(item)
 for side in out:out[side]=sorted(pool[side],key=lambda x:(-abs(x['score']),x['game_id'],x['player_id'],x['key']))[:policy['top_n']]
 return out,dict(eligible_players=eligible_players,best_per_player_side_pool={k:len(v)for k,v in pool.items()})
def review(folder,scoring_path):
 t=time.monotonic();cpu=time.process_time();p=Path(folder);control=load(p/'CORRECTED_CONTROL_W12_V2.json.gz');original=load(p/'ORIGINAL_W12_BOARD.json');variants=load(p/'FORECAST_VARIANTS_W12_V1.json');results=load(p/'W12_STRENGTH_RESULTS_V1.json');grades=load(p/'W12_CASE_GRADES_V1.json.gz');stats=load(p/'stats_2026_12.json');adjud=load(p/'ADJUDICATIONS_V1.json');policy=policy_from_code(p/'weekly_selected_rankings.py');fail=[];assertions=0
 def check(ok,name):
  nonlocal assertions
  assertions+=1
  if not ok:fail.append(name)
 def subkey(x):return identity(x)+(x.get('line_from'),x.get('line'))
 selections={};boards={}
 for arm in('0','0.5','1','published_reference'):
  b=copy.deepcopy(original if arm=='published_reference'else control)
  if arm!='published_reference':
   points={identity(x):x for x in variants['arms'][arm]}
   for player in b['players']:
    for prop in player['props']:
     k=(player['game_id'],player['id'],prop['key'])
     if k in points:prop['adj']=points[k].get('point')if points[k].get('available')else None
  chosen,coverage=select(b,policy,variants['decision_at']);expected=results['policies'][arm]['replay']['ranking']['picks'];boards[arm]=b
  this={}
  for side in('over','under'):
   check([subkey(x)for x in chosen[side]]==[subkey(x)for x in expected[side]],arm+':'+side+':ordered_membership')
   for left,right in zip(chosen[side],expected[side]):
    check(all(left[k]==right[k]for k in('adj','score','direction','line','line_from')),arm+':'+side+':values_scores')
   own=results['policies'][arm]['own_top12'][side];pickgrades=own['picks']
   check([subkey(x)for x in chosen[side]]==[subkey(x)for x in pickgrades],arm+':'+side+':graded_membership')
   tally=collections.Counter(x['result']for x in pickgrades)
   for name in('hit','miss','push','unresolved','dnp'):check(tally[name]==own[name],arm+':'+side+':'+name)
   this[side]=dict(selected=len(chosen[side]),tally=dict(tally),ordered_membership_SHA256=hashlib.sha256(canonical([list(subkey(x))for x in chosen[side]])).hexdigest())
  first=results['policies'][arm]['firstsix'];check([subkey(x)for x in chosen['under'][:6]]==[subkey(x)for x in first['ordered_legs']],arm+':firstsix_prefix')
  check([subkey(x)for x in first['ordered_legs']]==[subkey(x)for x in first['leg_grades']],arm+':firstsix_graded_order')
  check(first['no_later_replacement']is True,arm+':no_replacement')
  this['firstsix']=dict(legs=len(first['leg_grades']),grades=dict(collections.Counter(x['result']for x in first['leg_grades'])),declared_ticket=first['ticket_status'],ticket_settlement=first['ticket_settlement'])
  check(first['ticket_status']=='ALL_SIX_STATISTICAL_HITS'if len(first['leg_grades'])==6 and all(x['result']=='hit'for x in first['leg_grades'])else first['ticket_status']!='ALL_SIX_STATISTICAL_HITS',arm+':statistical_ticket')
  this['coverage']=coverage;selections[arm]=this
 # Safe reopening of exact inspected scoring; compile only reviewed grader predicates.
 spec=importlib.util.spec_from_file_location('B_review_scoring',scoring_path);scoring=importlib.util.module_from_spec(spec);spec.loader.exec_module(scoring)
 source=ast.parse((p/'grade.py').read_text());names={'_number','played','participation','_bound_stats'};tree=ast.Module(body=[x for x in source.body if isinstance(x,ast.FunctionDef)and x.name in names],type_ignores=[]);ns={'math':math,'scoring':scoring};exec(compile(tree,'inspected_canonical_grader','exec'),ns)
 players={x['id']:x for x in control['players']};native_counts=collections.defaultdict(collections.Counter);adjud_count=0
 for row in grades['1']:
  player=players[row['player_id']];entry=ns['_bound_stats'](control,player,stats.get(row['player_id']),game_id=row['game_id']);state=ns['participation'](entry);actual=scoring.stat_value(row['category'],entry['stats'])if state=='played'else None
  matched=[x for x in adjud['cases'].values()if(row['game_id'],row['player_id'],row['category'])==tuple(x['identity'][k]for k in('game_id','player_id','statistic'))]
  if matched:
   check(len(matched)==1,'unique_adjudication');a=matched[0];check((player['team'],player['opp'],player['pos'])==tuple(a['identity'][k]for k in('team','opponent','position')),'adjudicated_identity')
   # These are public adjudication projections, not independent raw-source reopening.
   if a['fact']['participation']=='dnp':
    state='unresolved'if state=='played'else'dnp';actual=None
   else:
    if state=='dnp'or actual is not None and actual!=a['fact']['value']:actual=None;state='unresolved'
    else:actual=a['fact']['value'];state='played'
   adjud_count+=1
  check((state,actual)==(row['participation'],row['outcome']),'native_outcome_and_participation')
  native_counts[row['category']]['eligible']+=1;native_counts[row['category']][state]+=1
  native_counts[row['category']]['known'if actual is not None else'unknown']+=1
  if actual==0:native_counts[row['category']]['reported_or_adjudicated_zero']+=1
 # Every candidate-selected offer retains the reference direction even when it abstains.
 selected_reference={}
 for arm in('0','0.5'):
  selected_reference[arm]={}
  for side in('over','under'):
   own=results['policies'][arm]['own_top12'][side]['picks'];panel={}
   for ref in('1','published_reference'):
    lookup={subkey(x):x for x in grades[ref]};counts=collections.Counter()
    for x in own:
     rr=lookup.get(subkey(x))
     if rr is None:counts['unavailable']+=1;continue
     counts['baseline_direction_'+str(rr.get('strict_direction'))]+=1
     counts['baseline_margin_'+str(rr.get('margin_direction'))]+=1
     counts['baseline_strict_grade_'+str(rr.get('strict_grade'))]+=1
    check(sum(v for k,v in counts.items()if k.startswith('baseline_direction_')or k=='unavailable')==len(own),'candidate_selected_reference_count')
    panel[ref]=dict(counts)
   selected_reference[arm][side]=panel
 return dict(id='B-W12-OWN-SELECTOR-NATIVE-OUTCOME-REVIEW-v1',state='PASS_SCOPED_DELIVERED_BOARD_AND_NATIVE_DATA'if not fail else'FAIL',assertions=assertions,discrepancies=fail,source='Website6894e302 exact reopened bodies; original board6815eaa3',policy_scope='CURRENT_POLICY_ON_HISTORICAL_INPUTS_ONE_PRE_SLATE_BOARD;notfullweeksequential',selection=selections,candidate_selected_reference_states=selected_reference,native_outcome_reproduction={k:dict(v)for k,v in native_counts.items()},adjudication_projection_rows=adjud_count,limits=['Two adjudication facts reproduced from exact public projections; original ESPN bodies not retained on opened public route, source authenticity remains not independently reproduced.','Native statistics/presence and identity rejection reproduced, not official raw source completeness/final status for every game.','Provider issue/quote/source clocks and roster/injury/participation feature clocks remain unqualified for original-time claims.','No wholeweek ticket independence claim; all four firstsix arms overlap the same exposed week.'],cost=dict(CPU_seconds=time.process_time()-cpu,wall_seconds=time.monotonic()-t,peak_RSS_bytes=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss*1024),new_fits=0,new_forecasts=0)
if __name__=='__main__':
 a=argparse.ArgumentParser();a.add_argument('--inputs',type=Path,required=True);a.add_argument('--scoring',type=Path,required=True);a.add_argument('--output',type=Path,required=True);x=a.parse_args();r=review(x.inputs,x.scoring);x.output.parent.mkdir(parents=True,exist_ok=True);x.output.write_text(json.dumps(r,indent=2)+'\n');print(json.dumps({k:v for k,v in r.items()if k not in('selection','candidate_selected_reference_states','native_outcome_reproduction')}))
