from django.contrib import admin
from .models import Lake, Station, Reading

# Register your models here.

admin.site.register(Lake)
admin.site.register(Station)
admin.site.register(Reading)