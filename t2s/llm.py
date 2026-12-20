"""LLM providers behind one tiny interface.

Provider SDKs are imported lazily, so the repo (and its tests) run without any
API key or SDK installed. Add a provider by subclassing `LLM`.
"""
from __future__ import annotations

import os
import time
from dataclasses import dataclass


@dataclass
class LLMResponse:
    text: str
    input_tokens: int = 0
    output_tokens: int = 0
    latency_s: float = 0.0


class LLM:
    name = "base"

    def complete(self, system: str, messages: list[dict]) -> LLMResponse:  # pragma: no cover
        raise NotImplementedError


class AnthropicLLM(LLM):
    """Claude via the Anthropic API. Needs ANTHROPIC_API_KEY."""

    def __init__(self, model: str | None = None):
        import anthropic

        self._anthropic = anthropic
        self.model = model or os.getenv("ANTHROPIC_MODEL", "claude-haiku-5-5")
        self.client = anthropic.Anthropic()
        self.name = f"anthropic:{self.model}"
        self._send_temperature = True

    def complete(self, system: str, messages: list[dict]) -> LLMResponse:
        kwargs = dict(model=self.model, max_tokens=1024, system=system, messages=messages)
        t0 = time.perf_counter()
        if self._send_temperature:
            kwargs["temperature"] = 0  # reproducible evals
        try:
            resp = self.client.messages.create(**kwargs)
        except self._anthropic.BadRequestError as exc:
            # Some models reject sampling parameters; retry once without them.
            if "temperature" in str(exc).lower() and self._send_temperature:
                self._send_temperature = False
                kwargs.pop("temperature", None)
                resp = self.client.messages.create(**kwargs)
            else:
                raise
        text = "".join(b.text for b in resp.content if getattr(b, "type", "") == "text")
        return LLMResponse(text, resp.usage.input_tokens, resp.usage.output_tokens,
                           time.perf_counter() - t0)


class GroqLLM(LLM):
    """Open models on Groq (free tier available). Needs GROQ_API_KEY."""

    def __init__(self, model: str | None = None):
        from groq import Groq

        self.model = model or os.getenv("GROQ_MODEL", "llama-3.3-70b-versatile")
        self.client = Groq()
        self.name = f"groq:{self.model}"

    def complete(self, system: str, messages: list[dict]) -> LLMResponse:
        t0 = time.perf_counter()
        resp = self.client.chat.completions.create(
            model=self.model,
            messages=[{"role": "system", "content": system}, *messages],
            temperature=0,
            max_tokens=1024,
        )
        usage = resp.usage
        return LLMResponse(resp.choices[0].message.content or "", usage.prompt_tokens,
                           usage.completion_tokens, time.perf_counter() - t0)


class OracleLLM(LLM):
    """Returns the gold SQL. Used to prove the harness scores a perfect system at 100%."""

    name = "oracle"

    def __init__(self, gold_by_question: dict[str, str]):
        self.gold = gold_by_question

    def complete(self, system: str, messages: list[dict]) -> LLMResponse:
        first = messages[0]["content"]
        for question, sql in self.gold.items():
            if question in first:
                return LLMResponse(f"```sql\n{sql}\n```")
        return LLMResponse("I do not know.")


def make_llm(provider: str, model: str | None = None, gold_by_question: dict[str, str] | None = None) -> LLM:
    provider = provider.lower()
    needs = {"anthropic": ("anthropic", "ANTHROPIC_API_KEY"), "groq": ("groq", "GROQ_API_KEY")}
    if provider in needs:
        package, key_var = needs[provider]
        try:
            __import__(package)
        except ImportError:
            raise SystemExit(f"The '{package}' package is not installed. Run: pip install -r requirements.txt")
        if not os.getenv(key_var):
            raise SystemExit(f"{key_var} is not set. Copy .env.example to .env and add your key.")
    if provider == "anthropic":
        return AnthropicLLM(model)
    if provider == "groq":
        return GroqLLM(model)
    if provider == "oracle":
        return OracleLLM(gold_by_question or {})
    raise ValueError(f"unknown provider '{provider}' (choose anthropic, groq or oracle)")
