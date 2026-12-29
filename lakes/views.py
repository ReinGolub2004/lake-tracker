from django.shortcuts import render, get_object_or_404
from django.http import HttpResponse
from lakes.models import Lake, Reading
from lakes.stats import past_levels, percentile, label, normal_range, past_levels_from
from datetime import date, timedelta

# Create your views here.


def home(request):
    
    lakes = Lake.objects.select_related("lakestatus").order_by("name")
    return render(request, "lakes/home.html", {"lakes": lakes})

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
        


    return render(request, "lakes/detail.html", {"lake" : lake, "points": points})

