"""Evaluate conversation memory: replay scripted conversations, judge the answer to the final message.

    python scripts/run_conversation_eval.py --memory rewrite|rewrite_edit|history [--ids 1,2]

The earlier turns are given (real SQL, results and answers computed on the database), so only the handling of
the final follow-up is measured. For "history" the user's raw messages are stored; for the rewrite variants the
standalone question of each turn is stored, as the real pipeline would.
"""
import argparse
import json
import time

from flights.config import ROOT, load_config
from flights.evaluation import results_match
from flights.session.memory import make_turn
from flights.pipeline import answer_question
from flights.sql.execute import run_query

parser = argparse.ArgumentParser()
parser.add_argument("--memory", required=True, choices=["rewrite", "rewrite_edit", "rewrite_state", "history"])
parser.add_argument("--model", default=None)
parser.add_argument("--ids", default=None)
args = parser.parse_args()

cases = json.loads((ROOT / "eval" / "conversations.json").read_text())
if args.ids:
    cases = [c for c in cases if c["id"] in {int(i) for i in args.ids.split(",")}]

records = []
for case in cases:
    start = time.time()
    history = []
    for t in case["turns"]:
        columns, rows, _ = run_query(t["sql"])
        history.append(make_turn(t["message"] if args.memory == "history" else t["standalone"], columns, rows, t["answer"]))
    record = {"id": case["id"], "kind": case["kind"], "final": case["final"]}
    try:
        refs = [run_query(sql)[1] for sql in [case["gold_sql"], *case["alternatives"]]]
        result = answer_question(case["final"], model=args.model, history=history, memory=args.memory, sql_only=True)
        record["sql"], record["understood_as"] = result.query.sql, result.question
        if not result.query.ok:
            record["status"], record["error"] = "error", result.query.error[:150]
        else:
            record["status"] = "correct" if any(results_match(r, result.query.rows, False) for r in refs) else "wrong"
    except Exception as e:
        record["status"], record["error"] = "eval_failure", str(e)[:150]
    record["seconds"] = round(time.time() - start, 1)
    records.append(record)
    print(f'{case["id"]:2d} {record["status"]:8s} {case["kind"]}')

print(f"\n[{args.memory}] correct: {sum(r['status'] == 'correct' for r in records)}/{len(records)}")
model = args.model or load_config().llm.model
out = ROOT / "eval" / "results" / f'conversations__{model.replace(":", "_")}__{args.memory}.json'
out.write_text(json.dumps({"model": model, "memory": args.memory, "records": records}, indent=1, ensure_ascii=False))
