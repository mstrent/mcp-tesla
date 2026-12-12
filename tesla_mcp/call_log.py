"""Log every tool call's arguments and a summary of its result (self-host only).

Registered as the outermost middleware, so it records what the client sent and
what the client got back, after the other middlewares have run. The Tesla token
travels in the HTTP Authorization header, never in the arguments, so it is not
logged. Set TESLA_MCP_LOG_CALLS=0 to turn this off.
"""

from __future__ import annotations

import json
import logging
import os
import time

from fastmcp.server.middleware import Middleware, MiddlewareContext

logger = logging.getLogger("tesla_mcp.calls")

_MAX_ARGS = 4000


def _summarize(result) -> str:
    content = getattr(result, "content", None) or []
    chars = sum(len(getattr(block, "text", "") or "") for block in content)
    parts = [f"{len(content)} content block(s), {chars} chars"]
    structured = getattr(result, "structured_content", None)
    if isinstance(structured, dict):
        inner = structured.get("result", structured)
        if isinstance(inner, dict) and isinstance(inner.get("response"), dict):
            parts.append(f"response keys={sorted(inner['response'])}")
        elif isinstance(inner, dict):
            parts.append(f"keys={sorted(inner)}")
    return ", ".join(parts)


class CallLogMiddleware(Middleware):
    async def on_call_tool(self, context: MiddlewareContext, call_next):
        name = getattr(context.message, "name", None)
        args = getattr(context.message, "arguments", None) or {}
        args_json = json.dumps(args, default=str, ensure_ascii=False)
        if len(args_json) > _MAX_ARGS:
            args_json = args_json[:_MAX_ARGS] + f"... ({len(args_json)} chars)"
        logger.info("[call] %s args=%s", name, args_json)
        start = time.monotonic()
        try:
            result = await call_next(context)
        except Exception as exc:
            logger.info("[call] %s FAILED after %.0f ms: %s", name, (time.monotonic() - start) * 1000, exc)
            raise
        logger.info("[call] %s ok after %.0f ms: %s", name, (time.monotonic() - start) * 1000, _summarize(result))
        return result


def enabled() -> bool:
    return os.environ.get("TESLA_MCP_LOG_CALLS", "1") != "0"
