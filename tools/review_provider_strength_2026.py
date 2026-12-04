"""Read-only B audit of the Website's frozen W6–12 provider panel.

The input directory contains reopened immutable bodies. Emit aggregate checks only.
Run with PYTHONPATH=. and --inputs, --hashes, --output. No model or selector is executed.
"""
from __future__ import annotations

import argparse
import ast
from collections import Counter, defaultdict
from datetime import datetime, timedelta
from fractions import Fraction
from functools import lru_cache
import gzip
import hashlib
import importlib.util
import json
import math
from pathlib import Path
import random
import resource
from statistics import fmean
import time

from nfl_v2.multiplier_strength_review import finite_number, forecast_at_strength

CATEGORIES = ('pass_yd', 'pass_td', 'pass_cmp', 'pass_att', 'pass_int',
              'rush_yd', 'rush_att', 'rec', 'rec_yd', 'rush_rec_yd')
ARMS = ('0', '0.5', '1')
WEEKS = range(6, 13)
MODEL_UNKNOWN = 'UNKNOWN_TAG/build_blob=e691985174387ed0dc6ecdda1f35b55c1012499c'
MODELS = {6: MODEL_UNKNOWN, 7: MODEL_UNKNOWN, 8: 'sleeper-matchup-classic-fg-identity-v1',
          **dict.fromkeys(range(9, 13), 'sleeper-matchup-classic-presence-strict-v2')}


def read(folder, name):
    return json.loads((folder / name).read_bytes())


def canonical_grader(folder):
    # Load only the two exact, previously inspected Website source bodies.
    pins = {'scoring.py': '2f99a10341024de523853d71011737d40b88edde1781bb45d2b9dadf5ae617a9',
            'grade.py': '59b1c6b0044c8571f5695b178ede5469b34e6db77c46a75eb98b7780cd184d1e'}
    for name, digest in pins.items():
        assert hashlib.sha256((folder / name).read_bytes()).hexdigest() == digest
    spec = importlib.util.spec_from_file_location('frozen_scoring', folder/'scoring.py')
    scoring = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(scoring)
    nodes = ast.parse((folder/'grade.py').read_text()).body
    functions = {'_number', '_bound_stats', 'played', 'participation'}
    module = ast.Module([n for n in nodes if isinstance(n, ast.FunctionDef) and n.name in functions], [])
    scope = {'scoring': scoring, 'math': math}
    exec(compile(module, 'reviewed_website_predicates', 'exec'), scope)
    return scoring, scope


def official_int(folder, case, source):
    raw = gzip.decompress((folder / ('INT_'+case['game_id']+'.gz')).read_bytes())
    assert len(raw) == source['raw_bytes']
    assert hashlib.sha256(raw).hexdigest() == source['raw_SHA256'] == case['source']['raw_SHA256']
    doc = json.loads(raw)
    head = doc['header']
    comp, = head['competitions']
    assert head['id'] == comp['id'] == case['game_id'] and comp['status']['type']['completed'] is True
    assert head['season']['year'] == 2026 and comp['status']['type']['state'] == 'post'
    tokens = case['source']['json_pointer'].split('/')
    assert len(tokens) == 10
    assert tokens[1:3] == ['boxscore', 'players'] and tokens[4::2] == ['statistics', 'athletes', 'stats']
    team = doc['boxscore']['players'][int(tokens[3])]
    group = team['statistics'][int(tokens[5])]
    athlete = group['athletes'][int(tokens[7])]
    column = int(tokens[9])
    assert group['name'] == 'passing' and group['labels'][column] == 'INT'
    ident = case['identity_admission']
    assert athlete['athlete']['id'] == case['source']['espn_athlete_id']
    if 'bridge' in ident:
        assert ident['bridge']['espn_id'] == athlete['athlete']['id']
        assert ident['bridge']['sleeper_id'] == case['player_id']
    else:
        assert ident['equal_birth_date'] is True and ident['same_name_QB_TB'] is True
        assert ident['espn_athlete_id'] == athlete['athlete']['id']
        assert ident['sleeper_player_id'] == case['player_id']
    norm = lambda s: {'LAR':'LA', 'WSH':'WAS'}.get(s, s)
    assert norm(team['team']['abbreviation']) == norm(case['team'])
    assert {norm(t['team']['abbreviation']) for t in comp['competitors']} == {norm(case['team']), norm(case['opponent'])}
    assert group['labels'][0] == 'C/ATT' and int(athlete['stats'][0].split('/')[1]) > 0
    assert int(athlete['stats'][column]) == case['verified_value']
    return case['verified_value']


def input_rows(folder):
    scoring, grader = canonical_grader(folder)
    im = read(folder, 'INPUT_MANIFEST.json')
    manifest = read(folder, 'MANIFEST.json')
    index = read(folder, 'index-v2.json')
    adjud = read(folder, 'ADJUDICATIONS_V1.json')['cases']
    bindings = read(folder, 'OUTCOME_BINDINGS.json')
    int_cases = {(c['week'], c['game_id'], c['player_id'], 'pass_int'): c for c in index['cases']}
    counts, rows, weekly = Counter(), [], []
    for week in WEEKS:
        board = read(folder, f'board{week}')
        final = read(folder, f'final{week}')
        stats = read(folder, f'stats{week}')
        slot = manifest['slots'][str(week)]
        origin = im['calendars'][week-1]['origin']
        assert slot['origin'] == origin['revision']
        cutoff = datetime.fromisoformat(origin['cutoff_utc'])
        generation = datetime.fromisoformat(board['generated_at'])
        assert generation <= datetime.fromisoformat(origin['commit_time']) <= cutoff
        assert cutoff - generation <= timedelta(days=1)
        pre = {g['id'] for g in board['games'] if g['state']=='pre' and datetime.fromisoformat(g['kickoff'])>cutoff}
        finalgames = {g['id'] for g in final['games'] if g['completed'] is True and g['state']=='post'}
        assert pre == finalgames and min(datetime.fromisoformat(g['kickoff']) for g in final['games']) - cutoff == timedelta(minutes=30)
        assert final['season'] == board['season'] == 2026 and final['week'] == board['week'] == week
        props = {}
        for player in board['players']:
            if player.get('late') or player['game_id'] not in pre:
                continue
            assert (player.get('reference_model') or (board.get('execution_model') or {}).get('model') or MODEL_UNKNOWN) == MODELS[week]
            for q in player['props']:
                if q['key'] in CATEGORIES:
                    k = (player['game_id'], player['id'], q['key'])
                    assert k not in props
                    props[k] = player, q
        points = read(folder, f'W{week:02}_POINTS.json')
        native = read(folder, f'W{week:02}_NATIVE.json')
        assert len(points)==len(native)==len(props)==slot['expected']
        assert list(props)==[tuple(p[:3]) for p in points]==[tuple(g[:3]) for g in native]
        assert Counter(p[3] for p in points) == slot['states']
        advertised = [b for bucket in bindings[str(week)].values() for b in bucket['bindings']]
        recorded = {tuple(b['key']):b for b in advertised}
        assert len(recorded)==len(advertised)
        seen = set()
        wc = Counter(frame=len(points),games=len(pre))
        for p,g in zip(points,native,strict=True):
            gid,pid,cat,state,base,factor,*tail = p
            values,book,line = tail[:3],tail[3],tail[4]
            key=(gid,pid,cat)
            player,q=props[key]
            assert (book,line)==(q.get('line_from'),q.get('line'))
            supported=q.get('source')=='model' and all(finite_number(q.get(k)) for k in ('proj','mf','adj'))
            assert supported==(state=='ok')
            actual=None
            if supported:
                wc['supported']+=1
                assert (base,factor,values[-1])==(q['proj'],q['mf'],q['adj'])
                assert values==[forecast_at_strength(base,factor,float(a)) for a in ARMS]
                entry=grader['_bound_stats'](final,player,stats.get(pid),game_id=gid)
                meta=((entry or {}).get('stats') or {}).get('_presence') or {}
                if meta and meta.get('original_row',{}).get('position') in (None,player['pos']) and grader['participation'](entry)=='played':
                    actual=scoring.stat_value(cat,entry['stats'])
                assert actual==g[-1] and (actual is not None)==(g[-2]=='explicit_native')
                wc['native_known']+=int(actual is not None)
            else:
                assert [base,factor,*values,g[-2],g[-1]]==[None]*7
            outcome=actual
            c=int_cases.get((week,*key)) if supported else None
            supplement=None
            if c:
                assert (c['team'],c['opponent'],c['position'])==(player['team'],player['opp'],player['pos'])
                v=official_int(folder,c,index['game_sources'][gid])
                supplement=(c['case_id'],v)
                if actual is None:
                    counts['INT_zero_additions' if v==0 else 'INT_positive_additions']+=1
                else:
                    assert actual==v
                    counts['INT_corroborated']+=1
            for case_name, record in adjud.items():
                ident=record['identity']
                if not supported or (week,gid,pid)!=(ident['week'],ident['game_id'],ident['player_id']):
                    continue
                fact=record['fact']
                if fact['participation']!='dnp' and cat!=ident['statistic']:
                    continue
                assert record['event']['completed'] and not record['history_admission_allowed']
                assert (player['team'],player['opp'],player['pos'])==(ident['team'],ident['opponent'],ident['position'])
                if fact['participation']=='dnp':
                    assert actual is None and grader['participation'](stats.get(pid))!='played'
                    supplement=(case_name,'dnp')
                    counts['DNP_category_views']+=1
                else:
                    assert cat=='pass_td' and fact['source_field']=='TD' and fact['participation']=='played'
                    assert fact['value']==0 and actual is None
                    supplement=(case_name,0)
                    counts['pass_TD_zero_additions']+=1
            if supplement:
                b=recorded[key]
                assert (b['case'],b['verified'],b['native'])==(*supplement,actual)
                seen.add(key)
                outcome=supplement[1]
            if supported:
                wc['dnp' if outcome=='dnp' else 'unresolved' if outcome is None else 'known']+=1
            rows.append((week,gid,cat,supported,values,book,line,outcome))
        assert seen==set(recorded)
        weekly.append(dict(week=week,model=MODELS[week],**wc))
    return rows,weekly,counts,{c:scoring.CATEGORIES[c]['lean'] for c in CATEGORIES}


def grade(point,line,margin,value):
    diff=point-line
    side='over' if diff>margin else 'under' if diff < -margin else 'abstain'
    if side=='abstain':
        return side,side
    if value is None or value=='dnp':
        return side,'unknown' if value is None else 'dnp'
    if value==line:
        return side,'push'
    return side,'hit' if (value>line)==(side=='over') else 'miss'


@lru_cache(maxsize=128)
def samples(n):
    rng=random.Random(20261201)
    return [rng.choices(range(n),k=n) for _ in range(1000)]


def cluster(groups):
    totals=[(sum(groups[k]),len(groups[k])) for k in sorted(groups)]
    n=sum(t[1] for t in totals)
    result=dict(cases=n,games=len(totals),delta=sum(t[0] for t in totals)/n if n else None,interval=None)
    if len(totals)>1:
        sims=sorted(sum(totals[i][0] for i in ix)/sum(totals[i][1] for i in ix) for ix in samples(len(totals)))
        result['interval']=[sims[24],sims[974]]
    return result


def compare_panel(rows,cat,ai,margin,pooled):
    errors=defaultdict(list)
    games=set()
    dnp=unknown=0
    dirs={k:Counter() for k in ('strict','margin')}
    pairs={k:Counter() for k in dirs}
    groups={k:defaultdict(list) for k in ('mae',*dirs)}
    for w,g,_,ok,v,book,line,outcome in rows:
        if ok:
            if finite_number(outcome):
                e=v[ai]-outcome
                errors[w].append(e)
                games.add(g)
                groups['mae'][g].append(abs(e)-abs(v[2]-outcome))
            elif outcome=='dnp':
                dnp+=1
            else:
                unknown+=1
        for policy,threshold in [('strict',0),('margin',margin)]:
            if book not in ('sleeper','dk') or not finite_number(line):
                dirs[policy]['no_external_line']+=1
                continue
            if not ok:
                dirs[policy]['unavailable']+=1
                continue
            s,r=grade(v[ai],line,threshold,outcome)
            rs,rr=grade(v[2],line,threshold,outcome)
            dirs[policy]['abstain' if s=='abstain' else s+'.'+r]+=1
            pairs[policy]['/'.join((s,r,rs,rr))]+=1
            if r in ('hit','miss') and rr in ('hit','miss'):
                groups[policy][g].append(int(r=='hit')-int(rr=='hit'))
            if s==rs:
                assert r==rr
    diff=[e for es in errors.values() for e in es]
    mse=fmean(e*e for e in diff)
    result=dict(known=len(diff),unknown=unknown,dnp=dnp,known_games=len(games),mae=fmean(map(abs,diff)),
                mse=mse,rmse=math.sqrt(mse),bias=fmean(diff),directions=dirs,paired_states=pairs,
                paired_cluster={k:cluster(groups[k]) for k in groups} if pooled and ai!=2 else None)
    if pooled:
        result['equal_week_mae']=fmean(fmean(map(abs,ls)) for ls in errors.values())
        result['loo_mae']={str(w):fmean(abs(e) for other,es in errors.items() if other!=w for e in es)
                           if len(errors)>1 else None for w in errors}
    return result


def compare(left,right,path,errors):
    if isinstance(left,dict) and isinstance(right,dict) and set(left)==set(right):
        for k in left:
            compare(left[k],right[k],path+'/'+str(k),errors)
    elif isinstance(left,list) and isinstance(right,list) and len(left)==len(right):
        for i,(a,b) in enumerate(zip(left,right)):
            compare(a,b,path+'/'+str(i),errors)
    elif finite_number(left) and finite_number(right):
        if not math.isclose(left,right,abs_tol=1e-10,rel_tol=1e-12):
            errors.append(path)
    elif left!=right:
        errors.append(path)


def review(folder):
    start=time.monotonic()
    cpu=time.process_time()
    rows,weeks,adds,margins=input_rows(folder)
    results=[]
    errors=[]
    delivered=read(folder,'ADJUDICATED_METRICS.json')
    panels={(c['week'],c['model'],c['category']) for c in delivered}
    expected={(w,MODELS[w],cat) for w in WEEKS for cat in CATEGORIES}
    expected.update((None,model,cat) for model in MODELS.values() for cat in CATEGORIES)
    assert len(panels)==len(delivered) and panels==expected
    for panel in delivered:
        week,model,cat=panel['week'],panel['model'],panel['category']
        period=[w for w in WEEKS if MODELS[w]==model and week in (None,w)]
        rr=[r for r in rows if r[0] in period and r[2]==cat]
        assert period==panel['weeks'] and len(rr)==panel['expected'] and sum(r[3] for r in rr)==panel['available']
        arms={}
        for ai,arm in enumerate(ARMS):
            actual=compare_panel(rr,cat,ai,margins[cat],week is None)
            compare(actual,panel['arms'][arm],f'{period}/{cat}/{arm}',errors)
            arms[arm]=actual
        results.append(dict(week=week,weeks=period,model=model,category=cat,expected=len(rr),available=panel['available'],arms=arms))
    ranking={}
    for row in results:
        if row['weeks']!=[9,10,11,12]:
            continue
        cat=row['category']
        mae={k:v['mae'] for k,v in row['arms'].items()}
        rates={}
        own={}
        for k,v in row['arms'].items():
            d=v['directions']['margin']
            w=sum(d[s+'.hit'] for s in ('over','under'))
            loss=sum(d[s+'.miss'] for s in ('over','under'))
            rates[k]=Fraction(w,w+loss)
            own[k]=dict(wins=w,losses=loss,decided=w+loss,rate=float(rates[k]))
        ranking[cat]=dict(lowest_MAE=[k for k in mae if mae[k]==min(mae.values())],
                          highest_margin_rate=[k for k in rates if rates[k]==max(rates.values())],
                          mae=mae,margin=own)
    return dict(weeks=weeks,adjudications=adds,panels=results,W9_12=ranking,discrepancies=errors,
                costs=dict(cpu_seconds=time.process_time()-cpu,wall_seconds=time.monotonic()-start,
                           peak_RSS_bytes=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss*1024))


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--inputs',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True)
    parser.add_argument('--hashes',type=Path,required=True)
    args=parser.parse_args()
    if not __debug__:
        parser.error('Run with Python assertions enabled')
    for item in json.loads(args.hashes.read_bytes())['files']:
        body = (args.inputs / item['name']).read_bytes()
        assert len(body) == item['size']
        assert hashlib.sha256(body).hexdigest() == item['sha256'], item['name']
    report=review(args.inputs)
    args.output.write_text(json.dumps(report,indent=2)+'\n')
    print('Verified',len(report['panels']),'panels. Metric discrepancies:',len(report['discrepancies']))
    if report['discrepancies']:
        raise SystemExit(1)
