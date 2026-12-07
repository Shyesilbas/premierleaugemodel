"""HTTP helper for the public, keyless JSON and HTML feeds (DFL, ESPN, LaLiga): browser user agent, retries on 429/5xx."""

from __future__ import annotations

import logging
import time
from typing import Any, Optional

import requests

logger = logging.getLogger("public_feeds")

USER_AGENT = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36"
TIMEOUT = 20
RETRIES = 4


def _get(url: str, session: Optional[requests.Session], accept: str) -> Optional[requests.Response]:
    http = session or requests
    for attempt in range(RETRIES):
        try:
            response = http.get(url, headers={"User-Agent": USER_AGENT, "Accept": accept}, timeout=TIMEOUT)
        except requests.RequestException as exc:
            if attempt == RETRIES - 1:
                raise
            logger.debug("Retrying %s after %s", url, exc)
            time.sleep(2 ** attempt)
            continue
        if response.status_code == 404:
            return None
        if response.status_code == 429 or response.status_code >= 500:
            if attempt == RETRIES - 1:
                response.raise_for_status()
            time.sleep(2 ** (attempt + 1))
            continue
        response.raise_for_status()
        return response
    return None


def get_json(url: str, session: Optional[requests.Session] = None) -> Any:
    """GET a JSON document; 404 returns None."""
    response = _get(url, session, "application/json")
    return response.json() if response is not None else None


def get_text(url: str, session: Optional[requests.Session] = None) -> Optional[str]:
    """GET an HTML page; 404 returns None."""
    response = _get(url, session, "text/html")
    return response.text if response is not None else None
