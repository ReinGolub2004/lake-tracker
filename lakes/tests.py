"""Run with: python manage.py test

Django makes an empty test database, so these never touch the real one.
Nothing here uses the internet: the sources are replaced with saved samples.
"""
from datetime import date, datetime, timedelta, timezone
from unittest.mock import patch
from zoneinfo import ZoneInfo

import requests
from django.core.management import call_command
from django.test import SimpleTestCase, TestCase

from lakes import weather
from lakes.finding import distance_km, find_lake
from lakes.management.commands import collect_others
from lakes.management.commands.add_lakes import short_name
from lakes.models import HourlyReading, Lake, LakeStatus, Reading, Station, Weather, WeatherCell
from lakes.zones import zone_name
from lakes.stats import label, normal_range, past_levels_from, percentile, same_day


def make_station(name="Test Lake", source="USGS", number="123", **lake):
    lake = Lake.objects.create(name=name, state="AL", **lake)
    return Station.objects.create(lake=lake, source=source, gauge_number=number, parameter_code="62614")


class PercentileTests(SimpleTestCase):

    def test_counts_the_share_that_is_lower(self):
        self.assertEqual(percentile([380, 381, 379, 382], 380.5), 50)

    def test_lowest_and_highest(self):
        self.assertEqual(percentile([1, 2, 3, 4], 0), 0)
        self.assertEqual(percentile([1, 2, 3, 4], 5), 100)

    def test_no_history(self):
        self.assertIsNone(percentile([], 380))

    def test_labels_change_at_the_right_places(self):
        expected = {0: "Very low", 9.9: "Very low", 10: "Low", 24.9: "Low", 25: "Normal",
                    75: "Normal", 75.1: "High", 90: "High", 90.1: "Very high"}
        for pct, name in expected.items():
            with self.subTest(pct=pct):
                self.assertEqual(label(pct), name)
        self.assertEqual(label(None), "No data")

    def test_normal_range_is_the_middle_half(self):
        self.assertEqual(normal_range(list(range(100))), (25, 75))
        self.assertEqual(normal_range([]), (None, None))


class SameDayTests(SimpleTestCase):

    def test_leap_day_becomes_the_28th(self):
        self.assertEqual(same_day(date(2028, 2, 29), 2027), date(2027, 2, 28))

    def test_other_days_stay_the_same(self):
        self.assertEqual(same_day(date(2026, 12, 29), 2010), date(2010, 12, 29))

    def test_history_works_on_a_leap_day(self):
        history = {date(2027, 2, 28): 100.0}
        self.assertEqual(past_levels_from(history, date(2028, 2, 29)), [100.0])

    def test_the_current_year_is_left_out(self):
        history = {date(2026, 6, 1): 1.0, date(2025, 6, 1): 2.0}
        self.assertEqual(past_levels_from(history, date(2026, 6, 1)), [2.0])


class ShortNameTests(SimpleTestCase):

    def test_real_names(self):
        for long, short in {
            "Lk Meredith nr Sanford, TX": "Lake Meredith",
            "CHAUTAUQUA LAKE AT BEMUS POINT NY": "Chautauqua Lake",
            "LAKE OF THE WOODS AT WARROAD, MN": "Lake of the Woods",
        }.items():
            with self.subTest(long=long):
                self.assertEqual(short_name(long), short)


class CleaningTests(TestCase):

    def test_one_wild_hour_does_not_change_the_day(self):
        noon = datetime(2026, 12, 1, 18, tzinfo=timezone.utc)
        hours = [(noon + timedelta(minutes=i), level) for i, level in enumerate([409.0, 409.2, 864.0, 409.1])]
        self.assertEqual(
            collect_others.daily_average(hours, ZoneInfo("America/Chicago")), {date(2026, 12, 1): 409.1}
        )

    def test_a_late_reading_belongs_to_the_local_day(self):
        moment = datetime(2026, 12, 2, 3, tzinfo=timezone.utc)  # still December 1 in Alabama
        self.assertEqual(
            list(collect_others.daily_average([(moment, 409.0)], ZoneInfo("America/Chicago"))), [date(2026, 12, 1)]
        )

    def test_drops_zeros_and_typos_but_keeps_a_flood(self):
        station = make_station()
        start = date(2026, 1, 1)
        levels = {start + timedelta(days=i): 593.0 for i in range(20)}
        levels[date(2026, 1, 5)] = 0.0
        levels[date(2026, 1, 9)] = 998877.0
        levels[date(2026, 1, 12)] = 615.0
        good = collect_others.without_jumps(levels, station)
        self.assertNotIn(date(2026, 1, 5), good)
        self.assertNotIn(date(2026, 1, 9), good)
        self.assertEqual(good[date(2026, 1, 12)], 615.0)

    def test_a_week_of_zeros_is_caught_by_the_last_saved_level(self):
        station = make_station()
        # 45 ft is close enough to 0 that only the rule about zeros catches it
        Reading.objects.create(station=station, date=date(2026, 1, 1), type="level", value=45.0)
        week = {date(2026, 1, 2) + timedelta(days=i): 0.0 for i in range(7)}
        self.assertEqual(collect_others.without_jumps(week, station), {})


class SourceTests(SimpleTestCase):
    """Each source's reader, on a small sample of what it really sends."""

    def read(self, function, text, station="1", days=7):
        class Answer:
            def __init__(self):
                self.text = text
        with patch.object(collect_others, "fetch", return_value=Answer()):
            end = date(2026, 12, 28)
            return function(Station(gauge_number=station), end - timedelta(days=days), end)

    def test_reclamation(self):
        text = (
            '"#SERIES DATA#","","","","","","","",""\n'
            '"Location","Parameter","Result","Units","Timestep","Aggregation","Datetime (UTC)","timeStep","resultType"\n'
            '"Lake Mead","Lake/Reservoir Elevation","1042.4","ft","daily","instant","2026-12-27 07:00:00","day","observed"\n'
            '"Lake Mead","Lake/Reservoir Elevation","","ft","daily","instant","2026-12-28 07:00:00","day","observed"\n'
        )
        self.assertEqual(self.read(collect_others.reclamation, text), {date(2026, 12, 27): 1042.4})

    def test_texas(self):
        text = (
            "# Disclaimer\n"
            "date,water_level,surface_area,reservoir_storage,conservation_storage,percent_full,conservation_capacity,dead_pool_capacity\n"
            "2026-12-27,680.31,1,1,1,1,1,1\n"
            "2026-12-28,,1,1,1,1,1,1\n"
        )
        self.assertEqual(self.read(collect_others.texas, text, "travis"), {date(2026, 12, 27): 680.31})


class IowaStateTests(SimpleTestCase):

    def table(self, columns, rows):
        lines = ["station,utc_valid," + ",".join(columns)]
        lines += [f"PICT1,{moment:%Y-%m-%d %H:%M:%S}," + ",".join(map(str, values)) for moment, *values in rows]
        return collect_others.iem_columns("\n".join(lines))["PICT1"]

    def hours(self, count, *values):
        start = datetime(2026, 12, 1, 6)  # midnight in Alabama
        return [(start + timedelta(hours=i), *values) for i in range(count)]

    def test_level_and_flow_from_one_table(self):
        columns = self.table(["HPIRZZZ", "QTHRZZZ"], self.hours(24, 409.5, 46.0))
        station = Station(gauge_number="PICT1", parameter_code="HPIRZZZ")
        self.assertEqual(collect_others.iem_levels(columns, station), {date(2026, 12, 1): 409.5})
        self.assertEqual(collect_others.iem_flow(columns, date(2026, 12, 9)), {date(2026, 12, 1): 46000})

    def test_hourly_flow_keeps_each_hour(self):
        columns = self.table(["QTHRZZZ"], [(datetime(2026, 12, 1, 6), 5.0), (datetime(2026, 12, 1, 18), 70.0)])
        flows = collect_others.iem_hourly_flow(columns)
        self.assertEqual(sorted(flows.values()), [5000, 70000])
        self.assertEqual(max(flows, key=flows.get), datetime(2026, 12, 1, 18, tzinfo=timezone.utc))

    def test_quarter_hours_become_one_hour(self):
        start = datetime(2026, 12, 1, 6)
        rows = [(start + timedelta(minutes=15 * i), flow) for i, flow in enumerate([10.0, 20.0, 30.0, 40.0])]
        self.assertEqual(list(collect_others.iem_hourly_flow(self.table(["QTIRGZZ"], rows)).values()), [25000])

    def test_a_daily_number_is_not_shown_as_hourly(self):
        self.assertEqual(collect_others.iem_hourly_flow(self.table(["QTDRZZZ"], self.hours(24, 3.8))), {})

    def test_forecasts_are_ignored(self):
        self.assertEqual(self.table(["QTDFZZ"], self.hours(24, 33.2)), {})

    def test_a_few_hours_are_not_a_day_of_flow(self):
        columns = self.table(["QTHRZZZ"], self.hours(10, 46.0))
        self.assertEqual(collect_others.iem_flow(columns, date(2026, 12, 9)), {})

    def test_today_is_not_finished_yet(self):
        columns = self.table(["QTDRZZZ"], self.hours(24, 4.0))
        self.assertEqual(collect_others.iem_flow(columns, date(2026, 12, 1)), {})

    def test_the_river_stage_is_not_used_as_the_lake_level(self):
        # Pickwick's gauge really sent 14.3 in 2015, when the lake was near 409
        columns = self.table(["HPIRZZ"], self.hours(24, 14.3))
        station = Station(gauge_number="PICT1", parameter_code="HPIRZZZ")
        self.assertEqual(collect_others.iem_levels(columns, station, typical=409.0), {})


class SavingTests(TestCase):

    def test_flow_and_level_on_the_same_day_are_separate_rows(self):
        station = make_station()
        day = date(2026, 12, 28)
        collect_others.save(station, {day: 409.5}, day, day)
        collect_others.save(station, {day: 46000}, day, day, type="flow")
        self.assertEqual(Reading.objects.count(), 2)

    def test_running_twice_updates_and_never_duplicates(self):
        station = make_station()
        day = date(2026, 12, 28)
        collect_others.save(station, {day: 100.0}, day, day)
        collect_others.save(station, {day: 101.5}, day, day)
        self.assertEqual(Reading.objects.get().value, 101.5)


class FindLakeTests(TestCase):

    def test_distance(self):
        # Birmingham to Montgomery is about 137 km
        self.assertAlmostEqual(distance_km(33.52, -86.81, 32.37, -86.30), 137, delta=3)

    def test_picks_the_closest_lake_with_that_name(self):
        Lake.objects.create(name="Mud Lake", state="MI", latitude=46.40, longitude=-86.60)
        near = Lake.objects.create(name="Mud Lake", state="MI", latitude=42.50, longitude=-85.90)
        self.assertEqual(find_lake("Mud Lake", "MI", 42.52, -85.91), near)

    def test_nothing_close_enough(self):
        Lake.objects.create(name="Mud Lake", state="MI", latitude=46.40, longitude=-86.60)
        self.assertIsNone(find_lake("Mud Lake", "MI", 42.52, -85.91))


class StatusTests(TestCase):

    def add_years(self, station, years):
        for year in range(2026 - years, 2026):
            Reading.objects.create(station=station, date=date(year, 12, 28), type="level", value=100.0 + year - 2020)
        Reading.objects.create(station=station, date=date(2026, 12, 28), type="level", value=50.0)

    def test_enough_history_gets_a_label(self):
        station = make_station()
        self.add_years(station, 5)
        call_command("update_status")
        status = LakeStatus.objects.get()
        self.assertEqual((status.label, status.percentile, status.years), ("Very low", 0, 5))

    def test_two_years_is_not_enough(self):
        station = make_station()
        self.add_years(station, 2)
        call_command("update_status")
        status = LakeStatus.objects.get()
        self.assertEqual(status.level, 50.0)
        self.assertIsNone(status.percentile)


class CollectTests(TestCase):

    def test_one_failed_request_does_not_stop_the_command(self):
        make_station()
        with patch("lakes.management.commands.collect.requests.get", side_effect=requests.ConnectionError("down")):
            call_command("collect")
        self.assertEqual(Reading.objects.count(), 0)


class BackfillTests(TestCase):

    def setUp(self):
        self.station = make_station(name="Pickwick", source="IEM", number="PICT1")
        self.station.parameter_code = "HPIRZZZ"
        self.station.save()

    def archive(self, stations, start, end):
        """A pretend archive with a level and a flow every hour since 2024."""
        lines = ["station,utc_valid,HPIRZZZ,QTHRZZZ"]
        day = max(start, date(2024, 1, 1))
        while day <= end:
            lines += [f"PICT1,{day} {hour:02}:00:00,409.5,46.0" for hour in range(24)]
            day += timedelta(days=1)
        return "\n".join(lines)

    def run_backfill(self, **options):
        with patch.object(collect_others, "iem_download", side_effect=self.archive), \
                patch("lakes.management.commands.backfill.time.sleep"):
            call_command("backfill", minutes=1, **options)
        self.station.refresh_from_db()

    def test_goes_back_until_there_is_nothing_left(self):
        Reading.objects.create(station=self.station, date=date(2026, 12, 20), type="level", value=409.5)
        self.run_backfill()
        levels = Reading.objects.filter(type="level")
        self.assertLessEqual(levels.earliest("date").date, date(2024, 1, 1))
        self.assertGreater(Reading.objects.filter(type="flow").count(), 1000)
        self.assertGreater(HourlyReading.objects.count(), 24000)
        self.assertTrue(self.station.history_done)

    def test_flow_option_goes_back_over_a_year_that_only_has_levels(self):
        today = date.today()
        for days in range(0, 100):
            Reading.objects.create(station=self.station, date=today - timedelta(days=days), type="level", value=409.5)
        Reading.objects.create(station=self.station, date=today - timedelta(days=1), type="flow", value=46000)
        self.run_backfill(flow=True)
        self.assertGreater(Reading.objects.filter(type="flow").count(), 300)
        self.assertEqual(Reading.objects.filter(type="level").count(), 100)


class HourlyFlowTests(TestCase):

    def test_runs_twice_without_duplicates_and_skips_dams_with_no_flow(self):
        dam = make_station(name="Pickwick", source="IEM", number="PICT1")
        make_station(name="Quiet Lake", source="IEM", number="QUIE1")
        now = datetime.now(timezone.utc).replace(minute=0, second=0, microsecond=0)
        HourlyReading.objects.create(station=dam, time=now, type="flow", value=1)
        text = f"station,utc_valid,QTHRZZZ\nPICT1,{now:%Y-%m-%d %H:%M:%S},70.0"
        with patch.object(collect_others, "iem_download", return_value=text) as download, \
                patch("lakes.management.commands.collect_flow.time.sleep"):
            call_command("collect_flow")
            call_command("collect_flow")
        self.assertEqual(HourlyReading.objects.get().value, 70000)
        self.assertEqual([s.gauge_number for s in download.call_args.args[0]], ["PICT1"])


class ZoneTests(SimpleTestCase):

    def test_states_and_the_ones_with_two_clocks(self):
        self.assertEqual(zone_name("AL", -86.4), "America/Chicago")
        self.assertEqual(zone_name("AZ", -114.0), "America/Phoenix")
        self.assertEqual(zone_name("TN", -86.6), "America/Chicago")   # Old Hickory
        self.assertEqual(zone_name("TN", -84.1), "America/New_York")  # Norris


class PageTests(TestCase):

    def setUp(self):
        self.tracked = make_station(name="Lake Guntersville", county="Marshall").lake
        self.plain = Lake.objects.create(name="Mud Lake", state="MI", county="Alger")

    def test_home_only_lists_lakes_with_a_gauge(self):
        page = self.client.get("/", {"state": "al"})
        self.assertContains(page, "Lake Guntersville")
        page = self.client.get("/", {"state": "MI"})
        self.assertNotContains(page, "Mud Lake")

    def test_home_without_a_state_lists_no_lakes(self):
        page = self.client.get("/")
        self.assertEqual(page.status_code, 200)
        self.assertNotContains(page, "Lake Guntersville</a>")

    def test_a_lake_without_a_gauge_still_has_a_page(self):
        self.assertContains(self.client.get(f"/lakes/{self.plain.id}/"), "no public water level")
        self.assertEqual(self.client.get("/lakes/999999/").status_code, 404)

    def test_flow_chart_only_shows_with_hourly_flow(self):
        url = f"/lakes/{self.tracked.id}/"
        self.assertNotContains(self.client.get(url), "flow-chart")
        now = datetime.now(timezone.utc).replace(minute=0, second=0, microsecond=0)
        for hours in range(3):
            HourlyReading.objects.create(
                station=self.tracked.station_set.get(), time=now - timedelta(hours=hours), type="flow", value=45000
            )
        self.assertContains(self.client.get(url), "flow-chart")

    def test_search(self):
        def names(words):
            return [lake["name"] for lake in self.client.get("/search/", {"q": words}).json()["lakes"]]
        self.assertEqual(names("gunters"), ["Lake Guntersville"])
        self.assertEqual(names("mud lake mi"), ["Mud Lake"])
        self.assertEqual(names("mud lake tx"), [])
        self.assertEqual(names("lake"), ["Lake Guntersville", "Mud Lake"])
        self.assertEqual(names(""), [])
        self.assertEqual(names("'; DROP TABLE lakes_lake; --"), [])


def nasa(days, **numbers):
    """A reply shaped like NASA's, with the same numbers every day."""
    normal = {"T2M_MAX": 10, "T2M_MIN": 0, "PRECTOTCORR": 25.4, "WS10M": 10, "WD10M": 180, "SLP": 101.3, "RH2M": 70}
    return {name: {day: value for day in days} for name, value in {**normal, **numbers}.items()}


class WeatherTests(TestCase):

    def setUp(self):
        self.lake = make_station(latitude=34.42, longitude=-86.24).lake

    def fill(self, cell, end, years=20, **now):
        """The same weather for every year, with the newest 40 days changed by `now`."""
        rows = []
        for year in range(end.year - years, end.year + 1):
            for i in range(-15, 60):
                day = same_day(end, year) - timedelta(days=i)
                if day <= end:
                    numbers = {"high": 50 + year % 5, "rain": 0.1, "wind": 5 + year % 3, "pressure": 30, "wind_from": 0}
                    if year == end.year and i < 40:
                        numbers.update(now)
                    rows.append(Weather(cell=cell, date=day, **numbers))
        Weather.objects.bulk_create(rows, ignore_conflicts=True)

    def test_finds_the_square_by_rounding(self):
        self.assertEqual(weather.cell_center(34.42, -86.24), (34.5, -86.25))
        self.assertEqual(weather.cell_center(42.7, -76.7), (42.5, -76.875))

    def test_two_lakes_in_one_square_share_it(self):
        neighbor = Lake.objects.create(name="Next Door", state="AL", latitude=34.5, longitude=-86.3)
        self.assertEqual(weather.link(self.lake), weather.link(neighbor))
        self.assertEqual(WeatherCell.objects.count(), 1)
        self.assertIsNone(weather.link(Lake.objects.create(name="Nowhere", state="AL")))

    def test_changes_to_us_units_and_leaves_out_missing_days(self):
        days = weather.read({**nasa(["20261225"]), "T2M_MAX": {"20261225": 10, "20261226": -999}})
        self.assertEqual(list(days), [date(2026, 12, 25)])
        self.assertEqual(days[date(2026, 12, 25)], {
            "high": 50, "low": 32, "rain": 1, "wind": 22.37, "wind_from": 180, "pressure": 29.91, "humidity": 70,
        })

    def test_saving_twice_updates_instead_of_repeating(self):
        cell = weather.link(self.lake)
        weather.save(cell, weather.read(nasa(["20261225"])))
        weather.save(cell, weather.read(nasa(["20261225"], T2M_MAX=20)))
        self.assertEqual(Weather.objects.get().high, 68)

    def test_wind_direction_and_ties(self):
        self.assertEqual([weather.direction(d) for d in (0, 90, 200, 350)], ["N", "E", "S", "N"])
        self.assertEqual(weather.rank([0, 0, 0, 0], 0), 50)
        self.assertEqual(weather.rank([1, 2, 3, 4], 5), 100)

    def test_total_needs_most_of_the_days(self):
        end = date(2026, 12, 26)
        days = {end - timedelta(days=i): {"rain": 0.5} for i in range(6)}
        self.assertEqual(weather.total(days, end, "rain", 7, True), 3)
        self.assertEqual(weather.total(days, end, "rain", 7, False), 0.5)
        del days[end]
        self.assertIsNone(weather.total(days, end, "rain", 7, True))

    def test_summary_compares_with_past_years(self):
        cell = weather.link(self.lake)
        self.fill(cell, date(2026, 12, 26), high=70, rain=0.0)
        result = weather.summary(cell)
        words = {item["name"]: item["words"] for item in result["items"]}
        self.assertEqual(result["date"], "2026-12-26")
        self.assertEqual(words["Average high, past 7 days"], "Much warmer than usual")
        self.assertEqual(words["Rain, past 30 days"], "Much drier than usual")
        self.assertEqual(words["Average wind, past 7 days"], "About usual")
        self.assertEqual((result["pressure_trend"], result["wind_from"], len(result["days"])), ("steady", "N", 30))

    def test_summary_works_on_february_29(self):
        cell = weather.link(self.lake)
        self.fill(cell, date(2028, 2, 29))
        self.assertEqual(len(weather.summary(cell)["items"]), 5)

    def test_first_visit_loads_and_the_next_one_does_not(self):
        url = f"/lakes/{self.lake.id}/weather/"
        reply = {"properties": {"parameter": nasa(["20261225", "20261226"])}}
        with patch.object(weather, "ask", return_value=reply) as ask:
            self.assertEqual(self.client.get(url).json()["date"], "2026-12-26")
            self.client.get(url)
        self.assertEqual(ask.call_count, 1)
        self.assertContains(self.client.get(f"/lakes/{self.lake.id}/"), url)

    def test_page_says_so_when_nasa_is_down(self):
        with patch.object(weather, "ask", side_effect=requests.ConnectionError("down")):
            reply = self.client.get(f"/lakes/{self.lake.id}/weather/")
        self.assertEqual(reply.status_code, 503)
        self.assertIn("isn't available", reply.json()["error"])

    @patch("time.sleep")
    def test_load_weather_links_everything_but_loads_only_tracked_lakes(self, sleep):
        Lake.objects.create(name="Mud Lake", state="MI", latitude=46, longitude=-86)
        reply = {"properties": {"parameter": nasa(["20261225"])}}
        with patch.object(weather, "ask", return_value=reply) as ask:
            call_command("load_weather")
            call_command("load_weather")
        self.assertFalse(Lake.objects.filter(weather_cell=None).exists())
        self.assertEqual(ask.call_count, 1)

    @patch("time.sleep")
    def test_daily_job_saves_all_or_nothing_for_a_box(self, sleep):
        cell = weather.link(self.lake)
        weather.save(cell, weather.read(nasa(["20261225"])))
        def answer(kind, start, end, names, **where):
            numbers = nasa(["20261225"], T2M_MAX=20)
            place = {"coordinates": [-86.25, 34.5, 200]}
            return {"features": [{"geometry": place, "properties": {"parameter": {n: numbers[n] for n in names}}}]}
        def fails_halfway(kind, start, end, names, **where):
            if names == ["WS10M"]:
                raise requests.ConnectionError("down")
            return answer(kind, start, end, names, **where)
        target = "lakes.management.commands.collect_weather.ask"
        with patch(target, side_effect=fails_halfway):
            call_command("collect_weather")
        self.assertEqual(Weather.objects.get().high, 50)
        with patch(target, side_effect=answer):
            call_command("collect_weather")
        self.assertEqual((Weather.objects.get().high, Weather.objects.get().wind), (68, 22.37))
