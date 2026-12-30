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


Tag hooks
~~~~~~~~~

Every registered tag class is called at each hook, regardless of whether it is used on
the page. Hooks are classmethods, and are called in the order the tags were registered:

``hook_parsed(cls, parsed, context, cache)``
    Called with the page split into a list of strings and tags, before any tag is
    rendered.

    Useful for prefetching everything your tags need in one go.

    Return the list of strings and tags to change it, or ``None`` to keep it.

``hook_html(cls, soup, context, cache)``
    Called with the BeautifulSoup tree once the tags have been rendered, before links
    to wiki pages and assets are resolved.

    Change it in place or return a new one, or return ``None`` to keep it.

``hook_rendered(cls, content, context, cache)``
    Called with the finished html. Return the new html, or ``None`` to keep it.

All three are passed the same ``context``, which has:

``obj``
    What is being rendered - usually a ``Page``, but it may be any object.

``page``, ``wiki``
    ``obj`` and its wiki if it is a ``Page``, otherwise ``None``.

``user``, ``api_key``
    Who the render is for.

``state``
    A dict shared by every hook and tag in the render, for passing data around.

    There are no namespaces; prefix your keys with your tag name.

The ``cache`` argument is true when the render is building the page's cached data during
the save operation, so is the time to write any other data to the database. If a hook
raises an error during a cache render, the whole save is rolled back.

Raise ``TagError`` in a hook to refuse the page:

* when viewing a page, the message is shown at the top of the page
* when saving, the ``TagError`` is raised from ``Page.save``. The page edit view shows
  it as a form error, and the API and MCP report it as an error. If you save pages
  yourself, catch ``TagError``.

Any other exception is not caught.


Rendering other objects
~~~~~~~~~~~~~~~~~~~~~~~

You can use the markup engines and wiki tags on text fields on your own models. Pass the
object being rendered as ``obj``, and it is then available to your tags and hooks as
``context.obj``:

.. code-block:: python

    from django_powerwiki.markup.loader import get_engine

    engine = get_engine("markdown")(wiki=None, page=None)
    html = engine.render(todo.description, user=request.user, obj=todo)

 Because it isn't a ``Page``, ``context.page`` and ``context.wiki`` are
``None``, and links to wiki pages and assets are not resolved.

Tags which need a page, such as ``[[index:]]``, should check ``context.page`` and raise
a ``TagError`` if it is ``None``.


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
