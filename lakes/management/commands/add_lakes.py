from datetime import date, timedelta

import requests
from django.core.management.base import BaseCommand, CommandError

from lakes.models import Lake, Station

URL = "https://api.waterdata.usgs.gov/ogcapi/v1/collections/combined-metadata/items"

# Every code USGS uses for a lake's water level
LEVEL_CODES = ["62614", "62615", "00065", "00062", "72214", "72264", "72275", "72375"]

# A lake needs at least this many years of history
MIN_YEARS = 3

# How USGS sums up each day, best first. Most gauges have a daily average;
# the others report one reading a day, or only the day's high or low.
STATISTICS = ["00003", "32400", "30800", "30600", "00001", "00002"]

# If one of these is in the USGS name, leave the gauge out
SKIP = ["UBC Dam", "LBC Dam", "RICHELIEU R"]

# Gauges to leave out by number, and why
SKIP_GAUGES = {
    "02427505": "river: Alabama River at Millers Ferry Dam",
    "15502000": "creek: Fish Creek, Alaska",
    "02335810": "river: Chattahoochee River at Morgan Falls Dam",
    "02343801": "river: Chattahoochee River near Columbia",
    "02196999": "river: Savannah River at New Savannah Lock and Dam",
    "02196483": "river: Savannah River at Stevens Creek Dam",
    "07352895": "bayou: Black Lake Bayou",
    "07027005": "bayou below the Reelfoot Lake spillway",
    "02172001": "below the dam: Lake Moultrie tailrace",
    "291929089562600": "salt water: Barataria Bay",
    "07387040": "salt water: Vermilion Bay",
    "11507001": "average of the other Upper Klamath Lake gauges",
    "0234296910": "river: Chattahoochee River at Eufaula",
    "103087853": "mine waste pond: Leviathan Mine Pond 1",
    "14070620": "canal pool: Prowell Springs Diversion Pool",
    "03211000": "Dewey Lake: daily levels only start in August 2024",
    "06331885": "White Earth Lake: few readings, and none since November 2026",
    "04097188": "Austin Lake: no readings since October 2026",
    "07099233": "Teller Reservoir: no levels since 2018",
    "10348800": "Little Washoe Lake: no levels since August 2026",
    "10387150": "Lake Abert: only one past winter of levels",
    "04294500": "Lake Champlain is already in under New York",
}

# Names the rules in short_name can't fix
RENAME = {
    "07362591": "Lake Winona",
    "09398300": "C.C. Cragin Reservoir",
    "10337000": "Lake Tahoe",
    "10340300": "Prosser Creek Reservoir",
    "11122000": "Gibraltar Reservoir",
    "11451290": "Indian Valley Reservoir",
    "01484143": "Haven Lake",
    "02344628": "Lake McIntosh",
    "16849000": "Fena Valley Reservoir",
    "12415500": "Lake Coeur d'Alene",
    "06922440": "Harry S. Truman Reservoir",
    "01387998": "Pompton Lake",
    "04219796": "Lake America (Lake Ontario)",
    "04220253": "Lake America (Lake Ontario)",
    "0423205342": "Lake America (Lake Ontario)",
    "04250772": "Lake America (Lake Ontario)",
    "0423207760": "Lake America (Lake Ontario)",
    "04220209": "Lake America (Lake Ontario)",
    "07312380": "North Fork Buffalo Creek Reservoir",
    "10010024": "Great Salt Lake",
    "10010027": "Great Salt Lake",
    "14217599": "Swift Reservoir",
    "11450000": "Clear Lake",
    "02344423": "Lake Horton",
    "02344671": "Lake Peachtree",
    "06886900": "Tuttle Creek Lake",
    "301200090072400": "Lake Pontchartrain",
    "300312091320000": "Grand Lake",
    "08025350": "Toledo Bend Reservoir",
    "02153550": "Ninety-Nine Islands Reservoir",
}

# Cut the name off at the first one of these
CUT = [
    " nr ", " near ", " at ", " abv ", " above ", " below ",
    " north of ", " sw of ", " e of ", " @ ", ",",
]

WORDS = {
    "Lk": "Lake",
    "Res": "Reservoir",
    "Re": "Reservoir",
    "Ck": "Creek",
    "Cr": "Creek",
    "Spgs": "Springs",
    "Rv": "River",
    "Mtn": "Mountain",
    "Ft": "Fort",
    "Fk": "Fork",
    "Of": "of",
    "The": "the",
}

STATES = {
    "Alabama": "AL", "Alaska": "AK", "Arizona": "AZ", "Arkansas": "AR",
    "California": "CA", "Colorado": "CO", "Connecticut": "CT", "Delaware": "DE",
    "Florida": "FL", "Georgia": "GA", "Hawaii": "HI", "Idaho": "ID",
    "Illinois": "IL", "Indiana": "IN", "Iowa": "IA", "Kansas": "KS",
    "Kentucky": "KY", "Louisiana": "LA", "Maine": "ME", "Maryland": "MD",
    "Massachusetts": "MA", "Michigan": "MI", "Minnesota": "MN", "Mississippi": "MS",
    "Missouri": "MO", "Montana": "MT", "Nebraska": "NE", "Nevada": "NV",
    "New Hampshire": "NH", "New Jersey": "NJ", "New Mexico": "NM", "New York": "NY",
    "North Carolina": "NC", "North Dakota": "ND", "Ohio": "OH", "Oklahoma": "OK",
    "Oregon": "OR", "Pennsylvania": "PA", "Rhode Island": "RI", "South Carolina": "SC",
    "South Dakota": "SD", "Tennessee": "TN", "Texas": "TX", "Utah": "UT",
    "Vermont": "VT", "Virginia": "VA", "Washington": "WA", "West Virginia": "WV",
    "Wisconsin": "WI", "Wyoming": "WY", "Puerto Rico": "PR", "Guam": "GU",
}


def short_name(name):
    if name.isupper():
        name = name.title()

    for text in CUT:
        place = name.lower().find(text)
        if place != -1:
            name = name[:place]

    words = []
    for word in name.split():
        words.append(WORDS.get(word, word))

    return " ".join(words)


class Command(BaseCommand):

    def add_arguments(self, parser):
        parser.add_argument("state_name", nargs="?")
        parser.add_argument("--save", action="store_true")

    def handle(self, *args, **options):
        state_name = options["state_name"]
        if state_name and state_name not in STATES:
            raise CommandError(f"Unknown state: {state_name}")

        # 1. Ask USGS for every lake gauge, in one state or all of them
        params = {
            "f": "json",
            "site_type_code": "LK",
            "data_type": "Daily values",
            "limit": 50000,
        }
        if state_name:
            params["state_name"] = state_name

        response = requests.get(URL, params=params, timeout=120)
        response.raise_for_status()
        data = response.json()

        # 2. Keep current water levels with enough years of history
        cutoff = date.today() - timedelta(days=7)
        first_year = date.today().year - MIN_YEARS

        gauges = {}
        for feature in data["features"]:
            info = feature["properties"]
            if info["state_name"] not in STATES:
                continue
            if any(text in info["monitoring_location_name"] for text in SKIP):
                continue
            if info["monitoring_location_number"] in SKIP_GAUGES:
                continue
            if info["parameter_code"] not in LEVEL_CODES:
                continue
            if info["statistic_id"] not in STATISTICS:
                continue
            if info["begin"] is None or info["end"] is None:
                continue

            begin = date.fromisoformat(info["begin"][:10])
            end = date.fromisoformat(info["end"][:10])
            if end < cutoff or begin.year > first_year:
                continue

            # A gauge can have several statistics: keep the best one,
            # and the longest history if there is a tie
            number = info["monitoring_location_number"]
            rank = (STATISTICS.index(info["statistic_id"]), info["begin"])
            if number not in gauges or rank < gauges[number][0]:
                gauges[number] = (rank, info)

        # 3. One gauge per lake: the one with the longest history.
        #    The state is part of the key because Clear Lake is in CA and in IA.
        best = {}
        for number, (rank, info) in gauges.items():
            name = RENAME.get(number) or short_name(info["monitoring_location_name"])
            key = (STATES[info["state_name"]], name)
            if key not in best or info["begin"] < best[key]["begin"]:
                best[key] = info

        # 4. Leave out lakes that are already in the database
        have_gauges = set(Station.objects.filter(source="USGS").values_list("gauge_number", flat=True))
        have_lakes = set(Lake.objects.values_list("state", "name"))

        new = 0
        for (state, name), info in sorted(best.items()):
            number = info["monitoring_location_number"]
            if number in have_gauges or (state, name) in have_lakes:
                continue

            new += 1
            print(state, name, "|", number, info["parameter_code"], info["statistic_id"], info["begin"][:4])

            if options["save"]:
                lake, created = Lake.objects.get_or_create(name=name, state=state)
                Station.objects.get_or_create(
                    lake=lake,
                    source="USGS",
                    gauge_number=number,
                    parameter_code=info["parameter_code"],
                    statistic_id=info["statistic_id"],
                )

        print(len(best), "lakes found,", new, "new")
        if options["save"]:
            print(Lake.objects.count(), "lakes and", Station.objects.count(), "stations saved")
        else:
            print("Nothing saved. Add --save to save them.")
