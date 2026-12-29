"""Private meal snapshots. Never persist images, bearer secrets or model traffic."""
import os
import sqlite3
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

from fastapi import HTTPException
from pydantic import TypeAdapter

from .engine import Item, example, summary

codec = TypeAdapter(list[Item])


@dataclass
class Meal:
    id: str
    created: str
    sample: bool
    items: list[Item]
    revision: int = 0

    @classmethod
    def new(cls, items, sample=False):
        return cls("sample" if sample else str(uuid4()), datetime.now(timezone.utc).isoformat(), sample, items)

    def public(self):
        return dict(id=self.id, created=self.created, sample=self.sample, **summary(self.items))


class Store:
    def __init__(self):
        url = os.getenv("DATABASE_URL")
        self.pool = None
        if url:
            from psycopg_pool import ConnectionPool
            self.pool = ConnectionPool(url, min_size=1, max_size=5, timeout=10,
                                       kwargs={"connect_timeout": 8, "prepare_threshold": None})
        else:
            self.path = os.getenv("SQLITE_PATH") or str(Path.home() / ".nutrilens.sqlite3")
        with self.connection() as db:
            for query in Path(__file__).with_name("schema.sql").read_text().split(";"):
                if query.strip():
                    db.execute(query)
            if self.pool:
                # The API runs as table owner. Deny implicit access through
                # hosted REST gateways, including Supabase's public schema.
                db.execute("ALTER TABLE nutrilens_meals ENABLE ROW LEVEL SECURITY")

    def close(self):
        if self.pool:
            self.pool.close()

    @contextmanager
    def connection(self):
        if self.pool:
            with self.pool.connection() as conn:
                yield conn
        else:
            conn = sqlite3.connect(self.path)
            try:
                with conn:
                    yield conn
            finally:
                conn.close()

    def query(self, sql, *params, fetch=False):
        with self.connection() as db:
            cursor = db.execute(sql.replace("?", "%s") if self.pool else sql, params)
            return cursor.fetchall() if fetch else cursor.rowcount

    def meals(self, owner, meal_id=None):
        sql = "SELECT id, created, sample, items, revision FROM nutrilens_meals WHERE owner_hash=?"
        rows = (self.query(sql+" AND id=?", owner, meal_id, fetch=True) if meal_id else
                self.query(sql+" ORDER BY created DESC LIMIT 50", owner, fetch=True))
        return [Meal(key, created, bool(sample), codec.validate_json(raw), rev)
                for key, created, sample, raw, rev in rows]

    def get(self, owner, meal_id):
        if meal_id == "sample":
            return Meal.new(example(), sample=True)
        rows = self.meals(owner, meal_id)
        if not rows:
            raise HTTPException(404, "Meal not found.")
        return rows[0]

    def save(self, owner, meal):
        raw = codec.dump_json(meal.items).decode()
        if not meal.revision:
            if meal.id == "sample":
                meal.id = str(uuid4())
            with self.connection() as db:
                mark = "%s" if self.pool else "?"
                db.execute("INSERT INTO nutrilens_meals (id,owner_hash,created,sample,items) VALUES (?,?,?,?,?)".replace("?",mark),
                           (meal.id, owner, meal.created, meal.sample, raw))
                db.execute("""DELETE FROM nutrilens_meals WHERE owner_hash=? AND id NOT IN
                    (SELECT id FROM nutrilens_meals WHERE owner_hash=? ORDER BY created DESC, id DESC LIMIT 50)""".replace("?",mark),
                           (owner,owner))
        elif self.query("UPDATE nutrilens_meals SET items=?,revision=revision+1 "
                        "WHERE id=? AND owner_hash=? AND revision=?",
                        raw, meal.id, owner, meal.revision) != 1:
            raise HTTPException(409, "This meal changed. Reopen it in history and retry.")
        meal.revision += 1
        return meal.public()

    def delete(self, owner, meal_id):
        if not self.query("DELETE FROM nutrilens_meals WHERE owner_hash=? AND id=?", owner, meal_id):
            raise HTTPException(404, "Meal not found.")
