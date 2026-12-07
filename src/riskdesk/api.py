from contextlib import asynccontextmanager
from pathlib import Path
from typing import Annotated, Literal
import asyncio
import io
import json
import uuid
from fastapi import FastAPI, Request, Depends, HTTPException, UploadFile
from fastapi.responses import StreamingResponse, FileResponse, JSONResponse
from pydantic import BaseModel, ConfigDict, Field
from PIL import Image, UnidentifiedImageError
from sqlalchemy import text
from openai import AsyncOpenAI, OpenAIError
from riskdesk import store, auth, providers, quant, valuation, analysis_window
from riskdesk.config import settings
from riskdesk.profiles import questionnaire, asset_catalog


@asynccontextmanager
async def lifespan(app):
    Path(settings.data_dir).mkdir(parents=True, exist_ok=True)
    yield


app = FastAPI(title="Risk Desk API", version="0.1.0", lifespan=lifespan)
app.include_router(auth.router)
User = Annotated[dict, Depends(auth.current_user)]


@app.exception_handler(KeyError)
async def not_found(request, exc):
    return JSONResponse(status_code=404, content={"detail": "Resource not found."})


@app.exception_handler(ValueError)
async def conflict(request, exc):
    return JSONResponse(status_code=409, content={"detail": str(exc)})


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)


class ProfileEdit(StrictModel):
    expected_version: int = Field(ge=0)
    answers: dict


class LayoutEdit(StrictModel):
    widget_order: list[str]


class Position(StrictModel):
    symbol: str = Field(min_length=1, max_length=20)
    quantity: float = Field(ge=0, le=1e12)


class HoldingsEdit(StrictModel):
    positions: list[Position] = Field(max_length=100)
    cash: float = Field(ge=0, le=1e12)


class HoldingsRefresh(StrictModel):
    expected_holdings_version: int = Field(ge=0, strict=True)
    refresh: bool = Field(default=False, strict=True)


class AnalysisWindowEdit(StrictModel):
    years: int = Field(ge=1, le=5, strict=True)
    expected_version: int = Field(ge=0, strict=True)
    expected_holdings_version: int = Field(ge=0, strict=True)
    expected_profile_version: int = Field(ge=0, strict=True)
    expected_portfolio_version: int = Field(ge=0, strict=True)


class ContextRef(StrictModel):
    kind: Literal["artifact", "holding", "allocation", "metric", "selection", "image"]
    id: str = Field(min_length=1, max_length=200)
    snapshot_id: str | None = None
    revision: int | None = None
    text: str | None = Field(default=None, max_length=4000)


class RunInput(StrictModel):
    question: str = Field(min_length=1, max_length=12000)
    context_refs: list[ContextRef] = Field(default_factory=list, max_length=30)
    attachment_ids: list[str] = Field(default_factory=list, max_length=4)
    intent: Literal["auto", "review", "generate", "explain"] = "auto"


class AcceptInput(StrictModel):
    expected_profile_version: int
    expected_holdings_version: int


@app.get("/healthz")
@app.get("/api/health")
def health():
    try:
        with store.engine().connect() as c:
            c.execute(text("SELECT 1"))
    except Exception:
        raise HTTPException(503, "Database unavailable.") from None
    return {"status": "ok"}


@app.get("/api/me")
def me(user: User):
    return user


@app.get("/api/questionnaire")
def questions(user: User):
    return questionnaire()


@app.get("/api/assets")
def assets(user: User):
    return {"assets": asset_catalog()}


@app.get("/api/profile")
def profile(user: User):
    return store.get_profile(user["id"])


@app.patch("/api/profile")
def edit_profile(body: ProfileEdit, user: User):
    return store.update_profile(user["id"], body.expected_version, body.answers)


@app.get("/api/artifacts/{artifact_id}/benchmark")
def benchmark(artifact_id: str, symbol: str, user: User):
    artifact = store.read_artifact(user["id"], artifact_id)
    if artifact["analysis_kind"] != "backtest":
        raise ValueError("Choose a backtest to compare.")
    if symbol not in {asset["symbol"] for asset in asset_catalog()}:
        raise ValueError("Choose a supported benchmark ticker.")
    dates = artifact["data"]["dates"]
    market = providers.snapshot_by_id(artifact["snapshot_id"])
    if symbol not in market["prices"]:
        coverage = market.get("coverage") or {}
        market = providers.market_prices(
            [symbol], coverage.get("requested_start", dates[0]), coverage.get("requested_end", dates[-1])
        )
    return {
        "series": {
            "id": f"benchmark-{symbol}",
            "label": symbol,
            "values": quant.benchmark_index(market, symbol, dates),
        },
        "snapshot_id": market["snapshot_id"],
        "source": market["source"],
        "delivery_source": market.get("delivery_source", "backtest_snapshot"),
    }


@app.get("/api/dashboard")
def dashboard(user: User):
    return store.dashboard(user["id"])


@app.put("/api/layout")
def layout(body: LayoutEdit, user: User):
    return store.save_layout(user["id"], body.widget_order)


@app.post("/api/analysis/window")
async def change_analysis_window(body: AnalysisWindowEdit, user: User):
    if body.years not in (1, 3, 5):
        raise HTTPException(422, "Choose a 1, 3 or 5 year analysis window.")
    try:
        return await analysis_window.change_window(user["id"], **body.model_dump())
    except analysis_window.AnalysisWindowUnavailable:
        raise HTTPException(503, "Analysis could not be updated. Try again.") from None


@app.put("/api/holdings")
def holdings(body: HoldingsEdit, user: User):
    return store.set_holdings(user["id"], [p.model_dump() for p in body.positions], body.cash)


@app.post("/api/holdings/refresh")
async def refresh_holdings(body: HoldingsRefresh, user: User):
    try:
        return await valuation.refresh_holdings(user["id"], body.expected_holdings_version, body.refresh)
    except valuation.ValuationUnavailable:
        raise HTTPException(503, "Prices could not be updated. Try again.") from None


@app.post("/api/demo/reset")
def demo_reset(user: User):
    if not user["is_demo"] or user["id"] != settings.demo_user_id:
        raise HTTPException(403, "Only the demo workspace can be reset.")
    store.seed_demo(reset=True)
    return store.dashboard(user["id"])


@app.post("/api/runs", status_code=202)
def create_run(body: RunInput, user: User):
    if not body.question.strip():
        raise HTTPException(422, "Enter a question.")
    return store.create_run(user["id"], body.model_dump())


@app.get("/api/runs/{run_id}")
def run(run_id: str, user: User):
    return store.get_run(user["id"], run_id)


@app.get("/api/runs/{run_id}/events")
async def events(run_id: str, request: Request, user: User, after: int = 0):
    await asyncio.to_thread(store.get_run, user["id"], run_id)
    try:
        after = max(after, int(request.headers.get("last-event-id", "0")))
    except ValueError:
        raise HTTPException(400, "Invalid event cursor.") from None

    async def generate():
        cursor = after
        while not await request.is_disconnected():
            # Recheck the current login session during long-lived streams.
            try:
                await asyncio.to_thread(auth.current_user, request)
            except HTTPException:
                return
            batch = await asyncio.to_thread(store.get_events, user["id"], run_id, cursor)
            for event in batch:
                cursor = event["id"]
                yield f"id: {cursor}\nevent: {event['type']}\ndata: {json.dumps(event['payload'], allow_nan=False)}\n\n"
            state = await asyncio.to_thread(store.get_run, user["id"], run_id)
            if state["status"] in {"completed", "failed", "cancelled"} and len(batch) < 200:
                return
            if not batch:
                yield ": heartbeat\n\n"
            await asyncio.sleep(0.4)

    return StreamingResponse(
        generate(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@app.post("/api/runs/{run_id}/cancel")
def cancel(run_id: str, user: User):
    return store.cancel_run(user["id"], run_id)


@app.post("/api/proposals/{proposal_id}/accept")
def accept(proposal_id: str, body: AcceptInput, user: User):
    return store.accept_proposal(
        user["id"], proposal_id, body.expected_profile_version, body.expected_holdings_version
    )


@app.post("/api/uploads")
async def upload(file: UploadFile, user: User):
    content = await file.read(8 * 1024 * 1024 + 1)
    if len(content) > 8 * 1024 * 1024:
        raise HTTPException(413, "Images must be smaller than 8 MB.")
    try:
        with Image.open(io.BytesIO(content)) as image:
            if image.format not in {"PNG", "JPEG", "WEBP"} or image.width * image.height > 20_000_000:
                raise ValueError("Unsupported image.")
            image.verify()
        with Image.open(io.BytesIO(content)) as image:
            # Re-encode to strip metadata and ignore untrusted filename extensions.
            image = image.convert("RGB")
            image.thumbnail((2560, 2560))
            output = io.BytesIO()
            image.save(output, format="JPEG", quality=90)
    except (UnidentifiedImageError, ValueError, OSError, Image.DecompressionBombError):
        raise HTTPException(422, "Upload a valid PNG, JPEG or WebP image.") from None
    identifier = str(uuid.uuid4())
    name = Path(file.filename or "image").name[:150]
    path = Path(settings.data_dir) / "uploads" / f"{identifier}.jpg"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(output.getvalue())
    with store.transaction() as s:
        s.add(
            store.Upload(
                id=identifier, user_id=user["id"], filename=name, mime="image/jpeg", path=str(path.resolve())
            )
        )
    return {"id": identifier, "name": name, "url": f"/api/uploads/{identifier}", "mime_type": "image/jpeg"}


@app.get("/api/uploads/{identifier}")
def read_upload(identifier: str, user: User):
    with store.transaction() as s:
        item = s.get(store.Upload, identifier)
        if not item or item.user_id != user["id"]:
            raise HTTPException(404, "Image not found.")
        return FileResponse(
            item.path,
            media_type=item.mime,
            headers={"X-Content-Type-Options": "nosniff", "Cache-Control": "private, no-store"},
        )


@app.post("/api/transcribe")
async def transcribe(file: UploadFile, user: User):
    if not settings.openai_api_key:
        raise HTTPException(503, "Dictation requires an OpenAI API key.")
    content = await file.read(20 * 1024 * 1024 + 1)
    if not content or len(content) > 20 * 1024 * 1024:
        raise HTTPException(413, "Recording must be between 1 byte and 20 MB.")
    allowed = {"audio/webm", "audio/mp4", "audio/mpeg", "audio/wav", "audio/x-wav", "audio/ogg"}
    mime = (file.content_type or "").split(";")[0]
    if mime not in allowed:
        raise HTTPException(422, "Unsupported audio format.")
    try:
        async with AsyncOpenAI(
            api_key=settings.openai_api_key, base_url=settings.openai_base_url or None, timeout=60
        ) as client:
            transcript = await client.audio.transcriptions.create(
                model=settings.transcription_model,
                file=(Path(file.filename or "recording.webm").name, content, mime),
                language="en",
            )
    except OpenAIError:
        raise HTTPException(502, "Transcription is unavailable. Try again or type your question.") from None
    return {"text": transcript.text}


# Connection routes live separately to keep signing and credentials away from chat context.
from riskdesk.connections import router as connection_router  # noqa: E402

app.include_router(connection_router)
