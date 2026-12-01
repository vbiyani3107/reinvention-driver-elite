"""Azure AI Foundry clients for the prototype (GPT and Claude).

Settings come from the environment or the .env file in the repo root.
Plain HTTP only, so there is nothing to install.

    from llm_client import gpt_chat, claude_chat
    gpt_chat("Explain this flag in plain language")
    claude_chat("Summarise this decision pack", system="You are a deal desk analyst")

Run `python3 prototype/llm_client.py` for a quick smoke test.
"""
import json
import os
import urllib.error
import urllib.request
from pathlib import Path


def _load_env():
    env = Path(__file__).resolve().parent.parent / ".env"
    if env.exists():
        for line in env.read_text().splitlines():
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                if v.strip():
                    os.environ.setdefault(k.strip(), v.strip().strip('"'))


def _post(url, headers, body, timeout=120):
    req = urllib.request.Request(url, data=json.dumps(body).encode(), headers=headers)
    try:
        return json.load(urllib.request.urlopen(req, timeout=timeout))
    except urllib.error.HTTPError as e:
        raise RuntimeError(f"HTTP {e.code} from {url}: {e.read().decode()[:300]}") from None


def gpt_chat(prompt, system=None, model=None):
    """One-shot call to GPT through the OpenAI-compatible endpoint."""
    _load_env()
    key = os.environ["AZURE_OPENAI_API_KEY"]
    base = os.environ.get("AZURE_OPENAI_ENDPOINT") or os.environ["AZURE_OPENAI_BASE_URL"]
    model = model or os.environ.get("AZURE_OPENAI_DEPLOYMENT") or "gpt-5.2"
    messages = ([{"role": "system", "content": system}] if system else []) + [
        {"role": "user", "content": prompt}
    ]
    r = _post(
        f"{base.rstrip('/')}/chat/completions",
        {"api-key": key, "Authorization": f"Bearer {key}", "content-type": "application/json"},
        {"model": model, "messages": messages},
    )
    return r["choices"][0]["message"]["content"]


def claude_chat(prompt, system=None, model=None, max_tokens=1024):
    """One-shot call to Claude through the Anthropic-style endpoint."""
    _load_env()
    key = os.environ["AZURE_OPENAI_API_KEY"]
    base = os.environ["AZURE_ANTHROPIC_ENDPOINT"]
    model = model or os.environ.get("AZURE_CLAUDE_DEPLOYMENT") or "claude-opus-5-5"
    body = {"model": model, "max_tokens": max_tokens, "messages": [{"role": "user", "content": prompt}]}
    if system:
        body["system"] = system
    r = _post(
        f"{base.rstrip('/')}/v1/messages",
        {"x-api-key": key, "anthropic-version": "2023-06-01", "content-type": "application/json"},
        body,
    )
    return "".join(b.get("text", "") for b in r["content"])


if __name__ == "__main__":
    print("gpt   :", gpt_chat("Reply with the word: pong"))
    print("claude:", claude_chat("Reply with the word: pong", max_tokens=20))
