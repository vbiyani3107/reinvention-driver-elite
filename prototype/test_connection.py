"""Connection test for the Foundry resource. Never prints the API key.

Usage: python3 prototype/test_connection.py
"""
import json
import os
import urllib.error
import urllib.request
from pathlib import Path


def load_env():
    env = Path(__file__).resolve().parent.parent / ".env"
    for line in env.read_text().splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            k, v = line.split("=", 1)
            if v.strip():
                os.environ[k.strip()] = v.strip().strip('"')


def post(url, headers, body):
    req = urllib.request.Request(url, data=json.dumps(body).encode(), headers=headers)
    try:
        return json.load(urllib.request.urlopen(req, timeout=60)), None
    except urllib.error.HTTPError as e:
        return None, f"HTTP {e.code}: {e.read().decode()[:200]}"
    except Exception as e:
        return None, f"{type(e).__name__}: {e}"


def main():
    load_env()
    key = os.environ.get("AZURE_OPENAI_API_KEY")
    if not key:
        print("FAIL  AZURE_OPENAI_API_KEY is missing from .env")
        return 1
    results = []

    # 1. GPT via the OpenAI-compatible endpoint
    base = os.environ.get("AZURE_OPENAI_ENDPOINT") or os.environ.get("AZURE_OPENAI_BASE_URL")
    model = os.environ.get("AZURE_OPENAI_DEPLOYMENT") or "gpt-5.2"
    r, err = post(
        f"{base.rstrip('/')}/chat/completions",
        {"api-key": key, "Authorization": f"Bearer {key}", "content-type": "application/json"},
        {"model": model, "messages": [{"role": "user", "content": "Reply with: pong"}]},
    )
    results.append((f"OpenAI endpoint / {model}", r["choices"][0]["message"]["content"] if r else err, bool(r)))

    # 2. Claude via the Anthropic-style endpoint
    abase = os.environ.get("AZURE_ANTHROPIC_ENDPOINT", "")
    cmodel = os.environ.get("AZURE_CLAUDE_DEPLOYMENT", "claude-opus-5-5")
    if abase:
        r, err = post(
            f"{abase.rstrip('/')}/v1/messages",
            {"x-api-key": key, "anthropic-version": "2023-06-01", "content-type": "application/json"},
            {"model": cmodel, "max_tokens": 20, "messages": [{"role": "user", "content": "Reply with: pong"}]},
        )
        results.append((f"Anthropic endpoint / {cmodel}", r["content"][0]["text"] if r else err, bool(r)))

    for name, out, ok in results:
        print(f"{'PASS' if ok else 'FAIL'}  {name}: {out.strip()}")
    return 0 if all(ok for *_, ok in results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
