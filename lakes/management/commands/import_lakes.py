"""Import every named lake in the United States, from lakes/data/us_lakes.csv.gz.

The list comes from the U.S. Board on Geographic Names, without cattle tanks and
waste ponds. The "ours" column marks the lakes we already track, so they get
updated instead of added twice. Safe to run again: it only adds what's missing.
"""
import csv
import gzip
from pathlib import Path

from django.core.management.base import BaseCommand
from django.db import transaction

from lakes.models import Lake

LIST = Path(__file__).resolve().parents[2] / "data" / "us_lakes.csv.gz"


class Command(BaseCommand):

    # All or nothing: if anything fails, no lakes are changed
    @transaction.atomic
    def handle(self, *args, **options):
        have = set(Lake.objects.exclude(gnis_id=None).values_list("gnis_id", flat=True))
        tracked = {
            (lake.name, lake.state): lake
            for lake in Lake.objects.filter(gnis_id=None)
        }

        new = []
        updated = []
        missing = []
        with gzip.open(LIST, "rt", encoding="utf-8", newline="") as file:
            for row in csv.DictReader(file):
                gnis_id = int(row["gnis_id"])
                if gnis_id in have:
                    continue

                if row["ours"]:
                    # Keep our row, so its station and readings stay attached
                    lake = tracked.get(tuple(row["ours"].split("|")))
                    if lake is None:
                        missing.append(row["ours"])
                    else:
                        lake.gnis_id = gnis_id
                        lake.county = row["county"]
                        lake.latitude = float(row["latitude"])
                        lake.longitude = float(row["longitude"])
                        updated.append(lake)
                        continue

                new.append(Lake(
                    gnis_id=gnis_id,
                    name=row["name"],
                    state=row["state"],
                    county=row["county"],
                    latitude=float(row["latitude"]),
                    longitude=float(row["longitude"]),
                ))

        Lake.objects.bulk_update(updated, ["gnis_id", "county", "latitude", "longitude"], batch_size=500)
        Lake.objects.bulk_create(new, batch_size=2000)

        print(len(updated), "of our lakes matched,", len(new), "lakes added")
        if missing:
            print("Not found here, so added as new:", ", ".join(missing[:10]))
        print(Lake.objects.count(), "lakes in total")
