"""Run the evaluation: python scripts/run_eval.py --model qwen2.5-coder:7b --label baseline"""
import argparse
import json
import time
from collections import defaultdict

from flights.config import ROOT
from flights.evaluation import results_match
from flights.sql.generate import generate_and_run
from flights.sql.execute import run_query

parser = argparse.ArgumentParser()
parser.add_argument("--model", default=None, help="defaults to the model in config.yaml")
parser.add_argument("--label", default="baseline", help="name of this pipeline variant")
parser.add_argument("--retries", type=int, default=0, help="correction attempts after a failed query")
parser.add_argument("--entities", default="none", choices=["none", "ngram", "llm"])
parser.add_argument("--set", default="dev", choices=["dev", "heldout"],
                    help="heldout = untouched test set; run it only for final numbers, never to tune")
parser.add_argument("--ids", default=None, help="comma-separated question ids, e.g. 8,17,39")
parser.add_argument("--tag", default=None, help="only questions with this tag, e.g. entity")
args = parser.parse_args()

questions_file = "questions.json" if args.set == "dev" else "heldout.json"
questions = json.loads((ROOT / "eval" / questions_file).read_text())
subset = bool(args.ids or args.tag)
if args.ids:
    questions = [q for q in questions if q["id"] in {int(i) for i in args.ids.split(",")}]
if args.tag:
    questions = [q for q in questions if args.tag in q.get("tags", [])]
records = []
for q in questions:
    start = time.time()
    record = {"id": q["id"], "lang": q["lang"], "difficulty": q["difficulty"],
              "tags": q.get("tags", []), "question": q["question"]}
    try:
        # A question may accept several equally valid reference answers.
        references = [run_query(sql)[1] for sql in [q["gold_sql"], *q.get("alternatives", [])]]
        result = generate_and_run(q["question"], model=args.model, max_retries=args.retries, entities=args.entities)
        record["sql"], record["attempts"] = result.sql, result.attempts
        if not result.ok:
            record["status"], record["error"] = "error", result.error[:200]
        else:
            ok = any(results_match(ref, result.rows, q["ordered"]) for ref in references)
            record["status"] = "correct" if ok else "wrong"
    except Exception as e:  # reference query or LLM call failed: a bug in the eval, not a model failure
        record["status"], record["error"] = "eval_failure", str(e)[:200]
    record["seconds"] = round(time.time() - start, 1)
    records.append(record)
    print(f'{q["id"]:2d} {q["difficulty"]:6s} {record["status"]:8s} {record["seconds"]}s')

def rate(rs):
    return f'{sum(r["status"] == "correct" for r in rs)}/{len(rs)}'

groups = defaultdict(list)
for r in records:
    groups["difficulty:" + r["difficulty"]].append(r)
    groups["lang:" + r["lang"]].append(r)
    for tag in r["tags"]:
        groups["tag:" + tag].append(r)
print("\nOverall:", rate(records))
for name, rs in sorted(groups.items()):
    print(f"  {name:18s} {rate(rs)}")

model = args.model or "default"
out = ROOT / "eval" / "results" / f'{model.replace(":", "_").replace("/", "_")}__{args.label}{"__subset" if subset else ""}{"__heldout" if args.set == "heldout" else ""}.json'
out.parent.mkdir(exist_ok=True)
out.write_text(json.dumps({"model": model, "label": args.label, "records": records}, indent=1, ensure_ascii=False))
print("saved", out.relative_to(ROOT))
