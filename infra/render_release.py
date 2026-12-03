"""Render a GKE release from already-published immutable image digests."""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import re
from urllib.parse import urlparse


def render(args: argparse.Namespace) -> None:
    if not re.fullmatch(r"[a-z0-9-]+-docker\.pkg\.dev/[a-z0-9-]+/[a-z0-9._-]+", args.registry):
        raise ValueError("registry must be REGION-docker.pkg.dev/PROJECT/REPOSITORY")
    origin = args.origin.rstrip("/")
    url = urlparse(origin)
    if url.scheme != "https" or not url.hostname or url.path or url.query or url.fragment or url.username or url.port:
        raise ValueError("origin must be an HTTPS origin without a path or port")
    for value in [args.backend_digest, args.web_digest, args.keycloak_digest]:
        if not re.fullmatch(r"sha256:[a-f0-9]{64}", value):
            raise ValueError("Each image digest must be sha256 followed by 64 hexadecimal characters")
    destination = Path(args.output).resolve()
    if destination.exists() and any(destination.iterdir()):
        raise ValueError("Release output must be an empty/new directory; preserve prior releases")
    destination.mkdir(parents=True, exist_ok=True)
    base = Path(__file__).resolve().parent / "k8s/gke"
    config = {
        "apiVersion": "kustomize.config.k8s.io/v1beta1",
        "kind": "Kustomization",
        "namespace": "riskdesk",
        "resources": [os.path.relpath(base, destination), "ingress.json"],
        "images": [
            {"name": "riskdesk-backend", "newName": f"{args.registry}/backend", "digest": args.backend_digest},
            {"name": "riskdesk-web", "newName": f"{args.registry}/web", "digest": args.web_digest},
            {"name": "riskdesk-keycloak", "newName": f"{args.registry}/keycloak", "digest": args.keycloak_digest},
        ],
        "configMapGenerator": [{"name": "riskdesk-config", "behavior": "merge", "literals": [
            f"APP_URL={origin}", f"KEYCLOAK_PUBLIC_URL={origin}/auth", f"OPENAI_MODEL={args.model}",
        ]}],
        "patches": [{"target": {"kind": "Service", "name": "web"}, "patch": json.dumps([
            {"op": "add", "path": "/metadata/annotations", "value": {
                "cloud.google.com/neg": '{"ingress":true}',
                "cloud.google.com/backend-config": '{"default":"riskdesk-backend"}',
            }}
        ])}, {"target": {"kind": "Job", "name": "riskdesk-initialize"}, "patch": json.dumps([
            {"op": "replace", "path": "/metadata/name", "value": f"riskdesk-initialize-{args.backend_digest[7:19]}"},
        ])}],
    }
    annotations = {
        "kubernetes.io/ingress.class": "gce",
        "networking.gke.io/managed-certificates": "riskdesk-certificate",
        "networking.gke.io/v1beta1.FrontendConfig": "riskdesk-frontend",
    }
    if args.static_ip:
        if not re.fullmatch(r"[a-z][a-z0-9-]{0,62}", args.static_ip):
            raise ValueError("static-ip must be an existing GCP global address resource name")
        annotations["kubernetes.io/ingress.global-static-ip-name"] = args.static_ip
    resources = [
        {"apiVersion": "networking.gke.io/v1", "kind": "ManagedCertificate", "metadata": {"name": "riskdesk-certificate"}, "spec": {"domains": [url.hostname]}},
        {"apiVersion": "networking.gke.io/v1beta1", "kind": "FrontendConfig", "metadata": {"name": "riskdesk-frontend"}, "spec": {"redirectToHttps": {"enabled": True, "responseCodeName": "MOVED_PERMANENTLY_DEFAULT"}}},
        {"apiVersion": "cloud.google.com/v1", "kind": "BackendConfig", "metadata": {"name": "riskdesk-backend"}, "spec": {"timeoutSec": 3600, "healthCheck": {"type": "HTTP", "requestPath": "/healthz", "port": 8080}, "connectionDraining": {"drainingTimeoutSec": 60}}},
        {"apiVersion": "networking.k8s.io/v1", "kind": "Ingress", "metadata": {"name": "riskdesk", "annotations": annotations}, "spec": {"rules": [{"host": url.hostname, "http": {"paths": [{"path": "/", "pathType": "Prefix", "backend": {"service": {"name": "web", "port": {"number": 80}}}}]}}]}},
    ]
    (destination / "kustomization.yaml").write_text(json.dumps(config, indent=2) + "\n")
    (destination / "ingress.json").write_text(json.dumps({"apiVersion": "v1", "kind": "List", "items": resources}, indent=2) + "\n")
    print(f"Rendered {destination}; no cloud resources were created.")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--registry", required=True)
    parser.add_argument("--backend-digest", required=True)
    parser.add_argument("--web-digest", required=True)
    parser.add_argument("--keycloak-digest", required=True)
    parser.add_argument("--origin", required=True)
    parser.add_argument("--model", default="gpt-4.1-mini")
    parser.add_argument("--static-ip")
    parser.add_argument("--output", required=True)
    render(parser.parse_args())


if __name__ == "__main__":
    main()
