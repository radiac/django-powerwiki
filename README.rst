===============================================
Django Powerwiki - Run multiple wikis in Django
===============================================

A wiki system for Django 5.2+ on Python 3.11+.

|pypi| |docs| |tests| |coverage|

.. |pypi| image:: https://img.shields.io/pypi/v/django-powerwiki.svg?style=for-the-badge
    :target: https://pypi.org/project/django-powerwiki/
    :alt: PyPI

.. |docs| image:: https://img.shields.io/readthedocs/django-powerwiki?style=for-the-badge
    :target: https://django-powerwiki.readthedocs.io/en/latest/
    :alt: Documentation

.. |tests| image:: https://img.shields.io/github/actions/workflow/status/radiac/django-powerwiki/ci.yml?branch=main&style=for-the-badge
    :target: https://github.com/radiac/django-powerwiki/actions/workflows/ci.yml
    :alt: Tests

.. |coverage| image:: https://img.shields.io/codecov/c/github/radiac/django-powerwiki/main?token=5VZNPABZ7E&style=for-the-badge
    :target: https://codecov.io/gh/radiac/django-powerwiki
    :alt: Coverage

* Project site: https://radiac.net/projects/django-powerwiki/
* Documentation: https://django-powerwiki.readthedocs.io/en/latest/
* Source code: https://github.com/radiac/django-powerwiki
* PyPI: https://pypi.org/project/django-powerwiki/

Powerwiki lets you run a single wiki or multiple wikis to help you organise your data
and control access. It also has an API so you can integrate it with other software, and
MCP support so it can function as a human-friendly knowledge base for your LLM.


Features
========

* Run one or multiple wikis from one installation
* Full control over who can read and edit content, by user or group
* Create pages in Markdown, reStructuredText, HTML, plain text, or a custom engine
* Syntax highlighting using CodeMirror
* Flexible responsive layout
* In-document navigation, full text search, assets support and more
* Support for nested wikis for data organisation and fine-grained access control
* REST API, with API keys which can be limited to specific wikis
* MCP server, for use with LLMs

See `Upgrading <docs/upgrading.rst>`_ for changelog and upgrade instructions


Quickstart
==========

#. Install in a single or multiple wiki configuration in your existing Django site - see
   `Installation <docs/installation.rst>`_

#. Add users, wikis and configure permissions in the admin site

#. Write pages using your choice of markup language - see `Usage <docs/usage.rst>`_


Credits
=======

Thanks to `dhanis <https://thenounproject.com/creator/dhanisrokhman/>`_ for the
`default wiki logo <https://thenounproject.com/icon/book-7442011/>`_.