"""Security invariants for hosted and local requests. No provider traffic."""
from io import BytesIO
from unittest.mock import AsyncMock
from uuid import uuid4
from fastapi.testclient import TestClient
from PIL import Image
from backend.main import app, providers
from backend.engine import example


def test_gateway_fails_closed_and_uses_verified_owner(monkeypatch,tmp_path):
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.setenv("SQLITE_PATH",str(tmp_path/"private.sqlite"))
    monkeypatch.setenv("NUTRILENS_ENV","production")
    monkeypatch.setenv("NUTRISCAN_HOSTED_DEMO","0")
    secret=uuid4().hex
    monkeypatch.setenv("NUTRILENS_GATEWAY_SECRET",secret)
    with TestClient(app) as client:
        client.headers["Authorization"]="Bearer "+str(uuid4())
        assert client.get("/api/history").status_code==401
        client.headers.update({"X-Nutrilens-User":"alice","X-Nutrilens-Client-IP":"192.0.2.1"})
        assert client.get("/api/history").status_code==401
        client.headers["X-Nutrilens-Gateway"]=secret
        assert client.patch("/api/meals/sample",json={"index":0,"grams":90}).status_code==200
        client.headers["Authorization"]="Bearer "+str(uuid4())
        response=client.get("/api/history")
        assert len(response.json())==1 and secret not in response.text
        client.headers["X-Nutrilens-User"]="bob"
        assert client.get("/api/history").json()==[]


def test_image_cache_is_private_and_mode_specific(monkeypatch,tmp_path):
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.setenv("SQLITE_PATH",str(tmp_path/"local.sqlite"))
    inference=AsyncMock(return_value=example())
    monkeypatch.setattr(providers,"analyze",inference)
    b=BytesIO()
    Image.new("RGB",(128,128)).save(b,"PNG")
    files={"file":("food.png",b.getvalue(),"image/png")}
    with TestClient(app) as client:
        client.headers["Authorization"]="Bearer "+str(uuid4())
        for mode in ("meal","meal","label"):
            assert client.post("/api/analyze",files=files,data={"mode":mode}).status_code==200
        assert inference.await_count==2
        client.headers["Authorization"]="Bearer "+str(uuid4())
        assert client.post("/api/analyze",files=files).status_code==200
        assert inference.await_count==3
        assert client.post("/api/chat",json={"prompt":"hello"}).status_code in (404,405)
        assert client.get("/backend/api.env").status_code==404
        assert client.get("/api/foods").json().count("Idli")==1
