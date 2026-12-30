"""Collect water levels from every source except USGS (collect.py does that one).

Each source has its own function. It takes a station and two dates, and returns
a dict of {date: level in feet}. Everything after that is the same for all of them.
"""
import csv
import io
import tempfile
import time
from collections import defaultdict
from contextlib import contextmanager
from datetime import date, datetime, timedelta
from pathlib import Path
from statistics import median
from zoneinfo import ZoneInfo

import requests
from django.core.management.base import BaseCommand

from lakes.models import HourlyReading, Reading, Station

try:
    import fcntl  # Linux only
except ImportError:
    fcntl = None

UTC = ZoneInfo("UTC")

# Stop asking a source after this many failures in a row: it is probably down
MAX_FAILURES = 5

# A level this far from the days around it is a bad reading, not water
MAX_JUMP = 60

# No lake here moves this far, so it catches long runs of zeros and typos
MAX_RANGE = 400


def fetch(url, params=None, timeout=90):
    response = requests.get(url, params=params, timeout=timeout)
    response.raise_for_status()
    return response


def daily_average(readings, zone):
    """Turn many readings a day, as (UTC time, level), into one average per local day."""
    days = defaultdict(list)
    for moment, level in readings:
        days[moment.astimezone(zone).date()].append(level)

    result = {}
    for day, levels in days.items():
        middle = median(levels)
        good = [level for level in levels if abs(level - middle) < 5]
        if good:
            result[day] = round(sum(good) / len(good), 2)
    return result


def reclamation(station, start, end):
    """U.S. Bureau of Reclamation: one level a day, as CSV."""
    text = fetch("https://data.usbr.gov/rise/api/result/download", {
        "type": "csv",
        "itemId": station.gauge_number,
        "after": start,
        "before": end + timedelta(days=1),
        "order": "ASC",
    }).text

    levels = {}
    in_data = False
    for row in csv.reader(io.StringIO(text)):
        if in_data and len(row) > 6 and row[2]:
            levels[date.fromisoformat(row[6][:10])] = float(row[2])
        elif row[:3] == ["Location", "Parameter", "Result"]:
            in_data = True
    return levels


def texas(station, start, end):
    """Texas Water Development Board: one level a day, as CSV."""
    # The short file covers the last 30 days
    ending = "-30day" if (end - start).days < 28 else ""
    text = fetch(
        f"https://www.waterdatafortexas.org/reservoirs/individual/{station.gauge_number.lower()}{ending}.csv"
    ).text

    lines = [line for line in text.splitlines() if not line.startswith("#")]
    levels = {}
    for row in csv.DictReader(lines):
        if row["water_level"]:
            levels[date.fromisoformat(row["date"])] = float(row["water_level"])
    return levels


def noaa(station, start, end):
    """NOAA Great Lakes gauges. Daily averages come out about a month late,
    so recent days are averaged here from the 6-minute readings."""
    url = "https://api.tidesandcurrents.noaa.gov/api/prod/datagetter"
    basic = {"station": station.gauge_number, "datum": "IGLD", "units": "english", "format": "json"}
    levels = {}

    recent = max(start, end - timedelta(days=29))
    first = start
    while first < recent:
        last = min(first + timedelta(days=3600), end)
        data = fetch(url, {
            **basic, "product": "daily_mean", "time_zone": "lst",
            "begin_date": f"{first:%Y%m%d}", "end_date": f"{last:%Y%m%d}",
        }).json()
        for row in data.get("data", []):
            if row["v"]:
                levels[date.fromisoformat(row["t"][:10])] = float(row["v"])
        first = last + timedelta(days=1)

    data = fetch(url, {
        **basic, "product": "water_level", "time_zone": "gmt",
        "begin_date": f"{recent:%Y%m%d}", "end_date": f"{end:%Y%m%d}",
    }).json()
    readings = [
        (datetime.fromisoformat(row["t"]).replace(tzinfo=UTC), float(row["v"]))
        for row in data.get("data", []) if row["v"]
    ]
    for day, level in daily_average(readings, ZoneInfo("America/New_York")).items():
        levels.setdefault(day, level)
    return levels


@contextmanager
def one_at_a_time():
    """Iowa State wants one request at a time. Three of our jobs use it, so each
    one waits here until the others are done. Linux lets go of the lock by
    itself if a job crashes."""
    with open(Path(tempfile.gettempdir()) / "lake-tracker-iem.lock", "w") as lock:
        if fcntl:
            fcntl.flock(lock, fcntl.LOCK_EX)
        yield


def iem_download(stations, start, end):
    """Ask Iowa State's archive for many gauges at once. It has the gauges the
    National Weather Service uses, with a column for each thing they measure."""
    with one_at_a_time():
        return fetch("https://mesonet.agron.iastate.edu/cgi-bin/request/hads.py", {
            "stations": ",".join(station.gauge_number for station in stations),
            "sts": f"{start}T06:00Z",
            "ets": f"{end + timedelta(days=1)}T06:00Z",
            "what": "txt",
            "delim": "comma",
        }, timeout=180).text


def iem_columns(text):
    """Sort the archive's table into {gauge: {column: [(time, value), ...]}}.

    Column names are codes. HP is a lake's level and QT is all the water leaving
    a dam. The fourth letter is R for a real reading, or F for a forecast.
    """
    found = defaultdict(lambda: defaultdict(list))
    for row in csv.DictReader(io.StringIO(text)):
        moment = datetime.fromisoformat(row["utc_valid"]).replace(tzinfo=UTC)
        for column, value in row.items():
            if column[:2] in ("HP", "QT") and column[3:4] == "R" and value not in ("", "M", None):
                found[row["station"]][column].append((moment, float(value)))
    return found


def iem_levels(columns, station, typical=None):
    """One level a day from the HP columns. A gauge can have more than one."""
    days = {
        name: daily_average(readings, ZoneInfo("America/Chicago"))
        for name, readings in columns.items() if name.startswith("HP")
    }
    levels = days.pop(station.parameter_code, {})

    # Fill missing days from the other columns, but only if they measure the
    # same thing: some are the level above the river bed, not above the sea
    if levels:
        typical = median(levels.values())
    for other in days.values():
        if other and (typical is None or abs(median(other.values()) - typical) < 60):
            for day, level in other.items():
                levels.setdefault(day, level)
            typical = median(levels.values())
    return levels


def iem_flow(columns, today):
    """The water leaving the dam, as a daily average in cubic feet per second.

    Dams run hard for a few hours and then stop, so a few readings can't stand
    in for a day: hourly columns need at least 18, and today is left out.
    """
    flows = {}
    for kind, needed in (("QTH", 18), ("QTI", 1), ("QTD", 1)):  # hourly, instant, daily
        for name, readings in columns.items():
            if not name.startswith(kind):
                continue
            days = defaultdict(list)
            for moment, flow in readings:
                days[moment.astimezone(ZoneInfo("America/Chicago")).date()].append(flow)
            for day, values in days.items():
                if day < today and len(values) >= needed and day not in flows:
                    # The archive counts in thousands of cubic feet per second
                    flows[day] = round(sum(values) / len(values) * 1000)
    return flows


def iem_hourly_flow(columns):
    """The water leaving the dam each hour, in cubic feet per second.

    This is the current an angler feels: a daily average hides that a dam ran
    hard from noon to six and barely at all in the morning. Dams that only report
    a daily number (QTD) aren't in here.
    """
    flows = {}
    for kind in ("QTH", "QTI"):
        hours = defaultdict(list)
        for name, readings in columns.items():
            if name.startswith(kind):
                for moment, flow in readings:
                    hours[moment.replace(minute=0, second=0, microsecond=0)].append(flow)
        for hour, values in hours.items():
            flows.setdefault(hour, round(sum(values) / len(values) * 1000))
    return flows


def iem(stations, start, end):
    """What many lakes reported: {gauge number: (levels, daily flows, hourly flows)}."""
    found = iem_columns(iem_download(stations, start, end))
    result = {}
    for station in stations:
        columns = found[station.gauge_number]
        saved = Reading.objects.filter(station=station, type="level").order_by("-date").first()
        levels = iem_levels(columns, station, saved.value if saved else None)
        result[station.gauge_number] = (
            without_jumps(levels, station),
            iem_flow(columns, date.today()),
            iem_hourly_flow(columns),
        )
    return result


SOURCES = {"USBR": reclamation, "TWDB": texas, "NOAA": noaa}

# Lakes to ask Iowa State for in one request
IEM_GROUP = 40


def without_jumps(levels, station):
    """Drop levels far from the days around them, such as 17 ft at a lake that sits at 409."""
    if not levels:
        return {}

    # What this lake usually reads: its newest saved level, or the middle of these
    saved = Reading.objects.filter(station=station, type="level").order_by("-date").first()
    usual = saved.value if saved else median(levels.values())
    levels = {
        day: level for day, level in levels.items()
        if abs(level - usual) <= MAX_RANGE and not (level == 0 and usual > 20)
    }

    days = sorted(levels)
    good = {}
    for i, day in enumerate(days):
        near = [levels[d] for d in days[max(0, i - 5):i + 6]]
        if abs(levels[day] - median(near)) <= MAX_JUMP:
            good[day] = levels[day]
    return good


def save(station, values, start, today, type="level"):
    rows = [
        Reading(station=station, date=day, type=type, value=value)
        for day, value in values.items() if start <= day <= today
    ]
    Reading.objects.bulk_create(
        rows,
        batch_size=1000,
        update_conflicts=True,
        unique_fields=["station", "date", "type"],
        update_fields=["value"],
    )
    return len(rows)


def save_hourly(station, values, type):
    HourlyReading.objects.bulk_create(
        [HourlyReading(station=station, time=time, type=type, value=value) for time, value in values.items()],
        batch_size=1000,
        update_conflicts=True,
        unique_fields=["station", "type", "time"],
        update_fields=["value"],
    )
    return len(values)


class Command(BaseCommand):

    def add_arguments(self, parser):
        parser.add_argument("--days", type=int, default=7)
        parser.add_argument("--new", action="store_true")
        parser.add_argument("--source", choices=[*SOURCES, "IEM"])

    def handle(self, *args, **options):
        today = date.today()
        start = today - timedelta(days=options["days"])

        if options["source"] in (None, "IEM") and not options["new"]:
            self.collect_iem(max(start, today - timedelta(days=30)), today)

        for source, get_levels in SOURCES.items():
            if options["source"] and source != options["source"]:
                continue

            stations = Station.objects.filter(source=source, is_active=True).select_related("lake")
            if options["new"]:
                # Only stations that have no readings yet
                stations = stations.filter(reading__isnull=True)

            saved = failed = in_a_row = readings = 0
            for station in stations:
                # One broken lake or source shouldn't stop the others
                try:
                    levels = without_jumps(get_levels(station, start, today), station)
                except (requests.RequestException, ValueError, KeyError) as error:
                    print("Problem with", station.lake, "-", type(error).__name__, str(error)[:120], flush=True)
                    failed += 1
                    in_a_row += 1
                    if in_a_row == MAX_FAILURES:
                        print(source, "looks down, so skipping the rest of it", flush=True)
                        break
                    continue

                in_a_row = 0
                readings += save(station, levels, start, today)
                saved += 1
                if options["days"] > 30:
                    print(source, station.lake, len(levels), flush=True)

            print(source, "-", saved, "stations,", readings, "readings,", failed, "problems", flush=True)

    def collect_iem(self, start, today):
        """Recent days only. The backfill command gets the older years."""
        stations = list(Station.objects.filter(source="IEM", is_active=True).select_related("lake"))
        readings = problems = 0
        for i in range(0, len(stations), IEM_GROUP):
            group = stations[i:i + IEM_GROUP]
            try:
                found = iem(group, start, today)
            except (requests.RequestException, ValueError, KeyError) as error:
                print("Problem with IEM -", type(error).__name__, str(error)[:120], flush=True)
                problems += 1
                if problems == MAX_FAILURES:
                    break
                continue
            for station in group:
                levels, flows, hourly = found[station.gauge_number]
                readings += save(station, levels, start, today)
                save(station, flows, start, today, type="flow")
                save_hourly(station, hourly, "flow")
            time.sleep(1)  # they ask for one gentle request at a time
        print("IEM -", len(stations), "stations,", readings, "readings,", problems, "problems", flush=True)
