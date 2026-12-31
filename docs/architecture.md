# Architecture

A **workflow**, not an autonomous agent: the code decides the order of the steps, the model fills in each step.
`pipeline.py` is the orchestrator: one small function per stage (`rewrite_question`, `run_sql`, `pick_format`, `draw_chart`, `write_answer`),
each timed by the `@traced` decorator, called in order by `answer_question`. No YAML-driven pipeline on purpose: the flow has branches
(stop if the SQL failed, table if the chart failed) and reads best as plain Python.

```mermaid
flowchart TD
    U[User message] --> P[session/planner<br/>split into sub-questions]
    P --> M[session/memory<br/>rewrite as a standalone question]
    M --> G1{{guardrails/grounding<br/>no invented entities}}
    G1 --> E[sql/entities<br/>airport and airline names -> codes]
    E --> S[sql/generate<br/>prompt + SQL + retry loop]
    S --> G2{{guardrails: guard, literals<br/>one SELECT, allowed functions, values exist}}
    G2 --> X[sql/execute<br/>cost check, read-only role, timeout, row cap]
    X --> F[viz/presentation<br/>text, table or chart]
    F --> C[viz/chartgen + charts<br/>Vega-Lite spec, validated, data injected by code]
    F --> A[answer<br/>written reply]
    C --> A
    A --> R[Answer + Trace]
```

## Packages (src/flights)
| Package / module | Role | Public-agent vocabulary |
|---|---|---|
| `pipeline.py` | Runs the stages in order, builds the `Answer` and the `Trace` | prompt chain / orchestrator |
| `session/` (`memory`, `planner`) | Conversation memory by query rewriting; splitting a message into parts | sessions, orchestrator |
| `sql/` (`entities`, `prompt`, `generate`, `execute`) | Text-to-SQL and safe execution | tool: database |
| `guardrails/` (`guard`, `literals`, `grounding`) | Checks on SQL and on model rewrites | guardrails |
| `viz/` (`presentation`, `chartgen`, `charts`) | Choice of format, chart spec and rendering | routing (format decision) |
| `answer.py` | Written reply, no-data message | |
| `tracing.py` | One timed `Trace` per message, JSONL journal | tracing |
| `prompts/` | Every prompt text as a `.txt` file (`load_prompt("sql_system")`); code only keeps the few-shot examples | |
| `types.py`, `config.py`, `llm.py` | Typed results, typed config (secrets in `.env`), one `chat()` call | |

Rule used for classes: a class only where there is state or a typed record (`Trace`, `Answer`, `Config`);
stateless logic stays in plain functions.

## Defence in depth for SQL
parser (`guard`) -> value check (`literals`) -> EXPLAIN cost limit -> read-only DB role -> statement timeout -> row cap.

## Tests
`tests/` mirrors `src/flights/`. `test_pipeline.py` replaces every stage with a stub, so orchestration is tested
without a model or a database. Tests that need Postgres skip themselves when it is down.
