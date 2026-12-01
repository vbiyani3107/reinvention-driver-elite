"""Tests for the repo-root deploy scripts (stdlib only, so they run with any python3)."""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "scripts"))

from check_prereqs import dockerignore_problems, missing_env  # noqa: E402
from env_from_dotenv import MAP, azd_values, parse_dotenv  # noqa: E402

FAKE_DOTENV = "\n".join(f"{name}=value-{i}" for i, name in enumerate(MAP)) + "\nAZURE_OPENAI_API_KEY=do-not-copy\n# comment\n"


def test_parse_dotenv_handles_quotes_and_export():
    assert parse_dotenv('export A="1"\nB=\'2\'\n# x\nC=3') == {"A": "1", "B": "2", "C": "3"}


def test_azd_values_copies_only_allowed_names():
    values = azd_values(parse_dotenv(FAKE_DOTENV))
    assert set(values) == set(MAP.values()) | {"AZURE_RESOURCE_GROUP"}
    assert "AZURE_OPENAI_API_KEY" not in values and "do-not-copy" not in values.values()
    assert values["AZURE_RESOURCE_GROUP"] == values["FOUNDRY_RESOURCE_GROUP"]


def test_azd_values_names_what_is_missing():
    with pytest.raises(SystemExit, match="AZURE_AI_PROJECT_ENDPOINT"):
        azd_values({"AZURE_TENANT_ID": "t"})


def test_dockerignore_rules():
    repo_file = Path(__file__).resolve().parents[3] / ".dockerignore"
    assert dockerignore_problems(repo_file.read_text(encoding="utf-8")) == []
    assert dockerignore_problems("prototype\n")
    assert dockerignore_problems("*\n!.env\n**/.env*\n")


def test_missing_env():
    assert missing_env({}) and missing_env({name: "x" for name in MAP.values()}) == ["AZURE_RESOURCE_GROUP"]
    assert missing_env({name: "x" for name in [*MAP.values(), "AZURE_RESOURCE_GROUP"]}) == []
