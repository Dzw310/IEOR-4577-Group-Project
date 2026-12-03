"""Official A2A and MCP clients with observable calls and private service identity."""

from __future__ import annotations

import asyncio
import hashlib
import json
import time
from collections.abc import Awaitable, Callable
from urllib.parse import quote
from uuid import uuid4

import httpx
import httpx2
from a2a.client import A2ACardResolver, ClientConfig, ClientFactory
from a2a.types import a2a_pb2 as protocol
from google.protobuf.json_format import MessageToDict, ParseDict
from google.protobuf.struct_pb2 import Value
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client

from riskdesk.config import settings
from riskdesk.internal_auth import internal_headers

Emit = Callable[[str, dict], Awaitable[None]]


def data_part(value: dict) -> protocol.Part:
    return protocol.Part(data=ParseDict(value, Value()), media_type="application/json")


def part_data(part: protocol.Part) -> dict | None:
    if part.HasField("data"):
        value = MessageToDict(part.data)
        return value if isinstance(value, dict) else None
    return None


async def call_mcp(tool: str, arguments: dict, user_id: str, agent: str, emit: Emit) -> dict:
    started = time.monotonic()
    await emit("tool_started", {"agent": agent, "tool": tool, "arguments": arguments})
    try:
        async with httpx2.AsyncClient(
            headers=internal_headers(user_id), timeout=httpx2.Timeout(10, read=90)
        ) as http:
            async with streamable_http_client(settings.mcp_url, http_client=http) as (read, write):
                async with ClientSession(read, write) as session:
                    await session.initialize()
                    result = await session.call_tool(tool, arguments)
        if result.is_error:
            raise ValueError("; ".join(item.text for item in result.content if hasattr(item, "text"))[:400])
        payload = result.structured_content
        if not payload:
            payload = json.loads(next(item.text for item in result.content if hasattr(item, "text")))
        if not isinstance(payload, dict):
            raise ValueError("The data tool returned an invalid structured result.")
        await emit(
            "tool_completed",
            {
                "agent": agent,
                "tool": tool,
                "arguments": arguments,
                "source": payload.get("source", "Portfolio database"),
                "cache_hit": payload.get("cache_hit", False),
                "delivery_source": payload.get("delivery_source", "database"),
                "data_as_of": payload.get("data_as_of"),
                "upstream_attempted": payload.get("upstream_attempted", False),
                "upstream_succeeded": payload.get("upstream_succeeded", False),
                "snapshot_id": payload.get("snapshot_id"),
                "elapsed_ms": round((time.monotonic() - started) * 1000),
            },
        )
        return payload
    except asyncio.CancelledError:
        raise
    except Exception as exc:
        await emit(
            "tool_failed",
            {
                "agent": agent,
                "tool": tool,
                "error": "The data query could not be completed.",
                "elapsed_ms": round((time.monotonic() - started) * 1000),
            },
        )
        raise ValueError(f"{tool}: data query unavailable.") from exc


def _task_result(task: protocol.Task) -> dict | None:
    for artifact in reversed(task.artifacts):
        for part in artifact.parts:
            body = part_data(part)
            if body and body.get("type") == "result":
                return body["result"]
    return None


async def delegate(role: str, payload: dict, emit: Emit) -> dict:
    """Use discovered A2A AgentCard and streamed protocol tasks, never a custom RPC."""
    base_url = getattr(settings, f"{role}_url").rstrip("/")
    user_id = payload["user_id"]
    task_id: str | None = None
    headers = internal_headers(user_id)
    async with httpx.AsyncClient(headers=headers, timeout=httpx.Timeout(10, read=240)) as http:
        card = await A2ACardResolver(http, base_url).get_agent_card()
        client = ClientFactory(ClientConfig(httpx_client=http, streaming=True)).create(card)
        await emit(
            "agent_status", {"agent": role, "status": "working", "activity": "Connecting to specialist"}
        )
        try:
            lookup = await http.get(f"{base_url}/operations/{quote(payload['operation_id'], safe='')}")
            if lookup.status_code == 200:
                prior = lookup.json()
                wire_payload = part_data(data_part(payload))
                digest = hashlib.sha256(
                    json.dumps(wire_payload, sort_keys=True, allow_nan=False).encode()
                ).hexdigest()
                if prior["input_hash"] != digest:
                    raise ValueError("The operation identifier was reused for different inputs.")
                if prior["state"] == "working" and prior["expires_at"] > time.time():
                    task_id = prior["task_id"]
                    await emit(
                        "agent_status",
                        {"agent": role, "status": "working", "activity": "Reconnecting to the existing task"},
                    )
                    deadline = time.monotonic() + 220
                    while prior["state"] == "working" and prior["expires_at"] > time.time():
                        task = await client.get_task(protocol.GetTaskRequest(id=task_id))
                        if task.status.state == protocol.TASK_STATE_COMPLETED and (
                            saved := _task_result(task)
                        ):
                            await emit(
                                "agent_status",
                                {
                                    "agent": role,
                                    "status": "completed",
                                    "activity": "Recovered saved specialist result",
                                },
                            )
                            return saved
                        if time.monotonic() > deadline:
                            raise ValueError(
                                "The existing specialist task exceeded the reconnection deadline."
                            )
                        await asyncio.sleep(0.5)
                        lookup = await http.get(
                            f"{base_url}/operations/{quote(payload['operation_id'], safe='')}"
                        )
                        lookup.raise_for_status()
                        prior = lookup.json()
                if prior["state"] == "completed":
                    task = await client.get_task(protocol.GetTaskRequest(id=prior["task_id"]))
                    if result := _task_result(task):
                        await emit(
                            "agent_status",
                            {
                                "agent": role,
                                "status": "completed",
                                "activity": "Recovered saved specialist result",
                            },
                        )
                        return result
            request = protocol.SendMessageRequest(
                message=protocol.Message(
                    message_id=str(uuid4()), role=protocol.ROLE_USER, parts=[data_part(payload)]
                )
            )
            result: dict | None = None
            async for response in client.send_message(request):
                if response.HasField("task"):
                    task_id = response.task.id
                    result = _task_result(response.task) or result
                    if response.task.status.state in (
                        protocol.TASK_STATE_FAILED,
                        protocol.TASK_STATE_CANCELED,
                        protocol.TASK_STATE_REJECTED,
                    ):
                        detail = " ".join(
                            part.text for part in response.task.status.message.parts if part.text
                        )
                        raise ValueError(detail or f"The {role} task did not complete.")
                if response.HasField("status_update"):
                    task_id = response.status_update.task_id
                    for part in response.status_update.status.message.parts:
                        body = part_data(part)
                        if body and body.get("event"):
                            await emit(body["event"], body["payload"])
                    if response.status_update.status.state in (
                        protocol.TASK_STATE_FAILED,
                        protocol.TASK_STATE_CANCELED,
                    ):
                        detail = " ".join(
                            part.text for part in response.status_update.status.message.parts if part.text
                        )
                        raise ValueError(detail or f"The {role} task did not complete.")
                if response.HasField("artifact_update"):
                    task_id = response.artifact_update.task_id
                    for part in response.artifact_update.artifact.parts:
                        body = part_data(part)
                        if body and body.get("type") == "result":
                            result = body["result"]
            if result is None:
                raise ValueError(f"The {role} service returned no result artifact.")
            await emit(
                "agent_status", {"agent": role, "status": "completed", "activity": "Analysis complete"}
            )
            return result
        except asyncio.CancelledError:
            if task_id:
                try:
                    await asyncio.shield(client.cancel_task(protocol.CancelTaskRequest(id=task_id)))
                except Exception:
                    pass
            raise
        finally:
            await client.close()
