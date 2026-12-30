"""Work out "is today normal?" for each lake with a gauge, and save the answer."""
from collections import defaultdict
from datetime import timedelta

from django.core.management.base import BaseCommand
from django.db.models import Q

from lakes.models import Lake, LakeStatus, Reading
from lakes.stats import label, percentile, same_day

# Fewer past years than this is too little to call a level normal or not
MIN_YEARS = 3


def levels_by_year(station, day):
    """Levels within a week of this date in each of the past 20 years.

    One query asks for all 20 weeks at once, instead of a query for each year.
    """
    weeks = Q()
    centers = {}
    for year in range(day.year - 20, day.year):
        center = same_day(day, year)
        centers[year] = center
        weeks |= Q(date__gte=center - timedelta(days=7), date__lte=center + timedelta(days=7))

    result = defaultdict(list)
    readings = Reading.objects.filter(weeks, station=station, type="level")
    for date, value in readings.values_list("date", "value"):
        # Around New Year's, a week can spill into the next calendar year
        year = min(centers, key=lambda y: abs((centers[y] - date).days))
        result[year].append(value)
    return result


class Command(BaseCommand):

    def handle(self, *args, **options):
        # Lakes without a station have no levels to compare
        for lake in Lake.objects.filter(station__isnull=False).distinct():
            latest = Reading.objects.filter(
                station__lake=lake, type="level"
            ).order_by("-date").first()

            if not latest:
                continue

            past = levels_by_year(latest.station, latest.date)
            levels = [level for year in past.values() for level in year]
            pct = percentile(levels, latest.value)

            # Still show the level, but don't judge it yet
            if len(past) < MIN_YEARS:
                pct = None

            LakeStatus.objects.update_or_create(
                lake=lake,
                defaults={
                    "level": latest.value,
                    "date": latest.date,
                    "percentile": pct,
                    "label": label(pct) if pct is not None else "Not enough history",
                    "years": len(past),
                },
            )

        print(LakeStatus.objects.count())
