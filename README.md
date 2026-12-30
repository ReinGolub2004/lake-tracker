# Lake Tracker

**Is today normal for this time of year?**

Lake Tracker compares today's water level on 1,446 U.S. lakes with the same time of year in past years. It's built for anglers, who care less about "593.4 feet" than about "low for late December."

<!-- Add a screenshot of the Cayuga chart here -->
<!-- Add the live link here once it's online -->

## What it does

- **Compares, not just reports.** Each lake's level is ranked against up to 20 past years, within a week of today's date.
- **Collects by itself.** Scheduled jobs on a Raspberry Pi gather new levels every morning from five public sources.
- **Finds any lake.** Search covers about 124,000 named lakes, including the 215 in Michigan called Mud Lake.
- **Says when it isn't sure.** Lakes with a short history say so, and lakes with under three past years aren't judged.

## How it works

```
USGS, Reclamation, Texas, NOAA, Iowa State archive
        -> Python jobs, scheduled with cron
        -> PostgreSQL (about 5 million daily readings)
        -> Django -> web pages and JSON search
```

## Problems worth reading about

- **2 seconds to 25 milliseconds.** The home page used to recalculate about 100 lakes on every visit. Now a daily job saves each answer, and the page reads them in one query.
- **Five sources, five formats.** Each source has one small function that returns the same shape, so everything after it is shared.
- **Bad data is normal.** One gauge reported a lake at 998,877 feet. Readings are checked against the days around them and the lake's usual level.
- **A slow, shared archive.** Years of history load one lake and one year at a time, overnight. The database itself records the progress, so the job can stop anywhere.

## Run it yourself

You need Python 3.13 and PostgreSQL.

```
git clone https://github.com/ReinGolub2004/lake-tracker.git
cd lake-tracker
python -m venv venv
source venv/bin/activate
pip install -r requirements.txt
createdb lake_tracker
echo "SECRET_KEY=change-me" > .env
python manage.py migrate
python manage.py add_lakes --save
python manage.py add_other_lakes
python manage.py import_lakes
python manage.py collect --new --days 1100
python manage.py update_status
python manage.py runserver
```

Then open http://localhost:8000.

Run the tests with `python manage.py test`.

## Data

U.S. Geological Survey, U.S. Bureau of Reclamation, NOAA, the Texas Water Development Board, and the Iowa Environmental Mesonet of Iowa State University. Lake names come from the U.S. Board on Geographic Names.

Recent levels can be revised. Don't use this site for safety or navigation.
