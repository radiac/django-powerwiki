# /// script
# dependencies = ["nanodjango", "django-style", "django-powerwiki", "psycopg2-binary"]
# ///
from nanodjango import Django

# The database from examples/compose.yml
app = Django(
    # Example settings
    ADMIN_URL="admin/",
    # django.contrib.postgres gives powerwiki full text search
    EXTRA_APPS=["django_fancy_formset", "django.contrib.postgres", "django_powerwiki"],
    DATABASES={
        "default": {
            "ENGINE": "django.db.backends.postgresql",
            "HOST": "localhost",
            "PORT": "5432",
            "NAME": "powerwiki",
            "USER": "powerwiki",
            "PASSWORD": "powerwiki",
        }
    },
    STYLE_SITE_TITLE="Powerwiki Example",
    STYLE_IS_APP=True,
)

app.path("", "django_powerwiki.urls")

# Minimal base.html that wires powerwiki's css/js blocks into django-style's simple theme
app.templates = {
    "base.html": """{% extends "django_style/simple/base.html" %}
{% block extra_head %}
    {% block css %}{% endblock %}
    <style>
        main > h1 {
            padding: 0 var(--gap);
            margin: 0;
        }
        body.app {
            & ul.messages {
                padding: .5rem 0 0 0;
                padding: .2rem 0 0 0;
            }
        }
        .powerwiki__container {
            & .powerwiki__menu {
                padding: 0 1em;
                padding: 0 var(--gap);
            }
        }
    </style>
{% endblock %}
{% block body_class %}{{ block.super }} {{ body_class }}{% endblock %}
{% block body %}{{ block.super }}{% block js %}{% endblock %}{% endblock %}
    """,
}

if __name__ == "__main__":
    app.invoke()
