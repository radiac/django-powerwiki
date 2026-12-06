"""
Compatibility shim - the 'powerwiki' package has been renamed to 'django_powerwiki'.

This shim re-exports everything from 'django_powerwiki' so that existing code
continues to work while you migrate. It will be removed in version 1.0.0.

To migrate:

* In ``INSTALLED_APPS``, change ``"powerwiki"`` to ``"django_powerwiki"``.
  No database migration is needed - the app label remains ``"powerwiki"``.
* In your urls, change ``include("powerwiki.urls")`` to
  ``include("django_powerwiki.urls")``.
* In Python imports, replace ``import powerwiki`` / ``from powerwiki import``
  with ``import django_powerwiki`` / ``from django_powerwiki import``.
* In settings which name classes by path, such as ``POWERWIKI_MARKUP_ENGINES``,
  replace ``powerwiki.`` with ``django_powerwiki.``.

Template and static paths (``powerwiki/...``) are unchanged.
"""

import importlib
import sys
import warnings
from importlib.machinery import ModuleSpec


warnings.warn(
    "The 'powerwiki' package has been renamed to 'django_powerwiki'. "
    "Update INSTALLED_APPS and your imports to use 'django_powerwiki'. "
    "The 'powerwiki' compatibility shim will be removed in version 1.0.0.",
    DeprecationWarning,
    stacklevel=2,
)

import django_powerwiki as _pkg  # noqa: E402


class _PowerwikiAliasFinder:
    """
    Resolve ``powerwiki.<name>`` imports as aliases for ``django_powerwiki.<name>``.
    """

    prefix = "powerwiki."

    def find_spec(self, fullname, path, target=None):
        if not fullname.startswith(self.prefix):
            return None
        return ModuleSpec(fullname, self, is_package=True)

    def create_module(self, spec):
        real_name = "django_powerwiki." + spec.name[len(self.prefix) :]
        return importlib.import_module(real_name)

    def exec_module(self, module):
        pass


sys.meta_path.insert(0, _PowerwikiAliasFinder())

# Replace this shim with django_powerwiki itself so that attribute access on the
# ``powerwiki`` name works transparently.
sys.modules["powerwiki"] = _pkg
