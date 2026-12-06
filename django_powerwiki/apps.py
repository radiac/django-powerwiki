from django.apps import AppConfig


class PowerwikiConfig(AppConfig):
    name = "django_powerwiki"
    # Neater in admin, and Preserve existing db tables and migrations
    label = "powerwiki"
