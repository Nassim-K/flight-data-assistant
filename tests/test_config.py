import pytest

from flights import config


def test_read_dotenv_skips_comments_and_blank_lines(tmp_path):
    f = tmp_path / ".env"
    f.write_text("# comment\nA=1\n\nB = two=2\n")
    assert config.read_dotenv(f) == {"A": "1", "B": "two=2"}


def test_missing_secret_is_a_clear_error(monkeypatch):
    monkeypatch.delenv("NOPE", raising=False)
    with pytest.raises(RuntimeError, match="NOPE"):
        config._secret("NOPE", {})


def test_environment_wins_over_dotenv(monkeypatch):
    monkeypatch.setenv("X_SECRET", "env")
    assert config._secret("X_SECRET", {"X_SECRET": "file"}) == "env"


def test_load_config_is_typed():
    cfg = config.load_config()
    assert isinstance(cfg.guardrails.max_rows, int) and cfg.pipeline.entities in ("none", "ngram", "llm")
    assert cfg.database.readonly_dsn.startswith("postgresql://")
