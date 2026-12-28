from django.shortcuts import render
from django.http import HttpResponse
from lakes.models import Lake, Reading
from lakes.stats import past_levels, percentile, label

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


