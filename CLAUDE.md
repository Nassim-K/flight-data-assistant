# Ask the Flights

Natural-language assistant over US flight data: a question goes in, and a written answer, a table or a chart comes out.
Everything runs locally (Ollama, PostgreSQL in Docker, FastAPI, React). See `README.md` for setup and `docs/architecture.md` for the design.

## Commands
```bash
docker compose up -d                                  # PostgreSQL
source .venv/bin/activate && export PYTHONPATH=src
python scripts/serve.py                               # web app on :8000 (needs `npm run build` in frontend/ first)
cd frontend && npm run dev                            # front-end development on :5173, next to serve.py
pytest -q                                             # database tests skip themselves if PostgreSQL is down
python scripts/run_eval.py --label X --retries 2 --entities llm    # add --ids 8,17 or --tag entity for a subset
```

## Layout
- `src/flights/pipeline.py`: runs the stages in order. Start reading here.
- `sql/`, `guardrails/`, `session/`, `viz/`, `web/`: one package per concern. `tests/` mirrors this layout.
- `prompts/*.txt`: every prompt text, loaded with `load_prompt(name)`. Few-shot examples stay in the code.
- `config.yaml`: model and limits. Database credentials live in `.env`.
- `frontend/src/`: React app. `components/ui/` holds shadcn/ui components.

## Code
- Code, comments, docs and commit messages are in English.
- Keep it simple: no LangChain, LlamaIndex or ORM. Use a class only for state or a typed record, plain functions otherwise.
- Comments are short and explain choices that are not obvious.
- No special cases written for one question. Prefer a general rule or a better data model.

## Safety
- Every query written by the model goes through `guardrails/` and the read-only role. Never bypass a layer or run model SQL with the admin role.
- The model never supplies chart data: it writes the spec, the code injects the rows.
- Never commit `.env`, `data/` or `logs/`.

## Evaluation
- Change one thing at a time, re-run the matching eval, and keep the change only if it clearly helps. One or two points is noise.
- When a bug is reported, add a failing test case before fixing it.
- `eval/heldout.json` is for one final run. Never tune on it, and never use its questions in prompts or examples.
- Always say which set a score comes from. Scores on the other sets are development scores.
