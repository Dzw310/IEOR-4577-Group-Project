"""Deployment contracts that do not need credentials, a daemon, or a cloud project."""

import importlib.util
import json
from pathlib import Path
import shutil
import stat
import subprocess
from types import SimpleNamespace

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[2]


def module(name):
    spec = importlib.util.spec_from_file_location(name, ROOT / "infra" / f"{name}.py")
    value = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(value)
    return value


def test_environment_creation_is_private_unique_and_never_overwrites(tmp_path):
    bootstrap = module("bootstrap")
    first, second = tmp_path / "first.env", tmp_path / "second.env"
    bootstrap.local_environment(first)
    original = first.read_bytes()
    bootstrap.local_environment(second)
    assert original != second.read_bytes()
    assert stat.S_IMODE(first.stat().st_mode) == 0o600
    assert "OPENAI_API_KEY=\n" in original.decode()
    with pytest.raises(FileExistsError):
        bootstrap.local_environment(first)
    assert first.read_bytes() == original


@pytest.fixture
def realm_environment(monkeypatch):
    values = {
        "APP_URL": "https://portfolio.example",
        "KEYCLOAK_CLIENT_SECRET": "fixture-client-secret",
        "DEMO_PASSWORD": "fixture-demo-password",
        "DEMO_EMAIL": "demo@example.test",
        "DEMO_USER_ID": "test-identity",
    }
    for key, value in values.items():
        monkeypatch.setenv(key, value)
    return values


def test_realm_uses_code_pkce_and_exact_demo_identity(tmp_path, realm_environment):
    module("bootstrap").realm(tmp_path)
    path = tmp_path / "riskdesk-realm.json"
    data = json.loads(path.read_text())
    client = data["clients"][0]
    assert client["redirectUris"] == ["https://portfolio.example/api/auth/callback"]
    assert client["attributes"]["pkce.code.challenge.method"] == "S256"
    assert client["standardFlowEnabled"] and not client["publicClient"]
    assert not client["directAccessGrantsEnabled"] and not client["serviceAccountsEnabled"]
    assert data["users"][0]["id"] == realm_environment["DEMO_USER_ID"]
    assert data["supportedLocales"] == ["en"]
    assert stat.S_IMODE(path.stat().st_mode) == 0o640


@pytest.mark.parametrize(
    "origin",
    [
        "ftp://portfolio.example",
        "https://portfolio.example/path",
        "https://user:pass@portfolio.example",
        "https://portfolio.example?query=value",
        "https://portfolio.example#fragment",
    ],
)
def test_realm_rejects_non_origin_app_url(tmp_path, realm_environment, monkeypatch, origin):
    monkeypatch.setenv("APP_URL", origin)
    with pytest.raises(ValueError, match="origin"):
        module("bootstrap").realm(tmp_path)
    assert not list(tmp_path.iterdir())


def release_args(path):
    return SimpleNamespace(
        registry="us-central1-docker.pkg.dev/example-project/riskdesk",
        backend_digest="sha256:" + "1" * 64,
        web_digest="sha256:" + "2" * 64,
        keycloak_digest="sha256:" + "3" * 64,
        origin="https://portfolio.example",
        model="school-enabled-model",
        static_ip=None,
        output=str(path),
    )


def test_release_is_immutable_and_preserves_prior_output(tmp_path):
    release = module("render_release")
    destination = tmp_path / "release"
    release.render(release_args(destination))
    before = {p.name: p.read_bytes() for p in destination.iterdir()}
    with pytest.raises(ValueError, match="empty/new"):
        release.render(release_args(destination))
    assert {p.name: p.read_bytes() for p in destination.iterdir()} == before
    config = json.loads((destination / "kustomization.yaml").read_text())
    assert all(i["digest"].startswith("sha256:") for i in config["images"])
    assert "riskdesk-initialize-111111111111" in json.dumps(config)


@pytest.fixture(scope="module")
def manifests():
    binary = shutil.which("kubectl")
    if not binary:
        pytest.skip("kubectl is required for the Kustomize rendering check")
    result = subprocess.run(
        [binary, "kustomize", str(ROOT / "infra/k8s/gke")],
        check=True,
        capture_output=True,
        text=True,
        timeout=30,
    )
    return list(yaml.safe_load_all(result.stdout))


def test_gke_private_services_and_shared_upload_contract(manifests):
    resources = {(x["kind"], x["metadata"]["name"]): x for x in manifests}
    api = resources["Deployment", "api"]["spec"]
    assert api["replicas"] == 1 and api["strategy"]["type"] == "Recreate"
    pod = api["template"]["spec"]
    assert not pod["automountServiceAccountToken"]
    containers = {c["name"]: c for c in pod["containers"]}
    assert set(containers) == {"api", "worker"}
    mounts = {
        name: next(v for v in c["volumeMounts"] if v["name"] == "uploads") for name, c in containers.items()
    }
    assert mounts["api"]["mountPath"] == mounts["worker"]["mountPath"] == "/data"
    assert not mounts["api"].get("readOnly", False) and mounts["worker"]["readOnly"]
    for item in manifests:
        if item["kind"] == "Service":
            assert item["spec"].get("type", "ClusterIP") == "ClusterIP"
    assert resources["NetworkPolicy", "default-deny"]["spec"]["podSelector"] == {}


def test_gke_environment_and_agent_discovery_references_resolve(manifests):
    config = next(
        o for o in manifests if o["kind"] == "ConfigMap" and o["metadata"]["name"] == "riskdesk-config"
    )["data"]
    secrets = {
        line.partition("=")[0]
        for line in (ROOT / ".env.example").read_text().splitlines()
        if "=" in line and not line.startswith("#")
    }
    for item in manifests:
        pod = item.get("spec", {}).get("template", {}).get("spec", {})
        for container in pod.get("containers", []) + pod.get("initContainers", []):
            for env in container.get("env", []):
                value = env.get("valueFrom", {})
                if "secretKeyRef" in value:
                    assert value["secretKeyRef"]["key"] in secrets
                if value.get("configMapKeyRef", {}).get("name") == "riskdesk-config":
                    assert value["configMapKeyRef"]["key"] in config
            if container["name"] in {"planner", "research", "quant"}:
                assert any(e["name"] == container["name"].upper() + "_URL" for e in container["env"])
            if container["name"] == "api":
                mcp = next(e for e in container["env"] if e["name"] == "MCP_URL")
                assert config[mcp["valueFrom"]["configMapKeyRef"]["key"]] == "http://mcp:8200/mcp"
                quant = next(e for e in container["env"] if e["name"] == "QUANT_URL")
                assert config[quant["valueFrom"]["configMapKeyRef"]["key"]] == "http://quant:8103"


def test_compose_exposes_only_local_web_and_mounts_worker_read_only():
    services = yaml.safe_load((ROOT / "compose.yaml").read_text())["services"]
    for name, service in services.items():
        if service.get("ports"):
            assert name == "web"
            assert all(str(port).startswith("127.0.0.1:") for port in service["ports"])
    assert "uploads:/data" in services["api"]["volumes"]
    assert "uploads:/data:ro" in services["worker"]["volumes"]
    assert services["api"]["environment"]["MCP_URL"] == "http://mcp:8200/mcp"
    assert services["api"]["depends_on"]["mcp"]["condition"] == "service_healthy"
    assert services["api"]["environment"]["QUANT_URL"] == "http://quant:8103"
    assert services["api"]["depends_on"]["quant"]["condition"] == "service_healthy"
    for name in ("planner", "research", "quant"):
        assert services[name]["environment"][name.upper() + "_URL"].startswith(f"http://{name}:")


def test_compose_web_restarts_when_its_upstreams_are_recreated():
    services = yaml.safe_load((ROOT / "compose.yaml").read_text())["services"]
    for upstream in ("api", "keycloak"):
        dependency = services["web"]["depends_on"][upstream]
        assert dependency == {"condition": "service_healthy", "restart": True}


def test_compose_blank_model_endpoint_uses_official_provider():
    config = yaml.safe_load((ROOT / "compose.yaml").read_text())
    assert config["x-model"]["OPENAI_BASE_URL"] == "${OPENAI_BASE_URL:-https://api.openai.com/v1}"


@pytest.mark.parametrize(
    ("resolver_file", "expected_resolver", "suffix"),
    [
        ("nameserver 127.0.0.11\n", "127.0.0.11", ""),
        (
            "search riskdesk.svc.cluster.local svc.cluster.local cluster.local\nnameserver 10.0.0.10\n",
            "10.0.0.10",
            ".riskdesk.svc.cluster.local",
        ),
        ("nameserver fd00::10\n", "[fd00::10]", ""),
    ],
)
def test_web_resolver_supports_docker_and_kubernetes(resolver_file, expected_resolver, suffix):
    result = subprocess.run(
        ["awk", "-f", str(ROOT / "infra/nginx/render-upstreams.awk")],
        input=resolver_file,
        capture_output=True,
        text=True,
        check=True,
    )
    assert f"resolver {expected_resolver} valid=5s ipv6=off;" in result.stdout
    assert f"server api{suffix}:8000 resolve;" in result.stdout
    assert f"server keycloak{suffix}:8080 resolve;" in result.stdout
    assert "zone riskdesk_api 64k;" in result.stdout


def test_web_readiness_reaches_api_and_startup_renders_dns(manifests):
    nginx = (ROOT / "infra/nginx/default.conf").read_text()
    assert "proxy_pass http://riskdesk_api/api/health;" in nginx
    assert "include /tmp/nginx-upstreams.conf;" in nginx
    assert "error_log /dev/stderr crit;" in nginx
    web = next(x for x in manifests if x["kind"] == "Deployment" and x["metadata"]["name"] == "web")
    container = web["spec"]["template"]["spec"]["containers"][0]
    assert container["command"] == ["/opt/riskdesk/start-nginx.sh"]


def test_auth_callback_query_parameters_are_excluded_from_access_logs(manifests):
    nginx = (ROOT / "infra/nginx/default.conf").read_text()
    assert '"$request_method $uri $server_protocol"' in nginx
    assert "access_log /dev/stdout request_path_only;" in nginx
    services = yaml.safe_load((ROOT / "compose.yaml").read_text())["services"]
    assert "--no-access-log" in services["api"]["command"]
    pod = next(
        item for item in manifests if item["kind"] == "Deployment" and item["metadata"]["name"] == "api"
    )["spec"]["template"]["spec"]
    assert "--no-access-log" in next(c for c in pod["containers"] if c["name"] == "api")["command"]
