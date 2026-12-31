"""Ask questions from the terminal (temporary front end).

    python scripts/ask.py                 # interactive session
    python scripts/ask.py "your question" # one-shot
    options: --no-open  do not open charts in the browser

Commands in a session: /good, /bad <comment> (feedback on the last answer), /new (forget the conversation), /help, quit.
"""
import sys
import webbrowser

from flights.display import format_table
from flights.tracing import log_answer, log_event, log_trace
from flights.pipeline import answer_message
from flights.types import Answer

HELP = "Commands: /good  /bad <comment>  (feedback on the last answer), /new (forget the conversation), /help, quit"


def show_sql(result: Answer) -> None:
    if result.question != result.asked:
        print(f"\nUnderstood as: {result.question}")
    print("\nSQL:\n" + result.query.sql)
    if result.query.entities:
        print("Entities:", ", ".join(result.query.entities))


def show_summary_line(result: Answer) -> None:
    q = result.query
    note = f" (chart failed, showing a table: {result.chart_error[:80]})" if result.chart_error else ""
    print(f"Format: {result.format} [{result.decided_by}]{note}   {result.seconds}s, {len(q.rows)} rows"
          + (f", {q.attempts - 1} retry" if q.attempts > 1 else ""))


def show_data(result: Answer, open_charts: bool) -> None:
    if result.format == "table":
        print("\n" + format_table(result.query.columns, result.query.rows))
    elif result.format == "chart":
        print(f"\nChart: {result.chart_path}")
        if open_charts:
            webbrowser.open(result.chart_path.as_uri())
    if result.query.truncated:
        print("(result truncated to the row limit)")


def show(result: Answer, open_charts: bool, with_answer: bool = True) -> None:
    show_sql(result)
    if not result.query.ok:
        print(f"\nFailed after {result.query.attempts} attempt(s): {result.query.error}\n")
        return
    show_summary_line(result)
    show_data(result, open_charts)
    if with_answer:
        print(f"\n{result.text}\n")


def show_final_text(results: list[Answer]) -> None:
    if results[-1].combined_answer:
        print(f"\n{results[-1].combined_answer}\n")
    elif len(results) > 1:  # no combined text (a part failed): show what we have, part by part
        for r in results:
            if r.text:
                print(f"\n[Part {r.part}] {r.text}")


def run(message: str, open_charts: bool, history: list | None = None) -> dict:
    """Answer a message; if it holds several questions, each one is answered in turn with its own format."""
    results = answer_message(message, history=history)
    for result in results:
        if result.parts > 1:
            print(f"\n--- Part {result.part}/{result.parts}: {result.asked}")
        show(result, open_charts, with_answer=result.parts == 1)  # several parts: one combined answer below
        log_answer(message, result, had_history=bool(history))
    log_trace(results[0].trace, message)
    show_final_text(results)
    return {"question": message, "sql": "\n".join(r.query.sql for r in results),
            "format": ",".join(str(r.format) for r in results)}


def save_feedback(line: str, last: dict | None) -> None:
    if not last:
        print("Nothing to rate yet.\n")
        return
    log_event({"type": "feedback", "rating": line.split()[0][1:],
               "comment": line.split(maxsplit=1)[1] if " " in line else "", **last})
    print("Feedback saved.\n")


def main() -> None:
    args = [a for a in sys.argv[1:] if a != "--no-open"]
    open_charts = "--no-open" not in sys.argv
    if args:
        run(" ".join(args), open_charts)
        return
    print("Ask the Flights - ask in English or French. " + HELP + "\n")
    last, history = None, []
    while True:
        try:
            line = input("> ").strip()
        except (EOFError, KeyboardInterrupt):
            print()
            break
        if line.lower() in ("quit", "exit", "q"):
            break
        if line == "/help":
            print(HELP)
        elif line == "/new":
            history.clear()
            print("Conversation cleared.\n")
        elif line.startswith(("/good", "/bad")):
            save_feedback(line, last)
        elif line:
            try:
                last = run(line, open_charts, history)
            except Exception as e:  # e.g. LLM server down or timed out; keep the session alive
                print(f"\nError: {e}\n")


if __name__ == "__main__":
    main()
