from calendar import timegm
from datetime import UTC, datetime

import feedparser
import httpx
from django.conf import settings
from django.core.management.base import BaseCommand
from django.utils.html import strip_tags

from study.models import Story


class Command(BaseCommand):
    help = "Import dated headlines from operator-configured HTTPS RSS/Atom feeds."

    def handle(self, **kwargs):
        for url in settings.NEWS_FEEDS:
            if not url.startswith("https://"):
                continue
            try:
                response = httpx.get(url, timeout=10)
                response.raise_for_status()
                for item in feedparser.parse(response.content).entries[:35]:
                    date = item.get("published_parsed") or item.get("updated_parsed")
                    link = item.get("link", "")
                    if (
                        not date
                        or not link.startswith("https://")
                        or len(link) > 500
                        or not item.get("title")
                    ):
                        continue
                    Story.objects.update_or_create(
                        url=link,
                        defaults=dict(
                            published=datetime.fromtimestamp(timegm(date), UTC),
                            title=strip_tags(item.title)[:250],
                            summary=strip_tags(item.get("summary", ""))[:800],
                        ),
                    )
            except httpx.HTTPError as error:
                self.stderr.write(str(error))
