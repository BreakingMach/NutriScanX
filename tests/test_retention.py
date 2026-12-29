from backend.storage import Store, Meal
from backend.engine import example
from fastapi import HTTPException
import pytest


def test_retention_is_per_owner(tmp_path,monkeypatch):
    monkeypatch.delenv("DATABASE_URL",raising=False)
    monkeypatch.setenv("SQLITE_PATH",str(tmp_path/"db"))
    store=Store()
    other=store.save("b",Meal.new(example()))
    first=store.save("a",Meal.new(example()))
    for _ in range(50):
        store.save("a",Meal.new(example()))
    assert len(store.meals("a"))==50
    with pytest.raises(HTTPException) as error:
        store.get("a",first["id"])
    assert error.value.status_code==404
    assert store.get("b",other["id"])
    store.close()
