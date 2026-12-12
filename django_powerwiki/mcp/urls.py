from django.urls import path

from .core import view


# No trailing slash - some MCP clients strip it
urlpatterns = [
    path("", view, name="mcp"),
]
