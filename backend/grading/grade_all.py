#!/usr/bin/env python3
import argparse,json,csv
from pathlib import Path
from grader_common import TASKS, grade_task
def main():
    p=argparse.ArgumentParser(description="Grade one or more model log files.")
    p.add_argument("inputs",nargs="+",type=Path)
    p.add_argument("--mode",choices=["symbolic","verified"],default="symbolic")
    p.add_argument("--output",type=Path,default=Path("results.json"))
    args=p.parse_args(); reports=[]
    for file in args.inputs:
        data=json.loads(file.read_text())
        tasks={t:grade_task(t,data["tasks"].get(t,[]),args.mode) for t in TASKS}
        reports.append({"model":data.get("model",file.stem),"mode":args.mode,"tasks":tasks,
                        "overall":sum(r["total"] for r in tasks.values()),
                        "metrics":{k:sum(r["scores"][k] for r in tasks.values()) for k in next(iter(tasks.values()))["scores"]}})
    args.output.write_text(json.dumps(reports,indent=2)+"\n")
    csvpath=args.output.with_suffix(".csv")
    with csvpath.open("w",newline="") as f:
        w=csv.writer(f); w.writerow(["model",*TASKS,"overall","state_understanding","reasoning_planning","action_execution","goal_completion"])
        for r in sorted(reports,key=lambda r:-r["overall"]):
            w.writerow([r["model"],*[round(r["tasks"][t]["total"],4) for t in TASKS],round(r["overall"],4),*[round(v,4) for v in r["metrics"].values()]])
    for r in reports: print(r["model"]," | ".join(f"{t}: {v['total']:.2f}/25" for t,v in r["tasks"].items()),f"Overall: {r['overall']:.2f}/100")
    print(f"Saved {args.output} and {csvpath}")
if __name__=="__main__": main()
