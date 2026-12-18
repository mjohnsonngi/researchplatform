from django.db import models
from django.contrib.postgres.fields import ArrayField
from sarlacc.models import Project, AbstractAssay

# Create your models here.


class WXSAssay(AbstractAssay):
    sample = models.ForeignKey(
        'Sample',
        on_delete=models.DO_NOTHING,
        related_name="wxs",
    )

    project = models.ForeignKey(
        'WXSProject',
        on_delete=models.DO_NOTHING,
        related_name="assay",
        related_query_name="assays",
    )

    REFERENCE_GENOME_CHOICES = [
                                ('h', "hg19"),
                                ('7', "GRCh37"),
                                ('8', "GRCh38"),
                                ('T', "T2T"),
                                ('U', "Unknown"),
                            ]
    reference_genome = models.CharField(
                            max_length=1, choices=REFERENCE_GENOME_CHOICES, default='U'
                            )

    env = models.FilePathField()

    @classmethod   
    def name(self):
        return self.sample.phenotype.uniquePhenoID()

    def barcode(self):
        return self.sample.barcode()

    def full_sample_id(self):
        "Returns the sample's full sample ID (FULLSMID)"
        return '%s^%s^%s' % (self.name.upper(), self.barcode.upper(), self.project)

    def __str__(self):
        return self.full_sample_id


class WXSProject(Project):
    seqcenter = models.CharField(max_length=10)
    WXS_CHOICES = [
                    ('G', "WGS"),
                    ('E', "WES"),
                    ('B', "WGS_WES"),
                    ('U', "Unknown"),
                ]
    wxs = models.CharField(
                    max_length=1, choices=WXS_CHOICES, default='U')

    @classmethod
    def full_name(self):
        "Returns the project's full name"
        return '%s_%s_%s_%s' % (self.start_date.strftime("%y%m"), self.center.upper(), self.wxs, self.name.upper())

    def __str__(self):
        return self.full_name()

