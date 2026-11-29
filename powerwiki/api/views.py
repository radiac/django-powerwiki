import json

from django.http import JsonResponse
from django.utils import timezone
from django.utils.decorators import method_decorator
from django.views import View
from django.views.decorators.csrf import csrf_exempt

from .. import app_settings
from ..models import ApiKey
from .actions import (
    SEARCH_LIMIT_DEFAULT,
    action_create_page,
    action_get_page,
    action_list_pages,
    action_list_wikis,
    action_search,
    action_update_page,
)


@method_decorator(csrf_exempt, name="dispatch")
class ApiView(View):
    api_key = None

    def auth(self, request):
        auth_header = request.headers.get("Authorization", "")
        if not auth_header.startswith("Bearer "):
            return None
        try:
            api_key = ApiKey.objects.select_related("user").get(
                key_hash=ApiKey.hash_key(auth_header[7:])
            )
        except ApiKey.DoesNotExist:
            return None
        if not api_key.user.is_active:
            return None
        return api_key

    def dispatch(self, request, *args, **kwargs):
        if not app_settings.API:
            return JsonResponse({"error": "Not found"}, status=404)
        self.api_key = self.auth(request)
        if self.api_key is None:
            return JsonResponse({"error": "Unauthorized"}, status=401)
        ApiKey.objects.filter(pk=self.api_key.pk).update(last_used_at=timezone.now())
        return super().dispatch(request, *args, **kwargs)

    def response(self, func, *args, status=200, transform=None, **kwargs):
        """
        Call an action function and map exceptions to HTTP responses

        If a transform is given it is called with the action's result to build the data
        to send.
        """
        try:
            data = func(*args, **kwargs)
            if transform:
                data = transform(data)
            return JsonResponse(data, safe=False, status=status)
        except PermissionError as e:
            return JsonResponse({"error": str(e)}, status=403)
        except LookupError as e:
            return JsonResponse({"error": str(e)}, status=404)
        except ValueError as e:
            return JsonResponse({"error": str(e)}, status=400)

    @staticmethod
    def flag(request, name):
        """
        Check for a boolean query parameter: off if missing, on if given unless it is 0 or false
        """
        return name in request.GET and request.GET[name].lower() not in ("0", "false")

    @staticmethod
    def int_param(request, name, default):
        try:
            return int(request.GET.get(name, default))
        except ValueError:
            return default

    @staticmethod
    def paged(request, found):
        """
        Build a paged response from the result of an action which pages its results

        ``next`` is the url for the next page of results, or null if there are no more.
        """
        next_url = None
        if found["next_offset"] is not None:
            params = request.GET.copy()
            if "limit" in found:
                params["limit"] = found["limit"]
            params["offset"] = found["next_offset"]
            next_url = request.build_absolute_uri(
                f"{request.path}?{params.urlencode()}"
            )
        return {"results": found["results"], "next": next_url}

    def get_data(self, request, **fields):
        """
        Parse the JSON object in the request body

        Pass the fields which must be strings, if given, as ``name=default``.

        Returns (data, None) where data has the fields, or (None, error_response).
        """
        try:
            body = json.loads(request.body)
        except (json.JSONDecodeError, UnicodeDecodeError):
            return None, JsonResponse({"error": "Invalid JSON"}, status=400)
        if not isinstance(body, dict):
            return None, JsonResponse({"error": "Expected a JSON object"}, status=400)

        data = {}
        for name, default in fields.items():
            value = body.get(name, default)
            if value is not None and not isinstance(value, str):
                return None, JsonResponse(
                    {"error": f"'{name}' must be a string"}, status=400
                )
            data[name] = value
        return data, None


class WikiListView(ApiView):
    def get(self, request):
        return self.response(
            action_list_wikis,
            self.api_key,
            offset=self.int_param(request, "offset", 0),
            transform=lambda found: self.paged(request, found),
        )


class PageListView(ApiView):
    def get(self, request, wiki_slug):
        return self.response(
            action_list_pages,
            self.api_key,
            wiki_slug,
            offset=self.int_param(request, "offset", 0),
            transform=lambda found: self.paged(request, found),
        )


class PageDetailView(ApiView):
    def get(self, request, wiki_slug, page_path):
        return self.response(
            action_get_page,
            self.api_key,
            wiki_slug,
            page_path,
            content=self.flag(request, "content"),
            html=self.flag(request, "html"),
            outline=self.flag(request, "outline"),
            base_url=request.build_absolute_uri("/"),
        )

    def post(self, request, wiki_slug, page_path):
        data, error = self.get_data(request, title="", content="", markup_engine=None)
        if error:
            return error
        return self.response(
            action_create_page,
            self.api_key,
            wiki_slug,
            page_path,
            status=201,
            **data,
        )

    def _handle_update(self, request, wiki_slug, page_path):
        data, error = self.get_data(
            request, title=None, content=None, markup_engine=None
        )
        if error:
            return error
        return self.response(
            action_update_page, self.api_key, wiki_slug, page_path, **data
        )

    def put(self, request, wiki_slug, page_path):
        return self._handle_update(request, wiki_slug, page_path)

    def patch(self, request, wiki_slug, page_path):
        return self._handle_update(request, wiki_slug, page_path)

    def delete(self, request, wiki_slug, page_path):
        return self.response(
            action_update_page, self.api_key, wiki_slug, page_path, content=""
        )


class SearchView(ApiView):
    def get(self, request):
        query = request.GET.get("q", "").strip()
        if not query:
            return JsonResponse({"error": "Missing query parameter 'q'"}, status=400)
        wiki_slugs = request.GET.getlist("wiki") or None
        return self.response(
            action_search,
            self.api_key,
            query,
            wiki_slugs=wiki_slugs,
            limit=self.int_param(request, "limit", SEARCH_LIMIT_DEFAULT),
            offset=self.int_param(request, "offset", 0),
            transform=lambda found: self.paged(request, found),
        )
