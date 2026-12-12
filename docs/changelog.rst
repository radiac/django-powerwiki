=================
Powerwiki Changes
=================

Changelog
=========

0.6.0, TBC
----------

Features:

* Optional REST API with granular access control - see :doc:`api` for more info
* Optional MCP server so LLMs can use wikis - see :doc:`mcp`
* Wikis can be nested inside other wikis - see :ref:`nested-wikis`
* New raw HTML markup engine
* Wiki syntax is now built from tags which can be extended - see :ref:`custom-tags`.
* Wiki tags can now be escaped - ``[\[`` writes a literal ``[[``
* Rendered pages are now sanitised using ``nh3``
* Pages track which pages they link to, and show their backlinks
* Assets track which pages use them, and have a new detail page listing them
* Wiki management views with new permission control
* New views listing a wiki's pages as a tree
* Pages which don't exist list their child pages
* Improved searching using cached rendered content
* Improved search when postgres isn't installed
* New ``wiki_update`` management command to refresh caches - see :doc:`commands`

Changes:

* Renamed python package from ``powerwiki`` to ``django_powerwiki`` - see
  `Upgrading from 0.5.1`_ below.
* Drop support for Django before 5.2, and Python before 3.11
* New wikis and pages default to Markdown
* ``POWERWIKI_MARKUP_ENGINES`` is now a dict of names to engine classes
* ``POWERWIKI_MARKUP_ENGINE_DEFAULT`` is now the name, not the engine class
* Per-user wiki permissions no longer have a "can read" option
* The frontend is now plain JavaScript and CSS, so you can customise it with CSS vars
* Page titles in ``[[index:]]`` listings are escaped.
* reStructuredText no longer allows the ``raw`` and ``include`` directives
* Removed zip import
* Wiki slugs, page paths and asset names are always lower case
* Better error handling in wiki tags

Bugfix:

* Fixed a permission check when determining which wikis a user can read
* Fixed saving an empty new page
* reStructuredText errors are shown on the page instead of causing a server error
* Links and index listings no longer crash on tags without a link
* Assets in wikis the viewer cannot read are no longer accessible from other wikis


Upgrading from 0.5.1
~~~~~~~~~~~~~~~~~~~~

* Run ``manage.py wiki_update`` after migrating to update cached data, needed for search

* The Python package name has changed from ``powerwiki`` to ``django_powerwiki``, to be
  consistent with Django's updated
  `packaging guidelines <https://docs.djangoproject.com/en/6.0/intro/reusable-apps/#packaging-your-app>`_.
  The PyPI package is still ``django-powerwiki``.

  ``powerwiki`` still works but will raise a deprecation warning, and will be removed in
  v1.0.0. No database migration is needed - the app label is still ``powerwiki``, so
  table names, migrations and URL namespaces are unchanged.

  You need to update your ``INSTALLED_APPS``::

      INSTALLED_APPS = [
          ...
          # was:
          # "powerwiki",
          # now:
          "django_powerwiki",
      ]

  your urls::

      # was:
      # path("wiki/", include("powerwiki.urls", namespace="powerwiki")),
      # now:
      path("wiki/", include("django_powerwiki.urls", namespace="powerwiki")),

  any imports (``from django_powerwiki.models import Page``), and any settings which
  name classes by path, such as ``POWERWIKI_MARKUP_ENGINES`` (change
  ``powerwiki.markup...`` to ``django_powerwiki.markup...``).

  Note that template and static paths are unchanged.

* Powerwiki now requires ``django-fancy-formset>=1.2.0``, which needs to be installed -
  to your ``INSTALLED_APPS`` add ``"django_fancy_formset"``.

* This release lowercases wiki slugs, page paths and asset names, and the migration will
  apply this to existing records. If you have two which would clash when lowercased, the
  migration will stop, and you will need to rename them manually to avoid the collision,
  before running the migration again.

* Powerwiki now has a REST API by default. Set ``POWERWIKI_API = False`` to turn it off.

* Rendered pages are now sanitised using ``nh3``. Control which HTML tags are allowed
  with ``POWERWIKI_ALLOWED_HTML``.

* ``POWERWIKI_MARKUP_ENGINES`` and ``POWERWIKI_MARKUP_ENGINE_DEFAULT`` have changed.

  To upgrade:

  1. If you customised the wiki engines, you will need to change your settings. Give
     each engine you use a name; the defaults are::

      POWERWIKI_MARKUP_ENGINES = {
          "markdown": "django_powerwiki.markup.md.Markdown",
          "restructuredtext": "django_powerwiki.markup.rest.RestructuredText",
          "plain": "django_powerwiki.markup.plain.PlainText",
          "html": "django_powerwiki.markup.html.Html",
      }
      POWERWIKI_MARKUP_ENGINE_DEFAULT = "markdown"

  2. Run ``migrate``. It uses your settings to rewrite the stored paths to names, using
     the standard names for the built-in engines.

     If a wiki or page uses an engine which your settings don't have a name for, the
     migration will stop and list them without changing anything. This can happen if you
     change the path of one of your engines as part of this upgrade.

     If that happens you will need to rewrite those values by hand first, eg::

        python manage.py shell -c "
        from django_powerwiki.models import Page, Wiki
        for model in (Wiki, Page):
            model.objects.filter(markup_engine='myproject.old.Wikimedia').update(
                markup_engine='wikimedia'
            )
        "


0.5.1, 2025-01-01
-----------------

Bugfix:

* Add missing default wiki logo


0.5.0, 2024-12-31
-----------------

Features:

* Archived wikis
* Global search, smarter wiki selection during search
* Redesigned index page with logo support for easier browsing

Changes:

* Documentation to Read The Docs
* Upgraded codemirror and configured tab to insert spaces
* Drop support for Django 2.2


0.4.0, 2023-05-01
-----------------

Features:

* In-document navigation sidebar (requires JavaScript)
* Enhanced search when using postgresql
* Ability to search multiple wikis at once
* New ``[[index:<path>]]`` tag
* Converts ``->`` into ``→``


Changes:

* New ``Page.depth`` value, requires migration
* Internal API: renamed ``WIKILINK_`` constants to ``TAG_``
* Removed support for Python <3.9 - may still work, no longer tested


0.3.1, 2021-02-20
-----------------

Bugfix:

* Relax path and asset validation rules


0.3.0, 2021-02-20
-----------------

Features:

* Add CodeMirror v5
* Add post-engine processing for ``[[..]]`` wiki links
* reStructuredText markup engine now supports ``:wiki:`` and ``:asset:`` roles for
  slugification consistent with the rest of Powerwiki
* Missing pages and assets are styled differently


Changes:

* Removed support for Python <3.7


Bugfix:

* Emptying a page's contents will delete it
* Cross-wiki linking no longer leaks page paths
* Missing assets no longer cause errors


0.2.2, 2020-12-20
-----------------

Bugfix:

* Correct index template


0.2.1, 2020-09-05
-----------------

Changed:

* Test fixes


0.2.0, 2020-09-05
-----------------

Features:

* Added option to select language


Changed:

* Removed support for Django <2.2
* Updated templates and replaced JS and CSS
* Added example project


0.1.0, 2014-04-25
-----------------

Features:

* Support for multiple wikis with access control
