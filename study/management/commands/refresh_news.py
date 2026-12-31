from calendar import timegm
from datetime import UTC, datetime, timedelta

import feedparser
import httpx
from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone
from django.utils.html import strip_tags

from study.models import Story


class Command(BaseCommand):
    help = "Import dated headlines from operator-configured HTTPS RSS/Atom feeds."

    def handle(self, **kwargs):
        failed = False
        for url in settings.NEWS_FEEDS:
            if not url.startswith("https://") or url not in settings.NEWS_RIGHTS:
                continue
            try:
                with httpx.stream(
                    "GET", url, timeout=10, follow_redirects=False
                ) as response:
                    response.raise_for_status()
                    payload = bytearray()
                    for block in response.iter_bytes(65536):
                        payload.extend(block)
                        if len(payload) > 2_000_000:
                            raise ValueError()
                for item in feedparser.parse(bytes(payload)).entries[:35]:
                    date = item.get("published_parsed") or item.get("updated_parsed")
                    link = item.get("link", "")
                    if (
                        not date
                        or not link.startswith("https://")
                        or len(link) > 500
                        or not item.get("title")
                    ):
                        continue
                    timestamp = datetime.fromtimestamp(timegm(date), UTC)
                    if (
                        not timezone.now() - timedelta(days=7)
                        <= timestamp
                        <= timezone.now()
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
            except (httpx.HTTPError, ValueError, OverflowError, OSError):
                failed = True
        if failed:
            raise CommandError("A feed could not be refreshed.")
