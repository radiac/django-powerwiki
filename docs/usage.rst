===============
Using Powerwiki
===============

Working with pages
==================

Add a page
----------

To add a page, create a link to a page that doesn't exist (or visit it directly by
changing the URL).

Links to pages that don't exist will be style differently; going to the page will take
you to the edit form (provided you have permission).


Delete a page
-------------

Remove all content from a page and save it to delete it.


Backlinks
---------

At the foot of a page, "N pages link here" lists the pages which link to it. Pages in
other wikis are included, with the wiki's title, but only if you can read that wiki.

Powerwiki records links when a page is saved, so a link to a page which doesn't exist
yet will appear as a backlink once that page is created. If backlinks or asset usage
ever look out of date, rebuild them with the :ref:`wiki_update` command.


Syntax
======

Powerwiki supports markup engines for writing in different source languages. You can add
your own engine too if there's another language you would like to support. Set the
default language with the ``POWERWIKI_MARKUP_ENGINE_DEFAULT`` setting, and override it by wiki
and page.

The built-in engines are ``markdown``, ``restructuredtext``, ``plain`` (plain text,
with any HTML escaped) and ``html``. HTML is cleaned before it is shown, whichever engine
you use - see ``POWERWIKI_ALLOWED_HTML`` for what is allowed.


Wiki syntax links
-----------------

The easiest way to link to pages and assets is using the custom wiki syntax. This is
available in all markup engines.

To link to a page in the same wiki::

    [[path]]
    [[path|label]]
    [[wiki:path]]
    [[:slug:path]]


To link to a page in another wiki::

    [[wiki:wiki_slug:path]]


To link to an asset::

    [[asset:path]]


To insert an asset as an image::

    [[image:path]]


To insert an index table (list of child pages) for the current page::

    [[index:]]

To insert an index table for another page in the same wiki::

    [[index:path]]

To write ``[[`` without starting a tag, add a backslash: ``[\[``.

Developers can add their own tags - see :ref:`custom-tags`.


Native links
------------

The engines adds URL schemes ``wiki:`` and ``asset:`` to add explicit links to pages and
assets. These urls will always be relative to the wiki root.

Relational links to wiki pages will be treated as ``wiki:`` links, but relative to the
current page rather than wiki root.

Wiki slugs must start with an alphanumeric character and can only contain letters,
numbers and dashes. For a :ref:`nested wiki <nested-wikis>`, use its whole slug, which
joins the slugs of its parents with dots, eg ``[[wiki:projects.alpha:path]]``.

Page paths can be arranged in a hierarchy with ``/``, but each slug must start with an
alphanumeric character. Asset names must also start with an alphanumeric character. Page
paths and asset names have no other restrictions.

Examples on a page ``animals/cats``::

    <a href=":path">...</a>
    <a href="wiki:path">...</a>


Inter-wiki links::

    <a href=":slug:path">...</a>
    <a href="wiki:slug:path">...</a>


Assets::

    <img src="asset:name">


reStructuredText
----------------

Normally reStructuredText slugifies links by stripping whitespace, for example::

    `Using Powerwiki`_
    # becomes
    <a href="usingpowerwiki">UsingPowerwiki</a>

Powerwiki prefers to slugify using dashes, so adds two custom roles to the rst parser::

    :wiki:`Using Powerwiki'_
    # becomes
    <a href="using-powerwiki">Using Powerwiki</a>

and for assets::

    :asset:`Using Powerwiki'_
    # becomes
    <a href="asset:using-powerwiki">Using Powerwiki</a>


Managing wikis
==============

Staff can add a wiki from the wiki index. Each wiki navigation then has:

* **Settings** - change wiki settings and permissions
* **API keys** - create and manage your API keys; see :doc:`api` and :doc:`mcp`.

Superusers and staff can see these, as can normal users who have been granted manage
permission over the wiki.

.. _nested-wikis:

Nested wikis
------------

A wiki can be nested inside another wiki - useful for organising and managing large
knowledge bases, and for managing access to subsets.

It is an unusual feature for a wiki, and if you don't know why you'd want it, you
probably don't need it - which is why ``POWERWIKI_NESTED = False`` by default.

To let people create nested wikis, set ``POWERWIKI_NESTED = True`` - see
:doc:`installation`. Managers will then see a *Parent* field when they add a wiki or
change its settings, listing the wikis they can manage.

Nested wiki slugs take the format ``parent_slug.slug_part`` - for example ``alpha``
inside ``projects`` has the slug ``projects.alpha``, and a wiki inside that called
``notes`` is ``projects.alpha.notes``. Nesting can go as deep as you like.

The slug is the wiki's identity everywhere: in urls (``/wiki/projects.alpha/``),
in links (``[[wiki:projects.alpha:path]]``), in the API and MCP server, and in media
paths. The ``slug_part`` only needs to be unique among siblings, so ``projects.notes``
and ``people.notes`` can both exist.

If you rename a wiki or move it to another parent, the slugs of everything nested
inside it change with it. Old urls and links will stop working, and existing asset
files are not moved.

The wiki index shows nested wikis indented below their parent. Searching a wiki also
searches the wikis nested inside it, and in the search filter, ticking a wiki ticks the
wikis inside it.

Permissions are inherited - granting access to a wiki also grants access to all its
descendants.

Note that by default only staff and superusers can add users to the wiki permissions.
Managers can only see users already associated with the wiki. If you want managers to
be able to select from all users on the site, set ``POWERWIKI_LIST_USERS=True``.


.. _searching:

Search
======

Search is performed against the title and rendered page content.
Searching a wiki also searches the wikis nested inside it.

By default this is a simple search which finds pages containing all the words.
On Postgres, add ``django.contrib.postgres`` to your ``INSTALLED_APPS`` to use Postgres
full text search instead, which will usually give better results.
