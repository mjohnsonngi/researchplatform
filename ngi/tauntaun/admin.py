from django.contrib import admin

from sarlacc.admin import LayerAssayAdmin

from .models import PROTAssay, PROTProject


@admin.register(PROTProject)
class PROTProjectAdmin(admin.ModelAdmin):
    list_display = ('full_name', 'start_date')
    search_fields = ('full_name', 'name')


@admin.register(PROTAssay)
class PROTAssayAdmin(LayerAssayAdmin):
    project_attr = 'protproject'
    list_display = LayerAssayAdmin.list_display + ('platform',)
    list_filter = LayerAssayAdmin.list_filter + ('platform',)
