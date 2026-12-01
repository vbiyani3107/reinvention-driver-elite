"""Model calls for the intent router, W6 answers and polishing. Any failure returns None, so callers fall back to basic mode."""
from __future__ import annotations

import time
from typing import Optional

PROBE_TTL_S = 300.0


class LLMClient:
    def __init__(self, provider: str, deployment: str, endpoint: Optional[str] = None, credential=None):
        self.provider = provider
        self.deployment = deployment
        self._client = None
        self._last_ok: Optional[bool] = None
        self._probed_at: Optional[float] = None
        if provider == "azure_openai" and endpoint and deployment and credential is not None:
            try:
                from azure.identity import get_bearer_token_provider
                from openai import OpenAI

                # endpoint must be the v1 address ending in /openai/v1 (AZURE_OPENAI_ENDPOINT as Foundry shows it).
                self._client = OpenAI(
                    base_url=endpoint,
                    api_key=get_bearer_token_provider(credential, "https://cognitiveservices.azure.com/.default"),
                )
            except Exception:  # missing package or bad settings: basic mode
                self._client = None

    @property
    def available(self) -> bool:
        return self._client is not None

    @property
    def mode(self) -> str:
        return "llm" if self.available and self._last_ok is not False else "basic"

    def probe(self, ttl_s: float = PROBE_TTL_S) -> str:
        """One tiny real call at most every ttl_s seconds, so health says whether the model answers, not just whether it is configured."""
        now = time.monotonic()
        if self.available and (self._probed_at is None or now - self._probed_at > ttl_s):
            self._probed_at = now
            self.complete("Reply with OK.", "ping", max_tokens=16)
        return self.mode

    def complete(self, system: str, prompt: str, max_tokens: int = 500) -> Optional[str]:
        if not self.available:
            return None
        try:
            r = self._client.chat.completions.create(
                model=self.deployment, max_completion_tokens=max_tokens, timeout=20,
                messages=[{"role": "system", "content": system}, {"role": "user", "content": prompt}],
            )
        except Exception:
            self._last_ok = False
            return None
        self._last_ok = True
        text = (r.choices[0].message.content or "").strip()
        return text or None
