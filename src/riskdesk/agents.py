"""Three independently served A2A specialists using the official protocol SDK."""

from __future__ import annotations

import asyncio
import hashlib
import json
import sys
import time
from functools import lru_cache
from uuid import uuid4

import uvicorn
from a2a.server.agent_execution import AgentExecutor, RequestContext
from a2a.server.events import EventQueue
from a2a.server.models import create_task_model
from a2a.server.request_handlers import DefaultRequestHandler
from a2a.server.routes import create_agent_card_routes, create_jsonrpc_routes
from a2a.server.tasks import DatabaseTaskStore, TaskUpdater
from a2a.types import a2a_pb2 as protocol
from langgraph.errors import NodeCancelledError
from sqlalchemy import JSON, Float, String, select
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column
from starlette.applications import Starlette
from starlette.responses import JSONResponse
from starlette.routing import Route

from riskdesk.agent_client import data_part, part_data
from riskdesk.agent_models import run_role
from riskdesk.config import settings
from riskdesk.internal_auth import InternalTokenMiddleware

ROLES = {
    "planner": ("Portfolio Planner", 8101),
    "research": ("Research Analyst", 8102),
    "quant": ("Quant & Forecast", 8103),
}


class AgentBase(DeclarativeBase):
    pass


class Operation(AgentBase):
    __tablename__ = "agent_operations"
    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    role: Mapped[str] = mapped_column(String(20))
    operation_id: Mapped[str] = mapped_column(String(250))
    user_id: Mapped[str] = mapped_column(String(250))
    task_id: Mapped[str] = mapped_column(String(250))
    input_hash: Mapped[str] = mapped_column(String(64))
    state: Mapped[str] = mapped_column(String(30))
    lease: Mapped[str] = mapped_column(String(64))
    expires_at: Mapped[float] = mapped_column(Float)
    result: Mapped[dict | None] = mapped_column(JSON, nullable=True)


def async_database_url() -> str:
    url = settings.database_url
    if url.startswith("postgresql"):
        return "postgresql+asyncpg://" + url.split("://", 1)[1]
    if url.startswith("sqlite"):
        return "sqlite+aiosqlite://" + url.split("://", 1)[1]
    raise ValueError("A2A persistence requires PostgreSQL or test SQLite.")


@lru_cache(maxsize=1)
def agent_engine():
    return create_async_engine(async_database_url(), pool_pre_ping=True)


def _owner(context) -> str:
    user_id = context.state.get("headers", {}).get("x-user-id")
    if not user_id:
        raise ValueError("An authenticated task owner is required.")
    return user_id


@lru_cache(maxsize=3)
def _role_task_model(role: str):
    # The pinned SDK creates a new SQLAlchemy table on each table_name argument.
    # Reuse its public model factory once per role across migration/app instances.
    return create_task_model(f"{role}_a2a_tasks")


def task_store(role: str, create: bool = False) -> DatabaseTaskStore:
    result = DatabaseTaskStore(agent_engine(), create_table=create, owner_resolver=_owner)
    result.task_model = _role_task_model(role)
    return result


async def initialize_agent_tables() -> None:
    async with agent_engine().begin() as connection:
        await connection.run_sync(AgentBase.metadata.create_all)
    for role in ROLES:
        await task_store(role, create=True).initialize()
    if settings.database_url.startswith("postgresql"):
        from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver

        url = "postgresql://" + settings.database_url.split("://", 1)[1]
        async with AsyncPostgresSaver.from_conn_string(url) as saver:
            await saver.setup()
    await agent_engine().dispose()
    agent_engine.cache_clear()


def operation_key(role: str, user_id: str, operation_id: str) -> str:
    return hashlib.sha256(f"{role}:{user_id}:{operation_id}".encode()).hexdigest()


async def _claim(role: str, payload: dict, task_id: str) -> tuple[str, dict | None]:
    key = operation_key(role, payload["user_id"], payload["operation_id"])
    digest = hashlib.sha256(json.dumps(payload, sort_keys=True, allow_nan=False).encode()).hexdigest()
    lease = str(uuid4())
    factory = async_sessionmaker(agent_engine(), expire_on_commit=False)
    async with factory.begin() as session:
        row = await session.scalar(select(Operation).where(Operation.id == key).with_for_update())
        if row:
            if row.input_hash != digest:
                raise ValueError("The operation identifier was reused for different inputs.")
            if row.state == "completed":
                return "", row.result
            if row.state == "cancelled":
                raise ValueError("The specialist task was cancelled.")
            if row.state == "working" and row.expires_at > time.time():
                raise ValueError("This specialist task is already running. Retry after it completes.")
            row.lease, row.expires_at, row.task_id, row.state = lease, time.time() + 90, task_id, "working"
        else:
            session.add(
                Operation(
                    id=key,
                    role=role,
                    operation_id=payload["operation_id"],
                    user_id=payload["user_id"],
                    task_id=task_id,
                    input_hash=digest,
                    state="working",
                    lease=lease,
                    expires_at=time.time() + 90,
                )
            )
    return lease, None


async def _finish(role: str, payload: dict, lease: str, state: str, result: dict | None = None) -> None:
    factory = async_sessionmaker(agent_engine(), expire_on_commit=False)
    async with factory.begin() as session:
        row = await session.scalar(
            select(Operation)
            .where(Operation.id == operation_key(role, payload["user_id"], payload["operation_id"]))
            .with_for_update()
        )
        if row is None or row.lease != lease or row.state != "working" or row.expires_at <= time.time():
            raise ValueError("The specialist execution lease is no longer valid.")
        row.state, row.result = state, result
        row.expires_at = time.time()


async def _lease_heartbeat(role: str, payload: dict, lease: str, execution: asyncio.Task) -> None:
    factory = async_sessionmaker(agent_engine(), expire_on_commit=False)
    while True:
        await asyncio.sleep(20)
        async with factory.begin() as session:
            row = await session.scalar(
                select(Operation)
                .where(Operation.id == operation_key(role, payload["user_id"], payload["operation_id"]))
                .with_for_update()
            )
            if row is None or row.lease != lease or row.state != "working" or row.expires_at <= time.time():
                execution.cancel()
                return
            row.expires_at = time.time() + 90


class SpecialistExecutor(AgentExecutor):
    def __init__(self, role: str):
        self.role = role
        self.running: dict[str, asyncio.Task] = {}

    async def execute(self, context: RequestContext, event_queue: EventQueue) -> None:
        if context.message is None or not context.task_id or not context.context_id:
            raise ValueError("An A2A message and task context are required.")
        payload = next((part_data(part) for part in context.message.parts if part_data(part)), None)
        if not payload or payload.get("user_id") != _owner(context.call_context):
            raise ValueError("The specialist task owner is invalid.")
        if not isinstance(payload.get("operation_id"), str) or len(payload["operation_id"]) > 250:
            raise ValueError("A bounded operation identifier is required.")
        updater = TaskUpdater(event_queue, context.task_id, context.context_id)
        await event_queue.enqueue_event(
            protocol.Task(
                id=context.task_id,
                context_id=context.context_id,
                status=protocol.TaskStatus(state=protocol.TASK_STATE_SUBMITTED),
                history=[context.message],
            )
        )
        await updater.start_work()
        lease: str | None = None
        heartbeat: asyncio.Task | None = None
        execution = asyncio.current_task()

        async def emit(event: str, body: dict) -> None:
            await updater.update_status(
                protocol.TASK_STATE_WORKING,
                message=updater.new_agent_message(parts=[data_part({"event": event, "payload": body})]),
            )

        try:
            lease, prior = await _claim(self.role, payload, context.task_id)
            if prior is not None:
                result = prior
            else:
                self.running[context.task_id] = execution
                heartbeat = asyncio.create_task(_lease_heartbeat(self.role, payload, lease, execution))
                async with asyncio.timeout(210):
                    result = await run_role(self.role, payload, emit)
                await _finish(self.role, payload, lease, "completed", result)
            await updater.add_artifact(
                [data_part({"type": "result", "result": result})], name=f"{self.role}-result", last_chunk=True
            )
            await updater.complete()
        except (asyncio.CancelledError, NodeCancelledError):
            if lease:
                try:
                    await _finish(self.role, payload, lease, "cancelled")
                except ValueError:
                    pass
            await updater.cancel()
            raise
        except Exception as exc:
            if lease:
                try:
                    await _finish(self.role, payload, lease, "failed")
                except ValueError:
                    pass
            detail = (
                str(exc)[:400]
                if isinstance(exc, ValueError)
                else "The specialist could not complete this task. Check service and provider availability."
            )
            await updater.failed(message=updater.new_agent_message([protocol.Part(text=detail)]))
        finally:
            self.running.pop(context.task_id, None)
            if heartbeat:
                heartbeat.cancel()
                await asyncio.gather(heartbeat, return_exceptions=True)

    async def cancel(self, context: RequestContext, event_queue: EventQueue) -> None:
        factory = async_sessionmaker(agent_engine(), expire_on_commit=False)
        async with factory.begin() as session:
            row = await session.scalar(
                select(Operation)
                .where(
                    Operation.task_id == context.task_id, Operation.user_id == _owner(context.call_context)
                )
                .with_for_update()
            )
            if row and row.state == "working":
                row.state = "cancelled"
        if task := self.running.get(context.task_id):
            task.cancel()
        updater = TaskUpdater(event_queue, context.task_id, context.context_id)
        await updater.cancel()


def create_app(role: str) -> Starlette:
    if role not in ROLES:
        raise ValueError("Choose planner, research or quant.")
    name, _ = ROLES[role]
    base = getattr(settings, f"{role}_url").rstrip("/")
    card = protocol.AgentCard(
        name=name,
        description=f"{name} for the portfolio workbench.",
        version="0.1.0",
        capabilities=protocol.AgentCapabilities(streaming=True),
        default_input_modes=["application/json"],
        default_output_modes=["application/json"],
        skills=[
            protocol.AgentSkill(
                id=role, name=name, description=f"Versioned {role} analysis", tags=["portfolio", role]
            )
        ],
        supported_interfaces=[
            protocol.AgentInterface(
                url=f"{base}/a2a/jsonrpc", protocol_binding="JSONRPC", protocol_version="1.0"
            )
        ],
    )
    handler = DefaultRequestHandler(SpecialistExecutor(role), task_store(role), card)

    async def health(_request):
        return JSONResponse({"status": "ok", "service": role, "protocol": "A2A 1.0"})

    async def lookup(request):
        user_id = request.headers["x-user-id"]
        factory = async_sessionmaker(agent_engine(), expire_on_commit=False)
        async with factory() as session:
            row = await session.get(
                Operation, operation_key(role, user_id, request.path_params["operation_id"])
            )
            if row is None:
                return JSONResponse({"detail": "Operation not found."}, status_code=404)
            return JSONResponse(
                {
                    "task_id": row.task_id,
                    "state": row.state,
                    "expires_at": row.expires_at,
                    "input_hash": row.input_hash,
                }
            )

    app = Starlette(
        routes=[
            Route("/healthz", health),
            Route("/operations/{operation_id:path}", lookup),
            *create_agent_card_routes(card),
            *create_jsonrpc_routes(handler, rpc_url="/a2a/jsonrpc"),
        ]
    )
    app.add_middleware(InternalTokenMiddleware)
    return app


if __name__ == "__main__":
    selected = sys.argv[1] if len(sys.argv) > 1 else "planner"
    uvicorn.run(create_app(selected), host="0.0.0.0", port=ROLES[selected][1])
