"""Offline integration tests. Never touch the developer's database or AI keys."""
from io import BytesIO
from unittest.mock import AsyncMock
from uuid import uuid4

import httpx
import pytest
from fastapi.testclient import TestClient
from PIL import Image

from backend.engine import example
from backend.main import app, providers


def session():
    return {"Authorization": f"Bearer {uuid4()}"}


@pytest.fixture
def inference(monkeypatch):
    mock = AsyncMock(return_value=example()[:1])
    monkeypatch.setattr(providers, "analyze", mock)
    return mock


@pytest.fixture
def client(tmp_path, monkeypatch, inference):
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.setenv("SQLITE_PATH", str(tmp_path / "history.db"))
    with TestClient(app) as api:
        api.headers.update(session())
        yield api


def photo(width=128):
    buffer = BytesIO()
    Image.new("RGB", (width, 128), "green").save(buffer, "PNG")
    return buffer.getvalue()


def test_auth_and_privacy(client):
    client.headers.pop("Authorization")
    assert client.get("/api/health").status_code == 200
    assert client.get("/api/history").status_code == 401
    assert client.get("/api/sample", headers={"Authorization": "Bearer bad"}).status_code == 401
    res = client.get("/api/sample", headers=session())
    assert res.headers["cache-control"] == "no-store"
    assert res.headers["x-content-type-options"] == "nosniff"


def test_sample_edit_history_isolation_and_delete(client, inference):
    sample = client.get("/api/sample").json()
    assert sample["sample"] and client.get("/api/history").json() == []
    change = {"index": 0, "grams": 100}
    edited = client.patch("/api/meals/sample", json=change).json()
    assert edited["id"] != "sample" and edited["sample"]
    assert edited["items"][0]["low"] == 80
    assert edited["items"][0]["high"] == 120
    assert edited["values"]["calories"] != sample["values"]["calories"]
    assert client.get("/api/history").json() == [edited]
    path = "/api/meals/" + edited["id"]
    other = session()
    assert client.get("/api/history", headers=other).json() == []
    assert client.patch(path, headers=other, json=change).status_code == 404
    assert client.delete(path, headers=other).status_code == 404
    assert client.patch(path, json={"index": 0, "remove": True}).status_code == 200
    assert len(client.get("/api/history").json()[0]["items"]) == 3
    assert client.delete(path).status_code == 204
    assert client.get("/api/history").json() == []
    inference.assert_not_awaited()


def test_analyze_preview_and_review(client, inference):
    inference.return_value[0].clarify = "Is the food grilled?"
    response = client.post("/api/analyze", data={"mode": "label"},
                           files={"file": ("test.png", photo(2200), "image/png")})
    assert response.status_code == 200
    _, image, label, name = inference.await_args.args
    assert label and name is None
    with Image.open(BytesIO(image)) as decoded:
        assert decoded.format == "JPEG" and decoded.width == 1800
    meal = response.json()
    assert not meal["sample"] and meal == client.get("/api/history").json()[0]
    assert "reference" not in meal["items"][0] and "image" not in meal
    path = "/api/meals/" + meal["id"]
    assert client.patch(path, json={"index": 0, "remove": True}).status_code == 422
    review = client.patch(path, json={"index": 0, "confirm": True}).json()
    assert review["items"][0]["clarify"] == ""
    inference.return_value = example()[1:2]
    add = {"index": 1, "name": "Basmati rice", "grams": 50}
    updated = client.patch(path, json=add).json()
    assert inference.await_args.args[1:] == (None, False, "Basmati rice")
    assert updated["items"][1]["values"]["calories"] == 65
    assert client.get("/api/history").json() == [updated]


def test_invalid_edits(client, inference):
    for patch in ({"grams": -1}, {"grams": 0}, {"grams": "100"}, {"grams": 10001},
                  {"source": "verified"}, {"name": " "}, {"index": 15}, {}):
        res = client.patch("/api/meals/sample", json={"index": 0, **patch})
        assert res.status_code == 422 and isinstance(res.json()["detail"], str)
    inference.assert_not_awaited()
    assert client.get("/api/history").json() == []


def test_reject_bad_images_before_inference(client, inference):
    for payload, mime, status in [
        (photo(), "image/jpeg", 415), (photo(), "text/plain", 415),
        (photo(16), "image/png", 422), (b"bad", "image/png", 422),
        (b"a" * (11 * 1024 * 1024), "image/jpeg", 413),
    ]:
        res = client.post("/api/analyze", files={"file": ("test.jpg", payload, mime)})
        assert res.status_code == status
    inference.assert_not_awaited()


def test_provider_errors_and_limits(client, inference):
    for index in range(11):
        inference.side_effect = httpx.ReadTimeout("secret") if index == 0 else ValueError("secret")
        res = client.patch("/api/meals/sample", json={"index": 0, "name": "Dosa"})
        assert res.status_code == (504 if index == 0 else 429 if index == 10 else 502)
        assert "secret" not in res.text
    assert inference.await_count == 10
    assert client.get("/api/history").json() == []
