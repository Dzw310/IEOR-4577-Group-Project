"""Read-only OKX import. Signing secrets never enter model or event payloads."""

import base64
import hashlib
import hmac
import json
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
from urllib.parse import urlencode
import httpx
from cryptography.fernet import Fernet, InvalidToken
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, Field
from typing import Annotated, Literal
from riskdesk import store
from riskdesk.auth import current_user
from riskdesk.config import settings
from riskdesk.profiles import asset_catalog

router = APIRouter(prefix="/api/connections/okx")
User = Annotated[dict, Depends(current_user)]
DOMAINS = {"global": "https://openapi.okx.com", "us": "https://us.okx.com", "eea": "https://eea.okx.com"}


class Credentials(BaseModel):
    model_config = ConfigDict(extra="forbid")
    api_key: str = Field(min_length=5, max_length=256)
    secret_key: str = Field(min_length=5, max_length=256)
    passphrase: str = Field(min_length=1, max_length=256)
    region: Literal["global", "us", "eea"] = "global"


def cipher():
    if len(settings.session_secret) < 32:
        raise HTTPException(503, "Connection encryption is not configured.")
    key = hashlib.sha256(("riskdesk-connections-v1:" + settings.session_secret).encode()).digest()
    return Fernet(base64.urlsafe_b64encode(key))


async def okx_get(client, credentials, path, params=None):
    target = path + ("?" + urlencode(params) if params else "")
    timestamp = datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")
    signature = base64.b64encode(
        hmac.new(
            credentials["secret_key"].encode(), (timestamp + "GET" + target).encode(), hashlib.sha256
        ).digest()
    ).decode()
    response = await client.get(
        DOMAINS[credentials["region"]] + target,
        headers={
            "OK-ACCESS-KEY": credentials["api_key"],
            "OK-ACCESS-SIGN": signature,
            "OK-ACCESS-TIMESTAMP": timestamp,
            "OK-ACCESS-PASSPHRASE": credentials["passphrase"],
        },
    )
    response.raise_for_status()
    data = response.json()
    if data.get("code") != "0":
        raise ValueError("OKX rejected this read request. Check region and read-only key permissions.")
    return data.get("data", [])


def decimal(value):
    try:
        number = Decimal(str(value or "0"))
    except InvalidOperation:
        raise ValueError("OKX returned an invalid balance.") from None
    if not number.is_finite():
        raise ValueError("OKX returned an invalid balance.")
    return number


@router.post("")
def connect(body: Credentials, user: User):
    if user["is_demo"]:
        raise HTTPException(403, "Use your personal account for a real OKX connection.")
    encrypted = cipher().encrypt(json.dumps(body.model_dump()).encode()).decode()
    identifier = "okx-" + user["id"]
    with store.transaction() as s:
        store.account(s, user["id"], True)
        item = s.get(store.Connection, identifier)
        if item is None:
            item = store.Connection(id=identifier, user_id=user["id"], provider="OKX")
            s.add(item)
        item.region = body.region
        item.encrypted = encrypted
        item.status = "configured"
    return {"provider": "OKX", "status": "configured", "region": body.region}


async def history(client, credentials, path, params):
    rows = []
    exhausted = False
    for _ in range(5):
        page = await okx_get(client, credentials, path, {**params, "limit": "100"})
        rows.extend(page)
        if len(page) < 100:
            exhausted = True
            break
        params = {**params, "after": page[-1].get("billId", page[-1].get("tradeId", ""))}
        if not params["after"]:
            break
    return rows, exhausted


@router.post("/sync")
async def sync(user: User):
    if user["is_demo"]:
        raise HTTPException(403, "Demo holdings do not use a real OKX account.")
    with store.transaction() as s:
        connection = s.get(store.Connection, "okx-" + user["id"])
        if not connection:
            raise HTTPException(404, "Configure an OKX connection first.")
        try:
            credentials = json.loads(cipher().decrypt(connection.encrypted.encode()))
        except (InvalidToken, ValueError):
            raise HTTPException(503, "Reconfigure the connection after the encryption key changed.") from None
        expected_credentials = connection.encrypted
        expected_holdings_version = store.account(s, user["id"]).holdings_version
    try:
        async with httpx.AsyncClient(timeout=20, follow_redirects=False) as client:
            config = await okx_get(client, credentials, "/api/v5/account/config")
            permission = config[0].get("perm", "") if config else ""
            if any(p.strip().lower() in {"trade", "withdraw"} for p in permission.split(",")):
                raise ValueError("Use an OKX key with Read permission only.")
            balances = await okx_get(client, credentials, "/api/v5/account/balance")
            funding = await okx_get(client, credentials, "/api/v5/asset/balances")
            positions = await okx_get(client, credentials, "/api/v5/account/positions")
            if any(decimal(p.get("pos")) != 0 for p in positions):
                raise ValueError("Leveraged or derivative positions are outside this spot-only import.")
            fills, fills_complete = await history(
                client, credentials, "/api/v5/trade/fills-history", {"instType": "SPOT"}
            )
            bills, bills_complete = await history(client, credentials, "/api/v5/account/bills-archive", {})
    except httpx.HTTPError:
        raise HTTPException(502, "OKX is unavailable. Check the connection region and try again.") from None
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from None
    totals = {}
    details = [d for b in balances for d in b.get("details", [])]
    for record in details:
        if any(decimal(record.get(k)) != 0 for k in ("liab", "uplLiab", "crossLiab", "isoLiab")):
            raise HTTPException(422, "Borrowed assets are outside this spot-only import.")
        amount = decimal(record.get("cashBal"))
        if amount < 0:
            raise HTTPException(422, "Negative spot balances require manual review.")
        totals[record["ccy"]] = totals.get(record["ccy"], Decimal(0)) + amount
    for record in funding:
        amount = decimal(record.get("bal"))
        if amount < 0:
            raise HTTPException(422, "Negative funding balance.")
        totals[record["ccy"]] = totals.get(record["ccy"], Decimal(0)) + amount
    supported = {"BTC": "BTC-USD", "ETH": "ETH-USD", "SOL": "SOL-USD"}
    excluded = sorted(c for c, v in totals.items() if v > 0 and c not in {*supported, "USD"})
    catalog = {a["symbol"]: a for a in asset_catalog()}
    moment = store.now_iso()
    with store.transaction() as s:
        a = store.account(s, user["id"], True)
        connection = s.get(store.Connection, "okx-" + user["id"])
        if connection.encrypted != expected_credentials or a.holdings_version != expected_holdings_version:
            raise HTTPException(409, "Holdings or connection changed during import. Retry sync.")
        previous = connection.metadata_json or {}
        if any(p["asset_class"] == "crypto" and p["source"] != "OKX" for p in a.positions):
            raise HTTPException(409, "Remove manual cryptocurrency positions before importing OKX balances.")
        kept = [p for p in a.positions if p["source"] != "OKX"]
        for currency, symbol in supported.items():
            quantity = totals.get(currency, Decimal(0))
            if quantity > 0:
                kept.append(
                    {
                        **catalog[symbol],
                        "quantity": float(quantity),
                        "price": None,
                        "value": None,
                        "weight": None,
                        "change_pct": None,
                        "source": "OKX",
                        "data_as_of": moment,
                    }
                )
        cash = a.cash - float(previous.get("imported_usd", 0)) + float(totals.get("USD", 0))
        if cash < 0:
            raise HTTPException(409, "Cash changed since the previous import. Reconcile it before syncing.")
        a.positions = kept
        a.cash = cash
        a.holdings_version += 1
        a.artifact_ids = []
        store._retain_allocation(s, a)
        # Preserve source events, do not sum fills and bills as independent trades.
        ledger = {
            "fills": fills,
            "bills": bills,
            "source": "OKX",
            "fetched_at": moment,
            "history_complete": False,
        }
        s.add(store.Version(user_id=a.id, kind="okx_import", version=a.holdings_version, payload=ledger))
        connection = s.get(store.Connection, "okx-" + user["id"])
        connection.status = "connected"
        connection.metadata_json = {
            "synced_at": moment,
            "unsupported_assets": excluded,
            "imported_usd": float(totals.get("USD", 0)),
            "fills_count": len(fills),
            "bills_count": len(bills),
            "available_window_exhausted": fills_complete and bills_complete,
            "coverage": "partial",
            "notes": [
                "Recent API history only; not a complete lifetime ledger.",
                "Unsupported currencies are not converted to USD.",
            ],
        }
    return {
        "status": "connected",
        "holdings_version": a.holdings_version,
        "coverage": "partial",
        "unsupported_assets": excluded,
    }
