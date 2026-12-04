"""Authoritative application state and leased jobs. Redis is never the source of truth."""

from contextlib import contextmanager
from copy import deepcopy
from datetime import datetime, timezone
from decimal import Decimal
import hashlib
import json
import math
import secrets
import time
import uuid
from sqlalchemy import create_engine, Column, String, Integer, Float, Boolean, JSON, select, or_, delete
from sqlalchemy.orm import DeclarativeBase, Session
from riskdesk.config import settings
from riskdesk.profiles import profile_envelope, validate_answers, asset_catalog

DEFAULT_WIDGETS = ["performance", "allocation", "scenario", "risk", "holdings"]


def now_iso():
    return datetime.now(timezone.utc).isoformat()


class Base(DeclarativeBase):
    pass


class Account(Base):
    __tablename__ = "accounts"
    id = Column(String, primary_key=True)
    email = Column(String, nullable=False)
    name = Column(String, nullable=False)
    is_demo = Column(Boolean, default=False)
    generation = Column(Integer, default=0)
    profile_version = Column(Integer, default=0)
    answers = Column(JSON, default=dict)
    holdings_version = Column(Integer, default=0)
    positions = Column(JSON, default=list)
    cash = Column(Float, default=0)
    ledger = Column(JSON, default=list)
    portfolio_version = Column(Integer, default=0)
    target = Column(JSON, nullable=True)
    proposal_id = Column(String, nullable=True)
    widget_order = Column(JSON, default=lambda: list(DEFAULT_WIDGETS))
    artifact_ids = Column(JSON, default=list)
    updated_at = Column(String, default=now_iso)


class Version(Base):
    __tablename__ = "account_versions"
    id = Column(String, primary_key=True, default=lambda: str(uuid.uuid4()))
    user_id = Column(String, index=True)
    kind = Column(String)
    version = Column(Integer)
    payload = Column(JSON)
    created_at = Column(String, default=now_iso)


class Run(Base):
    __tablename__ = "runs"
    id = Column(String, primary_key=True)
    user_id = Column(String, index=True)
    status = Column(String, index=True, default="queued")
    envelope = Column(JSON)
    generation = Column(Integer)
    lease_token = Column(String, nullable=True)
    lease_until = Column(Float, default=0, index=True)
    attempts = Column(Integer, default=0)
    checkpoint = Column(JSON, default=dict)
    result = Column(JSON, nullable=True)
    error = Column(String, nullable=True)
    created_at = Column(Float, default=time.time, index=True)


class Event(Base):
    __tablename__ = "run_events"
    id = Column(Integer, primary_key=True, autoincrement=True)
    run_id = Column(String, index=True)
    type = Column(String)
    payload = Column(JSON)
    created_at = Column(String, default=now_iso)


class Artifact(Base):
    __tablename__ = "artifacts"
    id = Column(String, primary_key=True)
    user_id = Column(String, index=True)
    payload = Column(JSON)


class Proposal(Base):
    __tablename__ = "proposals"
    id = Column(String, primary_key=True)
    user_id = Column(String, index=True)
    generation = Column(Integer)
    payload = Column(JSON)


class Message(Base):
    __tablename__ = "messages"
    id = Column(String, primary_key=True, default=lambda: str(uuid.uuid4()))
    user_id = Column(String, index=True)
    payload = Column(JSON)
    created_at = Column(Float, default=time.time)


class LoginSession(Base):
    __tablename__ = "login_sessions"
    id = Column(String, primary_key=True)
    user_id = Column(String, index=True)
    csrf = Column(String)
    expires = Column(Float, index=True)


class Upload(Base):
    __tablename__ = "uploads"
    id = Column(String, primary_key=True)
    user_id = Column(String, index=True)
    filename = Column(String)
    mime = Column(String)
    path = Column(String)


class Connection(Base):
    __tablename__ = "connections"
    id = Column(String, primary_key=True)
    user_id = Column(String, index=True)
    provider = Column(String)
    region = Column(String)
    encrypted = Column(String)
    status = Column(String, default="configured")
    metadata_json = Column(JSON, default=dict)


_engine = None


def engine():
    global _engine
    if _engine is None:
        options = {"pool_pre_ping": True}
        if settings.database_url.startswith("sqlite"):
            options["connect_args"] = {"check_same_thread": False}
        _engine = create_engine(settings.database_url, **options)
    return _engine


def reset_engine():
    global _engine
    if _engine is not None:
        _engine.dispose()
    _engine = None


@contextmanager
def transaction():
    with Session(engine(), expire_on_commit=False) as session:
        with session.begin():
            yield session


def migrate():
    Base.metadata.create_all(engine())


def account(session, user_id, lock=False):
    query = select(Account).where(Account.id == user_id)
    if lock:
        query = query.with_for_update().execution_options(populate_existing=True)
    value = session.scalar(query)
    if value is None:
        raise KeyError("Account not found.")
    return value


def ensure_account(user_id, email, name):
    with transaction() as s:
        a = s.get(Account, user_id)
        if a is None:
            s.add(Account(id=user_id, email=email, name=name, is_demo=False))


def _profile(a):
    return profile_envelope(a.answers, a.profile_version, a.updated_at)


def get_profile(user_id):
    with transaction() as s:
        return _profile(account(s, user_id))


def update_profile(user_id, expected_version, answers):
    with transaction() as s:
        a = account(s, user_id, True)
        if a.profile_version != expected_version:
            raise ValueError("Profile changed. Reload before saving.")
        merged = validate_answers({**a.answers, **answers})
        a.answers = merged
        a.profile_version += 1
        a.updated_at = now_iso()
        s.add(Version(user_id=user_id, kind="profile", version=a.profile_version, payload=_profile(a)))
        _retain_allocation(s, a)
        return _profile(a)


def save_layout(user_id, order):
    if (
        not order
        or len(order) > len(DEFAULT_WIDGETS)
        or len(set(order)) != len(order)
        or set(order) - set(DEFAULT_WIDGETS)
    ):
        raise ValueError("Layout must contain unique supported widgets.")
    order = list(order) + [name for name in DEFAULT_WIDGETS if name not in order]
    with transaction() as s:
        account(s, user_id, True).widget_order = list(order)
    return {"widget_order": order}


def set_holdings(user_id, positions, cash, source="Manual", ledger=None):
    catalog = {a["symbol"]: a for a in asset_catalog()}
    if not math.isfinite(cash) or cash < 0 or len(positions) > 100:
        raise ValueError("Holdings require nonnegative finite cash and at most 100 positions.")
    normalized = []
    seen = set()
    for p in positions:
        symbol = p["symbol"].upper()
        quantity = p["quantity"]
        if symbol not in catalog or symbol in seen or not math.isfinite(quantity) or quantity < 0:
            raise ValueError("Unsupported, duplicate or invalid holding.")
        seen.add(symbol)
        if quantity:
            normalized.append(
                {
                    **catalog[symbol],
                    "quantity": quantity,
                    "price": None,
                    "value": None,
                    "weight": None,
                    "change_pct": None,
                    "source": source,
                    "data_as_of": None,
                }
            )
    with transaction() as s:
        a = account(s, user_id, True)
        a.positions = normalized
        a.cash = float(cash)
        a.holdings_version += 1
        a.artifact_ids = []  # Old artifacts remain immutable, but aren't current holdings charts.
        a.ledger = ledger or []
        s.add(
            Version(
                user_id=user_id,
                kind="holdings",
                version=a.holdings_version,
                payload={"positions": normalized, "cash": cash, "ledger": a.ledger, "source": source},
            )
        )
        _retain_allocation(s, a)
    return {"holdings_version": a.holdings_version}


def _message(s, uid, role, content, **extras):
    mid = str(uuid.uuid4())
    payload = {"id": mid, "role": role, "content": content, "created_at": now_iso(), **extras}
    s.add(Message(id=mid, user_id=uid, payload=payload))


def _event(s, run_id, event_type, payload):
    e = Event(run_id=run_id, type=event_type, payload=payload)
    s.add(e)
    s.flush()
    return e.id


def _portfolio(a, s):
    proposal = s.get(Proposal, a.proposal_id) if a.proposal_id else None
    current_proposal = (
        proposal.payload
        if proposal
        and proposal.user_id == a.id
        and proposal.generation == a.generation
        and proposal.payload.get("profile_version") == a.profile_version
        and proposal.payload.get("holdings_version") == a.holdings_version
        else None
    )
    return {
        "revision": a.generation,
        "profile": _profile(a),
        "holdings": deepcopy(a.positions),
        "cash": a.cash,
        "holdings_version": a.holdings_version,
        "portfolio_version": a.portfolio_version,
        "target": deepcopy(a.target),
        "proposal": deepcopy(current_proposal),
    }


def get_user_portfolio(user_id):
    with transaction() as s:
        return _portfolio(account(s, user_id), s)


def _allocation_artifact(a):
    from riskdesk.notices import invested_allocation

    weights = (a.target or {}).get("weights", {})
    actual = invested_allocation(a.positions)
    rows = [
        {
            "symbol": p["symbol"],
            "actual": actual.get(p["symbol"], 0) if actual is not None else None,
            **({"target": weights.get(p["symbol"], 0)} if a.target else {}),
        }
        for p in a.positions
    ]
    for symbol, weight in weights.items():
        if symbol not in {p["symbol"] for p in a.positions}:
            rows.append({"symbol": symbol, "actual": 0 if actual is not None else None, "target": weight})
    fingerprint = hashlib.sha256(
        json.dumps(
            [
                "invested-allocation-v2",
                a.id,
                a.holdings_version,
                a.portfolio_version,
                a.profile_version,
                a.generation,
                rows,
                [p.get("data_as_of") for p in a.positions],
            ],
            sort_keys=True,
        ).encode()
    ).hexdigest()[:24]
    return {
        "id": f"allocation-{fingerprint}",
        "widget_id": "allocation",
        "title": "Invested allocation",
        "kind": "allocation",
        "portfolio_state": "actual",
        "analysis_kind": "valuation",
        "snapshot_id": f"holdings-{a.id}-{a.holdings_version}",
        "run_id": None,
        "revision": a.generation,
        "profile_version": a.profile_version,
        "portfolio_version": a.portfolio_version,
        "unit": "Invested weight",
        "currency": "USD",
        "data_as_of": next((p["data_as_of"] for p in a.positions if p["data_as_of"]), None),
        "source": "Demo" if a.is_demo else "Holdings",
        "status": "partial" if actual is None and (a.positions or weights) else "ready",
        "method": {
            "name": "Invested allocation comparison",
            "version": "2",
            "assumptions": ["Invested assets only; cash excluded", "Actual and target use the same invested-asset basis"],
        },
        "data": {"rows": rows},
    }


def _retain_allocation(s, a):
    artifact = _allocation_artifact(a)
    if s.get(Artifact, artifact["id"]) is None:
        s.add(Artifact(id=artifact["id"], user_id=a.id, payload=artifact))


def dashboard(user_id):
    from riskdesk.notices import portfolio_notices

    with transaction() as s:
        a = account(s, user_id)
        artifacts = [
            x.payload
            for x in s.scalars(
                select(Artifact).where(Artifact.user_id == user_id, Artifact.id.in_(a.artifact_ids or []))
            )
        ]
        if a.positions or a.target:
            artifacts = [x for x in artifacts if x["widget_id"] != "allocation"] + [_allocation_artifact(a)]
        proposal = s.get(Proposal, a.proposal_id) if a.proposal_id else None
        messages = list(
            s.scalars(
                select(Message)
                .where(Message.user_id == user_id)
                .order_by(Message.created_at.desc())
                .limit(60)
            )
        )
        active = s.scalar(
            select(Run)
            .where(Run.user_id == user_id, Run.status.in_(["queued", "running"]))
            .order_by(Run.created_at.desc())
        )
        complete = all(p.get("value") is not None for p in a.positions)
        total = a.cash + sum(p.get("value") or 0 for p in a.positions) if complete else None
        connections = [
            {"provider": c.provider, "status": c.status, "region": c.region, **c.metadata_json}
            for c in s.scalars(select(Connection).where(Connection.user_id == user_id))
        ]
        last_review = s.scalar(
            select(Run.created_at)
            .where(
                Run.user_id == user_id,
                Run.status == "completed",
                Run.generation == a.generation,
                Run.result["valuation"]["snapshot_id"].as_string().is_not(None),
            )
            .order_by(Run.created_at.desc())
            .limit(1)
        )
        notices = portfolio_notices(
            profile=_profile(a),
            holdings=a.positions,
            cash=a.cash,
            target=a.target,
            anchor=a.updated_at,
            last_review_at=datetime.fromtimestamp(last_review, timezone.utc) if last_review else None,
        )
        return {
            "user": {"name": a.name, "email": a.email, "is_demo": a.is_demo},
            "profile_version": a.profile_version,
            "holdings_version": a.holdings_version,
            "portfolio_version": a.portfolio_version,
            "currency": "USD",
            "cash": a.cash,
            "valuation_as_of": next((p["data_as_of"] for p in a.positions if p["data_as_of"]), None),
            "holdings": a.positions,
            "metrics": [
                {
                    "id": "value",
                    "label": "Account value",
                    "value": total,
                    "format": "currency",
                    "status": "ready" if complete else "partial",
                },
                {"id": "cash", "label": "Cash", "value": a.cash, "format": "currency", "status": "ready"},
                {
                    "id": "assets",
                    "label": "Assets",
                    "value": len(a.positions),
                    "format": "number",
                    "status": "ready",
                },
                {
                    "id": "crypto",
                    "label": "Crypto allocation",
                    "value": sum((p.get("weight") or 0) for p in a.positions if p["asset_class"] == "crypto")
                    if complete
                    else None,
                    "format": "percent",
                    "status": "ready" if complete else "partial",
                },
            ],
            "target": a.target,
            "proposal": proposal.payload if proposal else None,
            "artifacts": artifacts,
            "layout": {
                "widget_order": a.widget_order
                + [name for name in DEFAULT_WIDGETS if name not in a.widget_order]
            },
            "messages": [m.payload for m in reversed(messages)],
            "active_run_id": active.id if active else None,
            "connections": connections,
            "notices": notices,
            "capabilities": {"dictation": bool(settings.openai_api_key), "uploads": True, "okx": True},
            "coverage": {
                "status": "ready" if complete else "partial",
                "notes": [] if complete else ["Market valuation required."],
            },
        }


def read_artifact(user_id: str, artifact_id: str) -> dict:
    with transaction() as s:
        artifact = s.get(Artifact, artifact_id)
        if artifact is None or artifact.user_id != user_id:
            raise KeyError(artifact_id)
        return artifact.payload


def create_run(user_id, payload):
    with transaction() as s:
        a = account(s, user_id, True)
        active = s.scalar(select(Run).where(Run.user_id == user_id, Run.status.in_(["queued", "running"])))
        if active:
            raise ValueError("An analysis is already running. Stop it or wait for completion.")
        refs = payload.get("context_refs", [])
        resolved = []
        attachment_ids = list(dict.fromkeys(payload.get("attachment_ids", [])))
        remote_images = []
        for ref in refs:
            kind = ref.get("kind")
            identifier = ref.get("id")
            if kind == "artifact":
                current = _allocation_artifact(a)
                artifact = s.get(Artifact, identifier)
                data = (
                    current
                    if identifier == current["id"]
                    else artifact.payload
                    if artifact and artifact.user_id == user_id
                    else None
                )
                if (
                    data is None
                    or (ref.get("snapshot_id") and data["snapshot_id"] != ref["snapshot_id"])
                    or (ref.get("revision") is not None and data["revision"] != ref["revision"])
                ):
                    raise ValueError("Content reference is unavailable or belongs to another snapshot.")
                resolved.append({"reference": ref, "content": data})
            elif kind == "holding":
                matches = [p for p in a.positions if p["symbol"] == identifier]
                if not matches:
                    raise ValueError("Holding reference is unavailable.")
                resolved.append({"reference": ref, "content": matches[0]})
            elif kind == "allocation":
                p = s.get(Proposal, a.proposal_id) if a.proposal_id else None
                candidates = [a.target, p.payload if p and p.user_id == user_id else None]
                data = next(
                    (
                        item
                        for item in candidates
                        if item and item["id"] == identifier and item["version"] == ref.get("revision")
                    ),
                    None,
                )
                if data is None:
                    raise ValueError("Allocation changed or is unavailable. Select it again.")
                resolved.append({"reference": ref, "content": deepcopy(data)})
            elif kind == "image":
                if ref.get("text"):
                    from riskdesk.content import is_public_image_url, markdown_image_sources

                    message = s.get(Message, identifier)
                    url = ref["text"]
                    if (not message or message.user_id != user_id or not is_public_image_url(url)
                            or url not in markdown_image_sources(message.payload["content"])):
                        raise ValueError("Image reference is unavailable.")
                    if url not in remote_images:
                        remote_images.append(url)
                    content = {"image_url": url, "message_id": identifier}
                else:
                    upload = s.get(Upload, identifier)
                    if upload is None or upload.user_id != user_id:
                        raise ValueError("Image reference is unavailable.")
                    if identifier not in attachment_ids:
                        attachment_ids.append(identifier)
                    content = {"image_id": upload.id, "mime_type": upload.mime}
                resolved.append({"reference": ref, "content": content})
            elif kind == "selection":
                from riskdesk.content import contains_visible_selection

                message = s.get(Message, identifier)
                selected = ref.get("text") or ""
                if (
                    not message
                    or message.user_id != user_id
                    or not selected
                    or not (
                        selected in message.payload["content"]
                        or contains_visible_selection(message.payload["content"], selected)
                    )
                ):
                    raise ValueError("Selected text is not available in your conversation.")
                resolved.append(
                    {
                        "reference": ref,
                        "content": {
                            "selected_text": selected,
                            "message_id": identifier,
                            "message": message.payload["content"],
                            "source_role": message.payload["role"],
                        },
                    }
                )
            elif kind == "metric":
                complete = all(p.get("value") is not None for p in a.positions)
                metrics = {
                    "cash": a.cash,
                    "assets": len(a.positions),
                    "value": a.cash + sum(p.get("value") or 0 for p in a.positions) if complete else None,
                    "crypto": sum(p.get("weight") or 0 for p in a.positions if p["asset_class"] == "crypto")
                    if complete
                    else None,
                }
                if identifier not in metrics:
                    raise ValueError("Metric reference is unavailable.")
                resolved.append(
                    {
                        "reference": ref,
                        "content": {
                            "id": identifier,
                            "value": metrics[identifier],
                            "holdings_version": a.holdings_version,
                        },
                    }
                )
            else:
                raise ValueError("Unsupported context reference.")
        attachments = []
        if len(attachment_ids) + len(remote_images) > 4:
            raise ValueError("At most four images may be analyzed together.")
        for identifier in attachment_ids:
            upload = s.get(Upload, identifier)
            if upload is None or upload.user_id != user_id:
                raise ValueError("Attachment unavailable.")
            attachments.append({"id": upload.id, "path": upload.path, "mime_type": upload.mime})
        attachments.extend({"remote_url": url} for url in remote_images)
        history = list(
            s.scalars(
                select(Message)
                .where(Message.user_id == user_id)
                .order_by(Message.created_at.desc())
                .limit(12)
            )
        )
        envelope = {
            **_portfolio(a, s),
            "question": payload["question"],
            "intent": payload.get("intent", "auto"),
            "context_refs": resolved,
            "attachments": attachments,
            "revision": a.generation,
            "history": [m.payload for m in reversed(history)],
        }
        rid = str(uuid.uuid4())
        s.add(Run(id=rid, user_id=user_id, envelope=envelope, generation=a.generation))
        _message(
            s,
            user_id,
            "user",
            payload["question"],
            context_refs=refs,
            attachment_ids=attachment_ids,
        )
        return {"run_id": rid, "status": "queued"}


class LeaseLost(RuntimeError):
    pass


def _leased(s, run_id, token):
    owner = s.scalar(select(Run.user_id).where(Run.id == run_id))
    if owner is None:
        raise LeaseLost("Analysis is unavailable.")
    # All mutations involving both records acquire Account before Run.
    a = account(s, owner, True)
    r = s.scalar(
        select(Run).where(Run.id == run_id).with_for_update().execution_options(populate_existing=True)
    )
    if not r or r.status != "running" or r.lease_token != token or r.lease_until < time.time():
        raise LeaseLost("Analysis was cancelled or its execution lease expired.")
    if a.generation != r.generation:
        raise LeaseLost("Demo workspace was reset.")
    return r


def claim_run(worker_id):
    with transaction() as s:
        q = (
            select(Run)
            .where(or_(Run.status == "queued", (Run.status == "running") & (Run.lease_until < time.time())))
            .order_by(Run.created_at)
            .with_for_update(skip_locked=True)
        )
        r = s.scalar(q.limit(1))
        if r is None:
            return None
        if r.attempts >= settings.max_run_attempts:
            r.status = "failed"
            r.error = "Analysis exceeded the retry budget."
            _event(s, r.id, "run_failed", {"error": r.error})
            return None
        r.status = "running"
        r.attempts += 1
        r.lease_token = secrets.token_urlsafe(24)
        r.lease_until = time.time() + settings.lease_seconds
        _event(s, r.id, "run_started", {"run_id": r.id, "attempt": r.attempts})
        return {
            **deepcopy(r.envelope),
            "id": r.id,
            "user_id": r.user_id,
            "lease_token": r.lease_token,
            "checkpoint": deepcopy(r.checkpoint or {}),
            "worker_id": worker_id,
        }


def append_event(run_id, event_type, payload, lease_token=None):
    with transaction() as s:
        if lease_token is not None:
            _leased(s, run_id, lease_token)
        return _event(s, run_id, event_type, payload)


def heartbeat(run_id, lease_token):
    try:
        with transaction() as s:
            _leased(s, run_id, lease_token).lease_until = time.time() + settings.lease_seconds
        return True
    except LeaseLost:
        return False


def is_cancelled(run_id, lease_token):
    try:
        with transaction() as s:
            _leased(s, run_id, lease_token)
        return False
    except LeaseLost:
        return True


def checkpoint_run(run_id, lease_token, checkpoint):
    with transaction() as s:
        _leased(s, run_id, lease_token).checkpoint = deepcopy(checkpoint)


def complete_run(run_id, lease_token, result):
    from riskdesk.quant import validate_weights

    # Reject NaN and malformed output before persistence/SSE.
    json.dumps(result, allow_nan=False)
    with transaction() as s:
        r = _leased(s, run_id, lease_token)
        a = account(s, r.user_id, True)
        artifacts = result.get("artifacts", [])
        current = dict()
        for identifier in a.artifact_ids or []:
            old = s.get(Artifact, identifier)
            if old:
                current[(old.payload["widget_id"], old.payload["portfolio_state"])] = identifier
        for artifact in artifacts:
            if (
                artifact.get("run_id") != run_id
                or artifact.get("profile_version") != r.envelope["profile"]["version"]
                or artifact.get("revision") != r.envelope["revision"]
            ):
                raise ValueError("Artifact input versions do not match this run.")
            old = s.get(Artifact, artifact["id"])
            if old and (old.user_id != r.user_id or old.payload != artifact):
                raise ValueError("Artifact identifier collision.")
            if old is None:
                s.add(Artifact(id=artifact["id"], user_id=r.user_id, payload=artifact))
            current[(artifact["widget_id"], artifact["portfolio_state"])] = artifact["id"]
            _event(s, run_id, "artifact_ready", {"artifact": artifact})
        versions_current = (
            a.holdings_version == r.envelope["holdings_version"]
            and a.profile_version == r.envelope["profile"]["version"]
        )
        if versions_current:
            a.artifact_ids = list(current.values())
        valuation = result.get("valuation")
        if valuation and a.holdings_version == r.envelope["holdings_version"]:
            positions = deepcopy(a.positions)
            for position in positions:
                price = valuation.get("prices", {}).get(position["symbol"])
                if isinstance(price, (float, int)) and math.isfinite(price) and price > 0:
                    position.update(
                        price=float(price),
                        value=position["quantity"] * price,
                        data_as_of=valuation.get("prices_as_of", {}).get(position["symbol"])
                        or valuation["data_as_of"],
                        valuation_source=valuation["source"],
                    )
            total = a.cash + sum(p.get("value") or 0 for p in positions)
            for position in positions:
                position["weight"] = (
                    (position["value"] / total) if position.get("value") is not None and total else None
                )
            a.positions = positions
            _retain_allocation(s, a)
        proposal = result.get("proposal")
        if proposal:
            weights = validate_weights(proposal["weights"], r.envelope["profile"])
            pid = str(uuid.uuid4())
            value = {
                **proposal,
                "id": pid,
                "state": "proposal",
                "version": a.portfolio_version + 1,
                "weights": weights,
                "profile_version": r.envelope["profile"]["version"],
                "holdings_version": r.envelope["holdings_version"],
                "source_run_id": run_id,
            }
            s.add(Proposal(id=pid, user_id=r.user_id, generation=a.generation, payload=value))
            a.proposal_id = pid
            _event(s, run_id, "proposal_ready", {"proposal": value})
        content = result.get("content", "")
        if content:
            _message(s, r.user_id, "assistant", content)
        r.result = deepcopy(result)
        r.status = "completed"
        r.lease_until = 0
        if result.get("suggestion"):
            _event(s, run_id, "suggestion", {"text": result["suggestion"]})
        _event(s, run_id, "run_completed", {"run_id": run_id})


def fail_run(run_id, lease_token, error):
    with transaction() as s:
        r = _leased(s, run_id, lease_token)
        r.status = "failed"
        r.error = error[:1000]
        r.lease_until = 0
        _event(s, run_id, "run_failed", {"error": r.error})


def get_run(user_id, run_id):
    with transaction() as s:
        r = s.get(Run, run_id)
        if not r or r.user_id != user_id:
            raise KeyError("Analysis not found.")
        return {"id": r.id, "status": r.status, "result": r.result, "error": r.error}


def get_events(user_id, run_id, after=0):
    get_run(user_id, run_id)
    with transaction() as s:
        return [
            {"id": e.id, "type": e.type, "payload": e.payload}
            for e in s.scalars(
                select(Event).where(Event.run_id == run_id, Event.id > after).order_by(Event.id).limit(200)
            )
        ]


def cancel_run(user_id, run_id):
    with transaction() as s:
        r = s.scalar(select(Run).where(Run.id == run_id, Run.user_id == user_id).with_for_update())
        if r is None:
            raise KeyError("Analysis not found.")
        if r.status in {"queued", "running"}:
            r.status = "cancelled"
            r.lease_token = None
            r.lease_until = 0
            _event(s, run_id, "run_cancelled", {"run_id": run_id})
        return {"status": r.status}


def accept_proposal(user_id, proposal_id, expected_profile_version, expected_holdings_version):
    with transaction() as s:
        a = account(s, user_id, True)
        p = s.get(Proposal, proposal_id)
        if p is None or p.user_id != user_id:
            raise KeyError("Proposal not found.")
        if (
            a.profile_version != expected_profile_version
            or a.holdings_version != expected_holdings_version
            or p.payload["profile_version"] != a.profile_version
            or p.payload["holdings_version"] != a.holdings_version
            or p.generation != a.generation
            or a.proposal_id != p.id
        ):
            raise ValueError("This proposal is out of date. Generate a new proposal.")
        a.portfolio_version += 1
        a.target = {**p.payload, "state": "target", "version": a.portfolio_version}
        a.proposal_id = None
        retained = []
        accepted = []
        for identifier in a.artifact_ids or []:
            artifact = s.get(Artifact, identifier)
            if artifact is None:
                continue
            if artifact.payload["portfolio_state"] not in {"target", "proposal"}:
                retained.append(identifier)
            if artifact.payload["portfolio_state"] == "proposal" and artifact.payload[
                "run_id"
            ] == p.payload.get("source_run_id"):
                new_id = f"{identifier}:target:{a.portfolio_version}"
                cloned = {
                    **artifact.payload,
                    "id": new_id,
                    "portfolio_state": "target",
                    "portfolio_version": a.portfolio_version,
                }
                s.add(Artifact(id=new_id, user_id=user_id, payload=cloned))
                accepted.append(new_id)
        a.artifact_ids = retained + accepted
        s.add(Version(user_id=user_id, kind="target", version=a.portfolio_version, payload=a.target))
        _retain_allocation(s, a)
        return a.target


def seed_demo(reset=False):
    uid = settings.demo_user_id
    catalog = {a["symbol"]: a for a in asset_catalog()}
    trades = [
        ("AAPL", "60", "225"),
        ("MSFT", "40", "410"),
        ("NVDA", "80", "150"),
        ("JNJ", "60", "155"),
        ("JPM", "45", "210"),
        ("SPY", "30", "550"),
        ("BTC-USD", ".035", "90000"),
    ]
    with transaction() as s:
        a = s.scalar(
            select(Account)
            .where(Account.id == uid)
            .with_for_update()
            .execution_options(populate_existing=True)
        )
        if a is not None and not reset:
            return
        if a is None:
            a = Account(id=uid, email=settings.demo_email, name="Alex Morgan", is_demo=True, generation=0)
            s.add(a)
            s.flush()
        if not a.is_demo:
            raise ValueError("The demo identity belongs to a non-demo account.")
        for r in s.scalars(
            select(Run).where(Run.user_id == uid, Run.status.in_(["queued", "running"])).with_for_update()
        ):
            r.status = "cancelled"
            r.lease_token = None
            r.lease_until = 0
            _event(s, r.id, "run_cancelled", {"run_id": r.id})
        a.generation += 1
        a.profile_version += 1
        a.holdings_version += 1
        a.portfolio_version += 1
        answers = {
            "goal": "growth",
            "horizon": "5_10",
            "planned_amount": 100000,
            "contributions": 500,
            "cash_reserves": "over_6",
            "income_stability": "stable",
            "liquidity": "none",
            "experience": "new",
            "risk_willingness": "neutral",
            "loss_response": "hold",
            "sectors": ["Information Technology", "Health Care"],
            "crypto_inclusion": True,
            "crypto_assets": ["BTC-USD", "ETH-USD"],
            "max_crypto_weight": 5,
            "exclusions": [],
            "review_cadence": "quarterly",
            "material_deviation_alerts": True,
            "deviation_threshold": 5,
        }
        a.answers = validate_answers(answers)
        cash = Decimal("100000")
        ledger = [
            {"id": "deposit-1", "type": "deposit", "amount": "100000", "date": "2026-11-20", "source": "Demo"}
        ]
        positions = []
        for symbol, q, p in trades:
            value = Decimal(q) * Decimal(p)
            cash -= value + Decimal("1")
            ledger.append(
                {
                    "id": f"buy-{symbol}",
                    "type": "buy",
                    "symbol": symbol,
                    "quantity": q,
                    "price": p,
                    "fee": "1",
                    "date": "2026-11-20",
                    "source": "Demo",
                }
            )
            positions.append(
                {
                    **catalog[symbol],
                    "quantity": float(q),
                    "price": float(p),
                    "value": float(value),
                    "change_pct": None,
                    "source": "Demo",
                    "data_as_of": "2026-11-20",
                }
            )
        total = float(cash) + sum(p["value"] for p in positions)
        for p in positions:
            p["weight"] = p["value"] / total
        a.positions = positions
        a.cash = float(cash)
        a.ledger = ledger
        a.target = {
            "id": f"demo-target-{a.generation}",
            "version": a.portfolio_version,
            "state": "target",
            "weights": {
                "AAPL": 0.15,
                "MSFT": 0.2,
                "NVDA": 0.12,
                "JNJ": 0.15,
                "JPM": 0.13,
                "SPY": 0.2,
                "BTC-USD": 0.05,
            },
            "rationale": "Seeded demo target.",
            "profile_version": a.profile_version,
            "holdings_version": a.holdings_version,
        }
        a.proposal_id = None
        a.artifact_ids = []
        a.widget_order = list(DEFAULT_WIDGETS)
        a.updated_at = now_iso()
        _retain_allocation(s, a)
        s.execute(delete(Message).where(Message.user_id == uid))
        s.add(
            Version(
                user_id=uid,
                kind="demo_seed",
                version=a.generation,
                payload={"profile": _profile(a), "ledger": ledger, "source": "demo_fixture_v1"},
            )
        )


def publish_demo_snapshot(user_id, result):
    """Publish genuinely fetched initialization artifacts without creating a model conversation."""
    json.dumps(result, allow_nan=False)
    with transaction() as s:
        a = account(s, user_id, True)
        if not a.is_demo or user_id != settings.demo_user_id:
            raise ValueError("Market initialization is limited to the demo workspace.")
        if (
            a.profile_version != result["expected_profile_version"]
            or a.holdings_version != result["expected_holdings_version"]
            or a.generation != result["expected_revision"]
        ):
            raise ValueError("Demo data changed during initialization. Retry the warm-up.")
        artifacts = result["artifacts"]
        for artifact in artifacts:
            if (
                artifact["profile_version"] != a.profile_version
                or artifact["revision"] != a.generation
                or artifact["snapshot_id"] != result["valuation"]["snapshot_id"]
            ):
                raise ValueError("Initialization artifact versions do not match.")
            old = s.get(Artifact, artifact["id"])
            if old is not None and (old.user_id != user_id or old.payload != artifact):
                raise ValueError("Artifact identifier collision.")
            if old is None:
                s.add(Artifact(id=artifact["id"], user_id=user_id, payload=artifact))
        a.artifact_ids = [artifact["id"] for artifact in artifacts]
        valuation = result["valuation"]
        positions = deepcopy(a.positions)
        for position in positions:
            price = valuation["prices"].get(position["symbol"])
            if not isinstance(price, (int, float)) or not math.isfinite(price) or price <= 0:
                raise ValueError("Incomplete initialization prices.")
            position.update(
                price=price,
                value=price * position["quantity"],
                valuation_source=valuation["source"],
                data_as_of=valuation.get("prices_as_of", {}).get(position["symbol"])
                or valuation["data_as_of"],
            )
        total = a.cash + sum(p["value"] for p in positions)
        for position in positions:
            position["weight"] = position["value"] / total
        a.positions = positions
        _retain_allocation(s, a)
        s.add(
            Version(
                user_id=user_id,
                kind="demo_market_initialization",
                version=a.generation,
                payload={"snapshot_id": valuation["snapshot_id"], "artifact_ids": a.artifact_ids},
            )
        )
