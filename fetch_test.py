import requests

url = "https://api.waterdata.usgs.gov/ogcapi/v1/collections/daily/items"

params = {
    "f" : "json",
    "monitoring_location_id" : "USGS-04233500",
    "parameter_code" : "62615",
    "statistic_id" : "00003",
    "datetime" : "2026-12-20/2026-12-26"
}

response = requests.get(url, params=params, timeout=30)
data = response.json()

for feature in data["features"]:
    print(feature["properties"]["time"], feature["properties"]["value"])
   
