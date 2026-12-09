============
REST API
============

Powerwiki includes a REST API that lets external tools read and write wiki content.

All requests require an API key, including access to public wikis.

It is enabled by default; set ``POWERWIKI_API = False`` in your settings to turn it off.


.. _api-keys:

API Keys and URL
----------------

Users manage their API keys from the **API keys** link in the wiki navigation.

This page shows the API root URL - it will be at ``/powerwiki/_api/1/``, where
``/powerwiki/`` is the url you registered powerwiki. All endpoint paths below are
relative to that.

On the key management page you can create a new key with two access modes:

* **Access all your wikis** - the key can read every wiki the owner can access, and
  optionally write.
* **Access specific wikis** - add one row for each wiki the key can read, and choose
  whether it can also write to it

The key value is shown once at creation and cannot be retrieved afterwards - copy it
before leaving the page.

Your key cannot enable write on a wiki your user doesn't already have permission to
write to.


Authentication
--------------

Pass the key as a Bearer token in the HTTP request headers on every request::

    Authorization: Bearer pwk_...


Endpoints
=========

List wikis
----------

Returns the wikis the API key can read, ordered by title, 1000 at a time.

**Request**::

    GET wikis/[?offset=<n>]

**Parameters**

* ``offset`` - the number of wikis to skip (negative is treated as 0)

**Response**::

    {
      "results": [
        {
          "slug": "my-wiki",
          "parent": null,
          "title": "My Wiki",
          "description": "...",
          "archived": false,
          "markup_engine": "markdown"
        }
      ],
      "next": "https://example.com/wiki/_api/1/wikis/?offset=1000"
    }

**Data**:

* ``slug`` - the wiki's slug. For a :ref:`nested wiki <nested-wikis>` it includes its
  parents, eg ``projects.alpha``. Use this when an endpoint takes a ``<wiki_slug>``.
* ``parent`` - the slug of the parent wiki, or ``null``
* ``markup_engine`` - the name of the wiki's default markup engine
* ``next`` - the full URL of the next page of wikis, or ``null`` if there are no more.


List pages
----------

Returns the pages in a wiki, ordered by path, 1000 at a time.

**Request**::

    GET wikis/<wiki_slug>/pages/[?offset=<n>]

**Parameters**

* ``offset`` - the number of wikis to skip (negative is treated as 0)

**Response**::

    {
      "results": [
        {
          "path": "index",
          "title": "Home",
          "depth": 0,
          "is_locked": false
        },
        {
          "path": "guides/setup",
          "title": "Setup Guide",
          "depth": 1,
          "is_locked": false
        }
      ],
      "next": "https://example.com/wiki/_api/1/wikis/my-wiki/pages/?offset=1000"
    }


**Data**:

* ``next`` - the full URL of the next page of pages, or ``null`` if there are no more.


Get a page
----------

Returns the details of a page and the pages it links to.

The page's body is only included if you ask for it - see parameters below.

**Request**::

    GET wikis/<wiki_slug>/pages/<page_path>/?content&html&outline

**Parameters**:

* ``content`` - include ``content``, the raw source
* ``html`` - include ``html``, the rendered page, with links and media made absolute.
  It is rendered for the key's owner, so links to wikis they cannot read are not shown
  as links.
* ``outline`` - include ``outline``, the page's headings in order, each with its level
* These parameters can be combined, eg ``?content&html``

**Response**::

    {
      "wiki_slug": "my-wiki",
      "path": "guides/setup",
      "title": "Setup Guide",
      "markup_engine": "restructuredtext",
      "is_locked": false,
      "links": [
        {
          "id": 12,
          "wiki_slug": "my-wiki",
          "wiki_title": "My Wiki",
          "path": "guides/install",
          "title": "Install Guide"
        }
      ],
      "backlinks": [],
      "content": "...",
      "html": "<p>...</p>",
      "outline": [
        {"level": 1, "text": "Setup"},
        {"level": 2, "text": "Requirements"}
      ]
    }


**Data**:

* ``links`` - the pages this page links to
* ``backlinks`` - the pages which link to this page

Only pages in wikis the key can read are listed.


Create a page
-------------

Requires a write-enabled key. Returns status ``400`` if the page already exists.

**Request**::

    POST wikis/<wiki_slug>/pages/<page_path>/
    Content-Type: application/json

    {
      "title": "Setup Guide",
      "content": "...",
      "markup_engine": "restructuredtext"
    }

``markup_engine`` is the name of one of the configured markup engines (for example
``markdown``). It is optional; omit it to use the wiki's default engine.

**Response** (status ``201``)::

    {"path": "guides/setup", "title": "Setup Guide"}


Update a page
-------------

Requires a write-enabled key. Omit fields to keep their current values.

**Request**::

    PUT wikis/<wiki_slug>/pages/<page_path>/
    Content-Type: application/json

    {
      "title": "New Title",
      "content": "Updated content...",
      "markup_engine": "restructuredtext"
    }

``markup_engine`` changes the page's markup language; it must be one of the configured
engines. Omit it or leave it blank to keep the current one.

.. warning::

   As when editing in the browser, setting ``content`` to an empty string deletes the
   page and returns a ``DELETE`` response - see `Delete a page`_.

You can also use ``PATCH`` - both behave identically (partial update).

**Response**::

    {"path": "guides/setup", "title": "New Title"}


Delete a page
-------------

Requires a write-enabled key.

**Request**::

    DELETE wikis/<wiki_slug>/pages/<page_path>/

**Response**::

    {"path": "guides/setup", "deleted": true}


Search
------

Searches across one or more wikis. Results are filtered to wikis the key has access to.

**Request**::

    GET search/?q=<query>[&wiki=<slug>][&wiki=<slug>...][&limit=<n>][&offset=<n>]

**Parameters**:

* ``q=<query>`` - what to search for. Required.
* ``wiki=<slug>`` - wiki to search, including any wikis nested inside it. Repeat to
  search multiple wikis, omit to search all accessible wikis.
* ``limit=<n>`` - number of results per page, between 1 and 200. 50 by default.
* ``offset=<n>`` - number of results to skip (negative is treated as 0)

**Response**::

    {
      "results": [
        {
          "wiki_slug": "my-wiki",
          "wiki_title": "My Wiki",
          "path": "guides/setup",
          "title": "Setup Guide",
          "snippet": "... part of page that matched the query ..."
        }
      ],
      "next": "https://example.com/wiki/_api/1/search/?q=setup&limit=50&offset=50"
    }

**Data**:

* ``next`` - the full URL of the next page of results, or ``null`` if there are no more.


Error responses
===============

All errors return a JSON object with an ``error`` key:

.. code-block:: json

    {"error": "Page 'guides/setup' already exists in wiki 'my-wiki'"}

HTTP status codes:

- ``400`` - invalid input
- ``401`` - missing or invalid API key
- ``403`` - the key (or its owner) can read the wiki but lacks permission to write to
  it, or the page is locked
- ``404`` - wiki or page not found. A wiki the key isn't allowed to read, or whose owner
  can't read it, is also reported as not found
- ``405`` - method not allowed
