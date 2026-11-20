============
Contributing
============

Contributions are welcome, preferably via pull request. Check the github issues and
project `Roadmap`_ to see what needs work. If you're thinking about adding a new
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


Building JavaScript
===================

Because this is a reusable project, we distribute built frontend resources. To build::

    docker-compose -f docker-compose.dev.yml run -e FRONTEND_MODE=build frontend


Testing
=======

It is greatly appreciated when contributions come with unit tests.

Use ``pytest`` to run the tests in your virtual environment::

  pytest

These will also generate a ``coverage`` HTML report.

If running from within the docker container, you may need to run this using::

  unset DJANGO_CONFIGURATION
  PYTHONPATH=. pytest tests


Roadmap
=======

* Views for wiki admin and access management
* Support for history and diffing
* Migration tools for moving from other wikis
