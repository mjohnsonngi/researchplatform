from django.contrib import admin
from simple_history.admin import SimpleHistoryAdmin

from .models import Participant, Phenotype, Project, Sample


class PhenotypeInline(admin.TabularInline):
    model = Phenotype
    extra = 0
    fields = ('cohort', 'id_name', 'date_effective', 'simple_status', 'final_cc_status')
    show_change_link = True


class SampleInline(admin.TabularInline):
    model = Sample
    extra = 0
    fields = ('barcode', 'tissue', 'date_collected')
    show_change_link = True


@admin.register(Participant)
class ParticipantAdmin(SimpleHistoryAdmin):
    list_display = ('id', 'primary_id', 'date_added')
    search_fields = ('phenotypes__id_name', 'phenotypes__cohort')
    inlines = [PhenotypeInline, SampleInline]


@admin.register(Phenotype)
class PhenotypeAdmin(SimpleHistoryAdmin):
    list_display = ('uniquePhenoID', 'participant', 'date_effective',
                    'simple_status', 'final_cc_status', 'apoe')
    list_filter = ('cohort', 'simple_status', 'final_cc_status', 'apoe', 'race', 'ethnicity')
    search_fields = ('id_name', 'cohort')
    raw_id_fields = ('participant',)


@admin.register(Sample)
class SampleAdmin(SimpleHistoryAdmin):
    list_display = ('__str__', 'barcode', 'tissue', 'date_collected')
    list_filter = ('tissue',)
    search_fields = ('barcode', 'participant__phenotypes__id_name')
    raw_id_fields = ('participant',)


@admin.register(Project)
class ProjectAdmin(admin.ModelAdmin):
    list_display = ('full_name', 'start_date', 'description')
    search_fields = ('name',)
