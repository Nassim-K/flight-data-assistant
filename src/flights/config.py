"""Typed configuration: tunables from config.yaml, secrets (database DSNs) from the environment or a .env file."""
import os
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]


@dataclass(frozen=True)
class LLMConfig:
    base_url: str
    api_key: str
    model: str
    temperature: float
    max_tokens: int
    timeout_seconds: int


@dataclass(frozen=True)
class DatabaseConfig:
    admin_dsn: str      # loading data only
    readonly_dsn: str   # the app


@dataclass(frozen=True)
class GuardrailsConfig:
    max_rows: int
    chart_max_rows: int
    statement_timeout_ms: int
    max_plan_cost: int


@dataclass(frozen=True)
class PipelineConfig:
    max_retries: int
    memory: str    # rewrite | rewrite_edit | rewrite_state | history
    entities: str  # none | ngram | llm


@dataclass(frozen=True)
class Config:
    llm: LLMConfig
    database: DatabaseConfig
    guardrails: GuardrailsConfig
    pipeline: PipelineConfig


def read_dotenv(path: Path) -> dict[str, str]:
    """KEY=value lines; no quoting rules, no dependency. Real environment variables win over the file."""
    if not path.exists():
        return {}
    pairs = (line.split("=", 1) for line in path.read_text().splitlines() if "=" in line and not line.startswith("#"))
    return {k.strip(): v.strip() for k, v in pairs}


def _secret(name: str, dotenv: dict[str, str]) -> str:
    value = os.environ.get(name) or dotenv.get(name)
    if not value:
        raise RuntimeError(f"{name} is not set: copy .env.example to .env")
    return value


@lru_cache(maxsize=None)
def load_config(path: Path = ROOT / "config.yaml") -> Config:
    raw = yaml.safe_load(path.read_text())
    dotenv = read_dotenv(ROOT / ".env")
    database = DatabaseConfig(admin_dsn=_secret("FLIGHTS_ADMIN_DSN", dotenv),
                              readonly_dsn=_secret("FLIGHTS_READONLY_DSN", dotenv))
    return Config(llm=LLMConfig(**raw["llm"]), database=database,
                  guardrails=GuardrailsConfig(**raw["guardrails"]), pipeline=PipelineConfig(**raw["pipeline"]))
