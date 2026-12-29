"""Trusted configuration and owner identity. No provider credentials in browser traffic."""
import hashlib
import hmac
from ipaddress import ip_address
import os
from pathlib import Path
import re
from uuid import UUID

from dotenv import dotenv_values
from fastapi import HTTPException, Request

ROOT = Path(__file__).resolve().parent.parent
LOCAL = {"127.0.0.1", "::1", "testclient"}
SETTINGS = {
    "GEMINI_API_KEY", "OPENAI_API_KEY", "USDA_API_KEY", "GEMINI_MODEL",
    "OPENAI_MODEL", "AI_PROVIDER", "DATABASE_URL", "SQLITE_PATH", "IFCT_FILE",
    "FRONTEND_ORIGIN", "AI_PER_MINUTE", "AI_PER_DAY", "AI_GLOBAL_DAILY",
    "AI_CONCURRENCY", "NUTRILENS_GATEWAY_SECRET", "NUTRILENS_ENV",
    "NUTRISCAN_HOSTED_DEMO", "NUTRISCAN_SCAN_CODE", "NUTRISCAN_ALLOW_SHORT_CODE",
}


def hosted():
    return bool(os.getenv("RENDER")) or os.getenv("NUTRILENS_ENV", "local") != "local"


def hosted_demo():
    return hosted() and os.getenv("NUTRISCAN_HOSTED_DEMO") == "1"


def scan_configured():
    provider = os.getenv("AI_PROVIDER", "gemini")
    key_name = {"gemini": "GEMINI_API_KEY", "openai": "OPENAI_API_KEY"}.get(provider)
    minimum = 6 if os.getenv("NUTRISCAN_ALLOW_SHORT_CODE") == "1" else 32
    return (minimum <= len(os.getenv("NUTRISCAN_SCAN_CODE", "")) <= 256 and bool(key_name and os.getenv(key_name)))


def require_scan_access(request: Request):
    if not hosted_demo():
        return
    if not scan_configured():
        raise HTTPException(503, "Real scans are not configured yet. Explore the sample meal.")
    code = os.environ["NUTRISCAN_SCAN_CODE"]
    supplied = request.headers.getlist("x-nutriscan-access")
    if len(supplied) != 1 or len(supplied[0]) > 256 or not hmac.compare_digest(code.encode(), supplied[0].encode()):
        raise HTTPException(403, "Enter the scan access code to analyze new foods.")


def configure():
    # Hosted deployments never read credential files. Local dotenv files only
    # populate known server settings, without expansion of other environment data.
    if not hosted():
        for path in (ROOT / "backend" / "api.env", ROOT / ".env"):
            if not path.is_file():
                continue
            for name, value in dotenv_values(path, encoding="utf-8-sig", interpolate=False).items():
                if name in SETTINGS and value and value.strip():
                    os.environ.setdefault(name, value.strip())
    os.environ.setdefault("AI_PROVIDER", "gemini")


def gateway_ok(request: Request):
    secret = os.getenv("NUTRILENS_GATEWAY_SECRET", "")
    headers = request.headers.getlist("x-nutrilens-gateway")
    return (len(secret) >= 32 and len(headers) == 1 and
            hmac.compare_digest(secret.encode(), headers[0].encode()))


def client_ip(request: Request):
    if gateway_ok(request):
        try:
            return str(ip_address(request.headers.get("x-nutrilens-client-ip", "")))
        except ValueError:
            raise HTTPException(401, "Invalid gateway identity.") from None
    return request.client.host if request.client else "unknown"


async def identity(request: Request):
    """Only an authenticated upstream may assert a hosted user identity."""
    if not hosted_demo() and (hosted() or os.getenv("NUTRILENS_GATEWAY_SECRET")):
        names = request.headers.getlist("x-nutrilens-user")
        if (not gateway_ok(request) or len(names) != 1 or
                not re.fullmatch(r"[a-zA-Z0-9_.@-]{1,128}", names[0])):
            raise HTTPException(401, "Authenticated gateway required.")
        client_ip(request)
        return hashlib.sha256(b"gateway:" + names[0].encode()).hexdigest()

    if not hosted_demo() and client_ip(request) not in LOCAL:
        raise HTTPException(403, "Local development access only.")
    headers = request.headers.getlist("authorization")
    try:
        if len(headers) != 1 or not headers[0].startswith("Bearer "):
            raise ValueError
        token = UUID(headers[0][7:])
        if token.version != 4 or str(token) != headers[0][7:]:
            raise ValueError
        return hashlib.sha256(token.bytes).hexdigest()
    except ValueError:
        raise HTTPException(401, "A browser session is required.") from None
