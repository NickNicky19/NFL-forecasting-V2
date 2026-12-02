"""Independent arithmetic on frozen C probabilities. Never fits or issues a forecast."""
import argparse
import ast
import csv
import gzip
import hashlib
import json
import math
from bisect import bisect_right
from collections import Counter, defaultdict
from decimal import Decimal
from pathlib import Path

import numpy as np

STRENGTH = ("0", "0.5", "1")
WEEKS = (9, 10, 11, 12)
TOL = 1e-10


def opened(path):
    raw = path.read_bytes()
    return json.loads(gzip.decompress(raw) if path.suffix == ".gz" else raw)


def eq(actual, expected):
    if isinstance(expected, dict):
        for k, v in expected.items():
            eq(actual[k], v)
    elif isinstance(expected, (list, tuple)):
        assert len(actual) == len(expected)
        for a, e in zip(actual, expected):
            eq(a, e)
    elif isinstance(expected, (float, np.floating)):
        assert math.isclose(actual, expected, rel_tol=0, abs_tol=TOL), (actual, expected)
    else:
        assert actual == expected, (actual, expected)


def avg(x):
    return math.fsum(x)/len(x) if x else None


def cents(x):
    val = Decimal(str(x)) * 100
    assert val == int(val)
    return int(val)


def known(r):
    return r["participation"] == "played" and r["actual"] is not None


def ident(r):
    return (r["week"], r["g"], r["p"], r["k"])


def group(rows, keys):
    result = defaultdict(list)
    for row in rows:
        result[tuple(row[k] for k in keys)].append(row)
    return result


def directbin(r):
    return str(bisect_right([-120, -42, 42, 120], cents(r["points"]["1"])-cents(r["line"])))


def counts(bank, center, line):
    # Explicit integer scores on the committed observations, independent of the emitter's tail search.
    rounded = (bank + cents(center) + 50) // 100
    return int(np.count_nonzero(rounded > line)), len(rounded)


def check_fit(fit, historical):
    prior = [r for r in historical if r["week"] in (6, 7) and known(r)]
    grouped = group(prior, ["k", "source"])
    arrays = {}
    for tag, values in fit["banks"].items():
        cat, base, s = tag.split("|")
        rows = grouped[cat, base]
        residuals = sorted(cents(r["actual"])-cents(r["points"][s]) for r in rows)
        eq(values, dict(e_cents=residuals, games=len({r["g"] for r in rows})))
        arrays[cat, base, s] = np.array(residuals, dtype=int)
    direct = [r for r in prior if r["k"]=="rec" and r["book"] in {"dk","sleeper"}]
    for b, values in fit["direct"].items():
        rows = direct if b=="pooled" else [r for r in direct if directbin(r)==b]
        n, games = len(rows), len({r["g"] for r in rows})
        overs = sum(r["actual"]>r["line"] for r in rows)
        size, clusters = (30,5) if b=="pooled" else (10,3)
        eq(values, dict(n=n,games=games,overs=overs,p=(overs+.5)/(n+1) if n>=size and games>=clusters else None))
    w8 = [r for r in historical if r["week"]==8 and known(r) and r["book"] in {"dk","sleeper"}]
    errors = []
    for tag, values in fit["intercepts"].items():
        cat, s = tag.split("|")
        sample = []
        for r in w8:
            if r["k"] != cat:
                continue
            bank = arrays[cat,r["source"],s]
            if len(bank)<30 or fit["banks"]["|".join((cat,r["source"],s))]["games"]<5:
                continue
            k,n=counts(bank,r["points"][s],r["line"])
            sample.append((k,n,r["actual"]>r["line"],r["g"]))
        n=len(sample)
        games=len({g for _,_,_,g in sample})
        y=sum(hit for _,_,hit,_ in sample)
        eq(values,dict(n=n,games=games,overs=y,unders=n-y))
        d=values["d"]
        if n<40 or games<8 or min(y,n-y)<5:
            eq(d,None)
            continue
        # Stationarity check of the declared penalized objective at the supplied intercept.
        grad=d+math.fsum(1/(1+(nn-k+.5)/(k+.5)*math.exp(-d))-hit for k,nn,hit,_ in sample)
        assert -3<=d<=3 and (abs(grad)<1e-9 or d==-3 and grad>=0 or d==3 and grad<=0)
        errors.append(abs(grad))
    return arrays,max(errors)


def side(p):
    return "over" if p>.5 else "under" if p<.5 else "abstain"


def tally(items):
    c=Counter()
    for direction,r in items:
        if direction in {"unavailable","abstain"}:
            c[direction]+=1
            continue
        c["selected"]+=1
        state=r["state"]
        if state=="known":
            state="wins" if (direction=="over")==bool(r["y"]) else "losses"
        c[state]+=1
    n=c["wins"]+c["losses"]
    return dict(wins=c["wins"],losses=c["losses"],decided=n,rate=c["wins"]/n if n else None,
                selected=c["selected"],unknown=c["unknown"],void=c["void"],push=c["push"],
                abstained=c["abstain"],unavailable=c["unavailable"])


def bins(events):
    out=[]
    for i in range(10):
        group=[x for x in events if min(int(x[0]*10),9)==i]
        settled=[x for x in group if x[1] is not None]
        out.append(dict(total=len(group),decided=len(settled),unknown=sum(x[3]=="unknown" for x in group),
                        void=sum(x[3]=="void" for x in group),games=len({x[2] for x in group}),
                        mean_p=avg([x[0] for x in settled]),observed=avg([x[1] for x in settled]),
                        all_available_mean_p=avg([x[0] for x in group])))
    return out


def score(panel,rows,method):
    events=[]; decisions=[]
    for r in rows:
        triple=r["probs"].get(method)
        direction="unavailable" if triple is None else side(triple[2])
        decisions.append((direction,r))
        if triple is not None:
            events.append((triple[2],r["y"],r["g"],r["state"]))
    settled=[(p,y) for p,y,_,_ in events if y is not None]
    masses=[p if y else 1-p for p,y in settled]
    eq(panel,dict(eligible=len(rows),available=len(events),known=len(settled),unknown=sum(x[3]=="unknown" for x in events),
        void=sum(x[3]=="void" for x in events),eligible_unknown=sum(r["state"]=="unknown" for r in rows),
        games=len({r["g"] for r in rows}),player_games=len({(r["g"],r["p"]) for r in rows}),
        Brier=avg([(p-y)**2 for p,y in settled]),log_loss="INF" if 0 in masses else avg([-math.log(z) for z in masses]),
        endpoint_contradictions=masses.count(0),bias=avg([p-y for p,y in settled]),combined=tally(decisions),
        over=tally([x for x in decisions if x[0]=="over"]),under=tally([x for x in decisions if x[0]=="under"])))
    if "reliability" in panel:
        eq(panel["reliability"],bins(events))


def interval(draws):
    return np.quantile(draws,[.025,.975]).tolist()


def paired(panel,rows):
    a,b=panel["candidate"],panel["control"]
    games=sorted({(r["week"],r["g"]) for r in rows})
    ix={key:i for i,key in enumerate(games)}
    table=np.zeros((len(games),6))
    inf=[0,0]
    lower=upper=0.;unknown=0
    for r in rows:
        ma,mb=r["probs"].get(a),r["probs"].get(b)
        if ma is None or mb is None:continue
        p,q=ma[2],mb[2];y=r["y"]
        if y is None:
            if r["state"]=="unknown":
                diffs=[(p-z)**2-(q-z)**2 for z in (0,1)]
                lower+=min(diffs);upper+=max(diffs);unknown+=1
            continue
        cell=table[ix[r["week"],r["g"]]]
        cell[0]+=1;cell[1]+=(p-y)**2-(q-y)**2
        va,vb=(p,q) if y else (1-p,1-q)
        inf[0]+=int(va==0);inf[1]+=int(vb==0)
        if va and vb:cell[5]+=math.log(vb)-math.log(va)
        if .5 not in (p,q):
            cell[2]+=1
            cell[3]+=int((p>.5)==bool(y))-int((q>.5)==bool(y))
            cell[4]+=(p>.5)!=(q>.5)
    def subset(t):
        n,delta,dec,hit,_,_=t.sum(axis=0)
        return dict(n=int(n),delta_Brier=delta/n if n else None,both_decided=int(dec),delta_hit_rate=hit/dec if dec else None)
    total=table.sum(axis=0);n=total[0]
    eq(panel, dict(**subset(table),unknown=unknown,direction_disagreements=int(total[4]),Brier_sensitivity=[(total[1]+x)/(n+unknown) for x in (lower,upper)]))
    rng=np.random.default_rng(20261202); draws=np.zeros((1000,6))
    for w in sorted({w for w,_ in games}):
        mask=[ww==w for ww,_ in games]; t=table[mask];k=len(t)
        draws+=rng.multinomial(k,[1/k]*k,size=1000)@t
        eq(panel["by_week"][str(w)],subset(t))
        eq(panel["leave_one_week_out"][str(w)],subset(table[np.logical_not(mask)]))
    eq(panel["endpoint_violations"],inf)
    eq(panel["delta_log_loss"],("INDETERMINATE_BOTH_INF" if all(inf) else "INF" if inf[0] else "-INF") if any(inf) else total[5]/n)
    good=draws[:,0]>0
    eq(panel["finite_log_CI95"],None if any(inf) else interval(draws[good,5]/draws[good,0]))
    for name,x,y in (("Brier_CI95",1,0),("hit_CI95",3,2)):
        good=draws[:,y]>0
        eq(panel[name],interval(draws[good,x]/draws[good,y]) if sum(table[:,y]>0)>=2 else None)


def review(hist,native,board_path,policy_path):
    assert hashlib.sha256(policy_path.read_bytes()).hexdigest()=="18c4f7387cdab5d7f37c0e9909024439e234adefce579cba1f1052cddc747dd5"
    nodes=ast.parse(policy_path.read_text()).body
    policy=next(ast.literal_eval(x.value) for x in nodes if isinstance(x,ast.Assign) and getattr(x.targets[0],"id","")=="POLICY")
    data=lambda name:opened(hist/name)
    native_rows=lambda name:[r for r in opened(native/name) if r["lane"]=="COMMON" and r["tier"]=="ORIGINAL_INPUT"]
    points=native_rows("points.json.gz");grades=native_rows("graded-cases.json.gz");labels={ident(r):r for r in grades}
    fit=data("fit.json.gz");arrays,gradmax=check_fit(fit,grades)
    frozen=data("probabilities.json.gz");outcomes=data("outcomes.json.gz");fixture=data("fixture.json.gz")
    offers=[r for r in points if r["week"] in WEEKS and r["book"] in {"dk","sleeper"}]
    assert len(offers)==len(frozen)==len(outcomes)==len(set(map(ident,offers)))==2303
    pools=defaultdict(list); names={}; webrefs={}
    for w in WEEKS:
        board=opened(board_path/f"board{w}")
        for player in board["players"]:
            for prop in player.get("props",[]):
                names[w,player["game_id"],player["id"],prop["key"]]=player,prop
    for ref in native_rows("lists.json.gz"):
        if ref['week'] in WEEKS and ref['arm']=='1':
            webrefs[ref['week'],ref['side']]=[(x['game_id'],x['player_id'],x['key']) for x in ref['picks']]
    for i,(r,f,o) in enumerate(zip(offers,frozen,outcomes)):
        eq(f,{k:r[k] for k in ("origin","week","p","g","k","pos","team","opp","source","model","book","line","classification","period","base","factor","points")})
        eq(f["id"],i);y=labels[ident(r)];state="known" if known(y) else "void" if y["participation"]=="dnp" else "unknown"
        target=int(y["actual"]>r["line"]) if known(y) else None
        eq(o,dict(id=i,state=state,actual=y["actual"],participation=y["participation"],over_result=target,outcome_source=y["outcome_source"]))
        player,prop=names[ident(r)];cat=policy["categories"][r["k"]];minimum=policy["minimum_projected_ppr"].get(player["pos"])
        ok=minimum is not None and (player.get("proj_ppr") or 0)>=minimum and player.get("injury") not in policy["unavailable"] and (player.get("games_this_season") or 0)>=policy["minimum_games"] and (player.get("snap_share") or 0)>=policy["minimum_snap_share"]
        support=type(prop.get("over")) is int and type(prop.get("n")) is int and 0<=prop["over"]<=prop["n"]
        allowed={s:bool(ok and support and r["line"]>=cat["minimum_line"] and .4<=r["points"][s]/r["line"]<=2.5) for s in STRENGTH}
        gap=r["points"]["1"]-r["line"]; margin="over" if gap>cat["lean"] else "under" if gap < -cat["lean"] else "abstain"
        web=margin if allowed["1"] and margin!="abstain" and abs(gap/cat["scale"])>=policy["minimum_score"] else None
        gate=dict(arms=allowed,webside=web,margin_side=margin);eq(f["selector"],gate);eq(fixture["eligibility"][str(i)],gate)
        if web:pools[r["week"],"website",web].append((-abs(gap/cat["scale"]),(r["g"],r["p"],r["k"]),i))
        for s in STRENGTH:
            bank=arrays[r["k"],r["source"],s]; probs=dict.fromkeys(("raw","smooth","cal"))
            status="unavailable"
            if len(bank)>=30 and fit["banks"]["|".join((r["k"],r["source"],s))]["games"]>=5:
                k,n=counts(bank,r["points"][s],r["line"]);eq(f["residual_counts"][s],[k,n]);d=fit["intercepts"][r["k"]+"|"+s]["d"]
                probs={"raw":k/n,"smooth":(k+.5)/(n+1),"cal":k/n if d is None else 1/(1+math.exp(-d)*(n-k+.5)/(k+.5))}
                status="raw_fallback" if d is None else "fitted"
            eq(f["calibration"][s],status)
            for label,p in probs.items():
                eq(f["probs"][s+"_"+label],None if p is None else [1-p,0,p])
            mass=f["probs"][s+"_cal"]
            if mass is None:continue
            u,_,p=mass
            if allowed[s] and p!=.5:pools[r["week"],s,side(p)].append((-max(u,p),i,i))
            if web:pools[r["week"],s+"_rank_only",web].append((-(p if web=="over" else u),i,i))
        if r["k"]=="rec":
            b=fit["direct"][directbin(r)];p=b["p"];fallback=p is None
            if fallback:p=fit["direct"]["pooled"]["p"]
            eq(f["direct_support"],"pooled" if fallback else "bin");eq(f["probs"]["direct"],[1-p,0,p])
        eq(f["probs"]["neutral"],[.5,0,.5]);f.update(state=state,y=target)
    panels=data("H1-scores.json.gz"); strata=data("H1-strata.json.gz"); comparisons=data("H1-paired.json.gz")
    cats=group(frozen,["k"])
    for p in panels+strata:
        rows=cats[p["category"],]; m=p["method"]
        if "split" in p:
            split=p["split"]; label=p["value"]
            rows=[r for r in rows if (r["calibration"][m.split("_")[0]] if split=="contribution" else r[split])==label]
        elif p["week"]!="all":rows=[r for r in rows if r["week"]==p["week"]]
        score(p,rows,m)
    for p in comparisons:paired(p,cats[p["category"],])
    ordered={}
    for tag, entries in pools.items():
        ids=[];seen=set()
        for _,__,i in sorted(entries):
            player=frozen[i]["p"]
            if player not in seen:
                ids.append(i);seen.add(player)
            if len(ids)==12:break
        ordered[tag]=ids
        if tag[1]=="website":eq(webrefs[tag[0],tag[2]],[(frozen[i]["g"],frozen[i]["p"],frozen[i]["k"]) for i in ids])
    grades=data("list-grades.json.gz"); selection=data("ordered-lists.json.gz")
    assert len(ordered)==len(grades)==len(selection)==56
    for row in selection:eq(row["ids"],ordered[row["week"],row["method"],row["side"]])
    memberships={(int(x["week"]),x["policy"],x["side"],int(x["rank"])):x for x in csv.DictReader((hist/"WEEKLY_MEMBERSHIPS.csv").open())}
    assert len(memberships)==sum(map(len,ordered.values()))==672
    legs=defaultdict(list); weekly=defaultdict(list); selected=defaultdict(list)
    for g in grades:
        w,m,s=g["week"],g["method"],g["side"];ids=ordered[w,m,s];web=ordered[w,"website",s]
        states=[];states_probs=[]
        for rank,i in enumerate(ids,1):
            r=frozen[i];o=outcomes[i];c=memberships[w,m,s,rank];st=r["state"]
            label=st if st!="known" else "hit" if (s=="over")==bool(r["y"]) else "miss"
            eq(c["grade"],label);eq(int(c["case_ordinal"]),i);eq(int(c["first_six_under"]),int(s=="under" and rank<=6))
            eq([c[k] for k in ("game_id","player_id","category","book","team","participation")],[r["g"],r["p"],r["k"],r["book"],r["team"],o["participation"]]);eq(float(c["line"]),r["line"])
            eq((float(c["observed_stat"]) if c["observed_stat"] else None),o["actual"])
            if m!="website":
                mass=r["probs"][m.split("_")[0]+"_cal"];p=mass[2 if s=="over" else 0];eq(float(c["selected_side_probability"]),p)
                states_probs.append((p,None if st!="known" else int(label=="hit"),r["g"],st))
            states.append(label);legs[m,s].append((s,r))
        eq(g["settlements"],states);n=min(len(ids),len(web))
        eq(g,dict(own=tally([(s,frozen[i]) for i in ids]),matched_capacity=n,overlap=len(set(ids[:n])&set(web[:n])),
           candidate_only=sorted(set(ids[:n])-set(web[:n])),website_only=sorted(set(web[:n])-set(ids[:n])),
           website_at_capacity=tally([(s,frozen[i]) for i in web[:n]]),own_at_capacity=tally([(s,frozen[i]) for i in ids[:n]]),
           website_margin_on_candidate=tally([(frozen[i]["selector"]["margin_side"],frozen[i]) for i in ids])))
        def direction(i):
            r=frozen[i]
            if m=="website" or m.endswith("_rank_only"):return r["selector"]["margin_side"]
            mass=r["probs"][m+"_cal"];return side(mass[2]) if mass is not None else "unavailable"
        eq(g["candidate_on_website"],tally([(direction(i),frozen[i]) for i in web]))
        eq(g["candidate_directions_on_own"],tally([(direction(i),frozen[i]) for i in ids]))
        eq(g["website_on_website"],tally([(frozen[i]["selector"]["margin_side"],frozen[i]) for i in web]))
        ss=m.split("_")[0]
        by_web=m=="website" or m.endswith("_rank_only")
        week=[r for r in frozen if r["week"]==w]
        eligible=[r for r in week if (r["selector"]["webside"]==s if by_web else r["selector"]["arms"][ss])]
        unavailable=0 if m=="website" else sum(r["probs"][ss+"_cal"] is None for r in eligible)
        ties=0 if by_web else sum(r["probs"][ss+"_cal"]==[.5,0,.5] for r in eligible)
        eq(g,dict(full_board=len(week),eligible_pool=len(eligible),available_in_pool=len(eligible)-unavailable,technical_unavailable=unavailable,ties=ties))
        for cat,t in g["by_category"].items():eq(t,tally([(s,frozen[i]) for i in ids if frozen[i]["k"]==cat]))
        eq(g["selected_calibration"],{} if m=="website" else dict(Counter(frozen[i]["calibration"][ss] for i in ids)))
        ticket=None if s=="over" else "NO_TICKET" if len(ids)<6 else "FAIL" if "miss" in states[:6] else "ALL_HIT" if states[:6]==["hit"]*6 else "INDETERMINATE"
        eq(g["first_six"],ticket);weekly[m,s].append((w,states,ticket))
        if m!="website":
            selected[m,s].extend(states_probs);eq(g["selected_side_reliability"],bins(states_probs))
    summaries=data("list-summary.json")
    for g in summaries:
        m,s=g["method"],g["side"];eq(g["own"],tally(legs[m,s]));weeks=sorted(weekly[m,s])
        ref=sorted(weekly["website",s])
        if s=="under":eq(g["tickets"],dict(Counter(x[2] for x in weeks)))
        draws=np.random.default_rng(20261202).multinomial(4,[.25]*4,size=1000)
        for metric in (["week_cluster_matched_hit_difference","decided_ticket_rate_difference"] if s=="under" else ["week_cluster_matched_hit_difference"]):
            def vals(arr):
                if metric=="decided_ticket_rate_difference":return [[t=="ALL_HIT",t in ("FAIL","ALL_HIT")] for _,_,t in arr]
                return [[st.count("hit"),st.count("hit")+st.count("miss")] for _,st,_ in arr]
            a=np.array(vals(weeks),dtype=float);b=np.array(vals(ref),dtype=float)
            def diff(a,b):return a[...,0]/a[...,1]-b[...,0]/b[...,1]
            eq(g[metric],dict(delta=diff(a.sum(axis=0),b.sum(axis=0)),CI95=interval(diff(draws@a,draws@b))))
    bin_warnings=[]
    for panel in data("SELECTED_RELIABILITY.json"):
        tag=panel["method"],panel["side"];ev=selected[tag]
        for i,(b,e) in enumerate(zip(panel["bins"],bins(ev))):
            eq(b,dict(total=e["total"],decided=e["decided"],observed=e["observed"],distinct_games=e["games"],unknown=e["unknown"],void=e["void"]))
            if e["total"] and e["mean_p"]!=e["all_available_mean_p"] and math.isclose(b["mean_p"],e["all_available_mean_p"],abs_tol=TOL):
                bin_warnings.append([*tag,i])
            else:eq(b["mean_p"],e["mean_p"])
    return dict(score_panels=len(panels),strata=len(strata),paired=len(comparisons),lists=len(ordered),policy_slots=len(memberships),
        banks=len(arrays),intercept_records=len(fit["intercepts"]),maximum_stationarity_error=gradmax,
        primary=next(p for p in comparisons if (p["category"],p["candidate"],p["control"])==("rec","1_cal","1_raw")),
        primary_comparators=[{k:v for k,v in p.items() if k!="reliability"} for p in panels if p["category"]=="rec" and p["week"]=="all"],
        selected_bins_using_all_available_mean=bin_warnings,full_category=[p for p in panels if p["method"]=="1_cal" and p["week"]=="all"],
        ranking_summary=summaries)


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    for name in ("historical","native","boards","website_policy","receipt"):parser.add_argument(name,type=Path)
    a=parser.parse_args()
    result=review(a.historical,a.native,a.boards,a.website_policy)
    a.receipt.write_text(json.dumps(result,indent=2)+"\n")
