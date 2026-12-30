from django.db.models import Count, Exists, OuterRef, Q
from django.db.models.functions import Length
from django.http import JsonResponse
from django.shortcuts import render, get_object_or_404
from django.http import HttpResponse
from lakes.models import HourlyReading, Lake, LakeStatus, Reading, Station
from lakes.stats import past_levels, percentile, label, normal_range, past_levels_from
import requests
from lakes import weather
from lakes.zones import zone_name
from datetime import date, timedelta
from django.utils import timezone

# Create your views here.


# The most lakes one search shows
SEARCH_LIMIT = 30

STATES = set((
    "AL AK AZ AR CA CO CT DE FL GA GU HI ID IL IN IA KS KY LA ME MD MA MI MN MS MO "
    "MT NE NV NH NJ NM NY NC ND OH OK OR PA PR RI SC SD TN TX UT VT VA WA WV WI WY"
).split())


def home(request):
    """Search, a summary of the country, and the lakes in one state at a time."""
    tracked = Lake.objects.filter(station__isnull=False)
    states = list(tracked.values("state").annotate(lakes=Count("id", distinct=True)).order_by("state"))

    # Showing every lake at once made this page almost 1 MB
    state = request.GET.get("state", "").upper()
    lakes = []
    if any(row["state"] == state for row in states):
        lakes = tracked.filter(state=state).distinct().select_related("lakestatus").order_by("name")
    else:
        state = ""

    labels = dict(LakeStatus.objects.values_list("label").annotate(Count("id")))
    summary = {
        "low": labels.get("Very low", 0) + labels.get("Low", 0),
        "normal": labels.get("Normal", 0),
        "high": labels.get("High", 0) + labels.get("Very high", 0),
    }
    return render(request, "lakes/home.html", {
        "states": states, "state": state, "lakes": lakes, "summary": summary,
    })


def lake_detail(request, lake_id):
    lake = get_object_or_404(Lake, id=lake_id)
    today = date.today()
    start = today - timedelta(days=360)


    
    readings = Reading.objects.filter(
        station__lake=lake, type = "level", date__gte=start
    ).order_by("date")

    history = dict(Reading.objects.filter(
        station__lake=lake, type="level").values_list("date", "value")
        )
    
    points = []
    for reading in readings:
        levels = past_levels_from(history, reading.date)
        low, high = normal_range(levels)

        points.append({"date" : reading.date, "level" : reading.value, "low" : low, "high" : high})
        


    # The water leaving the dam each hour, for the past week
    flow = [
        {"time": time, "flow": value}
        for time, value in HourlyReading.objects.filter(
            station__lake=lake, type="flow", time__gte=timezone.now() - timedelta(days=7)
        ).order_by("time").values_list("time", "value")
    ]

    return render(request, "lakes/detail.html", {
        "lake": lake, "points": points, "flow": flow, "zone": zone_name(lake.state, lake.longitude),
    })


def search(request):
    """Lakes that match every word typed, as JSON. Lakes with a gauge come first."""
    words = request.GET.get("q", "").split()
    if not words:
        return JsonResponse({"lakes": [], "more": False})

    lakes = Lake.objects.annotate(
        tracked=Exists(Station.objects.filter(lake=OuterRef("pk")))
    )
    # A state at the end, like "mud lake mi", only looks at the state
    if len(words) > 1 and words[-1].upper() in STATES:
        lakes = lakes.filter(state=words.pop().upper())
    for word in words:
        # A word can be part of the name, a state like "TX", or the start of a county
        lakes = lakes.filter(
            Q(name__icontains=word) | Q(state__iexact=word) | Q(county__istartswith=word)
        )
    lakes = list(
        lakes.select_related("lakestatus").order_by("-tracked", Length("name"), "name", "state", "county")[:SEARCH_LIMIT + 1]
    )

    results = []
    for lake in lakes[:SEARCH_LIMIT]:
        status = getattr(lake, "lakestatus", None)
        results.append({
            "id": lake.id,
            "name": lake.name,
            "state": lake.state,
            "county": lake.county,
            "tracked": lake.tracked,
            "level": status.level if status else None,
            "date": f"{status.date:%b} {status.date.day}, {status.date.year}" if status else None,
            "label": status.label if status else None,
            "compared": bool(status and status.percentile is not None),
        })
    return JsonResponse({"lakes": results, "more": len(lakes) > SEARCH_LIMIT})


def lake_weather(request, lake_id):
    """A lake's weather, as JSON. The first person to open a lake in a new
    square waits a few seconds while NASA sends 20 years for it."""
    lake = get_object_or_404(Lake, id=lake_id)
    cell = weather.link(lake)
    if cell is None:
        return JsonResponse({"error": "This lake has no location."}, status=404)
    if not cell.weather_set.exists():
        try:
            weather.load_history(cell)
        except (requests.RequestException, ValueError, KeyError):
            return JsonResponse({"error": "Weather isn't available right now."}, status=503)
    return JsonResponse(weather.summary(cell))
