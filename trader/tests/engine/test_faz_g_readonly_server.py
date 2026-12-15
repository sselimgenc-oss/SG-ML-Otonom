# trader/tests/engine/test_faz_g_readonly_server.py
from __future__ import annotations

import json
import sys
import threading
import urllib.error
import urllib.request
from pathlib import Path

import pytest

SCRIPTS_DIR = Path(__file__).resolve().parents[2] / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

import faz_g_serve_readonly  # noqa: E402


@pytest.fixture()
def ro_server_url(tmp_path: Path):
    (tmp_path / "trader" / "var").mkdir(parents=True)
    (tmp_path / "trader" / "docs" / "devir").mkdir(parents=True)
    (tmp_path / "trader" / "var" / "dashboard.html").write_text("<html><body>OK_DASHBOARD</body></html>", encoding="utf-8")
    (tmp_path / "trader" / "docs" / "devir" / "OPS_AUDIT_REPORT.json").write_text(json.dumps({"exit_code": 0}), encoding="utf-8")

    srv = faz_g_serve_readonly.create_server("127.0.0.1", 0, base_dir=tmp_path)
    port = srv.server_address[1]
    t = threading.Thread(target=srv.serve_forever, daemon=True)
    t.start()
    try:
        yield f"http://127.0.0.1:{port}"
    finally:
        srv.shutdown()
        srv.server_close()


def test_readonly_server_serves_dashboard_and_health(ro_server_url: str) -> None:
    with urllib.request.urlopen(f"{ro_server_url}/") as r:
        assert r.status == 200
        assert "OK_DASHBOARD" in r.read().decode("utf-8")

    with urllib.request.urlopen(f"{ro_server_url}/api/health") as r:
        assert r.status == 200
        data = json.loads(r.read().decode("utf-8"))
        assert data["read_only"] is True
        assert data["live_execution_disabled"] is True


def test_readonly_server_rejects_write_methods_and_traversal(ro_server_url: str) -> None:
    for method in ("POST", "DELETE"):
        req = urllib.request.Request(f"{ro_server_url}/api/health", method=method, data=b"{}")
        with pytest.raises(urllib.error.HTTPError) as exc:
            urllib.request.urlopen(req)
        assert exc.value.code == 405

    with pytest.raises(urllib.error.HTTPError) as exc2:
        urllib.request.urlopen(f"{ro_server_url}/../../../etc/passwd")
    assert exc2.value.code == 404
