import asyncio
from hashlib import sha256
from cachetools import TTLCache
import logging
import os
from contextlib import asynccontextmanager
from io import BytesIO
from pathlib import Path
from fastapi.staticfiles import StaticFiles
import httpx
from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from starlette.datastructures import UploadFile
from starlette.exceptions import HTTPException as StarletteHTTPException
from PIL import Image, ImageOps
from pydantic import BaseModel, ConfigDict, Field
from starlette.concurrency import run_in_threadpool

from .security import identity, configure, client_ip, hosted_demo, scan_configured, require_scan_access
configure()
from .limits import Limits, ProviderTransport
from . import providers
from .engine import example
from .storage import Meal, Store

MAX_BYTES = 10 * 1024 * 1024
TYPES = {"image/jpeg": "JPEG", "image/png": "PNG", "image/webp": "WEBP"}


@asynccontextmanager
async def lifespan(app):
    app.state.store = await run_in_threadpool(Store)
    app.state.limits = Limits()
    # Short-lived, owner-scoped result cache. Never store image bytes.
    app.state.recent = TTLCache(maxsize=64, ttl=120)
    app.state.inferences = asyncio.Semaphore(int(os.getenv("AI_CONCURRENCY", "4")))
    app.state.decoders = asyncio.Semaphore(2)
    try:
        async with httpx.AsyncClient(trust_env=False, follow_redirects=False,
                transport=ProviderTransport(trust_env=False, limits=httpx.Limits(max_connections=12)), timeout=httpx.Timeout(45, connect=8)) as client:
            app.state.ai = providers.Vision(client)
            yield
    finally:
        logging.getLogger("uvicorn.error").info("NutriLens aggregate usage %s", dict(app.state.limits.totals))
        await run_in_threadpool(app.state.store.close)


app = FastAPI(title="NutriScanX", lifespan=lifespan)


async def authenticated(request: Request, owner: str = Depends(identity)):
    request.app.state.limits.check(owner=owner)
    return owner


@app.middleware("http")
async def guard(request: Request, call_next):
    try:
        if request.url.path != "/api/health":
            request.app.state.limits.check(ip=client_ip(request))
        if request.method in {"POST", "PATCH"}:
            length = request.headers.get("content-length", "")
            if len(request.headers.getlist("content-length")) != 1 or "transfer-encoding" in request.headers or not length.isdecimal() or len(length) > 12:
                raise HTTPException(411, "A valid content length is required.")
            if int(length) > (MAX_BYTES + 16384 if request.method == "POST" else 4096):
                raise HTTPException(413, "Request too large.")
        response = await call_next(request)
    except HTTPException as exc:
        response = JSONResponse({"detail": exc.detail}, status_code=exc.status_code, headers=exc.headers)
    except Exception:
        request.app.state.limits.count("internal_errors")
        response = JSONResponse({"detail": "Service unavailable. Please retry."}, status_code=500)
    response.headers["Cache-Control"] = "no-store"
    response.headers["X-Content-Type-Options"] = "nosniff"
    if hosted_demo():
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Content-Security-Policy"] = "default-src 'self'; connect-src 'self'; img-src 'self' blob: data:; font-src 'self'; style-src 'self' 'unsafe-inline'; frame-ancestors 'none'; base-uri 'none'; object-src 'none'"
    return response


app.add_middleware(CORSMiddleware,
    allow_origins=[o.strip() for o in os.getenv("FRONTEND_ORIGIN", "http://localhost:5173").split(",")],
    allow_methods=["GET", "POST", "PATCH", "DELETE"],
    allow_headers=["Authorization", "Content-Type"])


@app.exception_handler(RequestValidationError)
async def invalid(request, exc):
    return JSONResponse({"detail": "Invalid input. Check the file, food name and portion size."}, status_code=422)


def compress(data, mime):
    try:
        with Image.open(BytesIO(data), formats=list(TYPES.values())) as image:
            if TYPES.get(mime) != image.format or getattr(image, "is_animated", False):
                raise HTTPException(415, "Choose a still JPEG, PNG or WebP image.")
            if image.width * image.height > 24_000_000:
                raise HTTPException(413, "Choose a photo up to 24 megapixels.")
            if min(image.size) < 64:
                raise HTTPException(422, "Choose a larger, clearer photo.")
            image.thumbnail((1800, 1800))
            pixels = ImageOps.exif_transpose(image).convert("RGB")
            pixels.info.clear()
            output = BytesIO()
            pixels.save(output, "JPEG", quality=88)
            return output.getvalue()
    except (OSError, ValueError, SyntaxError, Image.DecompressionBombError):
        raise HTTPException(422, "Invalid image. Choose another photo.")


async def infer(request, owner, image=None, label=False, name=None):
    require_scan_access(request)
    state = request.app.state
    key = (owner, label, sha256(image).digest()) if image else None
    if key is not None and key in state.recent:
        state.limits.count("cache_hits")
        return [item.model_copy(deep=True) for item in state.recent[key]]
    if state.inferences.locked():
        state.limits.count("busy")
        raise HTTPException(429, "Analysis is busy. Please retry shortly.")
    ip = client_ip(request)
    state.limits.check(ip, owner, ai=True)

    def admit_retry():
        state.limits.check(ip, owner, ai=True)
        state.limits.count("provider_retries")

    try:
        async with state.inferences:
            result = await asyncio.wait_for(
                providers.analyze(state.ai, image, label, name, retry_admission=admit_retry), 80
            )
            state.limits.count("completed")
            if key is not None:
                state.recent[key] = [item.model_copy(deep=True) for item in result]
            return result
    except (asyncio.TimeoutError, httpx.TimeoutException):
        raise HTTPException(504, "Analysis timed out. Please retry.")
    except (httpx.HTTPError, ValueError, TypeError, KeyError, IndexError):
        raise HTTPException(502, "Analysis service returned an invalid response. Please retry.")


@app.get("/api/health")
async def health():
    return {"status": "ok"}


@app.get("/api/config")
async def config():
    return {"protected_scans": hosted_demo(), "scan_configured": not hosted_demo() or scan_configured()}


@app.get("/api/scan-access")
async def check_scan_access(request: Request, owner: str = Depends(authenticated)):
    require_scan_access(request)
    return {"status": "ok"}


@app.get("/api/sample")
async def sample(owner: str = Depends(authenticated)):
    return Meal.new(example(), sample=True).public()


@app.get("/api/foods")
async def food_options(owner: str = Depends(authenticated)):
    return sorted(name.capitalize() for name in providers.MANUAL)


@app.post("/api/analyze")
async def analyze(request: Request, owner: str = Depends(authenticated)):
    require_scan_access(request)
    if request.headers.get("content-type", "").split(";")[0].strip().lower() != "multipart/form-data":
        raise HTTPException(415, "Submit a multipart photo.")
    try:
        async with request.form(max_files=1, max_fields=1, max_part_size=64) as form:
            file = form.get("file")
            mode = form.get("mode", "meal")
            if (set(form) - {"file", "mode"} or len(form.multi_items()) != len(form)
                    or not isinstance(file, UploadFile) or not file.filename or mode not in ("meal", "label")):
                raise HTTPException(422, "Expected one photo and an optional meal or label mode.")
            if file.content_type not in TYPES or len(file.headers.getlist("content-type")) != 1:
                raise HTTPException(415, "Choose a JPEG, PNG or WebP file.")
            if file.size and file.size > MAX_BYTES:
                raise HTTPException(413, "Choose a photo up to 10 MiB.")
            async with request.app.state.decoders:
                data = await file.read(MAX_BYTES + 1)
                if len(data) > MAX_BYTES:
                    raise HTTPException(413, "Choose a photo up to 10 MiB.")
                image = await run_in_threadpool(compress, data, file.content_type)
                del data
    except HTTPException:
        raise
    except (StarletteHTTPException, ValueError, KeyError):
        raise HTTPException(422, "Invalid multipart upload.")
    items = await infer(request, owner, image, mode == "label")
    return await run_in_threadpool(request.app.state.store.save, owner, Meal.new(items))


class Edit(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True, strict=True)
    index: int = Field(ge=0, le=15)
    name: str | None = Field(None, min_length=1, max_length=120)
    grams: float | None = Field(None, gt=0, le=10000)
    confirm: bool = False
    remove: bool = False


@app.patch("/api/meals/{meal_id}")
async def edit(request: Request, meal_id: str, patch: Edit, owner: str = Depends(authenticated)):
    store = request.app.state.store
    meal = await run_in_threadpool(store.get, owner, meal_id)
    items, i = meal.items, patch.index
    adding = i == len(items)
    if i > len(items) or (adding and (not patch.name or not patch.grams or i >= 15)):
        raise HTTPException(422, "Choose an existing item or add a name and weight (15 items maximum).")
    if patch.remove:
        if adding or len(items) == 1:
            raise HTTPException(422, "A meal needs at least one food.")
        items.pop(i)
    else:
        changed = adding or (patch.name and patch.name != items[i].name)
        if changed:
            try:
                providers.validate_manual_name(patch.name)
            except ValueError:
                raise HTTPException(422, "Enter a food name only.")
            item = (await infer(request, owner, name=patch.name))[0]
            if adding:
                items.append(item)
            else:
                items[i] = item
        elif not patch.confirm and not patch.grams:
            raise HTTPException(422, "No changes requested.")
        item = items[i]
        if patch.grams:
            item.low = round(item.low / item.grams * patch.grams, 8)
            item.high = round(item.high / item.grams * patch.grams, 8)
            item.grams = patch.grams
            if not 0 < item.low <= item.grams <= item.high <= 20000:
                raise HTTPException(422, "Serving range outside supported limits.")
        if patch.confirm and not changed:
            item.clarify = ""
    return await run_in_threadpool(store.save, owner, meal)


@app.get("/api/history")
def history(request: Request, owner: str = Depends(authenticated)):
    return [meal.public() for meal in request.app.state.store.meals(owner)]


@app.delete("/api/meals/{meal_id}", status_code=204)
def delete(request: Request, meal_id: str, owner: str = Depends(authenticated)):
    request.app.state.store.delete(owner, meal_id)


@app.get("/api/meals/{meal_id}/nutrition")
def nutrition(request: Request, meal_id: str, owner: str = Depends(authenticated)):
    return request.app.state.store.get(owner, meal_id).public()


# Same-origin production frontend. Leaving it unmounted keeps local API-only development intact.
FRONTEND_DIST = Path(__file__).resolve().parent.parent / "dist"
if FRONTEND_DIST.is_dir():
    app.mount("/", StaticFiles(directory=FRONTEND_DIST, html=True), name="frontend")
