from django.contrib import admin

from sarlacc.admin import (
    ADMRaceFilter, LayerAssayAdmin, LayerDatafreezeAdmin, PCRaceFilter, make_datafreeze_filter,
)

from .models import WXSAssay, WXSDatafreeze, WXSProject


@admin.register(WXSProject)
class WXSProjectAdmin(admin.ModelAdmin):
    list_display = ('full_name', 'seqcenter', 'wxs', 'start_date', 'is_public_data')
    list_filter = ('wxs', 'seqcenter', 'is_public_data')
    search_fields = ('full_name', 'short_name', 'seqcenter')


@admin.register(WXSAssay)
class WXSAssayAdmin(LayerAssayAdmin):
    project_attr = 'wxsproject'
    list_display = LayerAssayAdmin.list_display + ('reference_genome', 'PC_race', 'ADM_race')
    list_filter = LayerAssayAdmin.list_filter + (
        'reference_genome', PCRaceFilter, ADMRaceFilter, make_datafreeze_filter(WXSDatafreeze))
    list_select_related = LayerAssayAdmin.list_select_related + ('PC_race', 'ADM_race')


@admin.register(WXSDatafreeze)
class WXSDatafreezeAdmin(LayerDatafreezeAdmin):
    pass
