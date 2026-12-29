import requests
from datetime import date, timedelta
from django.core.management.base import BaseCommand
from lakes.models import Lake, Station

def short_name(name):
    name = name.split(" nr ")[0]
    # same for " at "
    name = name.split(" at ")[0]
    # same for " abv "
    name = name.split(" abv ")[0]

    words = []

    for word in name.split():
        word = WORDS.get(word, word)
        words.append(word)

    name = " ".join(words)

    return name

LEVEL_CODES = ["62614", "62615", "00065"]

WORDS = {
    "Lk": "Lake",
    "Res": "Reservoir",
    "Ck": "Creek",
    "Spgs": "Springs",
    "Rv": "River",
    "Mtn": "Mountain",
    "Ft": "Fort",
    "Fk": "Fork",
}


url = "https://api.waterdata.usgs.gov/ogcapi/v1/collections/combined-metadata/items"

class Command(BaseCommand):
    def handle(self, *args, **options):


        params = {
            "f": "json",
            "state_name": "Texas",
            "site_type_code": "LK",
            "data_type": "Daily values",
            "statistic_id": "00003",
            "limit": 50000,
        }


        response = requests.get(url, params=params, timeout=30)
        response.raise_for_status()
        data = response.json()

        cutoff = date.today() - timedelta(days=7)
        first_year = date.today().year - 10






        levels = []
        for s in data["features"]:
            info = s["properties"]
            if "UBC Dam" in info["monitoring_location_name"]:
                continue

            if info["end"] is None:
                continue
            end = date.fromisoformat(info["end"][:10])
            begin = date.fromisoformat(info["begin"][:10])

            if info["parameter_code"] in LEVEL_CODES and end >= cutoff and begin.year <= first_year:
                levels.append(info)

        best = {}

        for info in levels:
            name = short_name(info["monitoring_location_name"])
            if name not in best or info["begin"] < best[name]["begin"]:
                best[name] = info

        print(len(best))
        print(best["Lake Granbury"]["begin"])

        for name, info in best.items():
            lake, created = Lake.objects.get_or_create(name=name, state="TX")
            Station.objects.get_or_create(
                lake=lake,
                source="USGS",
                gauge_number=info["monitoring_location_number"],
                parameter_code=info["parameter_code"],
            )
        print(Lake.objects.count())
        print(Station.objects.count())

