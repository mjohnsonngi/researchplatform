from django.contrib import admin

from .models import ExportLog


@admin.register(ExportLog)
class ExportLogAdmin(admin.ModelAdmin):
    list_display = ('filename', 'user', 'created', 'grain', 'n_people', 'n_rows')
    list_filter = ('grain', 'user')
    readonly_fields = [f.name for f in ExportLog._meta.fields]

    def has_add_permission(self, request):
        return False
