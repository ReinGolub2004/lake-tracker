"""Add the lakes that don't come from USGS, using the list in lakes/data/other_lakes.csv."""
import csv
from pathlib import Path

from django.core.management.base import BaseCommand

from lakes.finding import find_lake
from lakes.models import Lake, Station

LIST = Path(__file__).resolve().parents[2] / "data" / "other_lakes.csv"


class Command(BaseCommand):

    def handle(self, *args, **options):
        new = 0
        have_gauges = set(Station.objects.values_list("source", "gauge_number"))
        with open(LIST, encoding="utf-8", newline="") as file:
            for row in csv.DictReader(file):
                if (row["source"], row["gauge_number"]) in have_gauges:
                    continue

                # The ones without levels only need adding once
                if not row["source"] and Lake.objects.filter(name=row["name"], state=row["state"]).exists():
                    continue

                latitude = float(row["latitude"])
                longitude = float(row["longitude"])
                lake = find_lake(row["name"], row["state"], latitude, longitude)
                if lake is None:
                    lake = Lake.objects.create(
                        name=row["name"], state=row["state"], latitude=latitude, longitude=longitude
                    )

                # Some lakes have no public levels yet. They are here so they can
                # still get weather.
                if not row["source"]:
                    continue

                # One gauge per lake: leave a lake alone if its gauge already has
                # readings. Pickwick had a gauge but nothing to collect it.
                station = lake.station_set.first()
                if station and (station.source == row["source"] or station.reading_set.exists()):
                    continue

                Station.objects.update_or_create(
                    id=station.id if station else None,
                    defaults={
                        "lake": lake,
                        "source": row["source"],
                        "gauge_number": row["gauge_number"],
                        "parameter_code": row["parameter_code"],
                    },
                )
                new += 1

        print(new, "new gauges")
        print(Lake.objects.count(), "lakes and", Station.objects.count(), "stations saved")
