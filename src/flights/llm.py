"""Thin client for any OpenAI-compatible chat endpoint (Ollama, LM Studio, ...)."""
from collections.abc import Callable

from openai import OpenAI

from flights.config import load_config
from flights.tracing import check_cancelled, report_live, span


def chat(messages: list[dict], model: str | None = None, on_text: Callable[[str], None] | None = None,
         label: str = "model call") -> str:
    """Send a conversation to the configured LLM and return the reply text.

    With `on_text`, the reply is streamed: the callback receives each piece as it arrives (the full text is still returned).
    `label` names the call in the trace.
    """
    cfg = load_config().llm
    with span(label, "llm", model=model or cfg.model, streamed=on_text is not None) as node:
        node.input = messages
        node.output = _complete(cfg, messages, model, on_text, node)
        return node.output


def _complete(cfg, messages, model, on_text, node) -> str:
    """Always streamed, even when nobody wants the pieces: it lets a stop request interrupt the model mid-reply."""
    client = OpenAI(base_url=cfg.base_url, api_key=cfg.api_key, timeout=cfg.timeout_seconds)
    stream = client.chat.completions.create(
        model=model or cfg.model,
        messages=messages,
        temperature=cfg.temperature,
        max_tokens=cfg.max_tokens,  # small models can loop forever; cut them off
        stream=True,
        stream_options={"include_usage": True},
    )
    pieces = []
    prompt_estimate = sum(len(m["content"]) for m in messages) // 4  # ~4 characters per token; replaced by the real count at the end
    report_live(prompt_estimate, 0)
    try:
        for chunk in stream:
            check_cancelled()  # closing the stream below also makes the server stop generating
            if chunk.usage:
                node.meta["tokens"] = {"prompt": chunk.usage.prompt_tokens, "completion": chunk.usage.completion_tokens}
            piece = chunk.choices[0].delta.content if chunk.choices else None
            if piece:
                pieces.append(piece)
                report_live(prompt_estimate, len(pieces))  # about one token per streamed chunk
                if on_text:
                    on_text(piece)
    finally:
        stream.close()
    return "".join(pieces)
