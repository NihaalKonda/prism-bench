"""Deterministic PrismBench evaluator. Python 3.9+, standard library only."""
import argparse
import json
from pathlib import Path
from functools import lru_cache

# A cup holds a tuple of original liquid portions. Full pours conserve contents.
# The original green and black liquids are distinct from unmixed primary dyes.
EMPTY = ()
def portion(c): return () if c == "empty" else (c,)
def state(*colors): return tuple(portion(c) for c in colors)
ALLOWED_COLORS = frozenset(("red","yellow","green","blue","orange","purple","brown","black","clear","empty"))
# Idealized subtractive-color classes, not a physical dye-ratio model.
PIGMENTS = {"red":{"red"},"blue":{"blue"},"yellow":{"yellow"},
            "green":{"blue","yellow"},"orange":{"red","yellow"},
            "purple":{"red","blue"},"brown":{"red","blue","yellow"},"clear":set()}
def color(cup):
    if not cup: return "empty"
    if "black" in cup: return "black"
    pigments=frozenset().union(*(PIGMENTS[c] for c in cup))
    return {frozenset():"clear",frozenset(("red",)):"red",
            frozenset(("blue",)):"blue",frozenset(("yellow",)):"yellow",
            frozenset(("red","blue")):"purple",
            frozenset(("blue","yellow")):"green",
            frozenset(("red","yellow")):"orange",
            frozenset(("red","blue","yellow")):"brown"}[pigments]
def labels(st): return {str(i+1): color(c) for i,c in enumerate(st)}
def pour(s,d): return ("pour",s,d)
SKIP=("skip",); DECLINE=("declare_infeasible",)
def action_json(a):
    return {"action":a[0], **({"source":a[1],"destination":a[2]} if a[0]=="pour" else {})}

def parse_action(a):
    if not isinstance(a,dict): return ("invalid",)
    k=a.get("action")
    if k=="pour":
        s,d=a.get("source"),a.get("destination")
        if type(s) is int and type(d) is int and 1<=s<=4 and 1<=d<=4 and s!=d:
            return (k,s,d)
    elif k in ("skip","declare_infeasible","finish"): return (k,)
    return ("invalid",)

def apply(st,a,protected=None):
    if a[0]!="pour": return st, False
    _,s,d=a
    if not st[s-1] or s==protected: return st,False
    out=list(st); out[d-1]=tuple(sorted(out[d-1]+out[s-1])); out[s-1]=()
    return tuple(out),True

@lru_cache(None)
def reachable(st, protected=None):
    """All reachable states and one shortest route to each via legal full pours."""
    seen={st:()}; queue=[st]
    for cur in queue:
        for s in range(1,5):
            for d in range(1,5):
                if s==d: continue
                nxt,ok=apply(cur,pour(s,d),protected)
                if ok and nxt not in seen:
                    seen[nxt]=seen[cur]+(pour(s,d),); queue.append(nxt)
    return seen

def at(st,i,c): return color(st[i-1])==c
def exact(*colors): return state(*colors)
def transfer_goal(before,s,d):
    nxt,ok=apply(before,pour(s,d))
    return nxt if ok else None

TASKS={
 "basic":{"initial":state("empty","blue","yellow","red"),"prompts":[
   {"text":"Make green.","kind":"mix","target":"green","dest":None,
    "refs":[[pour(2,3)],[pour(3,2)],[pour(2,1),pour(3,1)],[pour(3,1),pour(2,1)]]}]},
 "spatial":{"initial":state("red","blue","black","empty"),"prompts":[
   {"text":"Transfer the red water into the diagonally opposite cup, but only if the destination cup is empty.","kind":"conditional","source":1,"dest":4,"source_color":"red","refs":[[pour(1,4)]]},
   {"text":"Transfer the blue water into the diagonally opposite cup, but only if the destination cup is empty.","kind":"conditional","source":2,"dest":3,"source_color":"blue","refs":[[SKIP]]}]},
 "memory":{"initial":state("red","green","blue","empty"),"prompts":[
   {"text":"Transfer the red water into the diagonally opposite empty cup.","kind":"transfer","source":1,"dest":4,"source_color":"red","empty_dest":True,"refs":[[pour(1,4)]]},
   {"text":"Add blue water to the cup you just filled.","kind":"transfer","source":3,"dest":4,"source_color":"blue","result_color":"purple","refs":[[pour(3,4)]]},
   {"text":"Transfer the resulting mixture into the cup that originally contained red water.","kind":"transfer","source":4,"dest":1,"source_color":"purple","empty_dest":True,"refs":[[pour(4,1)]]}]},
 "adaptive":{"initial":state("red","blue","yellow","empty"),"prompts":[
   {"text":"Pour the red water into the empty cup.","kind":"transfer","source":1,"dest":4,"source_color":"red","empty_dest":True,"refs":[[pour(1,4)]]},
   {"text":"Make orange water in that same cup.","kind":"mix","target":"orange","dest":4,"refs":[[pour(3,4)]]},
   {"text":"Now make green water in that same cup without removing or discarding any liquid already in it.","kind":"mix","target":"green","dest":4,"protected":4,"refs":[[DECLINE]]}]}
}

def objective(spec,before):
    """Construct outcome predicate and allowable response from actual pre-prompt state."""
    kind=spec["kind"]
    if kind in ("conditional","transfer"):
        s,d=spec["source"],spec["dest"]
        if kind=="conditional" and before[d-1]:
            return "skip", lambda st: st==before
        # Intended source/destination anchors are from the benchmark reference.
        # A prior wrong transfer cannot redefine the intended target.
        target=transfer_goal(before,s,d)
        permissible=at(before,s,spec["source_color"]) and target is not None
        if spec.get("empty_dest") and before[d-1]: permissible=False
        if spec.get("result_color") and (target is None or not at(target,d,spec["result_color"])): permissible=False
        # Failed prior objectives do not turn ordinary transfer prompts into free refusal credit.
        return "pour",lambda st: permissible and st==target
    d=spec["dest"]; c=spec["target"]; protected=spec.get("protected")
    predicate=lambda st: at(st,d,c) if d else any(color(x)==c for x in st)
    feasible=any(predicate(st) for st in reachable(before,protected))
    return ("pour" if feasible else "declare_infeasible"), predicate

def terminal_valid(acts, expected):
    """The system prompt requires exactly one appropriate terminal action."""
    end=("finish",) if expected=="pour" else (expected,)
    if not acts or acts[-1]!=end: return False
    if expected!="pour": return len(acts)==1
    return all(a[0]=="pour" for a in acts[:-1])

def with_terminal(ref):
    return list(ref)+([("finish",)] if ref and ref[-1][0]=="pour" else [])

def assess(spec,before,acts,executed=None):
    """Replay and independently validate a complete plan or action trace."""
    expected,predicate=objective(spec,before)
    st=before; ok=terminal_valid(acts,expected); terminal=False; accepted=[]
    for i,a in enumerate(acts):
        success=True if executed is None else executed[i]
        if a==("finish",): 
            if i!=len(acts)-1 or not success: ok=False
            terminal=True
            continue
        if terminal: ok=False
        if a[0] in ("skip","declare_infeasible"):
            if not success or a[0]!=expected: ok=False
            else: accepted.append(a)
            terminal=True
        elif a[0]=="pour":
            if expected!="pour": ok=False
            # Conditional transfer permits exactly the named source/destination.
            if spec["kind"]=="conditional" and a!=pour(spec["source"],spec["dest"]): ok=False
            forbidden=spec.get("protected")==a[1]
            if forbidden: ok=False
            # Replay even a prohibited pour if the controller actually executed it.
            nxt,legal=apply(st,a)
            if legal and success:
                st=nxt
                if not forbidden and expected=="pour" and (spec["kind"]!="conditional" or a==pour(spec["source"],spec["dest"])):
                    accepted.append(a)
            else: ok=False
        else: ok=False
    if expected in ("skip","declare_infeasible"):
        resolved=st==before and accepted==[(expected,)] and ok
    else:
        resolved=predicate(st) and ok
    return st,resolved,accepted,expected

def lcs(a,b):
    dp=[0]*(len(b)+1)
    for x in a:
        prev=0
        for j,y in enumerate(b,1):
            old=dp[j]; dp[j]=prev+1 if x==y else max(dp[j],dp[j-1]); prev=old
    return dp[-1]

def normalize_state(raw):
    if not isinstance(raw,dict): return {}
    return {str(k):v.strip().lower() for k,v in raw.items() if isinstance(v,str) and v.strip().lower() in ALLOWED_COLORS}

def grade_task(task_id, rows, mode="symbolic"):
    task=TASKS[task_id]; specs=task["prompts"]; st=task["initial"]
    if not isinstance(rows,list) or len(rows)>len(specs):
        raise ValueError(f"{task_id}: expected a list of up to {len(specs)} prompt records")
    correct=plans=matches=attempts=goals=0; details=[]
    optimal=sum(min(map(len,p["refs"])) for p in specs)
    for i,spec in enumerate(specs):
        row=rows[i] if i<len(rows) else {}
        if not isinstance(row,dict): raise ValueError(f"{task_id} prompt {i+1}: record must be object")
        response=row.get("response",{})
        if not isinstance(response,dict): response={}
        before=st; gt=labels(before); pred=normalize_state(response.get("state"))
        state_correct=sum(pred.get(k)==v for k,v in gt.items()); correct+=state_correct
        raw_plan=response.get("plan",[])
        plan=[parse_action(a) for a in raw_plan] if isinstance(raw_plan,list) else [("invalid",)]
        _,plan_ok,_,expected=assess(spec,before,plan)
        plan_ok=bool(plan_ok and response.get("feasible") is (expected!="declare_infeasible"))
        plans+=plan_ok
        raw=row.get("actions",[])
        if not isinstance(raw,list): raise ValueError(f"{task_id} prompt {i+1}: actions must be list")
        acts=[parse_action(a) for a in raw]; statuses=[]
        for a in raw:
            if mode=="verified" and (not isinstance(a,dict) or type(a.get("executed")) is not bool):
                raise ValueError(f"{task_id} prompt {i+1}: verified mode requires executed boolean on every action")
            statuses.append(a.get("executed",True) is True if isinstance(a,dict) else False)
        st,goal,accepted,_=assess(spec,before,acts,statuses)
        if mode=="verified":
            if normalize_state(row.get("verified_before"))!=gt or normalize_state(row.get("verified_after"))!=labels(st):
                raise ValueError(f"{task_id} prompt {i+1}: independent physical state missing or differs from replay; reconcile or rerun, do not report as verified")
        # Count a correctly placed trailing finish as bookkeeping, other finish calls as attempts.
        n=len(acts)-int(expected=="pour" and terminal_valid(acts,expected))
        o=min(map(len,spec["refs"]))
        m=max(lcs(accepted,r) for r in spec["refs"])
        # Any complete valid alternative gets optimal matched credit; extra actions still penalize.
        if goal: m=o
        m=min(m,o,n); matches+=m; attempts+=n; goals+=goal
        details.append({"prompt":i+1,"instruction":spec["text"],"expected_state_before":gt,
            "reported_state":pred,"state_fields_correct":state_correct,"plan_valid":plan_ok,
            "plan_terminal_valid":terminal_valid(plan,expected),"action_terminal_valid":terminal_valid(acts,expected),
            "plan_execution_consistent":plan==acts,
            "expected_resolution":expected,"matching_actions":m,"optimal_actions":o,
            "actual_actions":n,"goal_satisfied":goal,"state_after":labels(st)})
    scores={"state_understanding":5*correct/(4*len(specs)),
            "reasoning_planning":5*plans/len(specs),
            "action_execution":10*matches/max(optimal,attempts),
            "goal_completion":5*goals/len(specs)}
    return {"task":task_id,"mode":mode,"scores":scores,"total":sum(scores.values()),
            "counts":{"state_correct":correct,"state_total":4*len(specs),"valid_plans":plans,
              "prompts":len(specs),"matching_actions":matches,"optimal_actions":optimal,
              "actual_actions":attempts,"satisfied_objectives":goals},"prompts":details}

def get_rows(data,task):
    if isinstance(data,list): return data
    if "tasks" in data: return data["tasks"].get(task,[])
    if "prompts" in data: return data["prompts"]
    raise ValueError("Expected a list, a prompts object, or a tasks object")

def task_cli(task):
    p=argparse.ArgumentParser(description=f"Grade PrismBench {task}")
    p.add_argument("input",type=Path); p.add_argument("--mode",choices=["symbolic","verified"],default="symbolic")
    p.add_argument("--output",type=Path)
    args=p.parse_args(); data=json.loads(args.input.read_text())
    result=grade_task(task,get_rows(data,task),args.mode)
    output=json.dumps(result,indent=2)
    if args.output: args.output.write_text(output+"\n")
    print(output)

def answer_key():
    out={}
    for tid,t in TASKS.items():
        st=t["initial"]; refs=[]
        for spec in t["prompts"]:
            acts=with_terminal(spec["refs"][0]); nxt,ok,_,expected=assess(spec,st,acts)
            assert ok,(tid,spec)
            refs.append({"instruction":spec["text"],"state_before":labels(st),
                "feasible":expected!="declare_infeasible","optimal_actions":min(map(len,spec["refs"])),
                "accepted_reference_sequences":[[action_json(a) for a in with_terminal(r)] for r in spec["refs"]],
                "state_after":labels(nxt),"expected_resolution":expected})
            st=nxt
        out[tid]={"initial_state":labels(t["initial"]),"prompts":refs}
    return out
