"""A Groq client that remembers answers, waits out short limits, and counts usage."""

import hashlib
import json
import time
from dataclasses import dataclass
from pathlib import Path

import groq
from langchain_core.messages import AIMessage

# US dollars per million tokens (input, output), from each model's page on console.groq.com, 24 December 2026.
PRICES = {"openai/gpt-oss-120b": (0.33, 0.71), "qwen/qwen3.8-27b": (0.80, 4.00)}
LONGEST_WAIT = 90


@dataclass
class Usage:
    calls: int = 0
    input_tokens: int = 0
    output_tokens: int = 0
    seconds: float = 0.0  # time Groq spent on the request, without our waiting for limits

    def cost(self, model: str) -> float | None:
        if model not in PRICES:
            return None
        price_in, price_out = PRICES[model]
        return (self.input_tokens * price_in + self.output_tokens * price_out) / 1_000_000


class RecordingChat:
    def __init__(self, chat, model: str, temperature: float, cache: Path, sleep=time.sleep):
        self._chat, self._model, self._temperature = chat, model, temperature
        self._cache, self._sleep = cache, sleep
        self.usage = Usage()
        cache.mkdir(parents=True, exist_ok=True)

    def _call(self, messages) -> dict:
        while True:
            try:
                answer = self._chat.invoke(messages)
            except groq.RateLimitError as error:
                wait = float(error.response.headers.get("retry-after", LONGEST_WAIT + 1))
                if wait > LONGEST_WAIT:  # the daily limit, so stop and carry on another time
                    raise
                self._sleep(wait + 1)
                continue
            tokens = answer.response_metadata["token_usage"]
            return {
                "content": answer.content,
                "input_tokens": tokens["prompt_tokens"],
                "output_tokens": tokens["completion_tokens"],
                "seconds": tokens["total_time"],
            }

    def invoke(self, messages) -> AIMessage:
        key = json.dumps([self._model, self._temperature, [[m.type, m.content] for m in messages]])
        file = self._cache / f"{hashlib.sha256(key.encode()).hexdigest()}.json"
        if file.exists():
            record = json.loads(file.read_text(encoding="utf-8"))
        else:
            record = self._call(messages)
            file.write_text(json.dumps(record), encoding="utf-8")
        self.usage.calls += 1
        self.usage.input_tokens += record["input_tokens"]
        self.usage.output_tokens += record["output_tokens"]
        self.usage.seconds += record["seconds"]
        return AIMessage(record["content"])


def groq_chat(model: str, api_key: str, temperature: float):
    from langchain_groq import ChatGroq

    # Retries are handled above, so that waiting does not count as model time.
    return ChatGroq(model=model, api_key=api_key, temperature=temperature, max_retries=0)
