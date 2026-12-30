"""Link every lake to its weather square, then load 20 years for the squares that
hold a lake with a gauge. Safe to stop: it only loads squares that have nothing yet."""
import time
from collections import defaultdict

import requests
from django.core.management.base import BaseCommand
from django.db import transaction

from lakes.models import Lake, Weather, WeatherCell
from lakes.weather import cell_center, load_history


def link_all():
    """Point every lake at its square, one square at a time instead of one lake at a time."""
    groups = defaultdict(list)
    for lake_id, latitude, longitude in (
        Lake.objects.filter(weather_cell=None).exclude(latitude=None).values_list("id", "latitude", "longitude")
    ):
        groups[cell_center(latitude, longitude)].append(lake_id)

    WeatherCell.objects.bulk_create(
        [WeatherCell(latitude=latitude, longitude=longitude) for latitude, longitude in groups],
        ignore_conflicts=True,
    )
    linked = 0
    with transaction.atomic():
        for cell in WeatherCell.objects.all():
            ids = groups.get((cell.latitude, cell.longitude), [])
            for i in range(0, len(ids), 500):
                linked += Lake.objects.filter(id__in=ids[i:i + 500]).update(weather_cell=cell)
    return linked


class Command(BaseCommand):

    def handle(self, *args, **options):
        print(link_all(), "lakes linked,", WeatherCell.objects.count(), "squares", flush=True)

        have = set(Weather.objects.values_list("cell", flat=True).distinct())
        need = Lake.objects.filter(station__isnull=False).values("weather_cell")
        cells = [cell for cell in WeatherCell.objects.filter(id__in=need) if cell.id not in have]
        print(len(cells), "squares to load", flush=True)

        done = failed = in_a_row = 0
        for cell in cells:
            for attempt in range(3):
                try:
                    load_history(cell)
                    done += 1
                    in_a_row = 0
                    break
                except (requests.RequestException, ValueError, KeyError) as error:
                    problem = f"{type(error).__name__} {str(error)[:100]}"
                    time.sleep(5 * (attempt + 1))
            else:
                print("Problem with", cell, "-", problem, flush=True)
                failed += 1
                in_a_row += 1
                if in_a_row == 5:
                    print("NASA looks down, so stopping. Run this again later.", flush=True)
                    break
            if done and done % 25 == 0:
                print(done, "of", len(cells), "squares", flush=True)
            time.sleep(0.5)

        print("Weather -", done, "squares loaded,", failed, "problems", flush=True)
