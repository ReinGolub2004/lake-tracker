from datetime import timedelta
from .models import Reading


def past_levels(station, day):
    values = []

    for year in range(day.year - 20, day.year):

        
        center = day.replace(year=year)

        readings = Reading.objects.filter(
            station=station,
            type="level",
            date__gte=center - timedelta(days=7),
            date__lte=center + timedelta(days=7)
        )

        for reading in readings:
            values.append(reading.value)

    return values


def percentile(levels, current):
    if not levels:
        return None

    lower = 0
    for level in levels:
        if level < current:
            lower += 1

    return lower / len(levels) * 100


def label(pct):
    if pct is None:
        return "No data"
    if pct < 10:
        return "Very low"

    if pct < 25:
        return "Low"
    
    if pct <= 75:
        return "Normal"

    if pct <= 90:
        return "High"

    return "Very high"
