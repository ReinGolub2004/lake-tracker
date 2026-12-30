from datetime import timedelta
from .models import Reading


def same_day(day, year):
    """This month and day in another year. February 29 becomes February 28."""
    try:
        return day.replace(year=year)
    except ValueError:
        return day.replace(year=year, day=28)


def past_levels(station, day):
    values = []

    for year in range(day.year - 20, day.year):

        
        center = same_day(day, year)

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

def normal_range(levels):
    if not levels:
        return None, None

    sorted_levels = sorted(levels)

    lower_band = sorted_levels[len(levels) // 4]
    upper_band = sorted_levels[len(levels) * 3 // 4]

    return lower_band, upper_band


def past_levels_from(history, day):
    levels = []
    for year in range(day.year - 20, day.year):
        center = same_day(day, year)
        for offset in range(-7, 8):
            level = history.get(center + timedelta(days=offset))
            if level is not None:
                levels.append(level)
    return levels