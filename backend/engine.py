"""All numeric references are per 100 g. Preserve missing values throughout."""

import os, re, json
from pathlib import Path
from cachetools import TTLCache
from pydantic import BaseModel, ConfigDict, Field, model_validator
import httpx

IDS = dict(
    calories=1008,
    protein=1003,
    carbs=1005,
    fat=1004,
    saturated=1258,
    fibre=1079,
    sugar=2000,
    sodium=1093,
    calcium=1087,
    iron=1089,
    potassium=1092,
    vitaminA=1106,
    vitaminC=1162,
    vitaminD=1114,
    vitaminE=1109,
    vitaminK=1185,
    thiamin=1165,
    riboflavin=1166,
    niacin=1167,
    vitaminB6=1175,
    folate=1177,
    vitaminB12=1178,
)


class Food(BaseModel):
    model_config = ConfigDict(
        extra="forbid", allow_inf_nan=False, str_strip_whitespace=True
    )
    name: str = Field(min_length=1, max_length=120)
    query: str = Field(max_length=150)
    grams: float = Field(gt=0, le=10000)
    low: float
    high: float
    ingredients: list[str]
    preparation: str
    assumptions: str
    clarify: str

    @model_validator(mode="after")
    def valid(self):
        if not 0 < self.low <= self.grams <= self.high <= 20000:
            raise ValueError("Invalid serving interval")
        return self


class Item(Food):
    source: str
    reference: dict[str, float | None]

    @model_validator(mode="after")
    def check(self):
        validate_reference(self.reference)
        return self


def validate_reference(ref):
    """Reject impossible mass and energy densities, even for OCR and fallback estimates."""
    for k, v in ref.items():
        limit = (
            100
            if k in ("protein", "carbs", "fat", "saturated", "fibre", "sugar")
            else (1000 if k == "calories" else 1000000)
        )
        if k not in IDS or (v is not None and not 0 <= v <= limit):
            raise ValueError("Invalid reference")
    if not any(v is not None for v in ref.values()):
        raise ValueError("Missing nutrients")


def summary(items):
    def scale(i, grams):
        return {
            k: None if (v := i.reference.get(k)) is None else v * grams / 100
            for k in IDS
        }

    def total(key):
        rows = [scale(i, getattr(i, key)) for i in items]
        return {
            k: round(sum(r[k] for r in rows), 3)
            if all(r[k] is not None for r in rows)
            else None
            for k in IDS
        }

    return dict(
        items=[
            dict(
                **i.model_dump(exclude={"reference"}),
                values={
                    k: round(v, 3) if v is not None else None
                    for k, v in scale(i, i.grams).items()
                },
            )
            for i in items
        ],
        values=total("grams"),
        low=total("low"),
        high=total("high"),
    )


# Illustrative inputs for the bundled example only, never used to resolve uploads.
def example():
    rows = [
        (
            "Grilled chicken",
            125,
            "Grilled",
            "Chicken breast",
            [165, 31, 0, 3.6, 1, 0, 0, 74, 15, 1, 256, 6, 0],
        ),
        (
            "Basmati rice",
            170,
            "Steamed",
            "White basmati rice",
            [130, 2.7, 28.2, 0.3, 0.08, 0.4, 0.05, 1, 10, 0.2, 35, 0, 0],
        ),
        (
            "Broccoli",
            90,
            "Steamed",
            "Broccoli",
            [35, 2.4, 7.2, 0.4, 0.08, 3.3, 1.4, 41, 40, 0.7, 293, 77, 65],
        ),
        (
            "Avocado",
            70,
            "Raw, sliced",
            "Avocado",
            [160, 2, 8.5, 14.7, 2.1, 6.7, 0.7, 7, 12, 0.55, 485, 7, 10],
        ),
    ]
    return [
        Item(
            name=n,
            query=n,
            grams=g,
            low=g * 0.8,
            high=g * 1.2,
            ingredients=[ingredient],
            preparation=p,
            assumptions="Example portion ±20%, no added salt or oil.",
            clarify="",
            source="Illustrative sample estimate",
            reference=dict(zip(IDS, v)),
        )
        for n, g, p, ingredient, v in rows
    ]


cache = TTLCache(maxsize=1024, ttl=86400)
path = os.getenv("IFCT_FILE")


def load_ifct(filename):
    data = json.loads(Path(filename).read_text(encoding="utf8"))
    for row in data.values():
        if not str(row["code"]).strip():
            raise ValueError("Missing IFCT code")
        validate_reference(row["reference"])
    return {key.strip().casefold(): row for key, row in data.items()}


indian = load_ifct(path) if path else {}


def normal(s):
    return " ".join(re.findall("[a-z0-9]+", s.lower()))


def rank(row, terms):
    """Prefer a complete match with minimal extra terms. Never substitute a different dish."""
    words = set(normal(row["description"]).split())
    conflicts = {
        "raab",
        "rabe",
        "sprouts",
        "leaves",
        "stalks",
        "flavored",
        "salted",
        "raw",
        "uncooked",
        "dry",
        "fried",
        "dehydrated",
        "breaded",
        "soup",
        "sandwich",
        "flour",
        "powder",
        "juice",
        "dessert",
        "sauce",
        "salad",
        "chips",
        "oil",
        "butter",
        "candy",
        "mix",
        "drink",
    }
    extras = words - terms
    # Disallow unrequested varieties and mixed dishes even when they rank highly.
    descriptors = set("cooked boiled drained steamed roasted grilled baked fresh frozen without salt added no fat plain unsalted skinless meat only boneless skin removed all commercial varieties regular long grain enriched unenriched ns as to form from".split())
    if extras - descriptors or ("fat" in extras and "no" not in extras and "without" not in extras):
        return 10000
    if not terms <= words or extras & conflicts or ("salt" in extras and "without" not in words):
        return 10000
    return len(words - terms)


async def lookup(food, client):
    for alias in (food.name, food.query):
        if alias.casefold() in indian:
            row = indian[alias.casefold()]
            return ("ICMR-NIN IFCT · " + str(row["code"]), row["reference"])
    key = os.getenv("USDA_API_KEY")
    query = normal(food.query or food.name)
    if not key or not query:
        return
    if query in cache:
        return cache[query]
    try:
        r = await client.post(
            "https://api.nal.usda.gov/fdc/v1/foods/search",
            headers={"X-Api-Key": key},
            json={
                "query": query,
                "dataType": ["Foundation", "SR Legacy", "Survey (FNDDS)"],
                "pageSize": 15,
            },
            timeout=8,
        )
        r.raise_for_status()
        terms = set(query.split())
        for row in sorted(r.json()["foods"], key=lambda row: rank(row, terms)):
            if rank(row, terms) == 10000:
                continue
            values = {
                n["nutrientId"]: n["value"]
                for n in row["foodNutrients"]
                if n.get("value") is not None
            }
            ref = {k: values.get(v) for k, v in IDS.items()}
            if ref["calories"] is None:
                ref["calories"] = values.get(2048, values.get(2047))
            if ref["sugar"] is None:
                ref["sugar"] = values.get(1063)
            if ref["calories"] is None:
                continue
            validate_reference(ref)
            result = (f"USDA FDC {row['fdcId']} · {row['description']}", ref)
            cache[query] = result
            return result
    except (httpx.HTTPError, KeyError, ValueError, TypeError):
        return
