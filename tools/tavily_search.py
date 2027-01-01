"""Normal (non-pro) Tavily Web Search tools for proposal and requirement research."""

from __future__ import annotations

import asyncio
import json
import os
import urllib.error
import urllib.request
from typing import Any

from langchain.tools import tool

TAVILY_SEARCH_URL = "https://api.tavily.com/search"


def build_proposal_query(challenge_example: str) -> str:
    """Build the standardized proposal research query for a business challenge."""
    return (
        f"ビジネスにおける {challenge_example} という課題を解決するため、"
        "デジタル化されたWebアプリケーションを開発します。\n"
        "課題の背景、潜在的なユーザーとニーズ、解決策となるシーズを調査し、"
        "Webアプリケーションを提案してください。\n"
        "調査結果と提案内容を日本語でまとめ、アプリケーションの要件定義書として出力してください。"
    )


def _read_dotenv_value(var_name: str) -> str | None:
    """Read a variable directly from the project's .env file if present."""
    from pathlib import Path

    env_path = Path(__file__).resolve().parent.parent / ".env"
    if not env_path.is_file():
        return None
    try:
        for raw_line in env_path.read_text(encoding="utf-8").splitlines():
            line = raw_line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, val = line.split("=", 1)
            if key.strip() == var_name:
                cleaned = val.strip().strip('"').strip("'")
                if cleaned:
                    return cleaned
    except OSError:
        return None
    return None


def _get_tavily_api_key() -> str | None:
    """Resolve the Tavily API key, preferring project .env over stale OS env vars.

    Note: On Windows, an existing User-level ``TAVILY_API_KEY`` env var can shadow
    the key in ``.env`` when ``langgraph dev`` loads dotenv with ``override=False``.
    """
    for var_name in ("MDA_DEV_ORGANIZATION_TAVILY", "TAVILY_API_KEY"):
        value = _read_dotenv_value(var_name)
        if value:
            return value
    for var_name in ("MDA_DEV_ORGANIZATION_TAVILY", "TAVILY_API_KEY"):
        value = os.environ.get(var_name, "").strip()
        if value:
            return value
    return None


def _call_tavily_search(
    query: str,
    *,
    max_results: int = 5,
    search_depth: str = "basic",
    include_answer: bool = True,
) -> dict[str, Any]:
    """Call Tavily's standard Search REST API (not Deep Research / Pro)."""
    api_key = _get_tavily_api_key()
    if not api_key:
        raise RuntimeError(
            "Tavily API key is not configured. Set TAVILY_API_KEY or "
            "MDA_DEV_ORGANIZATION_TAVILY in .env."
        )

    payload = {
        "query": query,
        "search_depth": search_depth,  # "basic" = standard web search (not pro/deep research)
        "include_answer": include_answer,
        "max_results": max_results,
    }
    req = urllib.request.Request(
        TAVILY_SEARCH_URL,
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {api_key}",
        },
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=30) as resp:
        return json.loads(resp.read().decode("utf-8"))


def _format_search_response(query: str, data: dict[str, Any]) -> str:
    """Format a Tavily Search API response into readable Markdown."""
    lines = [
        "### Tavily Web Search Query",
        "",
        query.strip(),
        "",
    ]

    answer = data.get("answer")
    if answer:
        lines.extend([
            "### Summary Answer",
            "",
            str(answer).strip(),
            "",
        ])

    results = data.get("results") or []
    lines.append("### Search Results")
    lines.append("")
    if not results:
        lines.append("- No results returned.")
    else:
        for idx, item in enumerate(results, start=1):
            title = item.get("title") or "(No title)"
            url = item.get("url") or ""
            content = (item.get("content") or "").strip()
            score = item.get("score")
            score_text = f" (score: {score:.3f})" if isinstance(score, (int, float)) else ""
            lines.append(f"{idx}. **{title}**{score_text}")
            if url:
                lines.append(f"   - URL: {url}")
            if content:
                lines.append(f"   - Snippet: {content}")

    return "\n".join(lines)


@tool
async def tavily_prompt(challenge_example: str, max_results: int = 5) -> str:
    """Run standard Tavily Web Search (basic, non-pro) using the business challenge prompt template.

    Use this first when starting a new requirements definition from a user's business challenge.

    Args:
        challenge_example: The business challenge or idea to solve with a web application.
        max_results: Maximum number of search results to return (default: 5, range: 1-10).
    """
    query = build_proposal_query(challenge_example)
    clamped_max = max(1, min(int(max_results), 10))
    try:
        data = await asyncio.to_thread(
            _call_tavily_search,
            query,
            max_results=clamped_max,
            search_depth="basic",
            include_answer=True,
        )
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", errors="replace")[:500]
        return f"Tavily Web Search failed (HTTP {exc.code}): {body}"
    except Exception as exc:
        return f"Tavily Web Search failed: {exc}"

    return _format_search_response(query, data)


@tool
async def tavily_web_search(query: str, max_results: int = 5) -> str:
    """Run a standard Tavily Web Search (basic, non-pro) for follow-up research during calibration.

    Use this when reviewing and revising requirement_v0.md -> requirement_r1.md / r2.md / r3.md / r4.md / r5.md
    to resolve ambiguities or unconfirmed requirements.

    Args:
        query: Specific search query string for follow-up investigation.
        max_results: Maximum number of search results to return (default: 5, range: 1-10).
    """
    clamped_max = max(1, min(int(max_results), 10))
    try:
        data = await asyncio.to_thread(
            _call_tavily_search,
            query,
            max_results=clamped_max,
            search_depth="basic",
            include_answer=True,
        )
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", errors="replace")[:500]
        return f"Tavily Web Search failed (HTTP {exc.code}): {body}"
    except Exception as exc:
        return f"Tavily Web Search failed: {exc}"

    return _format_search_response(query, data)
