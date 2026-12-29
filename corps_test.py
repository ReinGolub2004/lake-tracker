import requests
from datetime import datetime
from zoneinfo import ZoneInfo

url = "https://cwms-data.usace.army.mil/cwms-data/timeseries"

params = {
    "name":"Pickwick-Lake.Elev.Inst.1Hour.0.Raw-TVA",
    "office":"LRD",
    "unit":"ft",
    "begin":"2026-12-27T00:00:00Z",
    "end":"2026-12-28T00:00:00Z",

}

response = requests.get(url, params=params, timeout=30)
response.raise_for_status()
data = response.json()

central = ZoneInfo("America/Chicago")

for ms, level, quality in data["values"]:
    print(datetime.fromtimestamp(ms / 1000, tz=central))
    print(level)
    print(quality)