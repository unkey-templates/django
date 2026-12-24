#!/usr/bin/env python3
"""Smoke test: boots gunicorn, verifies public UI, healthz, OpenAPI, and /v1/ auth flows."""

from __future__ import annotations

import json
import os
import signal
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.request
from typing import Any


def pick_free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


def http_request(
    url: str,
    *,
    method: str = "GET",
    headers: dict[str, str] | None = None,
    body: dict[str, Any] | None = None,
) -> tuple[int, dict[str, str], bytes]:
    req_headers = dict(headers or {})
    data: bytes | None = None
    if body is not None:
        data = json.dumps(body).encode("utf-8")
        req_headers.setdefault("Content-Type", "application/json")
    req = urllib.request.Request(url, data=data, headers=req_headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=5) as resp:
            return resp.status, dict(resp.headers.items()), resp.read()
    except urllib.error.HTTPError as err:
        return err.code, dict(err.headers.items()), err.read()


def wait_for_server(base_url: str, proc: subprocess.Popen[bytes], timeout_s: float = 15.0) -> None:
    deadline = time.monotonic() + timeout_s
    while time.monotonic() < deadline:
        if proc.poll() is not None:
            raise RuntimeError(f"gunicorn exited early with code {proc.returncode}")
        try:
            status_code, _, _ = http_request(f"{base_url}/healthz")
            if status_code == 200:
                return
        except (OSError, urllib.error.URLError):
            time.sleep(0.2)
            continue
        time.sleep(0.2)
    raise TimeoutError(f"gunicorn did not become ready at {base_url}/healthz within {timeout_s}s")


def stop_process(proc: subprocess.Popen[bytes]) -> None:
    if proc.poll() is not None:
        return
    proc.send_signal(signal.SIGTERM)
    try:
        proc.wait(timeout=5)
    except subprocess.TimeoutExpired:
        proc.kill()
        proc.wait(timeout=5)


def main() -> int:
    port = int(os.environ.get("SMOKE_PORT", str(pick_free_port())))
    base_url = f"http://127.0.0.1:{port}"
    env = os.environ.copy()
    env.setdefault("ALLOWED_HOSTS", "*")
    env["PORT"] = str(port)

    # Collect static files before starting gunicorn
    subprocess.run(
        [sys.executable, "manage.py", "collectstatic", "--noinput", "--verbosity", "0"],
        env=env,
        check=True,
    )

    gunicorn_cmd = [
        sys.executable,
        "-m",
        "gunicorn",
        "statusboard.wsgi:application",
        "--bind",
        f"127.0.0.1:{port}",
        "--workers",
        "2",
        "--threads",
        "2",
        "--log-level",
        "warning",
    ]
    proc = subprocess.Popen(gunicorn_cmd, env=env)

    try:
        wait_for_server(base_url, proc)

        # 1. Public status page
        code, _, raw = http_request(f"{base_url}/")
        assert code == 200, f"GET / expected 200, got {code}"
        assert b"Statusboard" in raw, "GET / missing Statusboard heading"
        print("OK   / 200")

        # 2. Health check
        code, _, raw = http_request(f"{base_url}/healthz")
        assert code == 200, f"GET /healthz expected 200, got {code}"
        health = json.loads(raw)
        assert health["status"] == "ok", f"unexpected healthz status: {health}"
        assert health["database"] == "up", f"unexpected healthz database: {health}"
        print(f"OK   /healthz 200 (database: {health['database']})")

        # 3. OpenAPI 3.1 schema
        code, _, raw = http_request(f"{base_url}/openapi.json")
        assert code == 200, f"GET /openapi.json expected 200, got {code}"
        spec = json.loads(raw)
        assert spec["openapi"] == "3.1.0", f"unexpected OpenAPI version: {spec.get('openapi')}"
        print(f"OK   /openapi.json 200 (OpenAPI {spec['openapi']})")

        # 4. Scalar API docs
        code, _, raw = http_request(f"{base_url}/docs")
        assert code == 200, f"GET /docs expected 200, got {code}"
        assert b"/openapi.json" in raw, "GET /docs missing /openapi.json reference"
        print("OK   /docs 200")

        # 5. Atom feed
        code, headers, raw = http_request(f"{base_url}/feed.xml")
        assert code == 200, f"GET /feed.xml expected 200, got {code}"
        assert b"<feed" in raw, "GET /feed.xml missing Atom <feed> element"
        print("OK   /feed.xml 200")

        # 6. Public GET /v1/services
        code, _, raw = http_request(f"{base_url}/v1/services")
        assert code == 200, f"GET /v1/services expected 200, got {code}"
        services_body = json.loads(raw)
        assert len(services_body["data"]) > 0, "GET /v1/services expected seeded services"
        print(f"OK   /v1/services 200 ({len(services_body['data'])} services)")

        # 7. Unauthenticated POST /v1/incidents -> 401 RFC 9457
        code, headers, raw = http_request(
            f"{base_url}/v1/incidents",
            method="POST",
            body={"title": "Smoke test unauthorized"},
        )
        assert code == 401, f"POST /v1/incidents without principal expected 401, got {code}"
        ctype = headers.get("Content-Type", headers.get("content-type", ""))
        assert ctype.startswith("application/problem+json"), f"expected problem+json, got {ctype}"
        print("OK   POST /v1/incidents 401 (unauthenticated)")

        # 8. Authenticated POST /v1/incidents -> 201, then clean up with DELETE
        principal = json.dumps(
            {
                "version": "v1",
                "subject": "smoke_user",
                "source": {
                    "key": {
                        "keyId": "key_smoke",
                        "keySpaceId": "ks_smoke",
                        "name": "Smoke",
                        "roles": [],
                        "permissions": ["status.write"],
                    }
                },
            }
        )
        code, _, raw = http_request(
            f"{base_url}/v1/incidents",
            method="POST",
            headers={"X-Unkey-Principal": principal},
            body={
                "title": "Smoke test incident",
                "slug": "smoke-test-incident",
                "impact": "none",
                "message": "Created by smoke test.",
            },
        )
        assert code == 201, f"POST /v1/incidents with principal expected 201, got {code}: {raw!r}"
        created = json.loads(raw)
        print(f"OK   POST /v1/incidents 201 ({created['slug']})")

        del_code, _, _ = http_request(
            f"{base_url}/v1/incidents/{created['slug']}",
            method="DELETE",
            headers={"X-Unkey-Principal": principal},
        )
        assert del_code == 204, (
            f"DELETE /v1/incidents/{created['slug']} expected 204, got {del_code}"
        )
        print(f"OK   DELETE /v1/incidents/{created['slug']} 204")

        print("OK   smoke")
        return 0
    finally:
        stop_process(proc)


if __name__ == "__main__":
    raise SystemExit(main())
