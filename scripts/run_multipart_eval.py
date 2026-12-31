"""Evaluate the planner: does it split multi-part messages (and only those), and is each part answered correctly?

    python scripts/run_multipart_eval.py [--ids 1,2]
A multi-part case passes if the number of parts is right AND every part's result matches its reference.
A single-question case (from the dev set) passes if the message is NOT split; its SQL is judged elsewhere.
"""
import argparse
import json

from flights.config import ROOT, load_config
from flights.evaluation import results_match
from flights.session.memory import make_turn
from flights.pipeline import answer_question
from flights.session.planner import plan_message
from flights.sql.execute import run_query

parser = argparse.ArgumentParser()
parser.add_argument("--model", default=None)
parser.add_argument("--ids", default=None)
args = parser.parse_args()

cases = json.loads((ROOT / "eval" / "multipart.json").read_text())
if args.ids:
    cases = [c for c in cases if c["id"] in {int(i) for i in args.ids.split(",")}]

records = []
for case in cases:
    expected = len(case["parts"])
    record = {"id": case["id"], "message": case["message"], "expected_parts": expected}
    try:
        plan = plan_message(case["message"], args.model)
        record["plan"] = plan
        record["split_ok"] = len(plan) == expected
        record["parts_ok"] = []
        history = []
        for question, ref in zip(plan, case["parts"]):  # run the parts in order; later ones see earlier results
            result = answer_question(question, args.model, history, sql_only=True)
            if not result.query.ok:
                record["parts_ok"].append(False)
                break
            refs = [run_query(s)[1] for s in [ref["gold_sql"], *ref["alternatives"]]]
            record["parts_ok"].append(any(results_match(r, result.query.rows, False) for r in refs))
            history.append(make_turn(result.question, result.query.columns, result.query.rows, f"Result: {result.query.rows[:3]}"))
        record["passed"] = record["split_ok"] and (expected == 1 or (all(record["parts_ok"]) and len(record["parts_ok"]) == expected))
    except Exception as e:
        record["passed"], record["error"] = False, str(e)[:150]
    records.append(record)
    shown = " | ".join(record.get("plan", []))[:150]
    print(f'{case["id"]:2d} {"ok " if record["passed"] else "XX "} expected {expected} part(s), got {len(record.get("plan", []))}: {shown}  parts_ok={record.get("parts_ok")}')

multi = [r for r in records if r["expected_parts"] > 1]
single = [r for r in records if r["expected_parts"] == 1]
print(f"\nMulti-part messages passed: {sum(r['passed'] for r in multi)}/{len(multi)}  (split right: {sum(r['split_ok'] for r in multi)})")
print(f"Single questions left unsplit: {sum(r['passed'] for r in single)}/{len(single)}")
model = args.model or load_config().llm.model
(ROOT / "eval" / "results" / f'multipart__{model.replace(":", "_")}.json').write_text(json.dumps(records, indent=1, ensure_ascii=False))
