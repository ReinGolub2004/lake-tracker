from django.shortcuts import render, get_object_or_404
from django.http import HttpResponse
from lakes.models import Lake, Reading
from lakes.stats import past_levels, percentile, label, normal_range, past_levels_from
from datetime import date, timedelta

# Create your views here.


def home(request):
    rows = []
    for lake in Lake.objects.all():
        latest = Reading.objects.filter(
            station__lake=lake, type = "level"
        ).order_by("-date").first()

        pct = None
        if latest:
            levels = past_levels(latest.station, latest.date)
            pct = percentile(levels, latest.value)
        lbl = label(pct)
        rows.append({"lake": lake, "latest" : latest, "pct": pct, "label" : lbl})
        
        #rows = [
        #{"lake": Cayuga,   "latest": its reading, "pct": 0.0},
        #{"lake": Bankhead, "latest": its reading, "pct": 68.04},
        #]

        
    return render(request, "lakes/home.html", {"rows": rows})

def lake_detail(request, lake_id):
    lake = get_object_or_404(Lake, id=lake_id)
    days = request.GET.get("days", 30)

    try:
        days = int(days)
    except ValueError:
        days = 30

    if days not in [30, 90, 180, 360]:
        days = 30

    today = date.today()
    start = today - timedelta(days)


    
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
        


    return render(request, "lakes/detail.html", {"lake" : lake, "days" : days, "points": points})

