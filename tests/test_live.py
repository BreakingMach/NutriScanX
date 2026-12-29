"""Explicit opt-in only. Vision checks send the bundled sample and incur provider charges."""
import asyncio
import os
from pathlib import Path

import httpx
import pytest
from backend.main import compress
from backend import engine, providers
from backend.limits import ProviderTransport


@pytest.mark.skipif(os.getenv("LIVE_USDA") != "1", reason="Live USDA disabled")
def test_live_usda():
    async def run():
        food = engine.example()[2]
        food.query = "broccoli cooked"
        async with httpx.AsyncClient() as client:
            result = await engine.lookup(food, client)
            assert result, "Check USDA_API_KEY and quota"
            source, reference = result
            print(source)
            assert source.startswith("USDA FDC")
            assert "raab" not in source.lower()
            assert "chinese" not in source.lower()
            assert reference["calories"] > 0
    asyncio.run(run())


@pytest.mark.skipif(os.getenv("LIVE_VISION") != "1", reason="Live AI disabled")
def test_live_vision():
    async def run():
        photo = compress(Path("public/meal.png").read_bytes(), "image/png")
        async with httpx.AsyncClient(timeout=60, trust_env=False,transport=ProviderTransport(trust_env=False)) as client:
            rows = await providers.analyze(providers.Vision(client),photo,False,None)
            assert len(rows) >= 2
            print("Recognized food count",len(rows))
            assert any(r.reference.get("calories") for r in rows)
    asyncio.run(run())


def test_variety_mismatch():
    assert engine.rank({"description":"Broccoli raab, cooked"},{"broccoli","cooked"}) == 10000
    assert engine.rank({"description":"Broccoli, Chinese, cooked"},{"broccoli","cooked"}) == 10000
