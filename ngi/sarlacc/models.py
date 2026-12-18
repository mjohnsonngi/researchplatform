from django.db import models
from simple_history.models import HistoricalRecords


class Participant(models.Model):
    date_added = models.DateField(auto_now_add=True)

    history = HistoricalRecords()

    @property
    def primary_id(self):
        """Most recent phenotype's cohort_ID (e.g. 'DIAN_ABC123'), or 'P<pk>' if none yet.

        NOTE: one query per call. Fine for admin/display; for bulk work annotate or
        prefetch instead. This gets replaced by a proper Identifier table later.
        """
        if self.pk is None:
            return 'New participant'
        pheno = self.phenotypes.order_by('-date_effective').first()
        return pheno.uniquePhenoID if pheno else 'P%06d' % self.pk

    def __str__(self):
        return self.primary_id


class Phenotype(models.Model):
    id_name = models.CharField(max_length=10)
    cohort = models.CharField(max_length=15)
    date_added = models.DateField(auto_now_add=True)
    date_effective = models.DateField()
    participant = models.ForeignKey(
        'Participant',
        on_delete=models.PROTECT,
        related_name='phenotypes',
    )

    date_of_birth = models.DateField(null=True, blank=True)
    RACE_CHOICES = [
        ('W', "White"),
        ('B', "Black/African American"),
        ('A', "Asian"),
        ('N', "American Indian/Native American"),
        ('M', "More than one race"),
        ('P', "Native Hawaiian or Other Pacific Islander"),
        ('U', "Unknown"),
    ]
    race = models.CharField(max_length=1, choices=RACE_CHOICES, default='U')
    ETHNICITY_CHOICES = [
        ('H', "Hispanic or Latinx"),
        ('N', "Not Hispanic or Latinx"),
        ('U', "Unknown"),
    ]
    ethnicity = models.CharField(
        max_length=1, choices=ETHNICITY_CHOICES, default='U')
    APOE_CHOICES = [
        ('22', "22"),
        ('23', "23"),
        ('24', "24"),
        ('33', "33"),
        ('34', "34"),
        ('44', "44"),
        ('NA', "NA"),
        ('UK', "Unknown"),
    ]
    apoe = models.CharField(max_length=2, choices=APOE_CHOICES, default='UK')
    education = models.PositiveSmallIntegerField(null=True, blank=True)
    FINAL_CC_STATUS_CHOICES = [
        ('AD', (
            ('AD', 'AD'),
            ('AAN', 'ADAD_Affected_Non_carrier'),
            ('AAC', 'ADAD_Affected_carrier'),
            ('ANC', 'ADAD_Non_carrier'),
            ('APC', 'ADAD_Presymptomatic_carrier'),
            ('NAD', 'Neuro_AD'),
            ('NAB', 'Neuro_AD_DLB'),  # was a duplicate 'NAD' code; confirm/rename
            ('NAF', 'Neuro_AD_FTD'),
            ('NAP', 'Neuro_AD_PD'),
            ('NPA', 'Neuro_PreSymptomatic_AD'),
            ('DEM', 'Dementia'),
        )),
        ('Control', (
            ('AUN', 'ADAD_Unaffected_Non_carrier'),
            ('CO', 'CO'),
            ('MUN', 'MAPT_Unaffected_Non_carrier'),
            ('NCO', 'Neuro_CO'),
            ('OCO', 'OT(CO)'),
            ('PUN', 'PGRN_Unaffected_Non_carrier'),
        )),
        ('Other', (
            ('C9+', 'C9ORF72+'),
            ('MAN', 'MAPT_Affected_Non_carrier'),
            ('MAC', 'MAPT_Affected_carrier'),
            ('MNC', 'MAPT_Non_carrier'),
            ('MPC', 'MAPT_Presymptomatic_carrier'),
            ('MC', 'MAPT_carrier'),
            ('PAN', 'PGRN_Affected_Non_carrier'),
            ('PAC', 'PGRN_Affected_carrier'),
            ('PNC', 'PGRN_Non_carrier'),
            ('PPC', 'PGRN_Presymptomatic_carrier'),
            ('PC', 'PGRN_carrier'),
            ('NAL', 'Neuro_ALS'),
            ('NDL', 'Neuro_DLB'),
            ('NFT', 'Neuro_FTD'),
            ('NOT', 'Neuro_OT'),
            ('NPD', 'Neuro_PD'),
            ('NPS', 'Neuro_PSP'),
            ('PRY', 'Neuro_Parry'),
            ('OT', 'OT'),
            ('DLB', 'DLB'),
            ('FTD', 'FTD'),
            ('PD', 'PD'),
        )),
        ('CHECK', (
            ('N19', 'CC_npthprim19'),
            ('L2P', 'LRRK2_positive'),
        )),
        ('NO', (
            ('NOS', 'NO-SHARING'),
            ('OSC', 'OSC'),
            ('UNK', 'Unknown'),
        )),
    ]
    final_cc_status = models.CharField(
        max_length=4, choices=FINAL_CC_STATUS_CHOICES, default='UNK')
    SIMPLE_STATUS_CHOICES = [
        ('AD', "Alzheimer's Disease"),
        ('CO', "Control"),
        ('ADAD', "Autosomal Dominant Alzheimer's Disease"),
        ('DLB', "Dementia with Lewy Bodies"),
        ('FTD', "FrontoTemporal Dementia"),
        ('PD', "Parkinson's Disease"),
        ('ALS', "ALS"),
        ('OT', "Other"),
        ('UNK', "Unknown"),
    ]
    simple_status = models.CharField(
        max_length=4, choices=SIMPLE_STATUS_CHOICES, default='UNK')
    CDR_CHOICES = [
        ('A', "0"),
        ('B', "0.5"),
        ('C', "1"),
        ('D', "2"),
        ('E', "3"),
        ('U', "Unknown"),
    ]
    cdr_final = models.CharField(
        max_length=1, choices=CDR_CHOICES, default='U')
    cdr_expiration = models.CharField(
        max_length=1, choices=CDR_CHOICES, default='U')
    age_onset = models.PositiveSmallIntegerField(null=True, blank=True)
    age_at_last = models.PositiveSmallIntegerField(null=True, blank=True)

    history = HistoricalRecords()

    @property
    def uniquePhenoID(self):
        return '%s_%s' % (self.cohort, self.id_name.upper())

    @uniquePhenoID.setter
    def uniquePhenoID(self, value):
        self.cohort, self.id_name = value.split('_', 1)

    def __str__(self):
        return self.uniquePhenoID


class Sample(models.Model):
    date_collected = models.DateField(null=True, blank=True)
    date_added = models.DateField(auto_now_add=True)
    last_modified = models.DateTimeField(auto_now=True)

    barcode = models.CharField(max_length=12, default='unk')
    TISSUE_CHOICES = [
        ('B', "Brain"),
        ('L', "Blood"),
        ('C', "CSF"),
        ('P', "Plasma"),
        ('I', "iPSC"),
        ('U', "Unknown"),
    ]
    tissue = models.CharField(
        max_length=1, choices=TISSUE_CHOICES, default='U')

    participant = models.ForeignKey(
        'Participant',
        on_delete=models.PROTECT,
        related_name='samples',
        related_query_name='sample',
    )

    history = HistoricalRecords()

    def __str__(self):
        return '%s_%s' % (self.participant.primary_id.upper(), self.barcode)


class Project(models.Model):
    name = models.CharField(max_length=30)
    date_added = models.DateField(auto_now_add=True)
    start_date = models.DateField()
    last_modified = models.DateField(auto_now=True)
    description = models.TextField(blank=True)

    @property
    def full_name(self):
        "The project's full name, e.g. 2205_MYPROJECT. Subclasses may extend it."
        return '%s_%s' % (self.start_date.strftime('%y%m'), self.name.upper())

    def __str__(self):
        return self.full_name


class AbstractAssay(models.Model):
    """Shared fields for every assay layer.

    Concrete subclasses MUST redefine `sample` and `project` (to give unique reverse
    names and a layer-specific project type) and should set a default `layer`.
    """
    date_added = models.DateField(auto_now_add=True)
    last_modified = models.DateTimeField(auto_now=True)
    LAYER_CHOICES = [
        ('GEN', "Genetics"),
        ('RNA', "Transcriptomics"),
        ('PRO', "Proteomics"),
        ('MET', "Metabolomics"),
        ('EPI', "Epigenetics"),
        ('UNK', "Unknown"),
    ]
    layer = models.CharField(
        max_length=3, choices=LAYER_CHOICES, default='UNK')

    sample = models.ForeignKey(
        'sarlacc.Sample',
        on_delete=models.PROTECT,
        related_name='assays',
        related_query_name='assay',
    )

    project = models.ForeignKey(
        'sarlacc.Project',
        on_delete=models.PROTECT,
        related_name='assays',
        related_query_name='assay',
    )

    history = HistoricalRecords(inherit=True)

    @property
    def name(self):
        "The participant's cohort_ID, upper-cased."
        return self.sample.participant.primary_id.upper()

    @property
    def full_sample_id(self):
        "The assay's full sample ID (FULLSMID): name^barcode^project."
        return '%s^%s^%s' % (self.name, self.sample.barcode.upper(), self.project)

    def __str__(self):
        return self.full_sample_id

    class Meta:
        abstract = True
