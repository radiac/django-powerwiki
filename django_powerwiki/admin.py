from django.contrib import admin

from .models import ApiKey, Asset, Page, Wiki, WikiApiPermission, WikiUserPermission


class WikiUserPermissionInline(admin.TabularInline):
    model = WikiUserPermission
    extra = 2
    fields = ["user", "can_edit", "can_manage"]


class WikiAdmin(admin.ModelAdmin):
    list_display = ["title", "slug", "perm_read", "perm_edit", "perm_manage"]
    readonly_fields = ["slug"]
    prepopulated_fields = {"slug_part": ("title",)}
    inlines = [
        WikiUserPermissionInline,
    ]


admin.site.register(Wiki, WikiAdmin)


class PageAdmin(admin.ModelAdmin):
    list_display = ["wiki", "title", "path", "is_locked"]
    list_filter = ("wiki", "is_locked")
    search_fields = ["title", "content"]
    prepopulated_fields = {"path": ("title",)}


admin.site.register(Page, PageAdmin)


class AssetAdmin(admin.ModelAdmin):
    list_display = ["name"]


admin.site.register(Asset, AssetAdmin)


class WikiApiPermissionInline(admin.TabularInline):
    model = WikiApiPermission
    extra = 1
    fields = ["wiki", "can_write"]


@admin.register(ApiKey)
class ApiKeyAdmin(admin.ModelAdmin):
    list_display = [
        "user",
        "name",
        "all_wikis",
        "can_write",
        "created_at",
        "last_used_at",
    ]
    list_filter = ["all_wikis", "can_write"]
    readonly_fields = ["key_hash", "created_at", "last_used_at"]
    search_fields = ["user__username", "name"]
    inlines = [WikiApiPermissionInline]
