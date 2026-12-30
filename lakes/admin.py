from django.contrib import admin
from .models import Lake, Station, Reading

# Register your models here.

admin.site.register(Lake)


@admin.register(Station)
class StationAdmin(admin.ModelAdmin):
    # A box for the lake's id, because a menu of 124,000 lakes would freeze the page
    raw_id_fields = ["lake"]


admin.site.register(Reading)