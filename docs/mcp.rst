==========
MCP Server
==========

Powerwiki includes an MCP (Model Context Protocol) server that allows LLMs to access
your wikis as native tools. LLMs can list wikis, read and search pages, and create, edit
and delete them, depending on API key permissions.


Installation
============

The MCP server is built on `django-mcpz <https://github.com/adamchainz/django-mcpz>`_,
which is installed with powerwiki. It is served at ``_mcp`` under the powerwiki URL
root, with no trailing slash - eg ``/wiki/_mcp``.

Your MCP URL is shown on the **API keys** page.

Set ``POWERWIKI_MCP = False`` in your settings to turn it off; it is on by default.


API Keys
========

MCP uses the same API keys as the :doc:`REST API <api>`; see :ref:`api-keys` for how
users create them and what they can limit them to. The API doesn't need to be enabled
for MCP support.

A key never gives its user more access than they already have.


Connecting LLMs
===============

Claude Code
-----------

In your project root create ``.mcp.json``, or for user-level add it to your
``~/.claude/claude.json``::

    {
      "mcpServers": {
        "test-wiki": {
          "type": "http",
          "url": "https://powerwiki.example.com/wiki/_mcp",
          "headers": {
            "Authorization": "Bearer pwk_secret_token"
          }
        }
      }
    }


Tools
=====

The tools describe themselves to the LLM, including every argument, so this page doesn't
repeat them. They are ``help``, ``list_wikis``, ``list_pages``, ``search``,
``get_page``, ``create_page`` and ``update_page``. The last two are only shown to keys
which can write to a wiki.

``help`` returns how to use the wikis: the configured markup engines and how to
write in each, how to link pages and assets, the rules for paths, paging, the
``get_page`` options and how to edit safely. The server tells the LLM to call it before
creating or editing pages. Engines describe themselves using their ``description``, so
if you add your own markup engine, set one.

Each wiki has a default markup engine, which ``list_wikis`` returns. ``create_page``
requires the LLM to choose an engine, so it doesn't save a page in an engine which that
wiki doesn't use.


Extending the MCP
=================

Your code can add its own tools to powerwiki's MCP server::

    # myapp/mcp.py
    from django_powerwiki.mcp import server

    @server.tool(description="List the people on the wiki", read_only=True)
    def myapp_list_people(request):
        ...

``server`` is a ``django_mcpz`` ``MCPServer``, so
see `django-mcpz docs <https://django-mcpz.readthedocs.io/en/latest/>`_ for more
details.

Each tool has its own descriptions, and the ``help`` tool provides general wiki usage
instructions. To add general help instructions::

    from django_powerwiki.mcp import help

    help.add("myapp_people", "Link to a person with [[person:ID]] ...")

The content is a string, or a function which returns the string each time help is
called. Return ``None`` to skip the section.

Tool names and help keys must be unique, so prefix yours with your app name to avoid
collisions.
