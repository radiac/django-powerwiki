from django.core.exceptions import ImproperlyConfigured
from yaa_settings import AppSettings

from . import constants


class PowerwikiSettings(AppSettings):
    prefix = "POWERWIKI"

    # If True, run powerwiki in single wiki mode
    SINGLE_MODE = False

    # Slug for the wiki definition to use in single wiki mode
    # Must be lower case
    def SINGLE_SLUG(self, value):
        return (value or "default").lower()

    # If True, wikis can be nested inside other wikis
    # Existing nesting is unaffected by switching this to False
    NESTED = False

    # If True, enable the REST API and the pages where users manage their API keys
    API = True

    # If True, enable the MCP server and the pages where users manage their API keys
    MCP = True

    # If True, allow managers to see all users on the site
    LIST_USERS = False

    # Permissions for who can see the wiki index (list of wikis)
    # Users will only see those wikis which they have access to
    PERM_INDEX = constants.PERM_PUBLIC

    # Path for the front page of the wiki
    # Must be lower case
    def FRONT_PATH(self, value):
        return (value or "index").lower()

    # Tags to check for wiki links
    # List of (tag, attr) tuples
    #   tag     Name of HTML tag
    #   attr    Field which contains the wiki link
    LINK_TAGS = [
        ("a", "href"),
        ("img", "src"),
    ]

    # List of LINK_TAGS tags which should have their contents if blank
    # If the target path exists in the database, the title will be used
    # If it doesn't, it will use the path
    LINK_TAG_CONTAINERS = ["a"]

    # Available markup engines, as {name: path to the engine class}
    def MARKUP_ENGINES(self, value):
        if value is None:
            return constants.MARKUP_ENGINES_DEFAULT
        if not isinstance(value, dict) or not value:
            raise ImproperlyConfigured(
                "POWERWIKI_MARKUP_ENGINES must be a dict of engine names to the paths"
                " of their classes, eg {'markdown': 'django_powerwiki.markup.md.Markdown'}"
            )
        return value

    # Name of the default markup engine - must be one of the MARKUP_ENGINES
    def MARKUP_ENGINE_DEFAULT(self, value):
        value = value or constants.MARKUP_ENGINE_NAME_DEFAULT
        if value not in self.MARKUP_ENGINES:
            raise ImproperlyConfigured(
                f"POWERWIKI_MARKUP_ENGINE_DEFAULT '{value}' is not one of the names in"
                f" POWERWIKI_MARKUP_ENGINES: {', '.join(self.MARKUP_ENGINES)}"
            )
        return value

    # Allowed HTML - arguments for nh3.clean
    def ALLOWED_HTML(self, value):
        if value is None:
            return constants.ALLOWED_HTML_DEFAULT
        if isinstance(value, dict):
            return value
        raise ImproperlyConfigured(
            "POWERWIKI_ALLOWED_HTML must be a dict of arguments for nh3.clean"
        )

    # HTML parser for BeautifulSoup
    HTML_PARSER = "html.parser"
