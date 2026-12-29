from django.db import models

# Create your models here.
class Lake(models.Model):
    name = models.CharField(max_length=100)
    state = models.CharField(max_length=2)

    def __str__(self):
        return self.name

class Station(models.Model):
    lake = models.ForeignKey(Lake, on_delete=models.CASCADE)
    source = models.CharField(max_length=50)
    gauge_number = models.CharField(max_length=100)
    parameter_code = models.CharField(max_length=10, blank=True, default="")
    is_active = models.BooleanField(default=True)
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
    percentile = models.FloatField()
    label = models.CharField(max_length=50)
    years = models.IntegerField(default=0)
