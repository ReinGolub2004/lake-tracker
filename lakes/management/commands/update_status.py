from datetime import timedelta

from django.core.management.base import BaseCommand

from lakes.models import Lake, LakeStatus, Reading
from lakes.stats import label, past_levels, percentile


def past_years(station, day):
    """Count the past years that have readings near this date."""
    years = 0
    for year in range(day.year - 20, day.year):
        center = day.replace(year=year)
        if Reading.objects.filter(
            station=station,
            type="level",
            date__gte=center - timedelta(days=7),
            date__lte=center + timedelta(days=7),
        ).exists():
            years += 1
    return years


class Command(BaseCommand):

    def handle(self, *args, **options):
        for lake in Lake.objects.all():
            latest = Reading.objects.filter(
                station__lake=lake, type="level"
            ).order_by("-date").first()

            if not latest:
                continue

            levels = past_levels(latest.station, latest.date)
            pct = percentile(levels, latest.value)

            # Nothing from past years to compare with
            if pct is None:
                continue

            LakeStatus.objects.update_or_create(
                lake=lake,
                defaults={
                    "level": latest.value,
                    "date": latest.date,
                    "percentile": pct,
                    "label": label(pct),
                    "years": past_years(latest.station, latest.date),
                },
            )

        print(LakeStatus.objects.count())
