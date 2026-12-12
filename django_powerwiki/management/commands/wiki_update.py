from django.core.management.base import BaseCommand

from django_powerwiki.models import Page


class Command(BaseCommand):
    help = "Rebuild wiki caches: asset usage, links and search text"

    def add_arguments(self, parser):
        parser.add_argument("--wiki", type=str, help="Limit to a specific wiki slug")
        parser.add_argument("--page", type=str, help="Limit to a specific page path")

    def handle(self, *args, **options):
        pages = Page.objects.select_related("wiki")
        if options["wiki"]:
            pages = pages.filter(wiki__slug=options["wiki"])
        if options["page"]:
            pages = pages.filter(path=options["page"])

        count = 0
        for page in pages:
            page.update_cache()
            count += 1
            if options["verbosity"] >= 2:
                self.stdout.write(f"  Updated: {page.wiki.slug}/{page.path}")

        self.stdout.write(
            self.style.SUCCESS(f"Updated derived data for {count} page(s)")
        )
