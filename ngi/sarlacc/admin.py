import csv

from django.contrib import admin
from django.db.models import Count
from django.http import HttpResponse
from simple_history.admin import SimpleHistoryAdmin

from .models import (
    Assay, CaseControlStatus, Datafreeze, Participant, Phenotype, Project, Sample,
    SimpleStatus, Tissue,
)


# ---------------------------------------------------------------------------
# Tissue and statuses
# ---------------------------------------------------------------------------

@admin.register(Tissue)
class TissueAdmin(admin.ModelAdmin):
    list_display = ('path', 'parent')
    list_select_related = ('parent',)
    search_fields = ('name',)
    ordering = ('parent__name', 'name')


@admin.register(SimpleStatus)
class SimpleStatusAdmin(admin.ModelAdmin):
    list_display = ('code', 'label')
    search_fields = ('code', 'label')


class MappedFilter(admin.SimpleListFilter):
    title = 'simple status mapping'
    parameter_name = 'mapped'

    def lookups(self, request, model_admin):
        return [('yes', 'Mapped'), ('no', 'Not mapped yet')]

    def queryset(self, request, queryset):
        if self.value() == 'yes':
            return queryset.filter(simple_status__isnull=False)
        if self.value() == 'no':
            return queryset.filter(simple_status__isnull=True)
        return queryset


@admin.register(CaseControlStatus)
class CaseControlStatusAdmin(SimpleHistoryAdmin):
    """Edit the simple-status column right in the list; every change is kept in History."""
    list_display = ('name', 'simple_status')
    list_editable = ('simple_status',)
    list_filter = (MappedFilter, 'simple_status')
    list_select_related = ('simple_status',)
    search_fields = ('name',)
    list_per_page = 200


# ---------------------------------------------------------------------------
# Participants, phenotypes, samples
# ---------------------------------------------------------------------------

class PhenotypeInline(admin.TabularInline):
    model = Phenotype
    extra = 0
    fields = ('cohort', 'id_name', 'date_effective', 'final_cc_status')
    show_change_link = True


class SampleInline(admin.TabularInline):
    model = Sample
    extra = 0
    fields = ('barcode', 'tissue', 'date_collected')
    show_change_link = True


@admin.register(Participant)
class ParticipantAdmin(SimpleHistoryAdmin):
    list_display = ('unique_pheno_id', 'alias', 'date_added')
    search_fields = ('unique_pheno_id',)
    raw_id_fields = ('alias',)
    inlines = [PhenotypeInline, SampleInline]


class MatchedFilter(admin.SimpleListFilter):
    title = 'participant match'
    parameter_name = 'matched'

    def lookups(self, request, model_admin):
        return [('yes', 'Matched'), ('no', 'Not matched yet')]

    def queryset(self, request, queryset):
        if self.value() == 'yes':
            return queryset.filter(participant__isnull=False)
        if self.value() == 'no':
            return queryset.filter(participant__isnull=True)
        return queryset


@admin.action(description="Match selected (unmatched) records to participants by ID")
def match_to_participants(modeladmin, request, queryset):
    "Only fills in empty matches; never overwrites one (so deliberate swaps are safe)."
    matched = missing = 0
    for pheno in queryset.filter(participant__isnull=True):
        participant = Participant.objects.filter(
            unique_pheno_id__iexact=pheno.unique_pheno_id).first()
        if participant:
            pheno.participant = participant
            pheno.save()
            matched += 1
        else:
            missing += 1
    modeladmin.message_user(
        request, 'Matched %d record(s); %d had no participant with that ID.' % (matched, missing))


@admin.register(Phenotype)
class PhenotypeAdmin(SimpleHistoryAdmin):
    list_display = ('unique_pheno_id', 'participant', 'date_effective',
                    'final_cc_status', 'simple_status_display')
    list_filter = (MatchedFilter, 'cohort', 'final_cc_status__simple_status', 'final_cc_status', 'apoe')
    list_select_related = ('participant', 'final_cc_status__simple_status')
    search_fields = ('cohort', 'id_name', 'participant__unique_pheno_id')
    raw_id_fields = ('participant',)
    actions = [match_to_participants]

    @admin.display(description='simple status', ordering='final_cc_status__simple_status__code')
    def simple_status_display(self, obj):
        return obj.simple_status or '-'


@admin.register(Sample)
class SampleAdmin(SimpleHistoryAdmin):
    list_display = ('barcode_or_placeholder', 'participant', 'tissue', 'date_collected')
    list_filter = ('tissue',)
    list_select_related = ('participant', 'tissue__parent')
    search_fields = ('barcode', 'participant__unique_pheno_id')
    raw_id_fields = ('participant',)


# ---------------------------------------------------------------------------
# Projects, assays, data freezes
# ---------------------------------------------------------------------------

@admin.register(Project)
class ProjectAdmin(admin.ModelAdmin):
    """Read-mostly: create projects through the layer-specific project pages."""
    list_display = ('full_name', 'start_date')
    search_fields = ('full_name', 'name')

    def has_add_permission(self, request):
        return False


ASSAY_CSV_HEADER = ['full_sample_id', 'unique_pheno_id', 'sample_barcode', 'tissue',
                    'layer', 'assay_type', 'project', 'qc_pass']


def _assay_csv_row(a):
    return [a.full_sample_id, a.sample.participant.unique_pheno_id, a.sample.barcode or '',
            a.sample.tissue.path, a.layer, a.assay_type, a.project.full_name, a.qc_pass]


@admin.action(description="Export selected assays to CSV")
def export_assays_csv(modeladmin, request, queryset):
    response = HttpResponse(content_type='text/csv')
    response['Content-Disposition'] = 'attachment; filename="assays.csv"'
    writer = csv.writer(response)
    writer.writerow(ASSAY_CSV_HEADER)
    for a in queryset.select_related('sample__participant', 'sample__tissue__parent', 'project'):
        writer.writerow(_assay_csv_row(a))
    return response


def _set_qc(queryset, value):
    # save() each row (not .update()) so the change is recorded in History
    changed = 0
    for assay in queryset:
        if assay.qc_pass != value:
            assay.qc_pass = value
            assay.save()
            changed += 1
    return changed


@admin.action(description="Mark selected as QC PASS")
def mark_qc_pass(modeladmin, request, queryset):
    modeladmin.message_user(request, '%d assay(s) marked pass.' % _set_qc(queryset, True))


@admin.action(description="Mark selected as QC FAIL")
def mark_qc_fail(modeladmin, request, queryset):
    modeladmin.message_user(request, '%d assay(s) marked fail.' % _set_qc(queryset, False))


class DatafreezeFilter(admin.SimpleListFilter):
    title = 'data freeze'
    parameter_name = 'freeze'

    def lookups(self, request, model_admin):
        return [('none', '(in no freeze)')] + [
            (str(f.pk), f.name) for f in Datafreeze.objects.order_by('-freeze_date', 'name')]

    def queryset(self, request, queryset):
        value = self.value()
        if value == 'none':
            return queryset.filter(datafreezes__isnull=True)
        if value:
            return queryset.filter(datafreezes__pk=value)
        return queryset


class LayerAssayAdmin(SimpleHistoryAdmin):
    """Base admin for every assay table. Layer admins extend list_display/list_filter."""
    project_attr = None   # e.g. 'wxsproject': limits the project dropdown to that kind
    list_display = ('full_sample_id', 'assay_type', 'qc_pass', 'project')
    list_filter = ('qc_pass', 'assay_type', DatafreezeFilter, 'sample__tissue', 'project')
    list_select_related = ('sample__participant', 'project')
    search_fields = ('sample__barcode', 'sample__participant__unique_pheno_id')
    raw_id_fields = ('sample',)
    actions = [mark_qc_pass, mark_qc_fail, export_assays_csv]

    def formfield_for_foreignkey(self, db_field, request, **kwargs):
        if db_field.name == 'project' and self.project_attr:
            kwargs['queryset'] = Project.objects.filter(**{'%s__isnull' % self.project_attr: False})
        return super().formfield_for_foreignkey(db_field, request, **kwargs)


@admin.register(Assay)
class AssayAdmin(LayerAssayAdmin):
    """Cross-layer view of every assay. Add new ones from the layer-specific pages."""
    list_display = LayerAssayAdmin.list_display + ('layer',)
    list_filter = LayerAssayAdmin.list_filter + ('layer',)

    def has_add_permission(self, request):
        return False


@admin.action(description="Export assays in selected data freezes to CSV")
def export_freeze_csv(modeladmin, request, queryset):
    response = HttpResponse(content_type='text/csv')
    names = list(queryset.values_list('name', flat=True))
    filename = (names[0] if len(names) == 1 else 'datafreezes').replace(' ', '_')
    response['Content-Disposition'] = 'attachment; filename="%s.csv"' % filename
    writer = csv.writer(response)
    writer.writerow(['datafreeze'] + ASSAY_CSV_HEADER)
    for freeze in queryset:
        assays = freeze.assays.select_related('sample__participant', 'sample__tissue__parent', 'project')
        for a in assays:
            writer.writerow([freeze.name] + _assay_csv_row(a))
    return response


@admin.register(Datafreeze)
class DatafreezeAdmin(admin.ModelAdmin):
    list_display = ('name', 'freeze_date', 'assay_count')
    search_fields = ('name',)
    autocomplete_fields = ('assays',)   # searchable picker; works with thousands of assays
    actions = [export_freeze_csv]

    def get_queryset(self, request):
        return super().get_queryset(request).annotate(_n_assays=Count('assays'))

    @admin.display(description='assays', ordering='_n_assays')
    def assay_count(self, obj):
        return obj._n_assays
