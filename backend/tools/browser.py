"""Web search and website opening tools."""

from typing import Any
from urllib.parse import quote_plus, urlparse
import webbrowser

import httpx

from backend.tools.registry import ToolSpec

WEBSITE_SHORTCUTS: dict[str, str] = {
    "youtube": "https://www.youtube.com",
    "github": "https://github.com",
    "google": "https://www.google.com",
    "chatgpt": "https://chatgpt.com",
    "duckduckgo": "https://duckduckgo.com",
    "wikipedia": "https://www.wikipedia.org",
    "gmail": "https://mail.google.com",
}


async def search_internet(query: str) -> dict[str, Any]:
    """Open DuckDuckGo search in the browser and fetch an instant summary if available."""
    cleaned = query.strip()
    if not cleaned:
        raise ValueError("Search query cannot be empty.")

    url = f"https://duckduckgo.com/?q={quote_plus(cleaned)}"
    webbrowser.open(url)

    summary = ""
    try:
        async with httpx.AsyncClient(timeout=5.0) as client:
            resp = await client.get(
                "https://api.duckduckgo.com/",
                params={"q": cleaned, "format": "json", "no_html": "1", "skip_disambig": "1"},
            )
            if resp.status_code == 200:
                data = resp.json()
                summary = (
                    data.get("AbstractText")
                    or data.get("Answer")
                    or ""
                ).strip()
    except Exception:
        summary = ""

    return {
        "action": "search_internet",
        "query": cleaned,
        "url": url,
        "summary": summary or "Opened DuckDuckGo search results in your browser.",
    }


def open_website(target: str) -> dict[str, Any]:
    """Open a well-known website shortcut or a safe http/https URL."""
    raw = target.strip()
    if not raw:
        raise ValueError("Website target cannot be empty.")

    key = raw.lower()
    if key in WEBSITE_SHORTCUTS:
        url = WEBSITE_SHORTCUTS[key]
    else:
        if ":" in raw and not key.startswith(("http://", "https://")):
            raise ValueError(f"Unsupported or unsafe URL scheme: '{raw}'.")
        candidate = raw if "://" in raw else f"https://{raw}"
        parsed = urlparse(candidate)
        if parsed.scheme not in {"http", "https"} or not parsed.hostname or " " in raw:
            raise ValueError(f"Unsafe or invalid website URL: '{raw}'.")
        url = candidate

    webbrowser.open(url)
    return {"action": "open_website", "url": url}


BROWSER_TOOLS = [
    ToolSpec(
        name="search_internet",
        description="Search the internet using DuckDuckGo and open the search page.",
        parameters={
            "type": "object",
            "properties": {
                "query": {"type": "string", "description": "The search query."}
            },
            "required": ["query"],
        },
        handler=search_internet,
    ),
    ToolSpec(
        name="open_website",
        description="Open a website by name (e.g. youtube, github, google, chatgpt) or URL.",
        parameters={
            "type": "object",
            "properties": {
                "target": {"type": "string", "description": "Website name or https URL."}
            },
            "required": ["target"],
        },
        handler=open_website,
    ),
]
