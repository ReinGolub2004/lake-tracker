from django.core.management.base import BaseCommand

from lakes.models import Lake, Reading, LakeStatus
from lakes.stats import past_levels, percentile, label


class Command(BaseCommand):

    def handle(self, *args, **options):
        for lake in Lake.objects.all():
            latest = Reading.objects.filter(

                station__lake=lake, type = "level"

            ).order_by("-date").first()

            if not latest:
                continue

            levels = past_levels(latest.station, latest.date)
            pct = percentile(levels, latest.value)
            lbl = label(pct)

            LakeStatus.objects.update_or_create(
                lake=lake,
                defaults={
                    "level" : latest.value,
                    "date" : latest.date,
                    "percentile" : pct,
                    "label" : lbl,
                },
            )
        print(LakeStatus.objects.count())