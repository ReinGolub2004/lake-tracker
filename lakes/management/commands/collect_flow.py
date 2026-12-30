"""Get the last day of hourly dam flow. Runs every hour, because dams turn on and
off during the day and a number from this morning is no use this afternoon."""
import time
from datetime import date, timedelta

import requests
from django.core.management.base import BaseCommand

from lakes.management.commands.collect_others import IEM_GROUP, iem, save_hourly
from lakes.models import HourlyReading, Station


class Command(BaseCommand):

    def handle(self, *args, **options):
        # Only the dams that report it by the hour, which the 6 AM job finds out
        reporting = HourlyReading.objects.filter(type="flow").values("station")
        stations = list(Station.objects.filter(source="IEM", is_active=True, id__in=reporting))
        today = date.today()
        hours = problems = 0

        for i in range(0, len(stations), IEM_GROUP):
            group = stations[i:i + IEM_GROUP]
            try:
                found = iem(group, today - timedelta(days=1), today)
            except (requests.RequestException, ValueError, KeyError) as error:
                print("Problem with hourly flow -", type(error).__name__, str(error)[:120], flush=True)
                problems += 1
                continue
            for station in group:
                hours += save_hourly(station, found[station.gauge_number][2], "flow")
            time.sleep(1)

        print("Hourly flow -", len(stations), "dams,", hours, "hours,", problems, "problems", flush=True)
