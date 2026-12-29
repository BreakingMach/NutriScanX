"""Public sample mode must never permit unapproved provider requests."""
from io import BytesIO
from unittest.mock import AsyncMock
from uuid import uuid4
from fastapi.testclient import TestClient
from PIL import Image
from backend.main import app, providers
from backend.engine import example


def test_hosted_demo_access(monkeypatch, tmp_path):
    monkeypatch.setenv("NUTRILENS_ENV", "production")
    monkeypatch.setenv("NUTRISCAN_HOSTED_DEMO", "1")
    code = "test-only-" + str(uuid4())
    monkeypatch.setenv("NUTRISCAN_SCAN_CODE", code)
    monkeypatch.setenv("AI_PROVIDER", "gemini")
    monkeypatch.setenv("GEMINI_API_KEY", "test-only-sentinel")
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.setenv("SQLITE_PATH", str(tmp_path / "demo.sqlite3"))
    headers = {"Authorization": "Bearer " + str(uuid4())}
    buf = BytesIO()
    Image.new("RGB", (128, 128)).save(buf, "PNG")
    photo = {"file": ("meal.png", buf.getvalue(), "image/png")}
    with TestClient(app) as client:
        mocked = AsyncMock(return_value=example())
        monkeypatch.setattr(providers, "analyze", mocked)
        assert client.get("/api/config").json() == {"protected_scans": True, "scan_configured": True}
        assert client.get("/api/sample", headers=headers).status_code == 200
        assert client.patch("/api/meals/sample", headers=headers, json={"index":0,"grams":125}).status_code == 200
        assert client.post("/api/analyze", headers=headers, files=photo).status_code == 403
        assert client.patch("/api/meals/sample", headers=headers, json={"index":0,"name":"rice"}).status_code == 403
        assert client.get("/api/scan-access", headers={**headers,"X-Nutriscan-Access":"wrong"}).status_code == 403
        mocked.assert_not_awaited()
        authorized = {**headers,"X-Nutriscan-Access":code}
        assert client.get("/api/scan-access", headers=authorized).status_code == 200
        assert client.post("/api/analyze", headers=authorized, files=photo).status_code == 200
        mocked.assert_awaited_once()
        assert all("Authorization" not in str(m) and code not in str(m) for m in client.get("/api/history", headers=headers).json())


def test_hosted_demo_fails_closed_without_code(monkeypatch, tmp_path):
    monkeypatch.setenv("NUTRILENS_ENV", "production")
    monkeypatch.setenv("NUTRISCAN_HOSTED_DEMO", "1")
    monkeypatch.delenv("NUTRISCAN_SCAN_CODE", raising=False)
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.setenv("SQLITE_PATH", str(tmp_path / "demo.sqlite3"))
    with TestClient(app) as client:
        headers = {"Authorization": "Bearer " + str(uuid4())}
        assert client.get("/api/sample", headers=headers).status_code == 200
        assert client.get("/api/scan-access", headers=headers).status_code == 503


def test_short_scan_code_requires_explicit_opt_in(monkeypatch, tmp_path):
    monkeypatch.setenv("NUTRILENS_ENV", "production")
    monkeypatch.setenv("NUTRISCAN_HOSTED_DEMO", "1")
    monkeypatch.setenv("NUTRISCAN_SCAN_CODE", "test42")
    monkeypatch.setenv("AI_PROVIDER", "gemini")
    monkeypatch.setenv("GEMINI_API_KEY", "test-only-sentinel")
    monkeypatch.delenv("NUTRISCAN_ALLOW_SHORT_CODE", raising=False)
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.setenv("SQLITE_PATH", str(tmp_path / "demo.sqlite3"))
    headers = {"Authorization": "Bearer " + str(uuid4()), "X-Nutriscan-Access": "test42"}
    with TestClient(app) as client:
        assert client.get("/api/scan-access", headers=headers).status_code == 503
        monkeypatch.setenv("NUTRISCAN_ALLOW_SHORT_CODE", "1")
        assert client.get("/api/scan-access", headers=headers).status_code == 200
        assert client.get("/api/scan-access", headers={**headers, "X-Nutriscan-Access":"wrong"}).status_code == 403
