from django.contrib import admin

from sarlacc.admin import LayerAssayAdmin, LayerDatafreezeAdmin, make_datafreeze_filter

from .models import PROTAssay, PROTDatafreeze, PROTProject


@admin.register(PROTProject)
class PROTProjectAdmin(admin.ModelAdmin):
    list_display = ('full_name', 'start_date', 'is_public_data')
    list_filter = ('is_public_data',)
    search_fields = ('full_name', 'short_name')


@admin.register(PROTAssay)
class PROTAssayAdmin(LayerAssayAdmin):
    project_attr = 'protproject'
    list_display = LayerAssayAdmin.list_display + ('platform',)
    list_filter = LayerAssayAdmin.list_filter + ('platform', make_datafreeze_filter(PROTDatafreeze))


@admin.register(PROTDatafreeze)
class PROTDatafreezeAdmin(LayerDatafreezeAdmin):
    pass
