"""The local HTTP API, exercised over HTTP (FastAPI's test client)."""

from __future__ import annotations

import os
import stat
import subprocess
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest

pytest.importorskip("fastapi")

from fastapi.testclient import TestClient

from bitroot.config import Settings
from bitroot.domain.errors import InvalidStateError
from bitroot.interfaces.api.app import build_app
from bitroot.interfaces.api.security import (
    host_allowed,
    is_loopback,
    load_or_create_token,
    token_matches,
)

TOKEN = "t" * 43

FILES = {
    "src/billing/price.py": (
        "def price(amount):\n    return amount * 2\n\n\n"
        "def discount(amount, pct):\n    return price(amount) * (1 - pct)\n"
    ),
    "src/billing/checkout.py": (
        "from billing.price import discount\n\n\n"
        "def checkout(amount):\n    return discount(amount, 0.1)\n"
    ),
    "tests/test_price.py": (
        "from billing.price import price\n\n\ndef test_price():\n    assert price(1) == 2\n"
    ),
}


def git(root: Path, *args: str) -> None:
    subprocess.run(["git", "-C", str(root), *args], capture_output=True, check=True)


@pytest.fixture(autouse=True)
def isolated_git(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", str(tmp_path / "gitconfig"))
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")
    for role in ("AUTHOR", "COMMITTER"):
        monkeypatch.setenv(f"GIT_{role}_NAME", "Test")
        monkeypatch.setenv(f"GIT_{role}_EMAIL", "test@example.invalid")


@pytest.fixture
def shop(tmp_path: Path) -> Path:
    root = tmp_path / "shop"
    for rel, text in FILES.items():
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        (root / rel).write_text(text)
    git(root, "init", "-q", "-b", "main")
    git(root, "add", "-A")
    git(root, "commit", "-q", "-m", "initial")
    return root.resolve()


@pytest.fixture
def client(bitroot_home: Path) -> Iterator[TestClient]:
    app = build_app(Settings(home=bitroot_home), TOKEN)
    with TestClient(
        app, base_url="http://localhost:8765", headers={"Authorization": f"Bearer {TOKEN}"}
    ) as c:
        yield c


@pytest.fixture
def pid(client: TestClient, shop: Path) -> str:
    r = client.post("/v1/projects", json={"path": str(shop)})
    assert r.status_code == 201, r.text
    project_id: str = r.json()["project"]["id"]
    r = client.post(f"/v1/projects/{project_id}/index", params={"wait": True})
    assert r.status_code == 200 and r.json()["status"] == "succeeded"
    return project_id


def error(r: Any) -> tuple[int, str]:
    return r.status_code, r.json()["error"]["code"]


# -- security ---------------------------------------------------------------------------


def test_requests_need_the_token_except_health(client: TestClient) -> None:
    assert client.get("/v1/health", headers={"Authorization": ""}).json()["status"] == "ok"
    assert error(client.get("/v1/projects", headers={"Authorization": ""})) == (
        401,
        "unauthorized",
    )
    wrong = {"Authorization": "Bearer " + "x" * 43}
    assert error(client.get("/v1/projects", headers=wrong)) == (401, "unauthorized")
    assert client.get("/v1/projects").status_code == 200


def test_foreign_host_headers_are_refused(client: TestClient) -> None:
    for host in ("evil.example", "evil.example:8765", "127.0.0.2", "localhost.evil.example"):
        r = client.get("/v1/health", headers={"Host": host})
        assert error(r) == (421, "host_not_allowed"), host
    for host in ("localhost", "127.0.0.1:9", "[::1]:8765"):
        assert client.get("/v1/health", headers={"Host": host}).status_code == 200, host


def test_no_cors_and_no_interactive_docs(client: TestClient) -> None:
    preflight = client.options(
        "/v1/projects",
        headers={"Origin": "https://evil.example", "Access-Control-Request-Method": "GET"},
    )
    assert "access-control-allow-origin" not in preflight.headers
    assert client.get("/docs").status_code == 404
    assert client.get("/v1/openapi.json").json()["info"]["title"] == "BitRoot"
    assert client.get("/v1/health").headers["cache-control"] == "no-store"


def test_token_file_is_private_and_stable(tmp_path: Path) -> None:
    home = tmp_path / "home"
    token = load_or_create_token(home)
    assert len(token) >= 32
    assert stat.S_IMODE(os.stat(home / "api-token").st_mode) == 0o600
    assert load_or_create_token(home) == token
    (home / "api-token").write_text("short")
    with pytest.raises(InvalidStateError):
        load_or_create_token(home)


def test_security_helpers() -> None:
    assert token_matches(TOKEN, f"Bearer {TOKEN}")
    assert token_matches(TOKEN, f"bearer {TOKEN}")
    assert not token_matches(TOKEN, TOKEN)
    assert not token_matches(TOKEN, None)
    assert not host_allowed(None)
    assert is_loopback("127.0.0.1") and is_loopback("::1") and is_loopback("localhost")
    assert not is_loopback("0.0.0.0") and not is_loopback("192.168.1.2")


# -- projects, codebase, relationships ----------------------------------------------------


def test_projects_and_status(client: TestClient, pid: str, shop: Path) -> None:
    assert [p["id"] for p in client.get("/v1/projects").json()] == [pid]
    again = client.post("/v1/projects", json={"path": str(shop)})
    assert again.status_code == 200 and again.json()["created"] is False
    status = client.get(f"/v1/projects/{pid}").json()
    assert status["file_count"] == 3 and status["index_state"] == "indexed"
    assert error(client.get("/v1/projects/nope")) == (404, "project_not_found")
    assert error(client.post("/v1/projects", json={"path": "relative/dir"})) == (
        400,
        "invalid_input",
    )
    assert error(client.post("/v1/projects", json={"path": str(shop / "src")})) == (
        409,
        "project_conflict",
    )


def test_codebase_endpoints(client: TestClient, pid: str) -> None:
    dirs = client.get(f"/v1/projects/{pid}/structure", params={"depth": 1}).json()
    assert {d["path"]: d["files"] for d in dirs} == {"src": 2, "tests": 1}

    outline = client.get(
        f"/v1/projects/{pid}/files/outline", params={"path": "src/billing/price.py"}
    ).json()
    assert [s["qualified_name"] for s in outline["symbols"]] == ["price", "discount"]

    hits = client.get(
        f"/v1/projects/{pid}/code/search", params={"q": "discount", "kind": "symbol"}
    ).json()["hits"]
    assert hits[0]["ref"].startswith("src/billing/price.py::discount")

    arch = client.get(f"/v1/projects/{pid}/architecture").json()
    assert isinstance(arch, dict)

    package = client.post(f"/v1/projects/{pid}/context", json={"task": "change discount"})
    assert package.status_code == 200 and package.json()["code"]
    md = client.post(
        f"/v1/projects/{pid}/context", params={"format": "markdown"}, json={"task": "discount"}
    )
    assert md.headers["content-type"].startswith("text/markdown") and "discount" in md.text


def test_paths_cannot_escape_the_project(client: TestClient, pid: str, shop: Path) -> None:
    url = f"/v1/projects/{pid}/files/outline"
    assert error(client.get(url, params={"path": "../../etc/passwd"})) == (400, "invalid_input")
    absolute = str(shop / "src/billing/price.py")
    assert error(client.get(url, params={"path": absolute})) == (400, "invalid_input")
    assert error(client.get(url, params={"path": "missing.py"})) == (404, "file_not_indexed")


def test_relationship_endpoints(client: TestClient, pid: str) -> None:
    url = f"/v1/projects/{pid}/relationships"
    deps = client.get(url, params={"target": "src/billing/price.py::price", "depth": 2}).json()
    found = {(r["path"], r["symbol"]) for r in deps["results"]}
    assert ("src/billing/checkout.py", "checkout") in found

    tests = client.get(
        url, params={"target": "src/billing/price.py::price", "direction": "tests"}
    ).json()
    assert "tests/test_price.py" in {r["path"] for r in tests["results"]}

    path = client.get(
        f"{url}/path",
        params={"from": "src/billing/checkout.py::checkout", "to": "src/billing/price.py::price"},
    ).json()
    assert len(path["links"]) == 2

    assert error(client.get(url, params={"target": "src/billing/price.py::"})) == (
        400,
        "invalid_input",
    )
    assert error(client.get(url, params={"target": "x.py", "depth": 9})) == (400, "invalid_input")


# -- memory ---------------------------------------------------------------------------------


def test_memory_lifecycle(client: TestClient, pid: str) -> None:
    url = f"/v1/projects/{pid}/memory"
    r = client.post(
        url,
        json={
            "kind": "decision",
            "title": "Prices are doubled before discounts",
            "body": "Discount applies to the doubled price.",
            "source_type": "human",
            "author": "dev",
            "anchors": ["src/billing/price.py::discount"],
            "tags": ["billing"],
        },
    )
    assert r.status_code == 201, r.text
    memory = r.json()
    assert memory["confidence"] == "verified" and memory["provenance"]["author"] == "dev"

    # An agent's memory is a suggestion until a person approves it (ADR 0034), and it
    # cannot claim to be verified.
    suggested = client.post(
        url,
        json={
            "kind": "note", "title": "Agent note", "source_type": "agent", "author": "bot",
            "confidence": "verified",
        },
    )  # fmt: skip
    assert suggested.status_code == 202, suggested.text
    assert suggested.json()["outcome"] == "suggested"
    sid = suggested.json()["suggestion"]["id"]
    assert [m["title"] for m in client.get(url, params={"kind": "note"}).json()] == []
    queue = f"/v1/projects/{pid}/memory-suggestions"
    assert [s["id"] for s in client.get(queue).json()] == [sid]
    approved = client.post(f"{queue}/{sid}/approve", json={"actor": "dev"})
    assert approved.status_code == 200, approved.text
    agent = approved.json()["memory"]
    assert agent["confidence"] == "asserted" and agent["provenance"]["author"] == "bot"
    assert approved.json()["suggestion"]["status"] == "approved"
    assert error(client.post(f"{queue}/{sid}/approve", json={"actor": "dev"})) == (
        409,
        "invalid_state",
    )
    assert client.get(queue).json() == []

    assert error(client.post(url, json={"kind": "note", "title": "No author"})) == (
        400,
        "invalid_input",
    )
    bad = client.post(
        url,
        json={
            "kind": "note",
            "title": "Bad anchor",
            "source_type": "human",
            "author": "dev",
            "anchors": ["nope.py"],
        },
    )
    assert error(bad) == (400, "invalid_input")

    listed = client.get(url, params={"path": "src/billing"}).json()
    assert [m["id"] for m in listed] == [memory["id"]]
    assert [m["title"] for m in client.get(url, params={"kind": "note"}).json()] == ["Agent note"]
    assert [m["id"] for m in client.get(url, params={"tag": "billing"}).json()] == [memory["id"]]
    assert memory["id"] in [m["id"] for m in client.get(url, params={"q": "doubled"}).json()]

    detail = client.get(f"{url}/{memory['id']}").json()
    assert detail["memory"]["id"] == memory["id"] and detail["events"]

    verified = client.post(f"{url}/{agent['id']}/verify", json={"actor": "dev"}).json()
    assert verified["confidence"] == "verified"

    retracted = client.post(
        f"{url}/{agent['id']}/retract", json={"actor": "dev", "reason": "obsolete"}
    ).json()
    assert retracted["status"] == "retracted"
    again = client.post(f"{url}/{agent['id']}/retract", json={"actor": "dev", "reason": "x"})
    assert error(again) == (409, "invalid_state")
    assert [m["status"] for m in client.get(url, params={"status": "retracted"}).json()] == [
        "retracted"
    ]
    assert error(client.get(f"{url}/ffffffffffff")) == (404, "memory_not_found")


def test_memory_policy_and_rejection(client: TestClient, pid: str) -> None:
    url = f"/v1/projects/{pid}/memory"
    policy_url = f"/v1/projects/{pid}/memory-policy"
    assert client.get(policy_url).json() == {"default": "review", "kinds": {}}
    r = client.put(policy_url, json={"mode": "record", "actor": "dev", "kinds": ["bug"]})
    assert r.json() == {"default": "review", "kinds": {"bug": "record"}}
    bug = {"kind": "bug", "title": "Rounding bug", "source_type": "agent", "author": "bot"}
    recorded = client.post(url, json=bug)
    assert recorded.status_code == 201 and recorded.json()["outcome"] == "recorded"

    note = {"kind": "note", "title": "Guess", "source_type": "agent", "author": "bot"}
    sid = client.post(url, json=note).json()["suggestion"]["id"]
    queue = f"/v1/projects/{pid}/memory-suggestions"
    rejected = client.post(f"{queue}/{sid}/reject", json={"actor": "dev", "reason": "wrong"})
    assert rejected.json()["status"] == "rejected" and rejected.json()["decision_note"] == "wrong"
    decided = client.get(queue, params={"status": ["approved", "rejected"]}).json()
    assert [s["id"] for s in decided] == [sid]


# -- changes ----------------------------------------------------------------------------


def test_change_analysis(client: TestClient, pid: str, shop: Path) -> None:
    price = shop / "src/billing/price.py"
    price.write_text(price.read_text().replace("def price(amount):", "def price(amount, tax):"))
    report = client.post(f"/v1/projects/{pid}/changes/analyze", json={}).json()
    changed = [s["qualified_name"] for f in report["files"] for s in f["symbols"]]
    assert changed == ["price"]
    assert "tests/test_price.py" in {i["path"] for i in report["tests"]}

    bad = client.post(f"/v1/projects/{pid}/changes/analyze", json={"spec": "no-such-rev"})
    assert error(bad) == (400, "invalid_input")


# -- browser UI -----------------------------------------------------------------------------

UI_DIR = Path(__file__).parents[1] / "src/bitroot/interfaces/api/ui"


def test_ui_is_served_with_a_strict_policy(client: TestClient) -> None:
    page = client.get("/", headers={"Authorization": ""})
    assert page.status_code == 200 and page.headers["content-type"].startswith("text/html")
    csp = page.headers["content-security-policy"]
    assert "script-src 'self'" in csp and "frame-ancestors 'none'" in csp
    assert "unsafe-inline" not in csp and "http" not in csp
    assert page.headers["x-frame-options"] == "DENY"
    assert page.headers["referrer-policy"] == "no-referrer"
    for name, kind in (("app.js", "text/javascript"), ("app.css", "text/css")):
        asset = client.get(f"/ui/{name}", headers={"Authorization": ""})
        assert asset.status_code == 200 and asset.headers["content-type"].startswith(kind)
    assert client.get("/ui/../app.py").status_code == 404
    assert client.get("/ui/secret.txt").status_code == 404
    # API responses forbid everything when loaded as a document
    assert client.get("/v1/health").headers["content-security-policy"] == "default-src 'none'"


def test_ui_code_never_injects_html() -> None:
    script = (UI_DIR / "app.js").read_text()
    for risky in ("innerHTML", "outerHTML", "insertAdjacentHTML", "document.write", "eval("):
        assert risky not in script, risky
    html = (UI_DIR / "index.html").read_text()
    assert "<script>" not in html and "style=" not in html and "http" not in html


def test_about_needs_the_token(client: TestClient, bitroot_home: Path) -> None:
    assert error(client.get("/v1/about", headers={"Authorization": ""})) == (401, "unauthorized")
    about = client.get("/v1/about").json()
    assert about["api"] == "v1" and about["home"] == str(bitroot_home)


def test_serve_command_checks(bitroot_home: Path) -> None:
    from typer.testing import CliRunner

    from bitroot.interfaces.cli.app import app as cli

    runner = CliRunner()
    refused = runner.invoke(cli, ["serve", "--host", "0.0.0.0"])
    assert refused.exit_code == 2 and "Refusing" in refused.output
    shown = runner.invoke(cli, ["serve", "--show-token"])
    assert shown.exit_code == 0
    assert shown.output.strip() == (bitroot_home / "api-token").read_text().strip()


def test_doctor_endpoint(client: TestClient, pid: str) -> None:
    r = client.get(f"/v1/projects/{pid}/doctor")
    assert r.status_code == 200
    body = r.json()
    assert body["health"] == "ok"
    assert {f["check"] for f in body["findings"]} >= {"database", "search documents"}
    assert client.get("/v1/projects/nope/doctor").status_code == 404


def test_memory_overlaps_endpoint(client: TestClient, pid: str) -> None:
    for kind, title in [
        ("decision", "Prices are stored in cents"),
        ("note", "Prices stored in cents"),
    ]:
        body = {"kind": kind, "title": title, "author": "me", "source_type": "human"}
        assert client.post(f"/v1/projects/{pid}/memory", json=body).status_code == 201
    r = client.get(f"/v1/projects/{pid}/memory-overlaps")
    assert r.status_code == 200
    assert [o["kind"] for o in r.json()["overlaps"]] == ["similar_title"]


def test_memory_import_previews_then_records(client: TestClient, pid: str, shop: Path) -> None:
    (shop / "AGENTS.md").write_text("# Shop\n\n## Money\n\nAmounts are integers in cents.\n")
    client.post(f"/v1/projects/{pid}/index", json={})
    preview = client.post(f"/v1/projects/{pid}/memory-import", json={}).json()
    assert preview["dry_run"] is True and preview["added"] == ["AGENTS.md: Money"]
    assert client.get(f"/v1/projects/{pid}/memory", params={"tag": "imported"}).json() == []
    done = client.post(f"/v1/projects/{pid}/memory-import", json={"dry_run": False}).json()
    assert done["added"] == ["AGENTS.md: Money"]
    listed = client.get(f"/v1/projects/{pid}/memory", params={"tag": "imported"}).json()
    assert [m["confidence"] for m in listed] == ["asserted"]
