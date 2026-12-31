"""Prompt texts live in .txt files next to this module, so they can be read and edited without touching code."""
from functools import lru_cache
from pathlib import Path

PROMPTS_DIR = Path(__file__).parent


@lru_cache(maxsize=None)
def load_prompt(name: str) -> str:
    """The text of prompts/<name>.txt, exactly as written (templates keep their {placeholders})."""
    return (PROMPTS_DIR / f"{name}.txt").read_text().rstrip("\n")
