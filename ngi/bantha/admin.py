from django.contrib import admin

from sarlacc.admin import (
    ADMRaceFilter, LayerAssayAdmin, LayerDatafreezeAdmin, PCRaceFilter, make_datafreeze_filter,
)

from .models import GWASAssay, GWASDatafreeze, GWASProject


@admin.register(GWASProject)
class GWASProjectAdmin(admin.ModelAdmin):
    list_display = ('full_name', 'grouped_array', 'start_date', 'is_public_data')
    list_filter = ('grouped_array', 'is_public_data')
    search_fields = ('full_name', 'short_name', 'dataset_name')


@admin.register(GWASAssay)
class GWASAssayAdmin(LayerAssayAdmin):
    project_attr = 'gwasproject'
    list_display = LayerAssayAdmin.list_display + ('grouped_array', 'reference_genome', 'PC_race', 'ADM_race', 'gwas_apoe')
    list_filter = LayerAssayAdmin.list_filter + (
        'grouped_array', 'reference_genome', PCRaceFilter, ADMRaceFilter,
        make_datafreeze_filter(GWASDatafreeze))
    list_select_related = LayerAssayAdmin.list_select_related + ('PC_race', 'ADM_race')


@admin.register(GWASDatafreeze)
class GWASDatafreezeAdmin(LayerDatafreezeAdmin):
    pass
