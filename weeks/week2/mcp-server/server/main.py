"""Transport entrypoints: stdio (local) and Streamable HTTP (remote, auth required)."""

from __future__ import annotations

import argparse
import os
from pathlib import Path

from dotenv import load_dotenv

for _parent in Path(__file__).resolve().parents:
    if (_parent / "weeks").is_dir() and (_parent / ".env.example").is_file():
        load_dotenv(_parent / ".env")
        break


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Shipment MCP server")
    parser.add_argument(
        "--transport",
        choices=("stdio", "http"),
        default="stdio",
        help="stdio = local Inspector/Cursor; http = Streamable HTTP with bearer auth",
    )
    parser.add_argument("--host", default=os.environ.get("MCP_HOST", "127.0.0.1"))
    parser.add_argument(
        "--port", type=int, default=int(os.environ.get("MCP_PORT", "8000"))
    )
    args = parser.parse_args(argv)

    from .app import create_server

    if args.transport == "stdio":
        mcp = create_server(with_http_auth=False, host=args.host, port=args.port)
        mcp.run(transport="stdio")
        return 0

    mcp = create_server(with_http_auth=True, host=args.host, port=args.port)
    # Prefer explicit streamable-http; fall back if signature differs.
    try:
        mcp.run(transport="streamable-http")
    except TypeError:
        mcp.run(transport="streamable_http")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
