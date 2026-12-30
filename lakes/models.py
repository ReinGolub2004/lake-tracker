from django.db import models

# Create your models here.
class Lake(models.Model):
    name = models.CharField(max_length=100)
    state = models.CharField(max_length=2)
    latitude = models.FloatField(null=True, blank=True)
    longitude = models.FloatField(null=True, blank=True)
    gnis_id = models.IntegerField(null=True, blank=True, unique=True)
    county = models.CharField(max_length=100, blank=True, default="")
    weather_cell = models.ForeignKey("WeatherCell", null=True, blank=True, on_delete=models.SET_NULL)

    def __str__(self):
        return self.name

class Station(models.Model):
    lake = models.ForeignKey(Lake, on_delete=models.CASCADE)
    source = models.CharField(max_length=50)
    gauge_number = models.CharField(max_length=100)
    parameter_code = models.CharField(max_length=10, blank=True, default="")
    is_active = models.BooleanField(default=True)
    history_done = models.BooleanField(default=False)
    statistic_id = models.CharField(max_length=5, default="00003")

    def __str__(self):
        return f"{self.lake} - {self.source} {self.gauge_number}"


class Reading(models.Model):
    station = models.ForeignKey(Station, on_delete=models.CASCADE)
    date = models.DateField()
    type = models.CharField(max_length=50)
    value = models.FloatField()

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=['station', 'date', 'type'],
                name='unique_reading'
            )
        ]

    def __str__(self):
        return f"{self.station} {self.date} {self.type}: {self.value}"
    
class LakeStatus(models.Model):
    lake = models.OneToOneField(Lake, on_delete=models.CASCADE)
    level = models.FloatField()
    date = models.DateField()
    percentile = models.FloatField(null=True, blank=True)
    label = models.CharField(max_length=50)
    years = models.IntegerField(default=0)


class HourlyReading(models.Model):
    """One number for one hour, such as the water leaving a dam."""
    station = models.ForeignKey(Station, on_delete=models.CASCADE)
    time = models.DateTimeField()
    type = models.CharField(max_length=50)
    value = models.FloatField()

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=['station', 'type', 'time'],
                name='unique_hourly_reading'
            )
        ]

    def __str__(self):
        return f"{self.station} {self.time} {self.type}: {self.value}"


class WeatherCell(models.Model):
    """One square on NASA's weather map, 0.5 degrees tall and 0.625 wide."""
    latitude = models.FloatField()
    longitude = models.FloatField()

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=['latitude', 'longitude'], name='unique_weather_cell')
        ]

    def __str__(self):
        return f"{self.latitude}, {self.longitude}"


class Weather(models.Model):
    """One day of weather for one square. The numbers always arrive together,
    so a day is one row, not one row for each number as in Reading."""
    cell = models.ForeignKey(WeatherCell, on_delete=models.CASCADE)
    date = models.DateField()
    high = models.FloatField(null=True)       # degrees F
    low = models.FloatField(null=True)        # degrees F
    rain = models.FloatField(null=True)       # inches, with snow melted
    wind = models.FloatField(null=True)       # average, mph
    wind_from = models.FloatField(null=True)  # degrees: 0 is north, 90 is east
    pressure = models.FloatField(null=True)   # inches of mercury, at sea level
    humidity = models.FloatField(null=True)   # percent

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=['cell', 'date'], name='unique_weather_day')
        ]

    def __str__(self):
        return f"{self.cell} {self.date}"
