"""Weather for a lake: which square it's in, getting it from NASA, and
"is this normal for the time of year?"

NASA POWER is free and goes back to 1981. It runs two or three days behind.
"""
from collections import defaultdict
from datetime import date, datetime, timedelta

import requests
from django.db.models import Q

from lakes.models import Weather, WeatherCell
from lakes.stats import same_day

URL = "https://power.larc.nasa.gov/api/temporal/daily/"
YEARS = 20

# NASA's name for each number, our column, and how to turn it into U.S. units
FIELDS = {
    "T2M_MAX": ("high", lambda c: c * 1.8 + 32),
    "T2M_MIN": ("low", lambda c: c * 1.8 + 32),
    "PRECTOTCORR": ("rain", lambda mm: mm / 25.4),
    "WS10M": ("wind", lambda ms: ms * 2.23694),
    "WD10M": ("wind_from", lambda degrees: degrees),
    "SLP": ("pressure", lambda kpa: kpa * 0.2953),
    "RH2M": ("humidity", lambda percent: percent),
}
COLUMNS = [column for column, convert in FIELDS.values()]
MISSING = -999


# ---- Which square a lake is in ----

def cell_center(latitude, longitude):
    """The middle of the NASA square that holds this point. It's only rounding."""
    return round(latitude / 0.5) * 0.5, round(longitude / 0.625) * 0.625


def link(lake):
    """Point a lake at its square, making the square if it's new."""
    if lake.weather_cell is None and lake.latitude is not None:
        latitude, longitude = cell_center(lake.latitude, lake.longitude)
        lake.weather_cell, _ = WeatherCell.objects.get_or_create(latitude=latitude, longitude=longitude)
        lake.save(update_fields=["weather_cell"])
    return lake.weather_cell


# ---- Getting it from NASA ----

def ask(kind, start, end, names, **where):
    response = requests.get(URL + kind, params={
        "parameters": ",".join(names),
        "community": "AG",
        "start": f"{start:%Y%m%d}",
        "end": f"{end:%Y%m%d}",
        "format": "JSON",
        **where,
    }, timeout=60)
    response.raise_for_status()
    return response.json()


def read(numbers):
    """Turn {NASA's name: {"20261226": value}} into {date: {column: value}}."""
    days = defaultdict(dict)
    for name, values in numbers.items():
        column, convert = FIELDS[name]
        for day, value in values.items():
            if value > MISSING:
                days[datetime.strptime(day, "%Y%m%d").date()][column] = round(convert(value), 2)
    return days


def save(cell, days):
    Weather.objects.bulk_create(
        [Weather(cell=cell, date=day, **values) for day, values in days.items()],
        batch_size=1000,
        update_conflicts=True,
        unique_fields=["cell", "date"],
        update_fields=COLUMNS,
    )
    return len(days)


def load_history(cell):
    """Twenty years for one square, in one request."""
    today = date.today()
    data = ask("point", same_day(today, today.year - YEARS), today, FIELDS,
               latitude=cell.latitude, longitude=cell.longitude)
    return save(cell, read(data["properties"]["parameter"]))


# ---- Is it normal? ----

# What to compare: name, column, days, add up or average, unit, and the words
# for far below usual, below, about usual, above and far above
TEMPERATURE = ("Much cooler than usual", "Cooler than usual", "About usual", "Warmer than usual", "Much warmer than usual")
RAIN = ("Much drier than usual", "Drier than usual", "About usual", "Wetter than usual", "Much wetter than usual")
WIND = ("Much calmer than usual", "Calmer than usual", "About usual", "Windier than usual", "Much windier than usual")
COMPARE = [
    ("Average high, past 7 days", "high", 7, False, "°F", TEMPERATURE),
    ("Average high, past 30 days", "high", 30, False, "°F", TEMPERATURE),
    ("Rain, past 7 days", "rain", 7, True, "in", RAIN),
    ("Rain, past 30 days", "rain", 30, True, "in", RAIN),
    ("Average wind, past 7 days", "wind", 7, False, "mph", WIND),
]


def rank(values, current):
    """Percentile, but a tie counts as half. A dry week in a place where most
    weeks are dry should come out in the middle, not at the bottom."""
    lower = sum(value < current for value in values)
    same = sum(value == current for value in values)
    return (lower + same / 2) / len(values) * 100


def describe(pct, words):
    """The same cutoffs as the water levels."""
    if pct < 10:
        return words[0]
    if pct < 25:
        return words[1]
    if pct <= 75:
        return words[2]
    if pct <= 90:
        return words[3]
    return words[4]


def total(days, end, column, length, add_up):
    """One number for the days up to `end`, or None if too many are missing."""
    values = [days[day][column] for day in (end - timedelta(days=i) for i in range(length))
              if day in days and days[day][column] is not None]
    if len(values) < length * 0.8:
        return None
    return sum(values) if add_up else sum(values) / len(values)


def direction(degrees):
    names = ["N", "NE", "E", "SE", "S", "SW", "W", "NW"]
    return names[round(degrees / 45) % 8]


def summary(cell):
    """What a lake page shows: the newest days, each one compared with the same
    time of year in the past 20 years."""
    newest = Weather.objects.filter(cell=cell, high__isnull=False).order_by("-date").first()
    if newest is None:
        return {"error": "No weather yet."}
    end = newest.date

    # Only the parts of each year we need: the past 60 days, and the same weeks before
    parts = Q(date__gt=end - timedelta(days=60))
    for year in range(end.year - YEARS, end.year):
        middle = same_day(end, year)
        parts |= Q(date__gt=middle - timedelta(days=37), date__lte=middle + timedelta(days=7))
    days = {row["date"]: row for row in Weather.objects.filter(parts, cell=cell).values("date", *COLUMNS)}

    items = []
    for name, column, length, add_up, unit, words in COMPARE:
        now = total(days, end, column, length, add_up)
        # Three looks at each past year, a week apart, so one odd week matters less
        past = [
            total(days, same_day(end, year) + timedelta(days=shift), column, length, add_up)
            for year in range(end.year - YEARS, end.year) for shift in (-7, 0, 7)
        ]
        past = sorted(value for value in past if value is not None)
        if now is None or len(past) < 30:
            continue
        pct = round(rank(past, now))  # rounded first, so the words and the color agree
        items.append({
            "name": name, "unit": unit, "now": round(now, 1), "usual": round(past[len(past) // 2], 1),
            "percentile": pct, "words": describe(pct, words),
        })

    earlier = days.get(end - timedelta(days=2))
    change = None
    if earlier and earlier["pressure"] and newest.pressure:
        change = newest.pressure - earlier["pressure"]

    return {
        "date": end.isoformat(),
        "items": items,
        "wind_from": direction(newest.wind_from) if newest.wind_from is not None else None,
        "pressure": newest.pressure,
        "pressure_trend": None if change is None else "steady" if abs(change) < 0.1 else "rising" if change > 0 else "falling",
        "days": [
            {"date": day.isoformat(), "high": row["high"], "low": row["low"], "rain": row["rain"]}
            for day, row in sorted(days.items()) if day > end - timedelta(days=30)
        ],
    }
