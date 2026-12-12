===================
Management Commands
===================

.. _wiki_update:

wiki_update
===========

Powerwiki tracks which assets are used by each page, which pages link to each other,
and the text of each rendered page for search.

This is done automatically when a page is saved, but
there are probably some edge cases where it can get out of date.

This command rebuilds it from the pages' current content::

    python manage.py wiki_update

Options
-------

``--wiki <slug>``
    Limit to pages in a specific wiki::

        python manage.py wiki_update --wiki my-wiki

``--page <path>``
    Limit to a specific page path (can be combined with ``--wiki``)::

        python manage.py wiki_update --wiki my-wiki --page guides/setup

Use ``-v 2`` for verbose output listing each page as it is updated.
