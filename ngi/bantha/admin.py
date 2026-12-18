from django.contrib import admin
from simple_history.admin import SimpleHistoryAdmin

from .models import GWASAssay, GWASProject


@admin.register(GWASProject)
class GWASProjectAdmin(admin.ModelAdmin):
    list_display = ('full_name', 'grouped_array', 'start_date')
    list_filter = ('grouped_array',)
    search_fields = ('name',)


@admin.register(GWASAssay)
class GWASAssayAdmin(SimpleHistoryAdmin):
    list_display = ('iid', 'array', 'project', 'date_added')
    list_filter = ('array', 'project')
    search_fields = ('barcode', 'sample__barcode', 'sample__participant__phenotypes__id_name')
    raw_id_fields = ('sample',)
