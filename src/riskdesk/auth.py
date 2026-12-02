"""OIDC authorization-code + PKCE, server-side sessions and mutation CSRF protection."""

from datetime import datetime, timezone, timedelta
import base64
import hashlib
import secrets
import time
from urllib.parse import urlencode, urlsplit
import httpx
import jwt
from fastapi import APIRouter, Request, HTTPException
from fastapi.responses import RedirectResponse, JSONResponse
from riskdesk.config import settings
from riskdesk import store

router = APIRouter(prefix="/api/auth")


def secure_cookie():
    return settings.app_url.startswith("https://")


def _check_config():
    if len(settings.session_secret) < 32 or not settings.keycloak_client_secret:
        raise HTTPException(503, "Authentication is not configured.")


def _realm(public=False):
    base = settings.keycloak_public_url if public else settings.keycloak_url
    return f"{base.rstrip('/')}/realms/{settings.keycloak_realm}"


@router.get("/login")
@router.get("/register")
def login(request: Request):
    _check_config()
    state = secrets.token_urlsafe(32)
    verifier = secrets.token_urlsafe(48)
    nonce = secrets.token_urlsafe(32)
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
    payload = {
        "state": state,
        "verifier": verifier,
        "nonce": nonce,
        "aud": "riskdesk-oidc",
        "exp": datetime.now(timezone.utc) + timedelta(minutes=10),
    }
    query = {
        "client_id": settings.keycloak_client_id,
        "redirect_uri": settings.app_url + "/api/auth/callback",
        "response_type": "code",
        "scope": "openid profile email",
        "state": state,
        "nonce": nonce,
        "code_challenge": challenge,
        "code_challenge_method": "S256",
        "prompt": "login",
    }
    action = "registrations" if request.url.path.endswith("/register") else "auth"
    response = RedirectResponse(_realm(True) + "/protocol/openid-connect/" + action + "?" + urlencode(query))
    response.set_cookie(
        "riskdesk_oidc",
        jwt.encode(payload, settings.session_secret, algorithm="HS256"),
        max_age=600,
        httponly=True,
        secure=secure_cookie(),
        samesite="lax",
        path="/api/auth",
    )
    return response


@router.get("/callback")
async def callback(request: Request, code: str = "", state: str = ""):
    _check_config()
    try:
        flow = jwt.decode(
            request.cookies.get("riskdesk_oidc", ""),
            settings.session_secret,
            algorithms=["HS256"],
            audience="riskdesk-oidc",
        )
        if not code or not secrets.compare_digest(state, flow["state"]):
            raise ValueError("Invalid sign-in state.")
        async with httpx.AsyncClient(timeout=20) as client:
            token_response = await client.post(
                _realm() + "/protocol/openid-connect/token",
                data={
                    "grant_type": "authorization_code",
                    "client_id": settings.keycloak_client_id,
                    "client_secret": settings.keycloak_client_secret,
                    "redirect_uri": settings.app_url + "/api/auth/callback",
                    "code": code,
                    "code_verifier": flow["verifier"],
                },
            )
            token_response.raise_for_status()
            encoded = token_response.json()["id_token"]
            keys = await client.get(_realm() + "/protocol/openid-connect/certs")
            keys.raise_for_status()
        header = jwt.get_unverified_header(encoded)
        jwk = next(
            k for k in keys.json()["keys"] if k.get("kid") == header.get("kid") and k.get("use") == "sig"
        )
        claims = jwt.decode(
            encoded,
            jwt.PyJWK.from_dict(jwk).key,
            algorithms=["RS256"],
            audience=settings.keycloak_client_id,
            issuer=_realm(True),
            options={"require": ["exp", "iat", "sub", "nonce"]},
        )
        if not secrets.compare_digest(claims["nonce"], flow["nonce"]):
            raise ValueError("Invalid sign-in nonce.")
        if claims.get("azp", settings.keycloak_client_id) != settings.keycloak_client_id:
            raise ValueError("Invalid token audience.")
    except (jwt.PyJWTError, ValueError, KeyError, StopIteration, httpx.HTTPError):
        raise HTTPException(401, "Sign-in could not be verified. Please try again.") from None
    store.ensure_account(
        claims["sub"],
        claims.get("email", ""),
        claims.get("name", claims.get("preferred_username", "Investor")),
    )
    token = secrets.token_urlsafe(48)
    with store.transaction() as s:
        s.add(
            store.LoginSession(
                id=hashlib.sha256(token.encode()).hexdigest(),
                user_id=claims["sub"],
                csrf=secrets.token_urlsafe(32),
                expires=time.time() + settings.session_hours * 3600,
            )
        )
    response = RedirectResponse(settings.app_url + "/")
    response.set_cookie(
        "riskdesk_session",
        token,
        httponly=True,
        secure=secure_cookie(),
        samesite="lax",
        max_age=settings.session_hours * 3600,
        path="/",
    )
    response.delete_cookie("riskdesk_oidc", path="/api/auth")
    return response


def current_user(request: Request):
    raw = request.cookies.get("riskdesk_session", "")
    if not raw:
        raise HTTPException(401, "Sign in to continue.")
    with store.transaction() as s:
        session = s.get(store.LoginSession, hashlib.sha256(raw.encode()).hexdigest())
        if session is None or session.expires < time.time():
            raise HTTPException(401, "Your session has expired. Sign in again.")
        a = store.account(s, session.user_id)
        if request.method not in {"GET", "HEAD", "OPTIONS"}:
            supplied = request.headers.get("x-csrf-token", "")
            if not secrets.compare_digest(supplied, session.csrf):
                raise HTTPException(403, "Invalid request token. Reload and try again.")
            origin = request.headers.get("origin")
            expected = urlsplit(settings.app_url)
            if origin and origin != f"{expected.scheme}://{expected.netloc}":
                raise HTTPException(403, "Cross-origin changes are not allowed.")
        return {
            "id": a.id,
            "email": a.email,
            "name": a.name,
            "is_demo": a.is_demo,
            "csrf_token": session.csrf,
        }


@router.post("/logout")
def logout(request: Request):
    current_user(request)
    with store.transaction() as s:
        row = s.get(
            store.LoginSession, hashlib.sha256(request.cookies["riskdesk_session"].encode()).hexdigest()
        )
        if row:
            s.delete(row)
    response = JSONResponse({"status": "signed_out"})
    response.delete_cookie("riskdesk_session", path="/")
    return response
