# Ask the Flights

Ask questions about US flights in plain English or French, and get a written answer, a table or a chart. You can see the SQL and every step that led to it.

Everything runs on your own machine: a local 14B model, a PostgreSQL database and a small web app. No paid API.

![A follow-up question answered with a bar chart, with the trace panel open](docs/screenshot.png)

*A follow-up question in French ("same thing, but as a bar chart"). The panel on the right shows how the message was rewritten, the SQL that ran, and the time spent in each step.*

## What it does

- Answers questions such as "How many Spirit flights were cancelled?" or "Quel est le retard moyen au départ de Las Vegas ?" over one month of US domestic flights.
- Remembers the conversation, so "what about United instead?" works.
- Splits a message that contains several questions and answers each part.
- Chooses between text, a table and a chart, and draws the chart you ask for.
- Streams the answer and shows each step live, with its time and token count. A trace panel gives the prompts, the raw model replies and the SQL.
- Lets you stop an answer, run several chats at once, and rate answers.

## How it works

It is a workflow, not an autonomous agent. The code decides the order of the steps and the model fills in each one:

1. **Plan**: split the message into separate questions if needed.
2. **Memory**: rewrite a follow-up as a standalone question.
3. **Entities**: match the names in the question to real airports and airlines.
4. **SQL**: write a query, check it, run it. If it fails, the model sees the error and tries again, up to twice.
5. **Format**: choose text, a table or a chart. For a chart, the model writes a Vega-Lite spec, and the code validates it and injects the data.
6. **Answer**: write the reply from the rows that came back.

There is no LangChain, LlamaIndex or ORM, so the logic stays easy to follow. [docs/architecture.md](docs/architecture.md) has the full diagram and the role of each module.

### Running SQL written by a model

A model will sometimes write a bad query, so several independent layers stand in the way:

- a parser that accepts a single `SELECT` using allowed functions only;
- a check that the values used in filters exist in the database;
- a limit on the cost PostgreSQL estimates for the query;
- a read-only database role;
- a statement timeout and a cap on the number of rows.

## Evaluation

Each part has its own set of test cases, in [eval/](eval/). These are the latest scores with `qwen2.5-coder:14b`:

| Set | What is checked | Score |
|---|---|---|
| SQL | the query returns the same rows as a reference query | 46 / 54 |
| Conversations | follow-up questions | 14 / 16 |
| Several questions in one message | every part is right | 8 / 9 |
| Format | text, table or chart | 33 / 33 |
| Charts | the chart fits the question | 20 / 20 |

**These are development scores.** I used these sets to improve the system, so expect lower results on new questions. A separate set of 20 questions, `eval/heldout.json`, has never been run and will be used once for a final number.

The sets were also used to decide what to keep. For example, matching names to database values took the SQL score from 42 to 47 out of 52, on an earlier version of the set.

## Limits

- The data covers January 2025 only.
- An answer often takes 15 to 20 seconds on a MacBook Pro with 24 GB of memory.
- The model still gets some questions wrong, mostly ambiguous ones: "the last week" or "in the morning" can be read in several ways. The SQL is always there to check.

## Run it

You need Docker, Python 3.12 or later, Node.js and [Ollama](https://ollama.com).

```bash
cp .env.example .env
docker compose up -d
ollama pull qwen2.5-coder:14b

python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
export PYTHONPATH=src
python scripts/download_data.py
python scripts/load_data.py

(cd frontend && npm install && npm run build)
python scripts/serve.py
```

The app opens on http://localhost:8000. To use it from the terminal instead, run `python scripts/ask.py`.

The model, the limits and the number of retries are set in [config.yaml](config.yaml). Any server compatible with the OpenAI API works.

### Tests

```bash
pytest -q
```

Tests that need PostgreSQL are skipped when it is not running. To run the SQL evaluation:

```bash
python scripts/run_eval.py --label my-change --retries 2 --entities llm
```

## Next

- Answer questions about aviation rules from FAA and EASA documents, with sources.
- Decide for each question whether to use the flight data, the documents or both.
- Load more months of data.

## Built with

Python, FastAPI, PostgreSQL, SQLite, sqlglot and Ollama on the back end; React, TypeScript, Tailwind, shadcn/ui and Vega-Lite on the front end. I built it with Claude Code; [CLAUDE.md](CLAUDE.md) holds the project rules it follows.

## Data

- Flights: [On-Time Performance](https://www.transtats.bts.gov/), US Bureau of Transportation Statistics.
- Airports: [OurAirports](https://ourairports.com/data/), public domain.

The data is downloaded by a script and is not stored in this repository. The Vega-Lite JSON schema included in `src/flights/viz/schemas/` comes from the [Vega-Lite project](https://github.com/vega/vega-lite) (BSD 3-Clause licence).
