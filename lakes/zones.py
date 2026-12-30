"""Which clock a lake runs on, so a dam's schedule shows in local time."""

ZONES = {
    "America/New_York": "CT DE GA MA MD ME MI NC NH NJ NY OH PA RI SC VA VT WV",
    "America/Chicago": "AL AR IA IL KS LA MN MO MS ND NE OK SD TX WI",
    "America/Denver": "CO MT NM UT WY",
    "America/Phoenix": "AZ",
    "America/Los_Angeles": "CA NV WA",
    "America/Anchorage": "AK",
    "Pacific/Honolulu": "HI",
    "America/Puerto_Rico": "PR",
    "Pacific/Guam": "GU",
}

# States with two clocks: (longitude, zone west of it, zone east of it).
# The real borders follow county lines, so a lake close to one can be an hour off.
SPLIT = {
    "TN": (-85.1, "America/Chicago", "America/New_York"),
    "KY": (-86.0, "America/Chicago", "America/New_York"),
    "FL": (-85.0, "America/Chicago", "America/New_York"),
    "IN": (-86.8, "America/Chicago", "America/New_York"),
    "ID": (-115.9, "America/Los_Angeles", "America/Boise"),
    "OR": (-117.9, "America/Los_Angeles", "America/Boise"),
}


def zone_name(state, longitude):
    if state in SPLIT:
        line, west, east = SPLIT[state]
        return west if longitude is None or longitude < line else east
    for zone, states in ZONES.items():
        if state in states.split():
            return zone
    return "America/Chicago"
