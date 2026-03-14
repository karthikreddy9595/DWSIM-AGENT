"""MCP (Model Context Protocol) server for DWSIM integration."""

from .dwsim_server import DWSIMMCPServer

__all__ = ["DWSIMMCPServer"]

# To run the MCP server for Claude Code:
# python -m app.mcp.mcp_server
