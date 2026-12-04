"""RBAC-gated Model Context Protocol (MCP) tool adapter.

Claude's MCP connector lets the model call any remote MCP server's tools
directly, with the API managing auth/tool discovery/error handling (see
https://claude.com/resources/articles/agent-capabilities-api). This module
gives this harness the same capability while keeping the one invariant that
matters most here: **every** tool call -- native or MCP -- passes through
``src/harness/feedforward_guards.py``'s RBAC check before it executes.

``MCPToolAdapter`` is deliberately transport-agnostic: it wraps any callable
that actually performs the MCP tool call, so it works with whichever
version/transport of the official ``mcp`` SDK you use (stdio, SSE, ...)
without this repo taking a hard dependency on it. ``build_stdio_tool_executor``
is an optional convenience that builds that callable using the real ``mcp``
package for a local stdio MCP server, guarded exactly like
``src/providers/litellm_provider.py``.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from src.harness.feedforward_guards import FeedforwardGuards

__all__ = ["MCPToolAdapter", "MCPToolCallResult", "build_stdio_tool_executor"]

ToolExecutor = Callable[[str, dict[str, Any]], str]


@dataclass
class MCPToolCallResult:
    tool_name: str
    content: str
    is_error: bool = False


class MCPToolAdapter:
    """Governs MCP tool calls with the same feedforward RBAC guard used for native tools."""

    def __init__(self, guards: FeedforwardGuards, role: str, tool_executor: ToolExecutor) -> None:
        self.guards = guards
        self.role = role
        self.tool_executor = tool_executor

    def call_tool(self, tool_name: str, arguments: dict[str, Any]) -> MCPToolCallResult:
        """Check RBAC for ``tool_name`` under ``self.role``, then execute it via MCP.

        Raises:
            RBACViolation: if ``self.role`` is not permitted to call ``tool_name``
                (propagated from ``FeedforwardGuards.check_rbac``, fail-closed as always).
        """
        self.guards.check_rbac(self.role, tool_name)
        try:
            content = self.tool_executor(tool_name, arguments)
        except Exception as exc:  # noqa: BLE001 - surfaced as a structured error result
            return MCPToolCallResult(tool_name=tool_name, content=str(exc), is_error=True)
        return MCPToolCallResult(tool_name=tool_name, content=content, is_error=False)


def build_stdio_tool_executor(command: str, args: list[str] | None = None) -> ToolExecutor:
    """Build a real MCP stdio-transport tool executor using the official ``mcp`` SDK.

    Requires ``pip install mcp`` (not a core dependency; add it only if you
    use this). Not exercised by this repo's test suite, which instead tests
    ``MCPToolAdapter``'s RBAC-gating logic against a fake in-process
    executor -- the genuinely reusable contribution here is the governance
    wrapper, not a reimplementation of the MCP transport itself.
    """
    try:
        import asyncio

        from mcp import ClientSession, StdioServerParameters
        from mcp.client.stdio import stdio_client
    except ImportError as exc:  # pragma: no cover - exercised only without the optional dep
        raise ImportError(
            "The `mcp` package is not installed. Install it with `pip install mcp` to use "
            "build_stdio_tool_executor."
        ) from exc

    server_params = StdioServerParameters(command=command, args=args or [])

    def _tool_executor(tool_name: str, arguments: dict[str, Any]) -> str:
        async def _call() -> str:
            async with stdio_client(server_params) as (read, write), ClientSession(read, write) as session:
                await session.initialize()
                result = await session.call_tool(tool_name, arguments)
                return "".join(
                    block.text for block in result.content if getattr(block, "type", None) == "text"
                )

        return asyncio.run(_call())

    return _tool_executor
