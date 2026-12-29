import asyncio
import httpx
import pytest
from fastapi import HTTPException
from backend.limits import Limits, ProviderTransport


def test_quota_keys_and_global_budget(monkeypatch):
    monkeypatch.setenv("AI_PER_MINUTE", "1")
    monkeypatch.setenv("AI_PER_DAY", "1")
    monkeypatch.setenv("AI_GLOBAL_DAILY", "2")
    monkeypatch.setattr("backend.limits.time.time", lambda: 120)
    limits = Limits()
    limits.check("ip1", "user1", True)
    for ip, owner in [("ip2", "user1"), ("ip1", "user2")]:
        with pytest.raises(HTTPException) as error:
            limits.check(ip, owner, True)
        assert error.value.status_code == 429
    monkeypatch.setattr("backend.limits.time.time", lambda: 240)
    with pytest.raises(HTTPException):
        limits.check("ip2", "user1", True)
    limits.check("ip2", "user2", True)
    with pytest.raises(HTTPException):
        limits.check("ip3", "user3", True)
    assert limits.totals == {"analyses": 2, "rate_limited": 4}


def test_egress_validation():
    async def check():
        async with ProviderTransport(trust_env=False) as transport:
            for url in ["https://example.org", "http://api.openai.com/v1/responses",
                        "https://api.openai.com/v1/other", "https://api.openai.com:8443/v1/responses"]:
                with pytest.raises(httpx.UnsupportedProtocol):
                    await transport.handle_async_request(httpx.Request("POST", url))
    asyncio.run(check())


def test_multipart_and_scoped_nutrition(tmp_path, monkeypatch):
    from uuid import uuid4
    from fastapi.testclient import TestClient
    from backend.main import app

    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.setenv("SQLITE_PATH", str(tmp_path / "test.sqlite"))
    with TestClient(app) as client:
        client.headers["authorization"] = f"Bearer {uuid4()}"
        upload = ("file", ("test.png", b"test", "image/png"))
        mode = ("mode", (None, "meal"))
        for fields in [[upload, upload], [upload, mode, mode], [upload, ("extra", (None, "bogus"))]]:
            assert client.post("/api/analyze", files=fields).status_code == 422
        meal = client.patch("/api/meals/sample", json={"index": 0, "grams": 125}).json()
        path = f"/api/meals/{meal['id']}/nutrition"
        assert client.get(path).json() == meal
        client.headers["authorization"] = f"Bearer {uuid4()}"
        assert client.get(path).status_code == 404
