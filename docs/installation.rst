============
Installation
============

#. Install ``django-powerwiki`` from `PyPI <https://pypi.org/project/django-powerwiki/>`_::

    pip install django-powerwiki


#. Add to ``INSTALLED_APPS``::

      INSTALLED_APPS = (
          ...
          "django_fancy_formset",
          "django_powerwiki",
      )

   Note you're also adding the dependency ``django_fancy_formset``.

   If you're using postgresql, also add ``"django.contrib.postgres"`` for full text
   search support.


#. Configure, for example::

    POWERWIKI_MARKUP_ENGINES = {
        "restructuredtext": "django_powerwiki.markup.rest.RestructuredText",
        "wikimedia": "myproject.markup.Wikimedia",
    }
    POWERWIKI_MARKUP_ENGINE_DEFAULT = "restructuredtext"
    POWERWIKI_SINGLE_MODE = True

    See `Configuration <configuration>`_ below for all configuration options.


#.  Add the project to your ``urls.py``, for example::

        path('wiki/', include('django_powerwiki.urls', namespace='powerwiki')),


#.  Configure your templates and styles so Powerwiki can render what it needs to.

    Powerwiki expects your site ``base.html`` to have ``title``, ``css`` and ``content``
    blocks.

    See `Templates`_ for more details.


Configuration
=============

``POWERWIKI_SINGLE_MODE``
    If ``True``, run in single wiki mode - no wiki slugs, the top level url will be the
    index page of the wiki.

    If ``False``, run in multiple wiki mode - wiki slugs, the top level url will be a
    list of available wikis.

    Default is multiple wiki mode::

        POWERWIKI_SINGLE_MODE = False


``POWERWIKI_SINGLE_SLUG``
    In single wiki mode, this is the slug given to the wiki internally. This will be
    used in the url if the wiki ever moves to multiple wikis, otherwise it is not used.

    Default::

        POWERWIKI_SINGLE_SLUG = "default"


``POWERWIKI_API``
    If ``True``, enable the :doc:`REST API <api>` and the page where users create and
    manage their API keys.

    If ``False`` the API returns ``404``.

    Default::

        POWERWIKI_API = True


``POWERWIKI_MCP``
    If ``True``, enable the :doc:`MCP server <mcp>`.

    If ``False`` the MCP endpoint returns ``404``.

    Default::

        POWERWIKI_MCP = True


``POWERWIKI_LIST_USERS``
    Tells powerwiki if it's ok to list all system users.

    This is used to determine who a wiki manager can see in the user dropdown.

    If ``False``, staff and superusers can choose from every user, but wiki managers
    can only choose from users who already have an explicit grant on that wiki.
    Use this when you don't want non-staff managers to know who else is on the system.

    If ``True``, managers can choose from every user on the site. Use this when you
    are happy for managers to know everyone on the system.

    Default::

        POWERWIKI_LIST_USERS = False


``POWERWIKI_PERM_INDEX``
    Permission for who can see the wiki index page in multiple wiki mode.

    This should be one of the permission constants in ``django_powerwiki.constants``:

    * ``PERM_SU`` - Superusers only
    * ``PERM_STAFF`` - Staff and superusers
    * ``PERM_USERS`` - Users, staff and superusers
    * ``PERM_PUBLIC`` - Everyone

    Default::

        from django_powerwiki.constants import PERM_PUBLIC
        POWERWIKI_PERM_INDEX = PERM_PUBLIC


``POWERWIKI_FRONT_PATH``
    Path for the front page of the wiki. Used internally, and used for linking to the
    named page. You will normally not need to change this.

    Default::

        POWERWIKI_FRONT_PATH = "index"


``POWERWIKI_LINK_TAGS``
    List of tag and attribute pairs to look for wiki links.

    Default::

        POWERWIKI_LINK_TAGS = [
            ("a", "href"),
            ("img", "src"),
        ]


``POWERWIKI_LINK_TAG_CONTAINERS``
    If the tags substituted by ``POWERWIKI_LINK_TAGS`` are empty, these are the tags
    which get the target page title as the link body.

    For example: ``<a href="some/page"></a>`` becomes
    ``<a href="/wiki/some/page/">Some Page</a>``.

    Default::

        POWERWIKI_LINK_TAG_CONTAINERS = ["a"]


``POWERWIKI_MARKUP_ENGINES``
    Dict of available markup engines.

    The key is the name used internally and stored in the database, the value is the
    path to its class.

    Default::

        POWERWIKI_MARKUP_ENGINES = {
            "markdown": "django_powerwiki.markup.md.Markdown",
            "restructuredtext": "django_powerwiki.markup.rest.RestructuredText",
            "plain": "django_powerwiki.markup.plain.PlainText",
            "html": "django_powerwiki.markup.html.Html",
        }

    Powerwiki will raise an error if this is not a dict.


``POWERWIKI_MARKUP_ENGINE_DEFAULT``
    Name of the default markup engine to use.

    Must be a name in ``POWERWIKI_MARKUP_ENGINES``, or Powerwiki will raise an error.

    Default::

        POWERWIKI_MARKUP_ENGINE_DEFAULT = "markdown"


``POWERWIKI_ALLOWED_HTML``
    Controls which HTML is allowed in rendered pages.

    Markup is rendered then passed through `nh3 <https://pypi.org/project/nh3/>`_ to
    make it safe.

    This is a dict of arguments for ``nh3.clean``. The default allows what the built-in
    markup engines produce. It does not allow scripts, forms or embeds, for example.

    Anything you set replaces the default for that key, so to add to it, start from the
    defaults in ``django_powerwiki.constants``::

        from django_powerwiki.constants import ALLOWED_HTML_DEFAULT

        POWERWIKI_ALLOWED_HTML = {
            **ALLOWED_HTML_DEFAULT,
            "tags": ALLOWED_HTML_DEFAULT["tags"] | {"video"},
        }

    Default is the strict list in ``django_powerwiki.constants.ALLOWED_HTML_DEFAULT``.


``POWERWIKI_NESTED``
    Allow wikis to be nested inside other wikis - see :ref:`nested-wikis`.

    This only controls whether nested wikis can be created or moved. Existing nested
    wikis are unchanged if you set this to False.

    Default::

        POWERWIKI_NESTED = False


``POWERWIKI_HTML_PARSER``
    HTML parser for BeautifulSoup. The default is the most supported, but there are
    faster parsers available if installed - see BeautifulSoup docs for more details.

    Default::

        POWERWIKI_HTML_PARSER = "html.parser"


Templates
=========

See the example project for a suggestion of how to set up your templates.

Powerwiki templates inherit from ``templates/powerwiki/base.html``, which in turn
inherits from ``templates/base.html``.

They expect the base template to use the following variables:

``{{ title }}``
    The page title. Should be used in the head ``<title>`` tag, and shown at the top of
    the page body.

``{{ body_class }}``
    A class name to add to the ``<body>`` tag based on the current page.


The base template should also provide the following blocks:

``{% block js %}{% endblock %}``
    Insert powerwiki JavaScript into the page.

``{% block css %}{% endblock %}``
    Insert powerwiki CSS into the page. This provides layout only.

    The parent container of the ``content`` block should be styled to the full width and
    height of the viewport.


``{% block content %}{% endblock %}``
    Insert the page content.


The base template should also render messages from Django's messaging framework, e.g.::

    {% for message in messages %}
    <p>{{ message|safe }}</p>
    {% endfor %}


Styles
======

The included stylesheet is largely for page layout and unopinionated about design. It
will attempt to create full-height elements for some pages, so the ``content`` block
should be styled to use as much width and height of the viewport as is possible within
your design, eg with ``min-height: 100%`` or vertical flexbox. See the example project
for details.

There are some CSS variables and properties you may want to override to fit with your
design, such as ``.powerwiki__content`` padding, or ``.powerwiki__content
a[data-missing=True]`` style - see stylesheets for details.
