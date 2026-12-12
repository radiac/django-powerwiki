"""
MCP server definition

Import ``server`` from ``django_powerwiki.mcp``, not from here, so that the tools are
registered on it.
"""

from django.http import Http404, HttpResponse
from django.utils import timezone
from django.views.decorators.csrf import csrf_exempt

from django_mcpz.server import MCPServer

from .. import __version__, app_settings
from ..models import ApiKey


def auth(request):
    """
    Authenticate with a powerwiki API key
    """
    header = request.headers.get("Authorization", "")
    if not header.startswith("Bearer "):
        return HttpResponse("Unauthorized", status=401)
    try:
        api_key = ApiKey.objects.select_related("user").get(
            key_hash=ApiKey.hash_key(header[7:])
        )
    except ApiKey.DoesNotExist:
        return HttpResponse("Unauthorized", status=401)
    if not api_key.user.is_active:
        return HttpResponse("Unauthorized", status=401)

    ApiKey.objects.filter(pk=api_key.pk).update(last_used_at=timezone.now())
    request.api_key = api_key
    request.user = api_key.user
    return None


server = MCPServer(
    name="django-powerwiki",
    version=__version__,
    instructions=(
        "Read, search and edit wiki pages. Call help first: it explains the markup"
        " engines, how to link pages, and how to call the other tools. Tools which list"
        " or search return a page of results and a next_offset; call again with that"
        " offset to get more."
    ),
    auth=auth,
)


@csrf_exempt
def view(request):
    """
    The MCP endpoint
    """
    if not app_settings.MCP:
        raise Http404
    return server(request)
