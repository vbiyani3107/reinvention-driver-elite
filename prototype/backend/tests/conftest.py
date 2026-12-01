from __future__ import annotations

import pytest

from app.config import Settings


@pytest.fixture
def settings() -> Settings:
    return Settings(db_path=":memory:", llm_provider="none")


from app.store.db import connect
from app.store.deal_store import DealStore


@pytest.fixture
def store(settings) -> DealStore:
    return DealStore(connect(settings.db_path, settings.data_dir, settings.seed_dir))


from app.mocks.m365 import Directory


@pytest.fixture
def directory(store, settings) -> Directory:
    return Directory(store.conn, settings.seed_dir / "approvers.json")


from app.audit import Audit
from app.config import AGENT_NAMES
from app.gateway.fallback import FallbackGateway
from app.gateway.foundry import FoundryGateway
from app.llm import LLMClient


@pytest.fixture
def audit(store) -> Audit:
    return Audit(store.conn)


@pytest.fixture
def llm() -> LLMClient:
    return LLMClient("none", "")


@pytest.fixture
def gateway(store, directory, settings, llm, audit) -> FoundryGateway:
    """No Foundry client: every call answers from the fallback stand-ins, as in basic mode."""
    return FoundryGateway(FallbackGateway(store, directory, settings, llm), None, AGENT_NAMES, {}, audit)


from app.orchestrator.events import EventBus
from app.orchestrator.workflows import WorkflowEngine


@pytest.fixture
def bus(store) -> EventBus:
    return EventBus(store.conn)


@pytest.fixture
def engine(store, gateway, audit, bus, directory, settings) -> WorkflowEngine:
    return WorkflowEngine(store, gateway, audit, bus, directory, settings)


from app.orchestrator.ask import Asker
from app.orchestrator.chat import ChatService


@pytest.fixture
def chat(engine, store, bus, llm, audit) -> ChatService:
    return ChatService(store.conn, engine, store, bus, Asker(store, llm), llm, audit)
