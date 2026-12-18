"""
Core schema (pilot: genetic + proteomic layers).

    Participant ─< Phenotype >─ CaseControlStatus >─ SimpleStatus
        │          (records as received; re-matchable)   (editable mapping)
        └─< Sample >─ Tissue      tissue is a hierarchy (Brain > region, Blood > Plasma, ...)
               └─< Assay          concrete table; bantha/ronto/tauntaun add layer-specific fields
                     ├─ Project   a batch/run; layer apps subclass it
                     └─ Datafreeze (many-to-many, optional) a named collection of assays

A Participant is known only by its unique_pheno_id (COHORT_IDNUM). Everything clinical or
demographic lives on Phenotype, because that is how the information reaches us.
"""
from django.core.exceptions import ValidationError
from django.db import models
from django.db.models import F, Q
from simple_history.models import HistoricalRecords


# ---------------------------------------------------------------------------
# Choice lists
# ---------------------------------------------------------------------------

class Race(models.TextChoices):
    WHITE = 'W', 'White'
    BLACK = 'B', 'Black/African American'
    ASIAN = 'A', 'Asian'
    NATIVE = 'N', 'American Indian/Native American'
    MULTI = 'M', 'More than one race'
    PACIFIC = 'P', 'Native Hawaiian or Other Pacific Islander'
    UNKNOWN = 'U', 'Unknown'


class Ethnicity(models.TextChoices):
    HISPANIC = 'H', 'Hispanic or Latinx'
    NOT_HISPANIC = 'N', 'Not Hispanic or Latinx'
    UNKNOWN = 'U', 'Unknown'


class Apoe(models.TextChoices):
    E22 = '22', '22'
    E23 = '23', '23'
    E24 = '24', '24'
    E33 = '33', '33'
    E34 = '34', '34'
    E44 = '44', '44'
    NA = 'NA', 'NA'
    UNKNOWN = 'UK', 'Unknown'


CDR_CHOICES = [
    ('A', '0'), ('B', '0.5'), ('C', '1'), ('D', '2'), ('E', '3'), ('U', 'Unknown'),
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
# Participants and phenotypes
# ---------------------------------------------------------------------------

class Participant(models.Model):
    """A person, known by unique_pheno_id (COHORT_IDNUM, e.g. 'DIAN_ABC123')."""
    unique_pheno_id = models.CharField(max_length=30, unique=True)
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


class CaseControlStatus(models.Model):
    """A detailed status exactly as it appears in incoming data, mapped to a SimpleStatus.

    This table replaces the status -> simple status spreadsheet. Add statuses and change
    mappings in the admin, or re-import the spreadsheet with `manage.py import_status_map`.
    Phenotypes point at the status, so a mapping change applies to every phenotype at once.
    """
    name = models.CharField(max_length=80, unique=True)
    simple_status = models.ForeignKey(
        SimpleStatus, null=True, blank=True, on_delete=models.PROTECT, related_name='statuses')

    history = HistoricalRecords()

    class Meta:
        ordering = ['name']
        verbose_name = 'case/control status'
        verbose_name_plural = 'case/control statuses'

    def __str__(self):
        return self.name


class Phenotype(models.Model):
    """A phenotype record as we received it, attached to a participant.

    cohort + id_name are the IDs from the source; `participant` is our match for them. The
    match can be empty (not matched yet) and can be changed later (sample/ID swaps).
    """
    cohort = models.CharField(max_length=15)
    id_name = models.CharField(max_length=10, help_text="ID number within the cohort, as received")
    participant = models.ForeignKey(
        Participant, null=True, blank=True, on_delete=models.PROTECT, related_name='phenotypes')
    date_effective = models.DateField()
    date_added = models.DateField(auto_now_add=True)

    date_of_birth = models.DateField(null=True, blank=True)
    apoe = models.CharField(max_length=2, choices=Apoe.choices, default=Apoe.UNKNOWN)
    education = models.PositiveSmallIntegerField(null=True, blank=True)
    final_cc_status = models.ForeignKey(
        CaseControlStatus, null=True, blank=True, on_delete=models.PROTECT, related_name='phenotypes')
    cdr_final = models.CharField(max_length=1, choices=CDR_CHOICES, default='U')
    cdr_expiration = models.CharField(max_length=1, choices=CDR_CHOICES, default='U')
    age_onset = models.PositiveSmallIntegerField(null=True, blank=True)
    age_at_last = models.PositiveSmallIntegerField(null=True, blank=True)

    history = HistoricalRecords()

    class Meta:
        ordering = ['cohort', 'id_name', '-date_effective']
        indexes = [models.Index(fields=['cohort', 'id_name'])]

    @property
    def simple_status(self):
        "Derived from the status mapping (so mapping changes apply immediately). None if unmapped."
        status = self.final_cc_status
        return status.simple_status if status is not None else None

    @property
    def unique_pheno_id(self):
        "The participant ID this record *claims* to belong to: COHORT_IDNUM."
        return '%s_%s' % (self.cohort, self.id_name.upper())

    def __str__(self):
        return '%s @ %s' % (self.unique_pheno_id, self.date_effective)


# ---------------------------------------------------------------------------
# Tissue hierarchy and samples
# ---------------------------------------------------------------------------

class Tissue(models.Model):
    """Hierarchical tissue category, e.g. Brain > Frontal cortex; Blood > Plasma."""
    name = models.CharField(max_length=60)
    parent = models.ForeignKey(
        'self', null=True, blank=True, on_delete=models.PROTECT, related_name='children')

    class Meta:
        ordering = ['name']
        constraints = [
            models.UniqueConstraint(fields=['parent', 'name'], nulls_distinct=False,
                                    name='uniq_tissue_parent_name'),
        ]

    @property
    def path(self):
        names, node, depth = [], self, 0
        while node is not None and depth < 10:
            names.append(node.name)
            node, depth = node.parent, depth + 1
        return ' > '.join(reversed(names))

    def self_and_descendants(self):
        "This tissue plus everything beneath it (e.g. Brain -> every brain region)."
        ids, frontier = [self.pk], [self.pk]
        while frontier:
            frontier = list(Tissue.objects.filter(parent_id__in=frontier).values_list('pk', flat=True))
            ids += frontier
        return Tissue.objects.filter(pk__in=ids)

    def clean(self):
        node, depth = self.parent, 0
        while node is not None and depth < 10:
            if self.pk and node.pk == self.pk:
                raise ValidationError({'parent': 'A tissue cannot sit beneath itself.'})
            node, depth = node.parent, depth + 1

    def __str__(self):
        return self.path


class Sample(models.Model):
    participant = models.ForeignKey(
        Participant, on_delete=models.PROTECT, related_name='samples', related_query_name='sample')
    barcode = models.CharField(max_length=16, unique=True, null=True, blank=True)
    tissue = models.ForeignKey(Tissue, on_delete=models.PROTECT, related_name='samples')
    date_collected = models.DateField(null=True, blank=True)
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
        "The barcode, or UNK<id> when it isn't known, so IDs built from it stay unique."
        return self.barcode or 'UNK%s' % (self.pk or 'NEW')

    def __str__(self):
        return '%s_%s' % (self.participant.unique_pheno_id.upper(), self.barcode_or_placeholder)


# ---------------------------------------------------------------------------
# Projects and assays
# ---------------------------------------------------------------------------

class Project(models.Model):
    """A batch/run. Layer apps subclass this (multi-table) to add their own fields."""
    name = models.CharField(max_length=30)
    start_date = models.DateField()
    description = models.TextField(blank=True)
    date_added = models.DateField(auto_now_add=True)
    last_modified = models.DateField(auto_now=True)
    # Stored (not computed on read) so it is cheap to display, filter and search.
    full_name = models.CharField(max_length=80, editable=False, blank=True, db_index=True)

    class Meta:
        ordering = ['-start_date', 'name']

    def build_full_name(self):
        "Subclasses override this to add their own parts."
        return '%s_%s' % (self.start_date.strftime('%y%m'), self.name.upper())

    def save(self, *args, **kwargs):
        self.full_name = self.build_full_name()
        super().save(*args, **kwargs)

    def __str__(self):
        return self.full_name or self.name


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
    def name(self):
        "Participant unique_pheno_id, upper-cased."
        return self.sample.participant.unique_pheno_id.upper()

    @property
    def full_sample_id(self):
        "FULLSMID: name^barcode^project."
        return '%s^%s^%s' % (self.name, self.sample.barcode_or_placeholder.upper(), self.project)

    def __str__(self):
        return self.full_sample_id


class Datafreeze(models.Model):
    """A named collection of assays (e.g. the set frozen for an analysis).

    Many-to-many and optional: assays start in no freeze, and one assay can belong to several.
    """
    name = models.CharField(max_length=60, unique=True)
    freeze_date = models.DateField(null=True, blank=True)
    description = models.TextField(blank=True)
    assays = models.ManyToManyField(Assay, blank=True, related_name='datafreezes')
    date_added = models.DateField(auto_now_add=True)

    class Meta:
        ordering = ['-freeze_date', 'name']

    def __str__(self):
        return self.name
