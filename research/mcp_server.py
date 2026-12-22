"""Read-only MCP server with two tools. Run: python -m research.mcp_server"""
import json
import os

from mcp.server.mcpserver import MCPServer

from .sources import source_from_env

MAX_CALLS = 8
server = MCPServer("research-sources")
source = source_from_env(dict(os.environ))
calls = 0


def _run(action) -> str:
    """Enforce the call limit here, where the model cannot talk its way past it."""
    global calls
    calls += 1
    if calls > MAX_CALLS:
        return json.dumps({"ok": False, "error": "step limit reached; stop calling tools"})
    try:
        return json.dumps({"ok": True, "result": action()})
    except Exception as error:  # reported to the agent and recorded, never hidden
        return json.dumps({"ok": False, "error": f"{type(error).__name__}: {error}"[:200]})


@server.tool()
def search_pages(query: str) -> str:
    """Search for pages. Returns page ids and titles. Read a page with fetch_page before using it."""
    query = query.strip()
    if not 2 <= len(query) <= 200:
        return _run(lambda: (_ for _ in ()).throw(ValueError("query must be 2 to 200 characters")))
    return _run(lambda: source.search(query))


@server.tool()
def fetch_page(page_id: str) -> str:
    """Read one page. page_id must be an id returned by search_pages."""
    return _run(lambda: source.fetch(page_id.strip()[:80]))


if __name__ == "__main__":
    server.run("stdio")
