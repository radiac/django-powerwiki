"""
Powerwiki models
"""

from __future__ import annotations

import hashlib
import json
import mimetypes
import os
import secrets

from bs4 import BeautifulSoup
from django.apps import apps
from django.contrib.auth import get_user_model
from django.contrib.auth.models import AbstractUser, AnonymousUser
from django.core.exceptions import ValidationError
from django.core.validators import RegexValidator
from django.db import connections, models, router, transaction
from django.db.models.functions import Concat, Length, Substr
from django.utils.functional import cached_property
from django.utils.html import mark_safe

from . import app_settings, constants, fields, utils
from .markup.loader import (
    engine_default,
    engine_field_choices,
    get_engine,
    load_engines,
)

#  Preload engines
load_engines()

# Unique strings for marking the match in a search snippet
SNIPPET_START = "[[pw:hl:start]]"
SNIPPET_STOP = "[[pw:hl:stop]]"


class WikiQuerySet(models.QuerySet):
    def active(self):
        return self.filter(archived=False)

    def archived(self):
        return self.filter(archived=True)

    def tree(self) -> list[Wiki]:
        """
        Return a flat list of the wikis in this queryset followed by their descendants

        A wiki whose parent isn't in the queryset is shown at root level

        Sets ``tree_depth`` on each wiki to its depth in this list
        """
        wikis = list(self)
        present = {wiki.pk for wiki in wikis}
        children = {}
        for wiki in wikis:
            key = wiki.parent_id if wiki.parent_id in present else None
            children.setdefault(key, []).append(wiki)

        ordered = []

        def walk(parent_id, depth):
            for wiki in sorted(
                children.get(parent_id, []), key=lambda w: (w.title.lower(), w.slug)
            ):
                wiki.tree_depth = depth
                ordered.append(wiki)
                walk(wiki.pk, depth + 1)

        walk(None, 0)
        return ordered

    def filter_inherited(self, query: models.Q):
        """
        Filter by inherited state (eg permission)

        Applies the query to to each wiki in this queryset and its ancestors.

        For example, with ``a``, ``a.b`` and ``a.b.c``, a query which only ``a``
        matches returns all three. If ``a.b`` matches, it returns that and ``a.b.c``.
        """
        outer = models.OuterRef("slug")
        matching = (
            Wiki.objects.filter(query)
            .annotate(
                outer_head=Substr(outer, 1, Length(models.F("slug")) + 1),
            )
            .filter(
                models.Q(slug=outer)
                | models.Q(outer_head=Concat(models.F("slug"), models.Value(".")))
            )
        )
        return self.filter(models.Exists(matching))

    def can_read(self, user):
        # Superusers get all
        if user.is_superuser:
            return self

        # Everyone gets public
        rules = models.Q(perm_read=constants.PERM_PUBLIC)
        if user.is_staff:
            rules |= models.Q(perm_read=constants.PERM_STAFF)

        if user.is_authenticated:
            rules |= models.Q(perm_read=constants.PERM_USERS)

            # And per-user - if they have a permission they can read
            special_wikis = WikiUserPermission.objects.filter(user=user).values_list(
                "wiki_id", flat=True
            )
            rules |= models.Q(id__in=special_wikis)

        # Anything granted on a wiki also applies to the wikis nested inside it
        return self.filter_inherited(rules)

    def can_manage(self, user):
        """
        Wikis the user can manage
        """
        if user.is_superuser:
            return self

        rules = models.Q()
        if user.is_staff:
            rules |= models.Q(perm_manage=constants.PERM_STAFF)

        if user.is_authenticated:
            managed = WikiUserPermission.objects.filter(
                user=user, can_manage=True
            ).values_list("wiki_id", flat=True)
            rules |= models.Q(id__in=managed)

        return self.filter_inherited(rules) if rules else self.none()

    def can_api_read(self, api_key: ApiKey) -> WikiQuerySet:
        """
        Wikis the key's user can read, and the key is allowed to read
        """
        wikis = self.can_read(api_key.user)
        if api_key.wiki_access is not None:
            wikis = wikis.filter_inherited(models.Q(pk__in=list(api_key.wiki_access)))
        return wikis

    def in_trees(self, slugs):
        """
        Wikis with one of these slugs, and all of their descendants
        """
        rules = models.Q(pk__in=[])
        for slug in slugs:
            rules |= models.Q(slug=slug) | models.Q(slug__istartswith=f"{slug}.")
        return self.filter(rules)


class Wiki(models.Model):
    """
    Wiki
    """

    title = models.CharField(
        max_length=255,
        help_text="Title of the wiki",
    )
    parent = models.ForeignKey(
        "self",
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="children",
        help_text="Parent wiki",
    )
    # Slug with no parents
    slug_part = fields.LowercaseSlugField(
        verbose_name="slug",
        help_text="Slug for the wiki",
    )
    slug = fields.LowercaseTextField(
        unique=True,
        editable=False,
        blank=True,
        help_text="Full slug, including parents",
    )
    description = models.TextField(blank=True, help_text="Description of wiki")
    logo = models.ImageField(blank=True, null=True)
    archived = models.BooleanField(
        default=False,
        help_text="Archived wikis are available but hidden from normal use",
    )
    perm_read = models.IntegerField(
        default=constants.PERM_SU,
        choices=constants.PERM_CHOICES,
        verbose_name="Read permission",
        help_text="Default read permissions",
    )
    perm_edit = models.IntegerField(
        default=constants.PERM_SU,
        choices=constants.PERM_CHOICES,
        verbose_name="Edit permission",
        help_text="Default edit permissions",
    )
    perm_manage = models.IntegerField(
        default=constants.PERM_SU,
        choices=constants.MANAGE_PERM_CHOICES,
        verbose_name="Manage permission",
        help_text="Who can manage wiki settings",
    )
    markup_engine = models.CharField(
        max_length=255,
        default=engine_default,
        choices=engine_field_choices,
    )
    users = models.ManyToManyField(
        get_user_model(), through="WikiUserPermission", related_name="wikis"
    )

    objects = WikiQuerySet.as_manager()

    class Meta:
        ordering = ("title",)
        constraints = [
            # Slugs are unique among siblings
            models.UniqueConstraint(
                fields=["parent", "slug_part"],
                name="powerwiki_unique_wiki_slug_part_per_parent",
            ),
            # Null for root wikis need their own rule
            models.UniqueConstraint(
                fields=["slug_part"],
                condition=models.Q(parent__isnull=True),
                name="powerwiki_unique_root_wiki_slug_part",
            ),
        ]

    def __str__(self):
        return "%s" % self.title

    def check_parent(self):
        """
        Check the parent isn't this wiki or one of its descendants
        """
        parent = self.parent
        if parent is None or self.pk is None:
            return
        if parent.pk == self.pk or parent.ancestors().filter(pk=self.pk).exists():
            raise ValidationError(
                {"parent": "A wiki cannot be nested inside itself or its children"}
            )

    def clean(self):
        super().clean()
        self.check_parent()

        # Existing nested wikis are left alone, but need to be checked
        if not app_settings.NESTED and self.parent_id:
            current = None
            if self.pk:
                current = (
                    Wiki.objects.filter(pk=self.pk)
                    .values_list("parent_id", flat=True)
                    .first()
                )
            if current != self.parent_id:
                raise ValidationError(
                    {"parent": "The parent cannot be changed while nesting is off"}
                )

    def save(self, *args, **kwargs):
        self.check_parent()
        old_slug = None
        if self.pk:
            old_slug = (
                Wiki.objects.filter(pk=self.pk).values_list("slug", flat=True).first()
            )

        # Never set the slug directly: it's always built from the parent and slug_part
        self.slug = (
            f"{self.parent.slug}.{self.slug_part}" if self.parent_id else self.slug_part
        )

        update_fields = kwargs.get("update_fields")
        if update_fields is not None and {"slug_part", "parent", "parent_id"} & set(
            update_fields
        ):
            kwargs["update_fields"] = {*update_fields, "slug"}

        with transaction.atomic():
            super().save(*args, **kwargs)
            if old_slug and old_slug != self.slug:
                # Renamed or moved - bring the descendants with it
                Wiki.objects.filter(slug__startswith=f"{old_slug}.").update(
                    slug=Concat(
                        models.Value(self.slug),
                        Substr("slug", len(old_slug) + 1),
                    )
                )

    @property
    def depth(self) -> int:
        """
        How many wikis this wiki is nested inside
        """
        return self.slug.count(".")

    def descendants(self) -> WikiQuerySet:
        """
        All wikis nested inside this one, at any depth
        """
        return Wiki.objects.filter(slug__startswith=f"{self.slug}.")

    def ancestors(self) -> WikiQuerySet:
        """
        All wikis this wiki is nested inside, at any depth
        """
        parts = self.slug.split(".")[:-1]
        return Wiki.objects.filter(
            slug__in=[".".join(parts[: i + 1]) for i in range(len(parts))]
        )

    def get_absolute_url(self):
        return utils.reverse_to_page(
            "powerwiki:page", self.slug, app_settings.FRONT_PATH
        )

    def lineage(self) -> list[Wiki]:
        """
        This wiki and every wiki it is nested inside, nearest first
        """
        if not self.parent_id:
            return [self]
        return [self, *sorted(self.ancestors(), key=lambda w: -len(w.slug))]

    def get_user_permissions(self, user) -> list[WikiUserPermission]:
        """
        Per-user permissions which apply to this wiki, including those on parents
        """
        if not user.is_authenticated:
            return []
        return list(
            WikiUserPermission.objects.filter(
                user=user, wiki__in=[w.pk for w in self.lineage()]
            )
        )

    def can_read(self, user) -> bool:
        """
        Check that the user can read
        """
        lineage = self.lineage()
        if any(utils.has_permission(user, w.perm_read) for w in lineage):
            return True
        if not user.is_authenticated:
            return False
        return WikiUserPermission.objects.filter(
            user=user, wiki__in=[w.pk for w in lineage]
        ).exists()

    def can_edit(self, user) -> bool:
        """
        Check that the user can edit
        """
        if any(utils.has_permission(user, w.perm_edit) for w in self.lineage()):
            return True
        return any(p.can_edit for p in self.get_user_permissions(user))

    def can_manage(self, user) -> bool:
        """
        Check that the user can manage the wiki's settings
        """
        if any(utils.has_permission(user, w.perm_manage) for w in self.lineage()):
            return True
        return any(p.can_manage for p in self.get_user_permissions(user))

    def get_api_access(self, api_key: ApiKey) -> dict[int, bool] | None:
        """
        The key's rules which apply to this wiki, as {wiki_id: can_write}
        """
        access = api_key.wiki_access
        if access is None:
            return None
        return {w.pk: access[w.pk] for w in self.lineage() if w.pk in access}

    def can_api_read(self, api_key: ApiKey) -> bool:
        """
        Check that the key's user can read this wiki, and that the key is allowed to
        """
        if not self.can_read(api_key.user):
            return False
        access = self.get_api_access(api_key)
        return access is None or bool(access)

    def can_api_write(self, api_key: ApiKey) -> bool:
        """
        Check that the key's user can edit this wiki, and that the key is allowed to
        """
        if not self.can_edit(api_key.user):
            return False
        access = self.get_api_access(api_key)
        if access is None:
            return api_key.can_write
        return any(access.values())

    def page_tree(self):
        """
        Return all pages in this wiki as a nested tree

        Each node is a dict of title, url, exists and children. Parents which don't
        exist as pages are included as nodes with exists=False.
        """
        all_pages = {page.path: page for page in self.pages.order_by("path")}

        # Collect all paths including any missing ancestors
        all_paths = set(all_pages)
        for path in list(all_paths):
            parts = path.split("/")
            for i in range(1, len(parts)):
                all_paths.add("/".join(parts[:i]))

        nodes = {}
        for path in sorted(all_paths):
            page = all_pages.get(path)
            nodes[path] = {
                "title": page.title if page else utils.title_from_path(path),
                "url": utils.reverse_to_page("powerwiki:page", self.slug, path),
                "exists": page is not None,
                "children": [],
            }

        # Wire up children
        roots = []
        for path, node in nodes.items():
            parent_path, _, _ = path.rpartition("/")
            if parent_path:
                nodes[parent_path]["children"].append(node)
            else:
                roots.append(node)

        return roots

    def gen_breadcrumbs(self, page_path=None):
        """
        Given a wiki and page path, build breadcrumbs
        """
        breadcrumbs = [
            {"title": self.title, "class": "", "url": self.get_absolute_url()}
        ]
        if page_path and page_path != app_settings.FRONT_PATH:
            path_root = ""
            for path_fragment in page_path.split("/"):
                path = path_root + path_fragment
                try:
                    crumb = Page.objects.select_related("wiki").get(
                        wiki=self, path=path
                    )
                    breadcrumbs.append(
                        {
                            "title": crumb.full_title(),
                            "class": "",
                            "url": crumb.get_absolute_url(),
                        }
                    )
                except Page.DoesNotExist:
                    breadcrumbs.append(
                        {
                            "title": utils.title_from_path(path_fragment),
                            "class": " doesnotexist",
                            "url": utils.reverse_to_page(
                                "powerwiki:page-edit",
                                self.slug,
                                path,
                            ),
                        }
                    )
                path_root += path_fragment + "/"
        return breadcrumbs


class WikiUserPermission(models.Model):
    """
    Per-user access to a wiki, on top of the wiki's general permissions

    Having a permission at all means the user can read the wiki.
    """

    user = models.ForeignKey(
        get_user_model(), related_name="wiki_permissions", on_delete=models.CASCADE
    )
    wiki = models.ForeignKey(
        Wiki, related_name="user_permissions", on_delete=models.CASCADE
    )
    can_edit = models.BooleanField(default=False, help_text="User can edit the wiki")
    can_manage = models.BooleanField(
        default=False, help_text="User can manage wiki settings"
    )

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["user", "wiki"], name="powerwiki_unique_user_wiki_permission"
            )
        ]


class ApiKey(models.Model):
    """
    A key for API access on behalf of a user

    A key never gives its user more access than they have themselves.
    """

    user = models.ForeignKey(
        get_user_model(),
        related_name="powerwiki_api_keys",
        on_delete=models.CASCADE,
    )
    name = models.CharField(max_length=100, help_text="Friendly label for this key")
    key_hash = models.CharField(
        max_length=64,
        unique=True,
        help_text="SHA-256 hex digest of the raw API key",
    )
    all_wikis = models.BooleanField(
        default=False,
        help_text="Access all of the owner's wikis. Leave off to use specific wiki grants.",
    )
    can_write = models.BooleanField(
        default=False,
        help_text=(
            "Key can create, edit and delete pages. Only applies to keys which are not"
            " restricted to specific wikis."
        ),
    )
    wikis = models.ManyToManyField(
        Wiki, through="WikiApiPermission", related_name="api_keys", blank=True
    )
    created_at = models.DateTimeField(auto_now_add=True)
    last_used_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ("-created_at",)

    def __str__(self):
        return f"{self.user} - {self.name}"

    @staticmethod
    def generate() -> tuple[str, str]:
        """
        Generate a key, returning (raw_key, key_hash)

        Only store the hash; the raw key can only be shown once.
        """
        raw = "pwk_" + secrets.token_urlsafe(32)
        return raw, ApiKey.hash_key(raw)

    @staticmethod
    def hash_key(raw: str) -> str:
        return hashlib.sha256(raw.encode()).hexdigest()

    @cached_property
    def wiki_access(self) -> dict[int, bool] | None:
        """
        The wikis this key is restricted to, as {wiki_id: can_write}

        None means all wikis. An empty mapping grants access to no wikis.
        """
        if self.all_wikis:
            return None
        return dict(self.wiki_permissions.values_list("wiki_id", "can_write"))


class WikiApiPermission(models.Model):
    """
    Restrict a key to specific wikis
    """

    api_key = models.ForeignKey(
        ApiKey, related_name="wiki_permissions", on_delete=models.CASCADE
    )
    wiki = models.ForeignKey(
        Wiki, related_name="api_key_permissions", on_delete=models.CASCADE
    )
    can_write = models.BooleanField(
        default=False, help_text="Key can write to this wiki"
    )

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["api_key", "wiki"], name="powerwiki_unique_key_wiki_permission"
            )
        ]


class SearchResults:
    """
    Search results container that acts like a queryset of Pages

    Postgres will already have a ``snippet`` showing the context of the matches, but
    sqlite won't. This ensures every Page has a snippet.
    """

    def __init__(self, queryset, terms: list[str] | None = None):
        """
        Args:
            queryset: the matching pages, in order
            terms: the search terms to build snippets from. Not needed if the queryset
                already provides a ``snippet`` annotation, as it does on postgres.

        Use ``PageQuerySet.add_snippets()`` to create one from a queryset.
        """
        self.queryset = queryset
        self.terms = terms
        self._count = None

    def add_snippets(self, pages):
        """
        Add snippets to the pages fetched from ``queryset``, and return them
        """
        if self.terms:
            for page in pages:
                page.snippet = page.get_search_snippet(self.terms)
        return pages

    def __iter__(self):
        return iter(self.add_snippets(list(self.queryset)))

    def __getitem__(self, key):
        if isinstance(key, slice):
            return self.add_snippets(list(self.queryset[key]))
        return self.add_snippets([self.queryset[key]])[0]

    def __len__(self):
        if self._count is None:
            self._count = self.queryset.count()
        return self._count

    def __bool__(self):
        return self.queryset.exists()


class PageQuerySet(models.QuerySet):
    def add_snippets(
        self, query: str | None = None, terms: list[str] | None = None
    ) -> SearchResults:
        """
        Turn a queryset of pages into SearchResults to ensure snippets on non-postgres

        Args:
            query: the search query to build snippets from; or
            terms: the search terms, if the query was already split
        """
        if apps.is_installed("django.contrib.postgres") and (
            connections[self.db].vendor == "postgresql"
        ):
            # Postgres adds the snippet to the queryset
            terms = None
        elif terms is None and query is not None:
            terms = [t for t in query.split() if t]
        return SearchResults(self, terms)

    def search(self, query: str, snippets: bool = True) -> SearchResults | PageQuerySet:
        """
        Find pages matching the query, best match first

        By default, this calls ``self.add_snippets`` at the end. Pass ``snippets=False``
        to get the plain queryset instead.
        """
        if apps.is_installed("django.contrib.postgres") and (
            connections[self.db].vendor == "postgresql"
        ):
            results = self._search_postgres(query)
        else:
            results = self._search_simple(query)
        return results.add_snippets(query) if snippets else results

    def _search_simple(self, query: str) -> PageQuerySet:
        """
        Plain field search, which works on any database
        """
        terms = [t for t in query.split() if t]
        if not terms:
            return self.none()

        # Each term must appear in title or content
        # (AND across terms, OR across fields)
        q = models.Q()
        title_match = models.Q()
        for term in terms:
            q &= models.Q(title__icontains=term) | models.Q(search_text__icontains=term)
            title_match |= models.Q(title__icontains=term)
        return (
            self.filter(q)
            # Pages with a term in the title first, then a stable order for paging
            .annotate(
                title_match=models.Case(
                    models.When(title_match, then=0),
                    default=1,
                    output_field=models.IntegerField(),
                )
            )
            .order_by("title_match", "path", "pk")
        )

    def _search_postgres(self, query: str) -> PageQuerySet:
        """
        Postgres full text search

        Uses the database's default text search configuration.
        """
        from django.contrib.postgres.search import (
            SearchHeadline,
            SearchQuery,
            SearchRank,
            SearchVector,
        )

        search_vector = SearchVector("title", weight="A") + SearchVector(
            "search_text", weight="B"
        )
        search_query = SearchQuery(query)

        search_snippet = SearchHeadline(
            "search_text",
            search_query,
            min_words=30,
            max_words=100,
            start_sel=SNIPPET_START,
            stop_sel=SNIPPET_STOP,
        )

        return (
            self.annotate(
                search=search_vector,
                rank=SearchRank(search_vector, search_query),
                snippet=search_snippet,
            )
            .filter(search=search_query)  # .filter(rank__gte=0.3)
            .order_by("-rank", "pk")
        )


class Page(models.Model):
    """
    Wiki page
    """

    wiki = models.ForeignKey(Wiki, related_name="pages", on_delete=models.CASCADE)
    title = models.CharField(
        max_length=255,
        help_text="Title of the page",
    )
    path = fields.LowercaseCharField(
        max_length=100,
        validators=[
            RegexValidator(
                r"^[a-z0-9][a-z0-9_\-]*(/[a-z0-9][a-z0-9_\-]*)*$",
                (
                    "A path can only be lowercase, numbers, hyphens and underscores, "
                    "using forward slashes to separate sub-pages, "
                    "with each page starting with a lowercase or number."
                ),
                "invalid",
            )
        ],
        help_text="Path for the page, under the wiki root",
    )
    depth = models.PositiveIntegerField(default=0)
    is_locked = models.BooleanField(
        default=False,
        help_text="If locked, can only be edited by wiki admin",
    )
    content = models.TextField(blank=True, help_text="Page content")
    markup_engine = models.CharField(
        max_length=255,
        default=engine_default,
        choices=engine_field_choices,
    )

    # Plain text of the rendered page, for search - see ``update_cache``
    search_text = models.TextField(blank=True, default="", editable=False)

    # Links from this `content` to other wiki pages
    links = models.ManyToManyField(
        "self",
        symmetrical=False,
        related_name="backlinks",
        blank=True,
    )

    # Track `links` whether the pages exist or not
    refs = models.JSONField(default=list, blank=True, editable=False)

    objects = PageQuerySet.as_manager()

    class Meta:
        unique_together = ("wiki", "path")
        ordering = ("title",)

    def __str__(self):
        return self.title

    def save(
        self, force_insert=False, force_update=False, using=None, update_fields=None
    ):
        self.depth = self.path.count("/")
        created = self._state.adding
        using = using or router.db_for_write(type(self), instance=self)
        with transaction.atomic(using=using):
            super().save(
                force_insert=force_insert,
                force_update=force_update,
                using=using,
                update_fields=update_fields,
            )
            self.update_cache()
            if created:
                # Check for any links that linked to this page before it was created
                ref = f"{self.wiki.slug}:{self.path}"
                match = models.Q(refs__icontains=json.dumps(ref)) | models.Q(
                    refs__icontains=json.dumps(ref, ensure_ascii=False)
                )
                self.backlinks.add(
                    *Page.objects.using(using).filter(match).exclude(pk=self.pk)
                )

    def get_absolute_url(self):
        return utils.reverse_to_page("powerwiki:page", self.wiki.slug, self.path)

    def get_edit_url(self):
        return utils.reverse_to_page("powerwiki:page-edit", self.wiki.slug, self.path)

    def as_ref(self) -> dict:
        """
        A short description of the page, for lists of pages in the API
        """
        return {
            "id": self.id,
            "wiki_slug": self.wiki.slug,
            "wiki_title": self.wiki.title,
            "path": self.path,
            "title": self.title,
        }

    def full_title(self):
        return "%s" % (self.title)

    def gen_breadcrumbs(self):
        return self.wiki.gen_breadcrumbs(self.path)

    def get_search_snippet(self, terms: list[str]) -> str:
        """
        Build a snippet for a search - the content around the first match

        Used by non-postgres search
        """
        content = self.search_text
        lower_content = content.lower()
        # Find the earliest match of any term
        pos = -1
        matched_term = ""
        for term in terms:
            p = lower_content.find(term.lower())
            if p != -1 and (pos == -1 or p < pos):
                pos = p
                matched_term = term

        if pos == -1:
            snippet = content[:200].strip()
            return snippet + ("..." if len(content) > 200 else "")

        start = max(0, pos - 100)
        end = min(len(content), pos + len(matched_term) + 100)
        snippet = content[start:end].strip()
        if start > 0:
            snippet = "..." + snippet
        if end < len(content):
            snippet = snippet + "..."

        lower_snippet = snippet.lower()
        match_pos = lower_snippet.find(matched_term.lower())
        if match_pos != -1:
            snippet = (
                snippet[:match_pos]
                + SNIPPET_START
                + snippet[match_pos : match_pos + len(matched_term)]
                + SNIPPET_STOP
                + snippet[match_pos + len(matched_term) :]
            )
        return snippet

    def render_content(
        self,
        user: AbstractUser,
        base_url: str = "",
        cache: bool = False,
        api_key: ApiKey | None = None,
        state: dict | None = None,
    ):
        """
        Render the page to html for the user

        Arguments:
            base_url (str): If set, links and media will be absolute
            cache (bool): If True, this is being used to build cached data
            api_key (ApiKey): If set, check API key access
            state (dict): If set, shared with the tags and hooks
        """
        engine_class = get_engine(self.markup_engine)
        engine = engine_class(wiki=self.wiki, page=self)
        html = engine.render(
            self.content, user=user, cache=cache, api_key=api_key, state=state
        )
        if base_url:
            from .html import make_absolute

            html = make_absolute(html, base_url)
        return mark_safe(html)

    def update_cache(self):
        """
        Update data cached from the rendered page
        """
        from .html import find_resolved

        page_queryset = Page.objects.using(self._state.db)
        html = str(self.render_content(AnonymousUser(), cache=True))
        soup = BeautifulSoup(html, features=app_settings.HTML_PARSER)

        # Find assets
        assets = {
            name
            for wiki_slug, name in find_resolved(
                soup, constants.SCHEME_ASSET, "asset_name"
            )
            if wiki_slug == self.wiki.slug
        }
        self.assets.set(
            Asset.objects.using(self._state.db).filter(wiki=self.wiki, name__in=assets)
        )

        # Find links to wiki pages whether they exist or not
        pages = find_resolved(soup, constants.SCHEME_WIKI, "page_path")
        pages.discard((self.wiki.slug, self.path))
        self.refs = sorted(f"{wiki_slug}:{path}" for wiki_slug, path in pages)
        page_queryset.filter(pk=self.pk).update(refs=self.refs)

        # Link to the ones which exist
        match_pages = models.Q(pk__in=[])
        for wiki_slug, path in pages:
            match_pages |= models.Q(wiki__slug=wiki_slug, path=path)
        self.links.set(page_queryset.filter(match_pages))

        # Strip tags and clean whitespace
        self.search_text = " ".join(soup.get_text(" ").split())
        page_queryset.filter(pk=self.pk).update(search_text=self.search_text)


def asset_upload_to(asset, filename):
    return os.path.join("powerwiki", asset.wiki.slug, filename)


class Asset(models.Model):
    """
    Wiki asset
    """

    wiki = models.ForeignKey(Wiki, related_name="assets", on_delete=models.CASCADE)
    name = fields.LowercaseSlugField(help_text="Internal name for the asset")
    file = models.FileField(upload_to=asset_upload_to)
    pages = models.ManyToManyField(
        "Page",
        related_name="assets",
        blank=True,
        help_text="Pages that reference this asset",
    )

    @property
    def is_image(self) -> bool:
        mimetype, _ = mimetypes.guess_type(self.file.name)
        return bool(mimetype and mimetype.startswith("image/"))

    def get_absolute_url(self):
        """
        Asset download url
        """
        return utils.reverse_to_asset("powerwiki:asset", self.wiki.slug, self.name)

    def get_edit_url(self):
        return utils.reverse_to_asset("powerwiki:asset-edit", self.wiki.slug, self.name)

    def get_media_url(self):
        return self.file.url
