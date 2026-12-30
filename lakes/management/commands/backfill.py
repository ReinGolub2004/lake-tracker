"""Fill in older years for the lakes that come from Iowa State's archive.

Their server is shared and slow for big requests, so this asks for one lake and
one year at a time, and stops after a set number of minutes. Run it every night
and it picks up where it left off, always helping the lakes with the least history.
"""
import time
from datetime import date, timedelta

import requests
from django.core.management.base import BaseCommand
from django.db.models import Min, Q

from lakes.management.commands.collect_others import iem, save, save_hourly
from lakes.models import Reading, Station

# The archive starts in late 2010
OLDEST = date(2010, 12, 1)


class Command(BaseCommand):

    def add_arguments(self, parser):
        parser.add_argument("--minutes", type=int, default=60)
        # Go back over years that were saved before this kept the flow
        parser.add_argument("--flow", action="store_true")

    def handle(self, *args, **options):
        stop = time.time() + options["minutes"] * 60
        chunks = problems = 0

        if options["flow"]:
            self.fill_flow(stop)
            return

        while time.time() < stop and problems < 5:
            station = (
                Station.objects.filter(source="IEM", is_active=True, history_done=False)
                .select_related("lake")
                .annotate(oldest=Min("reading__date", filter=Q(reading__type="level")))
                .exclude(oldest=None)
                .order_by("-oldest__year", "id")
                .first()
            )
            if station is None:
                print("Every lake has all the history there is")
                break

            end = station.oldest - timedelta(days=1)
            start = max(OLDEST, end - timedelta(days=364))
            try:
                levels, flows, hourly = iem([station], start, end)[station.gauge_number]
            except (requests.RequestException, ValueError, KeyError) as error:
                print("Problem with", station.lake, "-", type(error).__name__, str(error)[:120], flush=True)
                problems += 1
                time.sleep(30)
                continue

            problems = 0
            count = save(station, levels, start, end)
            save(station, flows, start, end, type="flow")
            save_hourly(station, hourly, "flow")
            print(station.lake, start, "to", end, "-", count, "days", flush=True)

            # An empty year, or the start of the archive, means there is no more
            if count == 0 or start == OLDEST:
                station.history_done = True
                station.save()
            chunks += 1
            time.sleep(2)

        left = Station.objects.filter(source="IEM", is_active=True, history_done=False).count()
        print(chunks, "years added,", left, "lakes still filling in")

    def fill_flow(self, stop):
        """Lakes whose newest full month has levels but no flow, one year each."""
        end = date.today() - timedelta(days=8)
        start = end - timedelta(days=364)
        month_ago = end - timedelta(days=30)
        stations = (
            Station.objects.filter(source="IEM", is_active=True)
            .filter(reading__type="level", reading__date__lt=month_ago)
            .exclude(id__in=Reading.objects.filter(type="flow", date__lt=month_ago).values("station"))
            # Only lakes whose dam reports flow, which the daily job shows by now
            .filter(id__in=Reading.objects.filter(type="flow").values("station"))
            .select_related("lake").distinct().order_by("id")
        )
        for station in stations:
            if time.time() > stop:
                break
            try:
                levels, flows, hourly = iem([station], start, end)[station.gauge_number]
            except (requests.RequestException, ValueError, KeyError) as error:
                print("Problem with", station.lake, "-", type(error).__name__, str(error)[:120], flush=True)
                time.sleep(30)
                continue
            save_hourly(station, hourly, "flow")
            print(
                station.lake, "-", save(station, flows, start, end, type="flow"), "days and",
                len(hourly), "hours of flow", flush=True,
            )
            time.sleep(2)
