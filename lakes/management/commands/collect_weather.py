"""Get the newest weather for every square we have. Runs once a day.

NASA can send a whole 10 by 10 degree box at once, but only one kind of number
per request. So this makes 7 requests for each box, and not one for each square.
It asks for the last 10 days, because NASA fills in and corrects recent ones.
"""
import time
from collections import defaultdict
from datetime import date, timedelta
from math import floor

import requests
from django.core.management.base import BaseCommand

from lakes.models import Weather, WeatherCell
from lakes.weather import COLUMNS, FIELDS, ask, read


class Command(BaseCommand):

    def add_arguments(self, parser):
        parser.add_argument("--days", type=int, default=10)

    def handle(self, *args, **options):
        end = date.today()
        start = end - timedelta(days=options["days"])

        boxes = defaultdict(dict)
        loaded = Weather.objects.values("cell").distinct()
        for cell in WeatherCell.objects.filter(id__in=loaded):
            corner = (floor(cell.latitude / 10) * 10, floor(cell.longitude / 10) * 10)
            boxes[corner][(cell.latitude, cell.longitude)] = cell

        saved = problems = 0
        for (south, west), cells in boxes.items():
            try:
                days = self.get_box(south, west, cells, start, end)
            except (requests.RequestException, ValueError, KeyError) as error:
                # Skip the whole box: saving some of the numbers would blank the others
                print("Problem with box", south, west, "-", type(error).__name__, str(error)[:100], flush=True)
                problems += 1
                if problems == 5:
                    print("NASA looks down, so stopping", flush=True)
                    break
                continue
            saved += self.save(cells, days)

        print("Weather -", len(boxes), "boxes,", saved, "days saved,", problems, "problems", flush=True)

    def get_box(self, south, west, cells, start, end):
        numbers = defaultdict(dict)
        for name in FIELDS:
            data = ask("regional", start, end, [name], **{
                "latitude-min": south, "latitude-max": south + 10,
                "longitude-min": west, "longitude-max": west + 10,
            })
            for feature in data["features"]:
                longitude, latitude = feature["geometry"]["coordinates"][:2]
                if (latitude, longitude) in cells:
                    numbers[(latitude, longitude)][name] = feature["properties"]["parameter"][name]
            time.sleep(0.3)
        return {place: read(values) for place, values in numbers.items()}

    def save(self, cells, boxes):
        rows = [
            Weather(cell=cells[place], date=day, **values)
            for place, days in boxes.items() for day, values in days.items()
        ]
        Weather.objects.bulk_create(
            rows, batch_size=1000, update_conflicts=True,
            unique_fields=["cell", "date"], update_fields=COLUMNS,
        )
        return len(rows)
