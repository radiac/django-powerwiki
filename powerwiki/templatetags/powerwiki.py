from django import template
from django.utils.html import escape
from django.utils.safestring import mark_safe

from ..models import SNIPPET_START, SNIPPET_STOP

register = template.Library()


@register.simple_tag(takes_context=True)
def render_wiki(context, page):
    rendered = page.render_content(user=context["request"].user)
    return mark_safe(rendered)


@register.filter
def powerwiki_snippet(snippet):
    escaped = escape(snippet)
    return mark_safe(
        escaped.replace(SNIPPET_START, "<b>").replace(SNIPPET_STOP, "</b>")
    )
