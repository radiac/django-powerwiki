"""
MCP server

``server`` is powerwiki's ``MCPServer``, with all of powerwiki's tools registered on it:
import it from here, not from ``core``, so that the tools are registered first.

``help`` holds the instructions which the ``help`` tool returns.
"""

from .core import auth, server  # noqa: F401
from . import tools  # noqa: F401  Registers the tools on the server
from .tools import help  # noqa: F401
