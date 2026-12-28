from django.core.management.base import BaseCommand
from lakes.models import Station, Reading
from datetime import date, timedelta
import requests

class Command(BaseCommand):

    def add_arguments(self, parser):
        parser.add_argument("--days", type=int, default=7)
    
    def handle(self, *args, **options):
        stations = Station.objects.filter(source="USGS", is_active=True)

        today = date.today()
        start = today - timedelta(days=options["days"])
        
        for station in stations:

            url = "https://api.waterdata.usgs.gov/ogcapi/v1/collections/daily/items"
            params = {
                "f": "json",
                "monitoring_location_id": f"USGS-{station.gauge_number}",
                "parameter_code": f"{station.parameter_code}",
                "statistic_id": "00003",
                "datetime": f"{start}/{today}",
                "limit": 50000,
            }

            response = requests.get(url, params=params, timeout=30)
            response.raise_for_status()
            data = response.json()

            for feature in data["features"]:
                Reading.objects.update_or_create(
                    station=station,
                    date=feature["properties"]["time"],
                    type="level",
                    defaults={"value" : float(feature["properties"]["value"])},
                )
            print(station.lake.name, len(data["features"]), "readings")