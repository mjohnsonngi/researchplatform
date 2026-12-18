"""
Core schema (pilot: genetic + proteomic layers).

    Participant ─< Phenotype >─ FullStatus >─ SimpleStatus
        │          (records as received; re-matchable)   (editable mapping)
        └─< Sample >─ Tissue (hierarchy)
               └─< Assay          concrete table; bantha/ronto/tauntaun add layer-specific fields
                     ├─ Project   a batch/run; layer apps subclass it
                     ├─ Ancestry (hierarchy, 1000 Genomes) via PC_race / ADM_race on genetic assays
                     └─ Datafreeze  layer apps subclass it; each collects assays of its own layer

A Participant is known only by its unique_pheno_id (COHORT_IDNUM). Everything clinical or
demographic lives on Phenotype, because that is how the information reaches us.
"""
from django.core.exceptions import ValidationError
from django.db import models
from django.db.models import F, Q
from django.db.models.signals import m2m_changed
from django.utils import timezone
from simple_history.models import HistoricalRecords


# ---------------------------------------------------------------------------
# Choice lists
# ---------------------------------------------------------------------------

class Apoe(models.TextChoices):
    E22 = '22', '22'
    E23 = '23', '23'
    E24 = '24', '24'
    E33 = '33', '33'
    E34 = '34', '34'
    E44 = '44', '44'
    NA = 'NA', 'NA'


class Sex(models.TextChoices):
    FEMALE = 'F', 'Female'
    MALE = 'M', 'Male'


class Amyloid(models.TextChoices):
    POSITIVE = 'A+', 'A+'
    NEGATIVE = 'A-', 'A-'


# What appears in IDs (FULLSMID) for a sample whose barcode is unknown.
UNKNOWN_BARCODE = 'unk'

# Optional on Phenotype: leave blank when unknown.
CDR_CHOICES = [
    ('A', '0'), ('B', '0.5'), ('C', '1'), ('D', '2'), ('E', '3'),
]


class GenomeBuild(models.TextChoices):
    HG19 = 'hg19', 'hg19'
    GRCH37 = 'GRCh37', 'GRCh37'
    GRCH38 = 'GRCh38', 'GRCh38'
    T2T = 'T2T', 'T2T'
    UNKNOWN = 'UNK', 'Unknown'


class Layer(models.TextChoices):
    GENETICS = 'GEN', 'Genetics'
    PROTEOMICS = 'PRO', 'Proteomics'


class AssayType(models.TextChoices):
    ARRAY = 'ARRAY', 'Genotyping array'
    WGS = 'WGS', 'Whole genome sequencing'
    WES = 'WES', 'Whole exome sequencing'
    PROTEIN = 'PROT', 'Proteomics'


# ---------------------------------------------------------------------------
# Hierarchical lookups (Tissue, Ancestry)
# ---------------------------------------------------------------------------

class HierarchicalModel(models.Model):
    """A lookup whose rows can sit beneath other rows (e.g. Brain > Parietal; EUR > CEU)."""
    parent = models.ForeignKey(
        'self', null=True, blank=True, on_delete=models.PROTECT, related_name='children')

    class Meta:
        abstract = True

    def node_label(self):
        return self.name

    @property
    def path(self):
        labels, node, depth = [], self, 0
        while node is not None and depth < 10:
            labels.append(node.node_label())
            node, depth = node.parent, depth + 1
        return ' > '.join(reversed(labels))

    def self_and_descendants(self):
        "This row plus everything beneath it, at any depth (e.g. Brain -> every brain region)."
        model = type(self)
        ids, frontier = [self.pk], [self.pk]
        while frontier:
            frontier = list(model._default_manager.filter(parent_id__in=frontier)
                            .values_list('pk', flat=True))
            ids += frontier
        return model._default_manager.filter(pk__in=ids)

    def clean(self):
        node, depth = self.parent, 0
        while node is not None and depth < 10:
            if self.pk and node.pk == self.pk:
                raise ValidationError({'parent': 'A row cannot sit beneath itself.'})
            node, depth = node.parent, depth + 1


class Tissue(HierarchicalModel):
    """Tissue category, e.g. Brain > Parietal cortex; Blood > Plasma."""
    name = models.CharField(max_length=60)

    class Meta:
        ordering = ['name']
        constraints = [
            models.UniqueConstraint(fields=['parent', 'name'], nulls_distinct=False,
                                    name='uniq_tissue_parent_name'),
        ]

    def __str__(self):
        return self.path


class Ancestry(HierarchicalModel):
    """1000 Genomes population hierarchy: super-population (EUR) > population (CEU)."""
    code = models.CharField(max_length=10, unique=True)
    name = models.CharField(max_length=100, blank=True)

    class Meta:
        ordering = ['code']
        verbose_name_plural = 'ancestries'

    def node_label(self):
        return self.code

    def __str__(self):
        return self.code


# ---------------------------------------------------------------------------
# Participants and phenotypes
# ---------------------------------------------------------------------------

class Participant(models.Model):
    """A person, known by unique_pheno_id (COHORT_IDNUM, e.g. 'DIAN_ABC123')."""
    unique_pheno_id = models.CharField(max_length=40, unique=True)
    alias = models.ForeignKey(
        'self', null=True, blank=True, on_delete=models.PROTECT, related_name='aliases',
        help_text="If this record is the same person as another participant, point to that "
                  "(canonical) participant.")
    date_added = models.DateField(auto_now_add=True)

    history = HistoricalRecords()

    class Meta:
        ordering = ['unique_pheno_id']
        constraints = [
            models.CheckConstraint(
                condition=Q(alias__isnull=True) | ~Q(alias=F('id')),
                name='participant_not_own_alias'),
        ]

    @property
    def canonical(self):
        "Follow the alias chain to the participant record that is treated as the real one."
        node, seen = self, set()
        while node.alias_id and node.pk not in seen:
            seen.add(node.pk)
            node = node.alias
        return node

    def clean(self):
        if self.alias_id and self.alias_id == self.pk:
            raise ValidationError({'alias': 'A participant cannot be its own alias.'})

    def __str__(self):
        return self.unique_pheno_id


class SimpleStatus(models.Model):
    """Broad diagnostic category (AD, Control, ...). Editable in the admin."""
    code = models.CharField(max_length=10, unique=True)
    label = models.CharField(max_length=80, blank=True)

    class Meta:
        ordering = ['code']
        verbose_name_plural = 'simple statuses'

    def __str__(self):
        return self.label or self.code


class FullStatus(models.Model):
    """A detailed status exactly as it appears in incoming data, mapped to a SimpleStatus.

    This table replaces the status -> simple status spreadsheet. Add statuses and change
    mappings in the admin, or re-import the spreadsheet with `manage.py import_status_map`.
    Phenotypes point at the status, so a mapping change applies to every phenotype at once.
    """
    name = models.CharField(max_length=200, unique=True)
    simple_status = models.ForeignKey(
        SimpleStatus, null=True, blank=True, on_delete=models.PROTECT, related_name='full_statuses')

    history = HistoricalRecords()

    class Meta:
        ordering = ['name']
        verbose_name = 'full status'
        verbose_name_plural = 'full statuses'

    def __str__(self):
        return self.name


class Phenotype(models.Model):
    """A phenotype record as we received it, attached to a participant.

    cohort + id_name are the IDs from the source; `participant` is our match for them. The
    match can be empty (not matched yet) and can be changed later (sample/ID swaps).
    """
    cohort = models.CharField(max_length=15)
    id_name = models.CharField(max_length=30, help_text="ID within the cohort, as received (may contain underscores)")
    participant = models.ForeignKey(
        Participant, null=True, blank=True, on_delete=models.PROTECT, related_name='phenotypes')
    date_effective = models.DateField(
        null=True, blank=True, help_text="Leave blank if the source gives no date.")
    date_added = models.DateField(auto_now_add=True)

    date_of_birth = models.DateField(null=True, blank=True)
    sex = models.CharField(max_length=1, choices=Sex.choices, blank=True)
    amyloid = models.CharField(max_length=2, choices=Amyloid.choices, blank=True)
    apoe = models.CharField(max_length=2, choices=Apoe.choices, blank=True)
    education = models.PositiveSmallIntegerField(null=True, blank=True)
    final_cc_status = models.ForeignKey(
        FullStatus, null=True, blank=True, on_delete=models.PROTECT, related_name='phenotypes')
    cdr_final = models.CharField(max_length=1, choices=CDR_CHOICES, blank=True)
    cdr_expiration = models.CharField(max_length=1, choices=CDR_CHOICES, blank=True)
    age_onset = models.FloatField(null=True, blank=True)
    age_at_last = models.FloatField(null=True, blank=True)

    history = HistoricalRecords()

    class Meta:
        ordering = ['cohort', 'id_name', F('date_effective').desc(nulls_last=True)]
        indexes = [models.Index(fields=['cohort', 'id_name'])]
        constraints = [
            # one record per source ID and effective date (undated counts as one date)
            models.UniqueConstraint(fields=['cohort', 'id_name', 'date_effective'], nulls_distinct=False,
                                    name='uniq_phenotype_id_date'),
        ]

    @property
    def simple_status(self):
        "Derived from the status mapping (so mapping changes apply immediately). None if unmapped."
        status = self.final_cc_status
        return status.simple_status if status is not None else None

    @property
    def unique_pheno_id(self):
        "The participant ID this record *claims* to belong to: COHORT_IDNUM."
        return '%s_%s' % (self.cohort, self.id_name)

    def __str__(self):
        return '%s @ %s' % (self.unique_pheno_id, self.date_effective or 'undated')


# ---------------------------------------------------------------------------
# Samples
# ---------------------------------------------------------------------------

class Sample(models.Model):
    participant = models.ForeignKey(
        Participant, on_delete=models.PROTECT, related_name='samples', related_query_name='sample')
    barcode = models.CharField(max_length=30, unique=True, null=True, blank=True)
    tissue = models.ForeignKey(Tissue, on_delete=models.PROTECT, related_name='samples')
    date_collected = models.DateField(null=True, blank=True)
    physical_sample = models.BooleanField(
        default=True,
        help_text="Untick when we only have the data, not the physical specimen (e.g. public data).")
    date_added = models.DateField(auto_now_add=True)
    last_modified = models.DateTimeField(auto_now=True)

    history = HistoricalRecords()

    class Meta:
        ordering = ['barcode']

    def save(self, *args, **kwargs):
        # Store "unknown" as NULL, never '' (blank strings would collide on the unique index)
        if not self.barcode:
            self.barcode = None
        super().save(*args, **kwargs)

    @property
    def barcode_or_placeholder(self):
        "The barcode, or 'unk' when it isn't known."
        return self.barcode or UNKNOWN_BARCODE

    def __str__(self):
        return '%s_%s' % (self.participant.unique_pheno_id, self.barcode_or_placeholder)


# ---------------------------------------------------------------------------
# Projects and assays
# ---------------------------------------------------------------------------

class Project(models.Model):
    """A batch/run. Layer apps subclass this (multi-table) to add their own fields."""
    short_name = models.CharField(max_length=30)
    start_date = models.DateField(
        null=True, blank=True, help_text="Month the batch started. Optional for legacy datasets.")
    description = models.TextField(blank=True)
    is_public_data = models.BooleanField(
        default=False, help_text="Tick for outside/public data (e.g. PPMI). Unticked = our own data.")
    date_added = models.DateField(auto_now_add=True)
    last_modified = models.DateField(auto_now=True)
    # Stored (not computed on read) so it is cheap to display, filter and search.
    full_name = models.CharField(max_length=80, editable=False, blank=True, db_index=True)

    class Meta:
        ordering = ['-start_date', 'short_name']

    @property
    def yyyymm(self):
        return self.start_date.strftime('%Y%m') if self.start_date else ''

    def build_full_name(self):
        "Subclasses override this to add their own parts."
        return '_'.join(p for p in (self.yyyymm, self.short_name.upper()) if p)

    def save(self, *args, **kwargs):
        self.full_name = self.build_full_name()
        super().save(*args, **kwargs)

    def __str__(self):
        return self.full_name or self.short_name


class Assay(models.Model):
    """One assay run on one sample.

    Layer-specific tables (GWASAssay, WXSAssay, PROTAssay) inherit from this (multi-table),
    so every assay is also a row here and cross-layer questions are a single query.
    """
    # Subclasses set these so layer/assay_type are filled in automatically.
    LAYER = None
    ASSAY_TYPE = None
    PROJECT_ATTR = None   # accessor name of the matching Project subclass, used for validation

    sample = models.ForeignKey(
        Sample, on_delete=models.PROTECT, related_name='assays', related_query_name='assay')
    project = models.ForeignKey(
        Project, on_delete=models.PROTECT, related_name='assays', related_query_name='assay')
    layer = models.CharField(max_length=3, choices=Layer.choices, editable=False)
    assay_type = models.CharField(
        max_length=5, choices=AssayType.choices, blank=True,
        help_text="Filled in automatically except for WGS/WES, where you choose.")
    qc_pass = models.BooleanField(
        default=False, help_text="Passed QC. New assays start as not passed until reviewed.")

    date_added = models.DateField(auto_now_add=True)
    last_modified = models.DateTimeField(auto_now=True)

    history = HistoricalRecords(inherit=True)

    class Meta:
        ordering = ['sample__barcode', 'assay_type']
        indexes = [models.Index(fields=['assay_type', 'qc_pass'])]

    def clean(self):
        super().clean()
        attr = self.PROJECT_ATTR
        if attr and self.project_id and not hasattr(self.project, attr):
            raise ValidationError({'project': 'This assay type needs a project of the matching kind.'})

    def save(self, *args, **kwargs):
        if self.LAYER:
            self.layer = self.LAYER
        if self.ASSAY_TYPE:
            self.assay_type = self.ASSAY_TYPE
        super().save(*args, **kwargs)

    @property
    def is_public_data(self):
        "Outside/public data? (set on the project)"
        return self.project.is_public_data

    @property
    def name(self):
        "Participant unique_pheno_id, as stored."
        return self.sample.participant.unique_pheno_id

    @property
    def full_sample_id(self):
        "FULLSMID: name^barcode^project."
        barcode = self.sample.barcode or UNKNOWN_BARCODE
        return '%s^%s^%s' % (self.name, barcode, self.project)

    def __str__(self):
        return self.full_sample_id


class GeneticAssayFields(models.Model):
    """Fields shared by the array and WGS/WES assays. Not a table of its own."""
    reference_genome = models.CharField(
        max_length=6, choices=GenomeBuild.choices, default=GenomeBuild.UNKNOWN)
    # Calculated from this assay's data (not a property of the participant).
    PC_race = models.ForeignKey(
        Ancestry, null=True, blank=True, on_delete=models.PROTECT, related_name='+',
        help_text="Ancestry called from principal components (1000 Genomes categories).")
    ADM_race = models.ForeignKey(
        Ancestry, null=True, blank=True, on_delete=models.PROTECT, related_name='+',
        help_text="Ancestry called from ADMIXTURE (1000 Genomes categories).")
    # Path to the env file holding the variables and file locations from this sample's run.
    env = models.CharField(max_length=500, blank=True)

    class Meta:
        abstract = True


# ---------------------------------------------------------------------------
# Data freezes
# ---------------------------------------------------------------------------

class Datafreeze(models.Model):
    """A named collection of assays frozen for analysis.

    Layer apps subclass this (GWASDatafreeze, WXSDatafreeze, PROTDatafreeze) and add an
    `assays` link to their own assay type, so a freeze can only hold assays of its own layer.
    An assay starts in no freeze and may belong to several.
    """
    name = models.CharField(max_length=60, unique=True)
    freeze_date = models.DateField(null=True, blank=True)
    description = models.TextField(blank=True)
    complete = models.BooleanField(default=False, help_text="Tick when the freeze is finished.")
    date_added = models.DateField(auto_now_add=True)
    last_modified = models.DateTimeField(
        auto_now=True, help_text="Also updated whenever assays are added to or removed from the freeze.")

    class Meta:
        ordering = ['-freeze_date', 'name']

    def __str__(self):
        return self.name


def touch_freeze_on_membership_change(freeze_model):
    """Make adding/removing assays update a freeze's last_modified (m2m changes skip save())."""
    def handler(sender, instance, action, reverse, pk_set, **kwargs):
        if action not in ('post_add', 'post_remove'):
            return
        now = timezone.now()
        if reverse:
            if pk_set:
                freeze_model.objects.filter(pk__in=pk_set).update(last_modified=now)
        else:
            freeze_model.objects.filter(pk=instance.pk).update(last_modified=now)
    m2m_changed.connect(handler, sender=freeze_model.assays.through, weak=False)
