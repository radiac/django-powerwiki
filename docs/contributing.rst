============
Contributing
============

Contributions are welcome, preferably via pull request. Check the github issues and
project roadmap to see what needs work. If you're thinking about adding a new
feature, it's worth opening a new ticket to check it's not already being worked on
elsewhere.


Installing
==========

Fork the project on GitHub, clone your fork, then create a virtual environment and
install the project with its development dependencies using `uv <https://docs.astral.sh/uv/>`_:

.. code-block:: bash

    git clone https://github.com/<your-username>/django-powerwiki.git
    cd django-powerwiki
    uv venv .venv
    source .venv/bin/activate
    uv pip install -e . --group dev

The ``dev`` group includes everything needed for testing and building the docs. It
includes ``psycopg2-binary``, so you can also test against PostgreSQL.


Example project
===============

``examples/example.py`` is a single-file `nanodjango <https://nanodjango.readthedocs.io/>`_
project for trying out the wiki. With the editable install from above, add its
requirements and run it from the project root::

    uv pip install nanodjango django-style
    nanodjango run examples/example.py

This example uses sqlite. To try it with PostgreSQL start the database in
``examples/compose.yml`` with Docker, then run ``examples/example_postgres.py``
instead::

    docker compose -f examples/compose.yml up -d
    nanodjango run examples/example_postgres.py


Static assets
=============

Powerwiki needs no build step: its JavaScript and CSS are plain files under
``powerwiki/static/powerwiki``.

The one exception is the bundled CodeMirror editor,
which is built from ``vendor/`` and committed; to rebuild it (requires Docker)::

    make codemirror


Testing
=======

It is greatly appreciated when contributions come with unit tests.

Use ``pytest`` to run the tests in your virtual environment::

  pytest

These will also generate a ``coverage`` HTML report.

The tests use sqlite by default. Tests for Postgres full text search are skipped unless
``POWERWIKI_TEST_POSTGRES`` is set to a database url. You can use the database in
``examples/compose.yml``, which has a user that can create the test database::

  docker compose -f examples/compose.yml up -d
  POWERWIKI_TEST_POSTGRES=postgres://powerwiki:powerwiki@127.0.0.1:5432/powerwiki pytest

With this set, the whole suite runs on Postgres instead of sqlite.
