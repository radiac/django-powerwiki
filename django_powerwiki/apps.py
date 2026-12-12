from django.apps import AppConfig
from django.utils.module_loading import autodiscover_modules


class PowerwikiConfig(AppConfig):
    name = "django_powerwiki"
    label = "powerwiki"

    def ready(self):
        # Look for powerwiki extensions
        autodiscover_modules("powerwiki")
