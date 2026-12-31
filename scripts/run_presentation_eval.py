"""Evaluate the text / table / chart decision on the reference SQL results.

    python scripts/run_presentation_eval.py --label baseline
"""
import argparse
import json
from collections import Counter

from flights.config import ROOT, load_config
from flights.viz.presentation import choose_format
from flights.sql.execute import run_query

parser = argparse.ArgumentParser()
parser.add_argument("--model", default=None)
parser.add_argument("--label", default="baseline")
args = parser.parse_args()

cases = json.loads((ROOT / "eval" / "presentation.json").read_text())
max_rows = load_config().guardrails.chart_max_rows
records = []
for case in cases:
    columns, rows, _ = run_query(case["sql"], max_rows=max_rows)
    decision = choose_format(case["question"], columns, rows, model=args.model)
    ok = decision["format"] in case["accept"]
    records.append({"id": case["id"], "question": case["question"], "accept": case["accept"], "ok": ok, **decision})
    print(f'{case["id"]:2d} {"ok " if ok else "XX "} chose {decision["format"]:5s} ({decision["decided_by"]:5s}) expected {"/".join(case["accept"])}')

print(f"\nAgreement: {sum(r['ok'] for r in records)}/{len(records)}")
by_expected = {}
for r in records:
    by_expected.setdefault(r["accept"][0], []).append(r["ok"])
for fmt, oks in sorted(by_expected.items()):
    print(f"  expected {fmt:6s} {sum(oks)}/{len(oks)}")
print("  decided by rule:", sum(r["decided_by"] == "rule" for r in records), "| by model:", sum(r["decided_by"] == "model" for r in records))
print("  confusion (expected -> chosen):", dict(Counter(f'{r["accept"][0]}->{r["format"]}' for r in records if not r["ok"])))
model = args.model or load_config().llm.model
out = ROOT / "eval" / "results" / f'presentation__{model.replace(":", "_").replace("/", "_")}__{args.label}.json'
out.write_text(json.dumps({"model": model, "label": args.label, "records": records}, indent=1, ensure_ascii=False))
