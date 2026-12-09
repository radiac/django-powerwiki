=========
Internals
=========

There are some things you may need to know if you want to work with Powerwiki from your
Python code.


Wiki slugs
==========

A wiki has two slug fields:

``slug_part``
    The part of the slug for this wiki, unique amongst its siblings

``slug``
    The wiki's full slug, used for urls, lookups, links, and the API and the MCP server.

    It is built from the parent's slug and the ``slug_part`` every time the wiki is
    saved, eg ``<parent slug>.<slug_part>`` (or just ``slug_part`` if no parent).

.. note::

   **Never set** ``slug`` **directly** - it is overwritten when the wiki is saved.

To create or rename a wiki, set ``slug_part``, and to nest or move it, set ``parent``::

    from django_powerwiki.models import Wiki

    projects = Wiki.objects.create(title="Projects", slug_part="projects")
    alpha = Wiki.objects.create(title="Alpha", slug_part="alpha", parent=projects)
    alpha.slug  # "projects.alpha"

    alpha.slug_part = "beta"
    alpha.save()
    alpha.slug  # "projects.beta"

When a wiki is renamed or moved, the slugs of its descendants are updated too.

Look wikis up by ``slug``::

    Wiki.objects.get(slug="projects.alpha")

Use ``wiki.descendants()`` and ``wiki.ancestors()`` to navigate nesting.

See :ref:`nested-wikis` for more about nesting.
