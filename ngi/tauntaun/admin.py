from django.contrib import admin
from simple_history.admin import SimpleHistoryAdmin

from .models import PROTAssay, PROTProject


@admin.register(PROTProject)
class PROTProjectAdmin(admin.ModelAdmin):
    list_display = ('full_name', 'start_date')
    search_fields = ('name',)


@admin.register(PROTAssay)
class PROTAssayAdmin(SimpleHistoryAdmin):
    list_display = ('full_sample_id', 'platform', 'project', 'date_added')
    list_filter = ('platform', 'project')
    search_fields = ('sample__barcode', 'sample__participant__phenotypes__id_name')
    raw_id_fields = ('sample',)
