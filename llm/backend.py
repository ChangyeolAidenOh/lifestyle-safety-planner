"""Anthropic Claude backend for the personalized safety guide.

One engine, no silent fallback: when the API key is missing or a call
fails, the caller gets a clear status instead of output from another model.
"""

import logging

logger = logging.getLogger(__name__)

# The value that turns thinking off differs by model, and the API rejects the
# other one. Models not listed here (Opus 5.5) cannot turn thinking off: the
# field is left out and the model thinks before answering.
THINKING_OFF = {
    "claude-sonnet-5-5": {"type": "between_tools"},
    "claude-haiku-5-5": {"type": "disabled"},
}

# Thinking tokens count toward max_tokens, so always-on models get this much headroom.
THINKING_HEADROOM = 2000


class LLMUnavailable(Exception):
    """Raised when the backend cannot be used (missing key or API error)."""


class AnthropicBackend:
    """Claude Messages API wrapper with per-instance token usage tracking."""

    def __init__(self, api_key, model):
        self.api_key = api_key
        self.model = model
        self.usage = {"calls": 0, "input_tokens": 0, "output_tokens": 0}
        self.last_stop_reason = None

    @classmethod
    def from_config(cls):
        from config import ANTHROPIC_API_KEY, ANTHROPIC_MODEL
        return cls(ANTHROPIC_API_KEY, ANTHROPIC_MODEL)

    def is_available(self):
        return bool(self.api_key)

    def generate(self, prompt, system=None, max_tokens=1024):
        """Return the text of one completion, or raise LLMUnavailable."""
        if not self.is_available():
            raise LLMUnavailable("ANTHROPIC_API_KEY is not set")

        import anthropic

        client = anthropic.Anthropic(api_key=self.api_key)
        kwargs = {
            "model": self.model,
            "max_tokens": max_tokens,
            "messages": [{"role": "user", "content": prompt}],
        }
        if self.model in THINKING_OFF:
            kwargs["thinking"] = THINKING_OFF[self.model]
        else:
            kwargs["max_tokens"] = max_tokens + THINKING_HEADROOM
        if system:
            kwargs["system"] = system

        try:
            response = client.messages.create(**kwargs)
        except anthropic.APIError as e:
            logger.error("Anthropic API call failed: %s", e)
            raise LLMUnavailable(str(e)) from e

        self.usage["calls"] += 1
        self.usage["input_tokens"] += response.usage.input_tokens
        self.usage["output_tokens"] += response.usage.output_tokens
        self.last_stop_reason = response.stop_reason
        if response.stop_reason == "max_tokens":
            logger.warning("Response hit max_tokens=%d and may be cut off.", max_tokens)
        return "".join(b.text for b in response.content if b.type == "text")
