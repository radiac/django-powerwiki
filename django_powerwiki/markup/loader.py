from django.utils.module_loading import import_string

from .. import app_settings


engines = {}


def load_engines():
    for name, path in app_settings.MARKUP_ENGINES.items():
        engines[name] = import_string(path)
    return engines


def get_engine(name):
    # Just sanity check to make sure something odd isn't going on
    if name not in engines:
        raise ValueError(f"Unknown wiki markup engine: {name}")
    return engines[name]


def engine_field_choices():
    return [(name, engines[name].label) for name in app_settings.MARKUP_ENGINES]


def engine_default():
    # Used by migrations, here for completeness
    return app_settings.MARKUP_ENGINE_DEFAULT
