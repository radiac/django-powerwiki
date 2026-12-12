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


Extending powerwiki
===================

Powerwiki imports the ``powerwiki`` module of each installed app, so put your extensions
in ``<yourapp>/powerwiki.py`` and they will be found automatically.


.. _custom-tags:

Wiki tags
---------

You can extend wiki syntax by adding your own tags. Tags are processed after the main
page engine (eg markdown).

Subclass ``django_powerwiki.tags.Tag``, and your tag will automatically be registered::

    # myapp/powerwiki.py
    from django.utils.html import format_html

    from django_powerwiki.tags import Tag, TagError


    class PersonTag(Tag):
        name = "person"
        label = "Person"
        icon = "myapp/icons/user.svg"

        def render(self, context, cache=False):
            try:
                person = Person.objects.get(pk=int(self.param))
            except (ValueError, Person.DoesNotExist):
                raise TagError("Unknown person")
            return format_html('<span class="person">{}</span>', person.name)

Now ``[[person:42]]`` works in a page, in every markup engine.

Tag attributes:

``name``
    The text before the colon. Tag names must be unique; registering a second tag with
    the same name is an error.

``label`` and ``icon``
    For future use: a human-readable name (defaults to the capitalised ``name``), and
    the ``{% static %}`` path to an svg icon (default icons use
    `Material Icons <https://fonts.google.com/icons>`_).

``abstract``
    Set ``abstract = True`` on a base class to stop it registering.

``param``
    The constructor stores the text after the colon as ``self.param``. A tag parses it
    itself - use ``django_powerwiki.tags.split_label`` for the usual ``path|label``.
    Don't validate in the constructor; validate in ``render``.

``render(context, cache=False)``
    Return the complete HTML to replace the tag with, including any ``<p>`` or ``<div>``
    it needs. ``context`` has the ``page``, the ``wiki`` and the ``user``.

    Raise ``TagError`` with a message if the tag is invalid to report the error to the
    user. Any other exceptions will raise when ``DEBUG=True``, otherwise will be
    swallowed.

    If your renderer returns HTML, you will need to mark it safe with ``mark_safe``.

    When ``cache=True``, only render data which should be cached and in search.

    If your tag links to pages or assets, output ``<a href="wiki:path">`` or
    ``<a href="asset:name">`` and the links will be resolved and tracked for you.

Text with no name, like ``[[path]]``, uses the ``wiki`` tag. Text with a name which isn't
registered isn't a tag, and is left as written.


Extending the MCP
-----------------

Your app can add its own tools, and its own section of the ``help`` tool, to
powerwiki's MCP server. Put them in ``powerwiki.py`` in your app to have them
automatically register on startup::

    # myapp/powerwiki.py
    from django_powerwiki.mcp import help, server

    @server.tool(description="List the people on the wiki", read_only=True)
    def myapp_list_people(request):
        ...

    help.add("myapp_people", "Link to a person with [[person:ID]] ...")

``server`` is a ``django_mcpz`` ``MCPServer``, so see the
`django-mcpz docs <https://django-mcpz.readthedocs.io/en/latest/>`_ for what a tool can
take and return.

The content of a help section is a string, or a function which returns the string each
time help is called; return ``None`` to skip the section.

Tool names and help keys must be unique, so prefix yours with your app name to avoid
collisions.
