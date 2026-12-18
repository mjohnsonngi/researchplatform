from django.contrib import admin

from sarlacc.admin import LayerAssayAdmin

from .models import GWASAssay, GWASProject


@admin.register(GWASProject)
class GWASProjectAdmin(admin.ModelAdmin):
    list_display = ('full_name', 'grouped_array', 'start_date')
    list_filter = ('grouped_array',)
    search_fields = ('full_name', 'name')


@admin.register(GWASAssay)
class GWASAssayAdmin(LayerAssayAdmin):
    project_attr = 'gwasproject'
    list_display = LayerAssayAdmin.list_display + ('array', 'race', 'ethnicity')
    list_filter = LayerAssayAdmin.list_filter + ('array', 'race', 'ethnicity')
