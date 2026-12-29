"""Process-local admission control. Only anonymous totals are logged."""
import logging
import os
import re
import time
from collections import Counter

import httpx
from fastapi import HTTPException

log = logging.getLogger("uvicorn.error")


class Limits:
    def __init__(self):
        self.minute = int(os.getenv("AI_PER_MINUTE", "10"))
        self.day = int(os.getenv("AI_PER_DAY", "40"))
        self.global_day = int(os.getenv("AI_GLOBAL_DAILY", "500"))
        self.windows = {}
        self.totals = Counter()

    def count(self, event):
        self.totals[event] += 1
        if self.totals[event] % 25 == 0:
            log.info("NutriLens aggregate usage %s", dict(self.totals))

    def check(self, ip=None, owner=None, ai=False):
        # Called on the event loop without await. Check all quotas before
        # charging, so rejected requests don't exhaust the global budget.
        now = time.time()
        pending = []
        for seconds, maximum in [(60, self.minute if ai else 120),
                                 (86400, self.day if ai else 2000)]:
            interval = int(now // seconds)
            if self.windows.get(seconds, (None,))[0] != interval:
                self.windows[seconds] = (interval, Counter())
            counts = self.windows[seconds][1]
            for kind, value, cap in (("ip", ip, maximum), ("owner", owner, maximum),
                                     ("global", True if ai and seconds == 86400 else None, self.global_day)):
                if value is None:
                    continue
                key = (kind, value, ai)
                if counts[key] >= cap or (len(counts) >= 100000 and key not in counts):
                    self.count("rate_limited")
                    raise HTTPException(429, "Usage limit reached. Try again later.",
                                        headers={"Retry-After": str((interval + 1) * seconds - int(now))})
                pending.append((counts, key))
        for counts, key in pending:
            counts[key] += 1
        self.count("analyses" if ai else "requests" if ip else "authenticated")


DESTINATIONS = {
    "api.openai.com": r"/v1/responses",
    "generativelanguage.googleapis.com": r"/v1beta/models/[A-Za-z0-9._-]+:generateContent",
    "api.nal.usda.gov": r"/fdc/v1/foods/search",
}


class ProviderTransport(httpx.AsyncHTTPTransport):
    async def handle_async_request(self, request):
        url = request.url
        pattern = DESTINATIONS.get(url.host)
        if (not pattern or request.method != "POST" or url.scheme != "https"
                or url.port not in (None, 443) or url.userinfo or url.query
                or not re.fullmatch(pattern, url.path)):
            raise httpx.UnsupportedProtocol("Disallowed provider destination")
        return await super().handle_async_request(request)
