from django.contrib import admin
from simple_history.admin import SimpleHistoryAdmin

from .models import WXSAssay, WXSProject


@admin.register(WXSProject)
class WXSProjectAdmin(admin.ModelAdmin):
    list_display = ('full_name', 'seqcenter', 'wxs', 'start_date')
    list_filter = ('wxs', 'seqcenter')
    search_fields = ('name', 'seqcenter')


@admin.register(WXSAssay)
class WXSAssayAdmin(SimpleHistoryAdmin):
    list_display = ('full_sample_id', 'reference_genome', 'project', 'date_added')
    list_filter = ('reference_genome', 'project')
    search_fields = ('sample__barcode', 'sample__participant__phenotypes__id_name')
    raw_id_fields = ('sample',)
