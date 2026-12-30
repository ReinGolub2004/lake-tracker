from datetime import date, timedelta

import requests
from django.core.management.base import BaseCommand

from lakes.models import Reading, Station

URL = "https://api.waterdata.usgs.gov/ogcapi/v1/collections/daily/items"
MAX_ROWS = 40000

# Extra sensors at a gauge that don't measure the lake itself
SKIP_SERIES = {
    "6d341896700346f6b9e8f8f2c4311303",  # Wind Lake, below the dam
    "bdaf7b5335194a37b294405269311261",  # Lake Murray, emergency spillway
    "217ee0168e0841a39e37e102c9bc35d8",  # Columbus Lake, below the dam
    "7ee70158f3a94538a78ddc44828a7a3f",  # Aberdeen Lake, below the dam
}


class Command(BaseCommand):

    def add_arguments(self, parser):
        parser.add_argument("--days", type=int, default=7)
        parser.add_argument("--new", action="store_true")

    def handle(self, *args, **options):
        days = options["days"]
        today = date.today()
        start = today - timedelta(days=days)

        stations = Station.objects.filter(source="USGS", is_active=True)
        if options["new"]:
            # Only stations that have no readings yet
            stations = stations.filter(reading__isnull=True)
        stations = list(stations)

        group_size = max(1, MAX_ROWS // (days + 1))

        # One request can only ask for one statistic, so do them one at a time
        for statistic in sorted({station.statistic_id for station in stations}):
            same = [station for station in stations if station.statistic_id == statistic]

            for i in range(0, len(same), group_size):
                group = same[i:i + group_size]
                # One failed request shouldn't stop the other groups
                try:
                    count = self.collect_group(group, statistic, start, today)
                except (requests.RequestException, ValueError, KeyError) as error:
                    print("Problem with", len(group), "stations -", type(error).__name__, str(error)[:120])
                    continue
                print(len(group), "stations,", count, "readings")

    def collect_group(self, group, statistic, start, today):
        # 1. Build the list of gauges, and a dict to find each station again
        ids = []
        codes = set()
        lookup = {}
        for station in group:
            usgs_id = f"USGS-{station.gauge_number}"
            ids.append(usgs_id)
            codes.add(station.parameter_code)
            lookup[(usgs_id, station.parameter_code)] = station

        # 2. One request for the whole group
        params = {
            "f": "json",
            "monitoring_location_id": ",".join(ids),
            "parameter_code": ",".join(codes),
            "statistic_id": statistic,
            "datetime": f"{start}/{today}",
            "limit": 50000,
        }
        response = requests.get(URL, params=params, timeout=120)
        response.raise_for_status()
        data = response.json()

        # 3. Match each reading to its station
        readings = {}
        for feature in data["features"]:
            info = feature["properties"]
            if info["time_series_id"] in SKIP_SERIES:
                continue
            station = lookup.get((info["monitoring_location_id"], info["parameter_code"]))
            if station is None or info["value"] is None:
                continue
            readings[(station.id, info["time"])] = Reading(
                station=station,
                date=info["time"],
                type="level",
                value=float(info["value"]),
            )

        # 4. Save them all together
        Reading.objects.bulk_create(
            readings.values(),
            batch_size=1000,
            update_conflicts=True,
            unique_fields=["station", "date", "type"],
            update_fields=["value"],
        )
        return len(readings)
