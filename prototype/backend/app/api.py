"""HTTP API and the web page. GUI buttons and chat messages reach the same WorkflowEngine."""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List, Optional

from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from .audit import Audit
from .config import AGENT_NAMES, Settings, load_settings
from .gateway.fallback import FallbackGateway
from .gateway.foundry import FoundryGateway
from .guardrails import GuardrailError, assert_can_read
from .llm import LLMClient
from .mocks.m365 import Directory
from .orchestrator.ask import Asker
from .orchestrator.chat import ChatService
from .orchestrator.events import EventBus
from .orchestrator.workflows import WorkflowEngine, WorkflowError
from .rules.ruleset import RULESET
from .store.db import connect, reset
from .store.deal_store import DealStore
from .views import all_quotes_view, deals_view, processes_view, tasks_view


@dataclass
class Services:
    settings: Settings
    store: DealStore
    audit: Audit
    bus: EventBus
    directory: Directory
    llm: LLMClient
    gateway: FoundryGateway
    engine: WorkflowEngine
    chat: ChatService


def _credential(settings: Settings):
    """The app's managed identity in Azure. Built only when Foundry or the model is configured."""
    if not (settings.foundry_project_endpoint or settings.llm_provider == "azure_openai"):
        return None
    from azure.identity import DefaultAzureCredential

    return DefaultAzureCredential(managed_identity_client_id=settings.azure_client_id)


def _foundry_client(settings: Settings, credential):
    if not settings.foundry_project_endpoint or credential is None:
        return None
    from .foundry_client import FoundryAgents

    return FoundryAgents(settings.foundry_project_endpoint, credential)


def build_services(settings: Settings) -> Services:
    conn = connect(settings.db_path, settings.data_dir, settings.seed_dir)
    store, audit, bus = DealStore(conn), Audit(conn), EventBus(conn)
    directory = Directory(conn, settings.seed_dir / "approvers.json")
    credential = _credential(settings)
    llm = LLMClient(settings.llm_provider, settings.llm_deployment, settings.azure_openai_endpoint, credential)
    gateway = FoundryGateway(FallbackGateway(store, directory, settings, llm), _foundry_client(settings, credential),
                             AGENT_NAMES, settings.agent_backends, audit, settings.foundry_timeout_s)
    engine = WorkflowEngine(store, gateway, audit, bus, directory, settings)
    chat = ChatService(conn, engine, store, bus, Asker(store, llm), llm, audit)
    return Services(settings, store, audit, bus, directory, llm, gateway, engine, chat)


class QuoteBody(BaseModel):
    user: str
    quote_id: str
    channel: str = "gui"


class FixBody(QuoteBody):
    fix_ids: List[str]


class ConfirmBody(BaseModel):
    user: str
    run_id: str
    token: str
    texts: Dict[str, str] = {}
    reason: Optional[str] = None
    channel: str = "gui"


class SubmitBody(QuoteBody):
    override_reason: Optional[str] = None


class RerouteBody(QuoteBody):
    to_person_id: str


class ChatBody(BaseModel):
    user: str
    text: str
    quote_id: Optional[str] = None


class OOOBody(BaseModel):
    person_id: str
    on: bool


def create_app(settings: Optional[Settings] = None) -> FastAPI:
    s = build_services(settings or load_settings())
    app = FastAPI(title="Deal Assistant")
    app.state.services = s

    def agents_on() -> None:
        if not s.settings.agents_enabled:
            raise HTTPException(503, "Agents are switched off. The workspace is read-only; use the manual process.")

    def run(fn, *args):
        try:
            return fn(*args)
        except WorkflowError as e:
            raise HTTPException(400, str(e))
        except GuardrailError as e:
            raise HTTPException(403, str(e))
        except KeyError as e:
            raise HTTPException(404, f"Not found: {e}")

    @app.get("/api/health")
    def health():  # sync on purpose: the probe is a blocking model call, so FastAPI runs it in a worker thread
        return {"llm_mode": s.llm.probe(), "agents_enabled": s.settings.agents_enabled,
                "rule_set_version": RULESET["version"], "foundry": s.gateway.live}

    @app.get("/api/users")
    async def users():
        return s.directory.users

    @app.get("/api/views/deals")
    async def deals(user: str):
        return deals_view(s.store, s.engine, user)

    @app.get("/api/views/tasks")
    async def tasks(user: str):
        return tasks_view(s.store, s.engine, s.bus, user)

    @app.get("/api/views/processes")
    async def processes(user: str):
        return processes_view(s.store, s.directory, user)

    @app.get("/api/views/all-quotes")
    async def all_quotes(user: str):
        return run(all_quotes_view, s.store, s.directory, user)

    @app.get("/api/quotes/{quote_id}")
    async def quote(quote_id: str, user: str):
        run(assert_can_read, s.store, s.directory, user, quote_id)
        b = s.store.bundle(quote_id)
        return {"header": b["header"], "opp": b["opp"], "lines": s.store.lines(quote_id, include_removed=True),
                "flags": b["flags"], "events": s.store.events(quote_id), "audit": s.audit.entries(quote_id=quote_id)}

    @app.post("/api/workflows/precheck")
    async def precheck(body: QuoteBody):
        agents_on()
        return run(s.engine.precheck, body.user, body.quote_id, body.channel)

    @app.post("/api/workflows/propose_fix")
    async def propose_fix(body: FixBody):
        agents_on()
        return run(s.engine.propose_fix, body.user, body.quote_id, body.fix_ids, body.channel)

    @app.post("/api/workflows/confirm")
    async def confirm(body: ConfirmBody):
        agents_on()
        result = run(s.engine.confirm, body.user, body.run_id, body.token, body.texts, body.reason, body.channel)
        s.chat.after_confirm(body.user, body.run_id, result)  # offers the next queued chat step, if any
        return result

    @app.post("/api/workflows/submit")
    async def submit(body: SubmitBody):
        agents_on()
        return run(s.engine.submit, body.user, body.quote_id, body.override_reason, body.channel)

    @app.post("/api/workflows/explain_rejection")
    async def explain(body: QuoteBody):
        agents_on()
        return run(s.engine.explain_rejection, body.user, body.quote_id, body.channel)

    @app.post("/api/workflows/reroute")
    async def reroute(body: RerouteBody):
        agents_on()
        return run(s.engine.reroute, body.user, body.quote_id, body.to_person_id, body.channel)

    @app.post("/api/workflows/offer")
    async def offer(user: str = Form(...), file: UploadFile = File(...)):
        agents_on()
        content = await file.read()
        return run(s.engine.offer_to_quote, user, content, "gui")

    @app.post("/api/chat")
    async def chat(body: ChatBody):
        agents_on()
        return s.chat.handle(body.user, body.text, body.quote_id, persona=s.directory.persona(body.user))

    @app.get("/api/chat/messages")
    async def messages(user: str, after: int = 0):
        return s.bus.messages(user, after)

    @app.post("/api/demo/ooo")
    async def ooo(body: OOOBody):
        return {"nudged": s.engine.simulate_ooo(body.person_id, body.on)}

    @app.post("/api/admin/reset-demo")
    async def reset_demo():
        reset(s.store.conn, s.settings.data_dir, s.settings.seed_dir)
        s.directory.outbox.clear()
        return {"reset": True}

    @app.get("/api/audit")
    async def audit(user: Optional[str] = None, quote_id: Optional[str] = None):
        return s.audit.entries(quote_id=quote_id, user_id=user)

    # The built front end, served from the same container. Registered last so /api/* wins.
    dist = Path(s.settings.frontend_dist)
    if dist.is_dir():
        app.mount("/", StaticFiles(directory=dist, html=True), name="web")

    return app
