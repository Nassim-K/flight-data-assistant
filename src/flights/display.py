"""Terminal rendering of a result table."""


def format_table(columns: list[str], rows: list[tuple], max_rows: int = 50) -> str:
    cells = [columns] + [["" if v is None else str(v) for v in row] for row in rows[:max_rows]]
    widths = [max(len(r[i]) for r in cells) for i in range(len(columns))]
    lines = ["  ".join(c.ljust(w) for c, w in zip(row, widths)).rstrip() for row in cells]
    lines.insert(1, "  ".join("-" * w for w in widths))
    if len(rows) > max_rows:
        lines.append(f"... and {len(rows) - max_rows} more rows")
    return "\n".join(lines)
