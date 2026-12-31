"""Evaluate chart generation on the reference SQL results (so SQL errors do not interfere).

    python scripts/run_chart_eval.py --label baseline [--ids 1,2]
"""
import argparse
import json
import time

from flights.viz.chartgen import generate_chart_spec
from flights.viz.presentation import requested_chart
from flights.config import ROOT, load_config
from flights.evaluation import chart_matches
from flights.sql.execute import run_query

parser = argparse.ArgumentParser()
parser.add_argument("--model", default=None)
parser.add_argument("--label", default="baseline")
parser.add_argument("--ids", default=None)
args = parser.parse_args()

cases = json.loads((ROOT / "eval" / "charts.json").read_text())
if args.ids:
    cases = [c for c in cases if c["id"] in {int(i) for i in args.ids.split(",")}]
max_rows = load_config().guardrails.chart_max_rows

records = []
for case in cases:
    start = time.time()
    record = {"id": case["id"], "question": case["question"]}
    try:
        columns, rows, truncated = run_query(case["sql"], max_rows=max_rows)
        requested = requested_chart(case["question"], args.model)  # the pipeline asks this before drawing
        result = generate_chart_spec(case["question"], columns, rows, model=args.model, requested=requested)
        record["attempts"] = result["attempts"]
        if "error" in result:
            record["status"], record["reason"] = "invalid", result["error"][:200]
        else:
            ok, reason = chart_matches(result["spec"], case["accept"])
            record["status"], record["reason"], record["spec"] = ("correct" if ok else "wrong"), reason, result["spec"]
    except Exception as e:  # bug in the eval itself, not a model failure
        record["status"], record["reason"] = "eval_failure", str(e)[:200]
    record["seconds"] = round(time.time() - start, 1)
    records.append(record)
    print(f'{case["id"]:2d} {record["status"]:8s} attempts={record.get("attempts", "-")} {record["seconds"]}s  {record["reason"] if record["status"] != "correct" else ""}')

correct = sum(r["status"] == "correct" for r in records)
first_try = sum(r["status"] == "correct" and r["attempts"] == 1 for r in records)
print(f"\nCorrect: {correct}/{len(records)}  (on the first attempt: {first_try})")
model = args.model or load_config().llm.model
out = ROOT / "eval" / "results" / f'charts__{model.replace(":", "_").replace("/", "_")}__{args.label}{'__subset' if args.ids else ''}.json'
out.write_text(json.dumps({"model": model, "label": args.label, "records": records}, indent=1, ensure_ascii=False))
print("saved", out.relative_to(ROOT))
