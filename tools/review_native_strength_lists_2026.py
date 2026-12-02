"""B's independent review of the frozen native ranked outputs and retained pointer prefixes."""
import argparse
from collections import Counter, defaultdict
from datetime import datetime
from functools import lru_cache
import gzip
import hashlib
import json
from pathlib import Path
from statistics import mean
import resource
import time
import zipfile

from review_provider_strength_2026 import ARMS, CATEGORIES, canonical_grader, finite_number, forecast_at_strength
from review_w12_strength_selection_outcomes_v1 import canonical, policy_from_code, select

REF = '6894e30222fd6523c31a4bcc726deadd91375fb3'
ARCHIVE_HASH = 'dfbb533920cf8c1974dae65b59f30a4da98ea95d93840a15194f0949b208729f'
FEATURE = '925d07235a63477d80077f54fb3b71589fff3b4f628912a614e416e0c27afa16'
PICK_FIELDS = ('game_id','player_id','key','line_from','line','direction','adj','score')


def digest(b):
    return hashlib.sha256(b).hexdigest()


def signature(row):
    return tuple(row.get(k) for k in PICK_FIELDS)


def settle(side,line,actual):
    if actual in (None,'dnp'):
        return 'dnp' if actual=='dnp' else 'unresolved'
    return 'push' if actual==line else 'hit' if (side=='over')==(actual>line) else 'miss'


def review(root, policy_path):
    t=time.monotonic()
    cpu=time.process_time()
    arc=root/'native.zip'
    assert digest(arc.read_bytes())==ARCHIVE_HASH
    output=root/'native'
    sources=root/'native-sources'
    src_records=json.loads((sources/'READS.json').read_bytes())['files']
    src={}
    for r in src_records:
        p=sources/r['name']
        if not p.exists():
            p=root/r['name']
        assert digest(p.read_bytes())==r['sha256']
        src[r['ref'],r['path']]=p
    get=lambda rev,path:json.loads(src[rev,path].read_bytes())
    with zipfile.ZipFile(arc) as archive:
        members={i.filename:digest(archive.read(i)) for i in archive.infolist()}
    assert all(digest((output/n).read_bytes())==h for n,h in members.items())
    def load(name):
        data=(output/name).read_bytes()
        return json.loads(gzip.decompress(data) if name.endswith('.gz') else data)
    freeze=load('forecast-freeze.json')
    assert len(freeze)==5 and all(members[n]==h for n,h in freeze.items())
    scoring,grader=canonical_grader(root)
    selector_bytes=policy_path.read_bytes()
    assert hashlib.sha1(b'blob '+str(len(selector_bytes)).encode()+b'\0'+selector_bytes).hexdigest()=='0d13434c55649ceb6cdaa324362a7e97b33f7421'
    policy=policy_from_code(policy_path)
    feature=get(REF,f'data/history-admission-v1/inputs/{FEATURE}.json')
    hist=defaultdict(list)
    for slot in feature['weekly_inputs']:
        w=slot['week']
        if slot['season']!=2026 or w>11:
            continue
        compressed=(sources/f'derived{w}.gz').read_bytes()
        raw=gzip.decompress(compressed)
        assert digest(compressed)==slot['derived']['sha256'] and digest(raw)==slot['derived']['raw_sha256']
        for pid,e in json.loads(raw).items():
            if grader['played'](e):
                hist[pid].append((w,e['stats']))
    caseindex=json.loads((root/'index-v2.json').read_bytes())
    ints={(c['game_id'],c['player_id']):c for c in caseindex['cases']}
    extras=json.loads((root/'ADJUDICATIONS_V1.json').read_bytes())['cases']
    @lru_cache(maxsize=9)
    def final_inputs(w):
        if w>=6:
            final=json.loads((root/f'final{w}').read_bytes())
            stats=json.loads((root/f'stats{w}').read_bytes())
        else:
            final=get(REF,f'output/data/weeks/2026_w{w:02}.json')
            stats=get(REF,f'data/cache/stat-keys-presence-strict-v3/stats_2026_{w:02}.json')
        completed={g['id'] for g in final['games'] if g.get('completed') is True and g.get('state')=='post'}
        completed.update(c['game_id'] for c in ints.values() if c['week']==w and c['source']['final_status'].startswith('Final'))
        return final,stats,completed
    @lru_cache(maxsize=None)
    def outcome(w,gid,pid,team,opp,pos,cat):
        final,stats,finalgames=final_inputs(w)
        evidence=ints.get((gid,pid))
        if gid not in finalgames and not (evidence and evidence['source']['final_status'].startswith('Final')):
            return None
        entry=grader['_bound_stats'](final,dict(id=pid,game_id=gid,team=team,opp=opp),stats.get(pid),game_id=gid)
        value=scoring.stat_value(cat,entry['stats']) if grader['participation'](entry)=='played' else None
        for extra in extras.values():
            i=extra['identity']
            if (gid,pid,team,opp,pos,w)==tuple(i[k] for k in ('game_id','player_id','team','opponent','position','week')):
                fact=extra['fact']
                if fact['participation']=='dnp':
                    assert value is None and grader['participation'](entry)!='played'
                    return 'dnp'
                if cat==fact['statistic']:
                    assert value in (None,fact['value'])
                    return fact['value']
        if evidence and cat=='pass_int' and (team,opp,pos,w)==tuple(evidence[k] for k in ('team','opponent','position','week')):
            assert value in (None,evidence['verified_value'])
            return evidence['verified_value']
        return value

    rawlists=load('lists.json.gz')
    grades=load('graded-lists.json.gz')
    key=lambda s:(s['origin'],s['arm'],s['side'])
    bylist={key(v):v for v in rawlists}
    assert len(bylist)==len(rawlists)==len(grades) and set(bylist)=={key(v) for v in grades}
    boards={b['origin']:b for b in load('boards.json')}
    watch={s['origin'] for s in rawlists}
    points=defaultdict(dict)
    for r in load('points.json.gz'):
        if r['origin'] in watch:
            k=(r['g'],r['p'],r['k'])
            assert k not in points[r['origin']]
            points[r['origin']][k]=r
    selected_outcomes={}
    armrecords={}
    for origin in sorted(watch):
        meta=boards[origin]
        ref,path=meta['source']['revision'],meta['source']['path']
        board=get(ref,path)
        assert digest(src[ref,path].read_bytes())==meta['source']['sha256']
        w=meta['week']
        who={(pl['game_id'],pl['id']):pl for pl in board['players']}
        for (o,arm,side),frozen in bylist.items():
            if o!=origin:
                continue
            if arm=='ORIGINAL_BOARD_LIST':
                actual=board['picks'][side]
            elif arm=='ORIGINAL_TYPED_DISPLAY':
                binding=meta['original_typed_display']
                assert digest(src[ref,binding['path']].read_bytes())==binding['sha256']
                actual=get(ref,binding['path'])['picks'][side]
            else:
                for (gid,pid),player in who.items():
                    for prop in player['props']:
                        cat=prop['key']
                        if cat not in CATEGORIES:
                            continue
                        r=points[origin].get((gid,pid,cat))
                        if r is None:
                            continue
                        prop['adj']=r['points'].get(arm)
                        if 'LATER_CORRECTED' in meta['tier']:
                            vals=[round(v,2) for past,stats in hist[pid] if past<w
                                  and (v:=scoring.stat_value(cat,stats)) is not None]
                            prop['n']=len(vals)
                            if finite_number(prop.get('line')):
                                prop['over']=sum(v>prop['line'] for v in vals)
                actual=select(board,policy,meta['decision_at'])[0][side]
            assert list(map(signature,actual))==list(map(signature,frozen['picks'])),(origin,arm,side,'membership')
            for pick in frozen['picks']:
                g,p,cat=pick['game_id'],pick['player_id'],pick['key']
                pl=who[g,p]
                selected_outcomes[o,g,p,cat]=outcome(w,g,p,pl['team'],pl['opp'],pl['pos'],cat)
    totals=Counter()
    issues=[]
    same_bets={}
    for doc in grades:
        o,a,side=key(doc)
        original=bylist[key(doc)]
        assert doc['selected']==len(doc['picks'])==len(original['picks'])
        results=[]
        baseline=Counter()
        for p,q in zip(original['picks'],doc['picks'],strict=True):
            assert all(q[k]==v for k,v in p.items())
            gid,pid,cat=p['game_id'],p['player_id'],p['key']
            act=selected_outcomes[o,gid,pid,cat]
            r=settle(side,p['line'],act)
            if r!=q['result']:
                issues.append(dict(type='snapshot_grade',week=doc['week'],arm=a,side=side,local=r,published=q['result']))
            bet=(gid,pid,cat,p['line_from'],p['line'],side)
            assert same_bets.setdefault(bet,r)==r
            results.append(r)
            row=points[o].get((gid,pid,cat))
            expected=None
            if row and row['book']==p['line_from'] and row['line']==p['line'] and row['points']:
                line=p['line'];difference=row['points']['1']-line;m=scoring.CATEGORIES[cat]['lean']
                direction='over' if difference>m else 'under' if difference< -m else 'abstain'
                expected=[direction,'abstain' if direction=='abstain' else settle(direction,line,act)]
            assert expected==q['control_margin_same_offer']
            baseline['/'.join(expected) if expected else 'unavailable']+=1
        tally=Counter(results)
        certified=Counter({s:doc['tally'][s] for s in ('hit','miss','push','dnp','unresolved')})
        if tally!=certified:
            issues.append(dict(type='snapshot_tally',week=doc['week'],arm=a,side=side))
        result=dict(week=doc['week'],lane=doc['lane'],tier=doc['tier'],arm=a,side=side,
                    selected=len(results),record=dict(tally),control_margin=dict(baseline),order_sha256=digest(canonical(list(map(signature,original['picks'])))))
        result['category_counts']=dict(Counter(p['key'] for p in original['picks']))
        assert doc['categories']==result['category_counts']
        if a in ARMS and side=='under':
            prefix=results[:6]
            ticket='NO_TICKET' if len(prefix)<6 else 'FAIL' if 'miss' in prefix else 'ALL_HIT' if prefix.count('hit')==6 else 'INDETERMINATE'
            if doc['first_six']!={'legs':prefix,'result':ticket}:
                issues.append(dict(type='ticket',week=doc['week'],arm=a))
            result.update(ticket=ticket,first_six=prefix)
            totals['first_six_lists']+=1
        ref=bylist.get((o,'1',side))
        if ref:
            bets=lambda ps:{(x['game_id'],x['player_id'],x['key'],x['line_from'],x['line'],x['direction']) for x in ps}
            left,right=bets(original['picks']),bets(ref['picks'])
            result['overlap']=dict(shared=len(left&right),candidate_only=len(left-right),control_only=len(right-left))
            assert doc['overlap']==result['overlap']
        armrecords[key(doc)]=result
        totals['stored_lists']+=1
        totals['snapshot_leg_views']+=len(results)

    summaries=defaultdict(list)
    for (origin,arm,side),row in armrecords.items():
        b=boards[origin]
        if arm=='ORIGINAL_TYPED_DISPLAY':
            selector=b['original_typed_display']['policy']
        elif arm=='ORIGINAL_BOARD_LIST':
            selector=f"ORIGINAL_UNVERIFIED_SELECTOR_W{row['week']:02}"
        else:
            selector=b['policy_sha256']
        summaries[row['lane'],row['tier'],arm,side,b['model'],selector].append(row)
    summary_body=load('selection-summary.json')
    assert len(summaries)==len(summary_body)
    sensitivities=[]
    def record(c):
        counts={k:c.get(k,0) for k in ('hit','miss','unresolved','dnp','push')}
        n=counts['hit']+counts['miss']
        return dict(counts,n_decided=n,pct=round(100*counts['hit']/n,1) if n else None)
    for entry in summary_body:
        keytuple=tuple(entry[k] for k in ('lane','tier','arm','side','historical_model','selector'))
        group=sorted(summaries.pop(keytuple),key=lambda r:r['week'])
        assert entry['weeks']==[v['week'] for v in group]
        total=sum((Counter(v['record']) for v in group),Counter())
        assert record(total)==entry['tally'] and sum(total.values())==entry['selected']
        assert Counter(v['ticket'] for v in group if 'ticket' in v)==entry['tickets']
        rates=[];leave={}
        for r,body in zip(group,entry['week_records'],strict=True):
            assert body==dict(week=r['week'],tally=record(r['record']),selected=r['selected'],overlap=r.get('overlap'),categories=r['category_counts'])
            c=Counter(r['record'])
            if c['hit']+c['miss']:
                rates.append(c['hit']/(c['hit']+c['miss']))
            without=total-c
            n=without['hit']+without['miss']
            leave[r['week']]=without['hit']/n if n else None
        sensitivities.append(dict(group=list(keytuple),weeks=entry['weeks'],tally=record(total),
                                  tickets=entry['tickets'],equal_week_rate=mean(rates) if rates else None,
                                  leave_one_week_out=leave))
    assert not summaries
    seq=load('sequential-freeze.json.gz')
    saved=load('sequential-grades.json.gz')
    assert seq['stops']==saved['stops'] and len(seq['batches'])==len(saved['batches'])
    previous={}
    positions={v['ref']:i for i,v in enumerate(reversed(json.loads((sources/'POINTER_HISTORY.json').read_bytes())))}
    batchpos=defaultdict(list)
    stats_byweek=defaultdict(Counter)
    previous_players={}
    originals={}
    for batch,graded in zip(seq['batches'],saved['batches'],strict=True):
        assert all(v==graded[k] for k,v in batch.items() if k!='picks')
        w,ref,clock=batch['week'],batch['ref'],batch['decision_at']
        now=datetime.fromisoformat(clock)
        b=get(ref,'output/data/week.json')
        ptr=get(ref,'output/data/weekly-selected-rankings.json')
        docpath='output/data/'+ptr['path']
        header=get(ref,docpath)
        assert ptr['sha256']==digest(src[ref,docpath].read_bytes())==batch['observed_ranking']
        assert ptr['display_board_sha256'] in (digest(src[ref,'output/data/week.json'].read_bytes()),digest(canonical(b)))
        assert (b['week'],header['week'],header['prepared_at'],ptr['published_at'])==(w,w,clock,batch['published_at'])
        assert now<=datetime.fromisoformat(ptr['published_at'])
        batchpos[w].append(positions[ref])
        started={g['id'] for g in b['games'] if g['state']!='pre' or datetime.fromisoformat(g['kickoff'])<=now}
        assert w in previous_players or not started
        players={pl['id']:pl for pl in b['players']}
        assert {pid for pid,g in previous_players.get(w,{}).items() if g in started}<=players.keys()
        previous_players[w]={pid:pl['game_id'] for pid,pl in players.items()}
        for pl in b['players']:
            if pl['game_id'] in started:
                continue
            for prop in pl['props']:
                if prop['key'] not in CATEGORIES:
                    continue
                vals=prop.get('values')
                if isinstance(vals,list):
                    assert all((v['s'],v['w'])<(2026,w) for v in vals)
                if 'forecast_base' in prop or 'base_used' in prop:
                    base=prop.get('forecast_base',prop.get('base_used'))
                elif prop.get('source')=='model':
                    base=prop.get('proj')
                elif prop.get('source')=='average' and isinstance(vals,list) and len(vals)==prop.get('n') and len(vals)>=2 and all(v['s']==2026 and finite_number(v['v']) for v in vals):
                    base=mean(v['v'] for v in vals)
                else:
                    base=None
                prop['_b_base']=base
        for arm in ARMS:
            for pl in b['players']:
                if pl['game_id'] not in started:
                    for q in pl['props']:
                        if q['key'] in CATEGORIES:
                            base=q['_b_base']
                            q['adj']=forecast_at_strength(base,q['mf'],float(arm)) if finite_number(base) and finite_number(q.get('mf')) else None
            fresh=select(b,policy,clock)[0]
            for side in ('over','under'):
                old=previous.get((w,arm,side),[])
                locked=[item for item in old if item['game_id'] in started]
                expect=locked+fresh[side][:12-len(locked)]
                order=lambda x:(-abs(x['score']),x['game_id'],x['player_id'],x['key'])
                expect.sort(key=order)
                picks=batch['picks'][arm][side]
                assert list(map(signature,expect))==list(map(signature,picks)),(w,ref,arm,side,'sequential')
                for item in locked:
                    assert item in picks
                for p,q in zip(picks,graded['picks'][arm][side],strict=True):
                    assert all(q[k]==v for k,v in p.items())
                    pl=players[p['player_id']]
                    if p['game_id'] not in started:
                        assert p['selected_at']==clock
                        assert (pl['team'],pl['opp'],pl['pos'],pl['game_id'])==(p['team'],p['opp'],p['pos'],p['game_id'])
                        originals[w,arm,side,signature(p),p['selected_at']]=ptr['published_at']
                    assert datetime.fromisoformat(originals[w,arm,side,signature(p),p['selected_at']])<datetime.fromisoformat(p['kickoff_utc'])
                    act=outcome(w,p['game_id'],p['player_id'],p['team'],p['opp'],p['pos'],p['key'])
                    assert q['actual']==(None if act=='dnp' else act) and q['result']==settle(side,p['line'],act)
                previous[w,arm,side]=picks
                stats_byweek[w]['list_views']+=1
                stats_byweek[w]['leg_views']+=len(picks)
                stats_byweek[w]['retained_started_slots']+=len(locked)
        stats_byweek[w]['batches']+=1
    for w,pp in batchpos.items():
        assert pp==list(range(pp[0],pp[-1]+1))
    for sw,stop in seq['stops'].items():
        w=int(sw);ref=stop['ref'];b=get(ref,'output/data/week.json')
        ptr=get(ref,'output/data/weekly-selected-rankings.json')
        doc=get(ref,'output/data/'+ptr['path']);clock=datetime.fromisoformat(doc['prepared_at'])
        started={g['id'] for g in b['games'] if g['state']!='pre' or datetime.fromisoformat(g['kickoff'])<=clock}
        if w not in batchpos:
            assert positions[ref]==0 and started and stop['reason']=='MISSING_EARLIEST_DECISION_BATCH'
        else:
            assert positions[ref]==batchpos[w][-1]+1
            missing={pid for pid,g in previous_players[w].items() if g in started}-{p['id'] for p in b['players']}
            assert missing and stop['reason']=='MISSING_PREVIOUS_STARTED_PLAYER'
    return dict(artifact_SHA256=ARCHIVE_HASH,run=46937095569,artifact=15638770626,member_hashes=members,
                freeze_bindings=freeze,totals=totals,snapshots=list(armrecords.values()),sequential=stats_byweek,
                stops=seq['stops'],group_summaries=sensitivities,discrepancies=issues,elapsed=time.monotonic()-t,cpu=time.process_time()-cpu,
                peak_RSS_bytes=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss*1024)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--inputs',type=Path,required=True)
    parser.add_argument('--policy',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args()
    if not __debug__:
        parser.error('Run with Python assertions enabled')
    result=review(args.inputs,args.policy)
    args.output.write_text(json.dumps(result,indent=2)+'\n')
    print(result['totals'],len(result['discrepancies']))
