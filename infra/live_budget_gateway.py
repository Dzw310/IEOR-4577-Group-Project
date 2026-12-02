"""Explicitly started, local-only QA gateway for a maximum $2 estimated OpenAI budget.

This is a test guard, not a provider billing guarantee or production proxy.
It never logs prompts, responses, audio, authorization values, or API keys.
"""

import argparse
from contextlib import contextmanager
from decimal import Decimal, ROUND_CEILING
import fcntl
import hashlib
import json
import logging
import os
from pathlib import Path
import secrets
import subprocess
import tempfile
import uuid
import wave

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import Response, StreamingResponse
import httpx
from starlette.formparsers import MultiPartParser
import uvicorn

CHAT_MODEL = "gpt-4.1-mini"
AUDIO_MODEL = "gpt-4o-mini-transcribe"
MAX_CHAT_BYTES = 512 * 1024
MAX_AUDIO_BYTES = 2 * 1024 * 1024
MAX_OUTPUT = 2000
MAX_BUDGET_MICROUSD = 2_000_000


class BudgetExceeded(ValueError):
    pass


class Ledger:
    """Cross-process reservations persisted before any outbound request."""

    def __init__(self, path: Path, budget_microusd=MAX_BUDGET_MICROUSD):
        if not 0 < budget_microusd <= MAX_BUDGET_MICROUSD:
            raise ValueError("QA budget must be positive and no more than $2")
        self.path = path
        self.budget = budget_microusd
        path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)

    @contextmanager
    def locked(self):
        descriptor = os.open(str(self.path) + ".lock", os.O_RDWR | os.O_CREAT, 0o600)
        with os.fdopen(descriptor, "a+") as lock:
            fcntl.flock(lock.fileno(), fcntl.LOCK_EX)
            if self.path.exists():
                data = json.loads(self.path.read_text())
                if data.get("version") != 1 or data.get("budget_microusd") != self.budget:
                    raise ValueError("Existing budget ledger is incompatible")
                if not isinstance(data.get("requests"), list):
                    raise ValueError("Invalid budget ledger")
            else:
                data = {"version": 1, "budget_microusd": self.budget, "requests": []}
            yield data
            descriptor, name = tempfile.mkstemp(prefix=".budget-", dir=self.path.parent)
            try:
                with os.fdopen(descriptor, "w") as stream:
                    json.dump(data, stream, indent=2, allow_nan=False)
                    stream.flush()
                    os.fsync(stream.fileno())
                os.replace(name, self.path)
            finally:
                if os.path.exists(name):
                    os.unlink(name)

    def reserve(self, model, amount):
        with self.locked() as data:
            used = sum(row["charged_microusd"] for row in data["requests"])
            if amount <= 0 or used + amount > self.budget:
                raise BudgetExceeded("QA model budget is exhausted")
            identifier = uuid.uuid4().hex
            data["requests"].append(
                {
                    "id": identifier,
                    "model": model,
                    "status": "reserved",
                    "reserved_microusd": amount,
                    "charged_microusd": amount,
                }
            )
            return identifier

    def finish(self, identifier, status, usage=None, http_status=None):
        with self.locked() as data:
            row = next(row for row in data["requests"] if row["id"] == identifier)
            if row["status"] != "reserved":
                return
            row["status"] = status
            row["http_status"] = http_status
            if usage is not None and row["model"] == CHAT_MODEL:
                prompt, cached, output = usage
                cost = micro_cost(prompt, cached, output)
                row.update(
                    prompt_tokens=prompt,
                    cached_input_tokens=cached,
                    completion_tokens=output,
                    charged_microusd=cost,
                )
                if cost > row["reserved_microusd"]:
                    # Fail closed on future reservations if the conservative bound was ever exceeded.
                    row["status"] = "reservation_bound_exceeded"
                    data["budget_microusd"] = -1

    def summary(self):
        with self.locked() as data:
            used = sum(row["charged_microusd"] for row in data["requests"])
            return {
                "budget_usd": self.budget / 1_000_000,
                "reserved_or_spent_usd": used / 1_000_000,
                "requests": len(data["requests"]),
            }


def micro_cost(prompt, cached, output):
    value = Decimal(prompt - cached) * Decimal("0.40") + Decimal(cached) * Decimal("0.10")
    value += Decimal(output) * Decimal("1.60")
    return int(value.to_integral_value(rounding=ROUND_CEILING))


def valid_usage(payload):
    if not isinstance(payload, dict) or not isinstance(payload.get("usage"), dict):
        return None
    usage = payload["usage"]
    prompt, output = usage.get("prompt_tokens"), usage.get("completion_tokens")
    details = usage.get("prompt_tokens_details") or {}
    if not isinstance(details, dict):
        return None
    cached = details.get("cached_tokens", 0)
    if any(type(value) is not int or value < 0 for value in (prompt, output, cached)) or cached > prompt:
        return None
    return prompt, cached, output


class UsageObserver:
    def __init__(self):
        self.buffer = b""
        self.usage = None

    def feed(self, chunk):
        self.buffer += chunk
        if len(self.buffer) > MAX_CHAT_BYTES:
            self.buffer = b""
            return
        while b"\n" in self.buffer:
            line, self.buffer = self.buffer.split(b"\n", 1)
            if line.startswith(b"data:"):
                try:
                    usage = valid_usage(json.loads(line[5:].strip()))
                except (ValueError, TypeError):
                    continue
                if usage is not None:
                    self.usage = usage


async def bounded_body(request, maximum):
    result = bytearray()
    async for chunk in request.stream():
        result.extend(chunk)
        if len(result) > maximum:
            raise HTTPException(413, "QA request exceeds the byte limit")
    return bytes(result)


def chat_request(raw):
    try:
        body = json.loads(raw)
    except ValueError:
        raise HTTPException(400, "Invalid JSON") from None
    if not isinstance(body, dict) or body.get("model") != CHAT_MODEL:
        raise HTTPException(400, "Model is outside the QA allowlist")
    if (
        type(body.get("n", 1)) is not int
        or body.get("n", 1) != 1
        or body.get("service_tier") not in {None, "auto", "default"}
    ):
        raise HTTPException(400, "Only one default-tier completion is permitted")
    if type(body.get("stream", False)) is not bool:
        raise HTTPException(400, "Streaming must be a boolean")
    if "max_tokens" in body and "max_completion_tokens" in body:
        raise HTTPException(400, "Use only one output limit field")
    if body.get("modalities", ["text"]) != ["text"] or body.get("prediction") is not None:
        raise HTTPException(400, "Only ordinary text completions are permitted")
    for key in ("max_tokens", "max_completion_tokens"):
        if key in body and (type(body[key]) is not int or not 1 <= body[key] <= MAX_OUTPUT):
            raise HTTPException(400, "Output cap must be between 1 and 2000")
    if "max_tokens" not in body and "max_completion_tokens" not in body:
        body["max_completion_tokens"] = MAX_OUTPUT
    messages = body.get("messages")
    if not isinstance(messages, list) or not 1 <= len(messages) <= 128:
        raise HTTPException(400, "Invalid or excessive messages")
    images = 0
    for message in messages:
        if not isinstance(message, dict):
            raise HTTPException(400, "Invalid message")
        content = message.get("content")
        if isinstance(content, list):
            for part in content:
                if not isinstance(part, dict) or part.get("type") not in {"text", "image_url"}:
                    raise HTTPException(400, "Unsupported content type")
                images += part.get("type") == "image_url"
    if images > 8:
        raise HTTPException(400, "Too many images for QA")
    if not isinstance(body.get("tools", []), list) or any(
        not isinstance(tool, dict) or tool.get("type") != "function" for tool in body.get("tools", [])
    ):
        raise HTTPException(400, "Only application function tools are allowed")
    if body.get("stream"):
        if not isinstance(body.get("stream_options", {}), dict):
            raise HTTPException(400, "Invalid stream options")
        body["stream_options"] = {**body.get("stream_options", {}), "include_usage": True}
    body["service_tier"] = "default"
    output = min(body.get("max_completion_tokens", MAX_OUTPUT), body.get("max_tokens", MAX_OUTPUT))
    reserve = micro_cost(len(raw) + 8192 + 5000 * images, 0, output)
    return body, reserve


def create_app(key, ledger, *, transport=None, audio_hashes=()):
    if not key:
        raise ValueError("An authorized runtime API key is required")
    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)

    def authenticate(request):
        supplied = request.headers.get("authorization", "")
        if not secrets.compare_digest(supplied.encode(), ("Bearer " + key).encode()):
            raise HTTPException(401, "Authentication required")

    @app.get("/healthz")
    def health():
        return {"status": "ok", "mode": "bounded-qa"}

    @app.get("/budget")
    def budget(request: Request):
        authenticate(request)
        return ledger.summary()

    @app.post("/v1/{endpoint:path}")
    async def forward(endpoint: str, request: Request):
        authenticate(request)
        if endpoint not in {"chat/completions", "audio/transcriptions"}:
            raise HTTPException(404, "Endpoint is outside the QA allowlist")
        if request.url.query:
            raise HTTPException(400, "Query parameters are not accepted")
        if endpoint == "chat/completions":
            raw = await bounded_body(request, MAX_CHAT_BYTES)
            body, reserve = chat_request(raw)
            content = json.dumps(body, ensure_ascii=False).encode()
            content_type = "application/json"
            model = CHAT_MODEL
            streaming = bool(body.get("stream"))
        else:
            if not audio_hashes:
                raise HTTPException(403, "No authorized QA audio fixture configured")
            raw = await bounded_body(request, MAX_AUDIO_BYTES + 16_384)

            async def source():
                yield raw

            form = await MultiPartParser(request.headers, source(), max_files=1, max_fields=8).parse()
            try:
                file = form.get("file")
                data = await file.read(MAX_AUDIO_BYTES + 1) if hasattr(file, "read") else b""
                if (
                    form.get("model") != AUDIO_MODEL
                    or not data
                    or len(data) > MAX_AUDIO_BYTES
                    or hashlib.sha256(data).hexdigest() not in audio_hashes
                ):
                    raise HTTPException(400, "Only the authorized short transcription fixture is allowed")
                if form.get("stream") not in {None, "false"}:
                    raise HTTPException(400, "Audio streaming is outside this QA check")
            finally:
                await form.close()
            content, content_type = raw, request.headers.get("content-type", "")
            model, reserve, streaming = AUDIO_MODEL, 500_000, False
        try:
            reservation = ledger.reserve(model, reserve)
        except BudgetExceeded:
            raise HTTPException(429, "QA model budget exhausted; no upstream request sent") from None
        except (ValueError, OSError):
            raise HTTPException(503, "Budget ledger unavailable; no upstream request sent") from None
        client = httpx.AsyncClient(
            transport=transport, timeout=httpx.Timeout(90, connect=10), follow_redirects=False
        )
        upstream = None
        try:
            outbound = client.build_request(
                "POST",
                "https://api.openai.com/v1/" + endpoint,
                content=content,
                headers={
                    "Authorization": "Bearer " + key,
                    "Content-Type": content_type,
                    "Accept-Encoding": "identity",
                },
            )
            upstream = await client.send(outbound, stream=True)
        except BaseException:
            await client.aclose()
            ledger.finish(reservation, "upstream_error_reserve_retained")
            raise HTTPException(502, "Upstream request failed; reservation retained") from None
        if streaming and upstream.status_code == 200:

            async def chunks():
                observer = UsageObserver()
                completed = False
                try:
                    async for chunk in upstream.aiter_raw():
                        observer.feed(chunk)
                        yield chunk
                    completed = True
                finally:
                    await upstream.aclose()
                    await client.aclose()
                    ledger.finish(
                        reservation,
                        "completed" if completed else "interrupted_reserve_retained",
                        observer.usage,
                        upstream.status_code,
                    )

            return StreamingResponse(
                chunks(),
                media_type="text/event-stream",
                headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
            )
        try:
            content = await upstream.aread()
            try:
                usage = valid_usage(json.loads(content)) if model == CHAT_MODEL else None
            except ValueError:
                usage = None
            ledger.finish(
                reservation,
                "completed" if upstream.status_code < 400 else "error_reserve_retained",
                usage,
                upstream.status_code,
            )
            return Response(
                content,
                status_code=upstream.status_code,
                media_type=upstream.headers.get("content-type", "application/json"),
            )
        except BaseException:
            ledger.finish(reservation, "interrupted_reserve_retained")
            raise
        finally:
            await upstream.aclose()
            await client.aclose()

    return app


def audio_fixture_hash(name, decoder=None):
    path = Path(name)
    data = path.read_bytes()
    if not 0 < len(data) <= MAX_AUDIO_BYTES:
        raise ValueError("Audio fixture must be between 1 byte and 2 MiB")
    try:
        with wave.open(str(path), "rb") as audio:
            duration = audio.getnframes() / audio.getframerate()
    except (wave.Error, EOFError):
        if decoder is None:
            raise ValueError("A local audio decoder is required to validate a non-WAV fixture") from None
        result = subprocess.run(
            [
                str(decoder),
                "-hide_banner",
                "-loglevel",
                "error",
                "-nostdin",
                "-i",
                str(path.resolve()),
                "-map",
                "0:a:0",
                "-ac",
                "1",
                "-ar",
                "16000",
                "-t",
                "31",
                "-f",
                "s16le",
                "pipe:1",
            ],
            capture_output=True,
            timeout=20,
        )
        if result.returncode:
            raise ValueError("Audio fixture could not be decoded")
        # Decode at most31seconds to bounded PCM; reject anything longer than30seconds.
        duration = len(result.stdout) / (16000 * 2)
    if not 0 < duration <= 30:
        raise ValueError("QA audio fixture must contain at most 30 seconds of decoded audio")
    return hashlib.sha256(data).hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--env-file", default=".env.local")
    parser.add_argument("--ledger", default=".local/qa/model-budget.json")
    parser.add_argument("--audio-fixture", action="append", default=[])
    parser.add_argument("--audio-decoder", help="Optional local ffmpeg executable for non-WAV fixtures")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8900)
    args = parser.parse_args()
    values = {}
    for line in Path(args.env_file).read_text().splitlines():
        name, separator, value = line.partition("=")
        if separator:
            values[name.strip()] = value.strip().strip('"').strip("'")
    hashes = [audio_fixture_hash(name, args.audio_decoder) for name in args.audio_fixture]
    ledger = Ledger(Path(args.ledger))
    ledger.summary()  # Fail before opening the listening socket if the ledger is corrupt.
    app = create_app(values.get("OPENAI_API_KEY", ""), ledger, audio_hashes=hashes)
    logging.getLogger("httpx").setLevel(logging.WARNING)
    uvicorn.run(app, host=args.host, port=args.port, access_log=False, log_level="warning")


if __name__ == "__main__":
    main()
