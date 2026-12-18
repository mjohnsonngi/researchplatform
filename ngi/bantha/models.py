from django.contrib.postgres.fields import ArrayField
from django.db import models

from sarlacc.models import AbstractAssay, Project


class GWASProject(Project):
    GROUPED_ARRAY_CHOICES = [
        ('6', "660W"),
        ('G', "GSA"),
        ('O', "OmniEx"),
        ('H', "Human610-Quadv1"),
        ('A', "Axiom"),
        ('M', "MEGA"),
        ('N', "NeuroX2"),
        ('Q', "Omni1-Quad"),
        ('2', "Omni2.5M"),
        ('U', "Unknown"),
    ]
    grouped_array = models.CharField(
        max_length=1, choices=GROUPED_ARRAY_CHOICES, default='U')


class GWASAssay(AbstractAssay):
    layer = models.CharField(
        max_length=3, choices=AbstractAssay.LAYER_CHOICES, default='GEN')

    sample = models.ForeignKey(
        'sarlacc.Sample',
        on_delete=models.PROTECT,
        related_name='gwas',
    )
    project = models.ForeignKey(
        'bantha.GWASProject',
        on_delete=models.PROTECT,
        related_name='assays',
    )

    array = models.CharField(max_length=15)
    # Principal components. Floats, 10 values; blank until computed.
    # (Eventually these should live with the analysis that produced them.)
    PCs = ArrayField(models.FloatField(), size=10, null=True, blank=True)
    # Array-specific barcode (e.g. chip position). Falls back to the sample barcode in iid.
    barcode = models.CharField(max_length=12, blank=True)

    @property
    def iid(self):
        "The sample's IID: name^barcode^project."
        return '%s^%s^%s' % (self.name, (self.barcode or self.sample.barcode).upper(), self.project)

    @property
    def full_sample_id(self):
        return self.iid
