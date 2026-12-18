from django.contrib import admin

from sarlacc.admin import LayerAssayAdmin

from .models import WXSAssay, WXSProject


@admin.register(WXSProject)
class WXSProjectAdmin(admin.ModelAdmin):
    list_display = ('full_name', 'seqcenter', 'wxs', 'start_date')
    list_filter = ('wxs', 'seqcenter')
    search_fields = ('full_name', 'name', 'seqcenter')


@admin.register(WXSAssay)
class WXSAssayAdmin(LayerAssayAdmin):
    project_attr = 'wxsproject'
    list_display = LayerAssayAdmin.list_display + ('reference_genome', 'race', 'ethnicity')
    list_filter = LayerAssayAdmin.list_filter + ('reference_genome', 'race', 'ethnicity')
