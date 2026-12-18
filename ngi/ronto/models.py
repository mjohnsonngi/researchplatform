from django.db import models

from sarlacc.models import AbstractAssay, Project


class WXSProject(Project):
    seqcenter = models.CharField(max_length=10)
    WXS_CHOICES = [
        ('G', "WGS"),
        ('E', "WES"),
        ('B', "WGS_WES"),
        ('U', "Unknown"),
    ]
    wxs = models.CharField(max_length=1, choices=WXS_CHOICES, default='U')

    @property
    def full_name(self):
        "e.g. 2205_BROAD_G_MYPROJECT"
        return '%s_%s_%s_%s' % (
            self.start_date.strftime('%y%m'), self.seqcenter.upper(),
            self.wxs, self.name.upper())


class WXSAssay(AbstractAssay):
    layer = models.CharField(
        max_length=3, choices=AbstractAssay.LAYER_CHOICES, default='GEN')

    sample = models.ForeignKey(
        'sarlacc.Sample',
        on_delete=models.PROTECT,
        related_name='wxs',
    )
    project = models.ForeignKey(
        'ronto.WXSProject',
        on_delete=models.PROTECT,
        related_name='assays',
    )

    REFERENCE_GENOME_CHOICES = [
        ('h', "hg19"),
        ('7', "GRCh37"),
        ('8', "GRCh38"),
        ('T', "T2T"),
        ('U', "Unknown"),
    ]
    reference_genome = models.CharField(
        max_length=1, choices=REFERENCE_GENOME_CHOICES, default='U')

    # Path to this sample's pipeline environment/outputs. A plain text field, because
    # FilePathField validates against the *local* filesystem, which is not what we want.
    env = models.CharField(max_length=500, blank=True)
