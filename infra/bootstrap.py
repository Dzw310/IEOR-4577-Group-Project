"""Generate local configuration and the dedicated demonstration identity."""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import secrets
import time
from urllib.parse import urlparse


DEMO_ID = "11111111-1111-4111-8111-111111111111"


def local_environment(destination: Path) -> None:
    """Create new private values without opening or replacing existing secrets."""
    app_password = secrets.token_urlsafe(32)
    values = {
        "APP_URL": "http://localhost:8080",
        "WEB_PORT": "8080",
        "POSTGRES_PASSWORD": secrets.token_urlsafe(32),
        "APP_DB_PASSWORD": app_password,
        "KEYCLOAK_DB_PASSWORD": secrets.token_urlsafe(32),
        "DATABASE_URL": f"postgresql+psycopg://riskdesk:{app_password}@postgres:5432/riskdesk",
        "REDIS_URL": "redis://redis:6379/0",
        "INTERNAL_TOKEN": secrets.token_urlsafe(48),
        "SESSION_SECRET": secrets.token_urlsafe(48),
        "KEYCLOAK_CLIENT_SECRET": secrets.token_urlsafe(32),
        "KEYCLOAK_ADMIN_PASSWORD": secrets.token_urlsafe(32),
        "KEYCLOAK_REALM": "riskdesk",
        "KEYCLOAK_CLIENT_ID": "riskdesk-web",
        "KEYCLOAK_URL": "http://keycloak:8080/auth",
        "KEYCLOAK_PUBLIC_URL": "http://localhost:8080/auth",
        "DEMO_USER_ID": DEMO_ID,
        "DEMO_EMAIL": "demo@portfolio.example",
        "DEMO_PASSWORD": secrets.token_urlsafe(18),
        "OPENAI_API_KEY": "",
        "OPENAI_MODEL": "gpt-4.1-mini",
        "OPENAI_BASE_URL": "",
        "DATA_DIR": "/data",
    }
    fd = os.open(destination, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "w") as file:
        file.write("# Private local configuration; never commit this file.\n")
        file.writelines(f"{key}={value}\n" for key, value in values.items())
    print(f"Created {destination}; add the school API key and allowed model there.")
    print("The demo email and generated password are in that private file.")


def required(name: str) -> str:
    value = os.environ.get(name, "")
    if not value:
        raise ValueError(f"Missing required environment setting: {name}")
    return value


def realm(destination: Path) -> None:
    app_url = required("APP_URL").rstrip("/")
    parsed = urlparse(app_url)
    if (
        parsed.scheme not in {"http", "https"}
        or not parsed.hostname
        or parsed.username is not None
        or parsed.path
        or parsed.params
        or parsed.query
        or parsed.fragment
        or any(character.isspace() for character in app_url)
    ):
        raise ValueError("APP_URL must be an HTTP(S) origin")
    realm_name = os.environ.get("KEYCLOAK_REALM", "riskdesk")
    email = os.environ.get("DEMO_EMAIL", "demo@portfolio.example")
    payload = {
        "realm": realm_name,
        "enabled": True,
        "displayName": "Risk Desk",
        "loginTheme": "riskdesk",
        "internationalizationEnabled": True,
        "supportedLocales": ["en"],
        "defaultLocale": "en",
        "registrationAllowed": True,
        "registrationEmailAsUsername": True,
        "loginWithEmailAllowed": True,
        "duplicateEmailsAllowed": False,
        "resetPasswordAllowed": False,
        "verifyEmail": False,
        "sslRequired": "external" if parsed.scheme == "https" else "none",
        "bruteForceProtected": True,
        "clients": [
            {
                "clientId": os.environ.get("KEYCLOAK_CLIENT_ID", "riskdesk-web"),
                "name": "Risk Desk Workbench",
                "enabled": True,
                "protocol": "openid-connect",
                "publicClient": False,
                "secret": required("KEYCLOAK_CLIENT_SECRET"),
                "standardFlowEnabled": True,
                "directAccessGrantsEnabled": False,
                "serviceAccountsEnabled": False,
                "redirectUris": [f"{app_url}/api/auth/callback"],
                "webOrigins": [app_url],
                "attributes": {
                    "pkce.code.challenge.method": "S256",
                    "post.logout.redirect.uris": f"{app_url}/*",
                },
                "defaultClientScopes": ["web-origins", "acr", "profile", "roles", "email"],
            }
        ],
        "users": [
            {
                "id": os.environ.get("DEMO_USER_ID", DEMO_ID),
                "username": email,
                "email": email,
                "emailVerified": True,
                "enabled": True,
                "firstName": "Alex",
                "lastName": "Morgan",
                "credentials": [{"type": "password", "value": required("DEMO_PASSWORD"), "temporary": False}],
                "requiredActions": [],
            }
        ],
    }
    destination.mkdir(parents=True, exist_ok=True)
    target = destination / f"{realm_name}-realm.json"
    target.write_text(json.dumps(payload, indent=2) + "\n")
    target.chmod(0o640)
    print("Rendered demonstration realm; credentials were not printed.")


def wait_database() -> None:
    import psycopg

    url = required("DATABASE_URL").replace("postgresql+psycopg://", "postgresql://", 1)
    deadline = time.monotonic() + 180
    while True:
        try:
            with psycopg.connect(url, connect_timeout=3) as conn:
                conn.execute("SELECT 1")
            print("Database is ready.")
            return
        except psycopg.OperationalError:
            if time.monotonic() >= deadline:
                raise RuntimeError("Database readiness timed out") from None
            time.sleep(2)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["env", "realm", "wait-db"])
    parser.add_argument("path", nargs="?")
    args = parser.parse_args()
    if args.action == "env":
        local_environment(Path(args.path or ".env.local"))
    elif args.action == "realm":
        realm(Path(args.path or "/realm"))
    else:
        wait_database()


if __name__ == "__main__":
    main()
