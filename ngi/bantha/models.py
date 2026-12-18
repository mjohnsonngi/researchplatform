from django.db import models
from django.contrib.postgres.fields import ArrayField
from sarlacc.models import AbstractAssay, Project

# Create your models here.

class GWASAssay(AbstractAssay):
    array = models.CharField(max_length=15)
    PCs = ArrayField(models.DecimalField(
        max_digits=8, decimal_places=8), size=10)
    barcode = models.CharField(max_length=12)

    sample = models.ForeignKey(
        'Sample',
        on_delete=models.DO_NOTHING,
        related_name="gwas",
    )

    project = models.ForeignKey(
        'GWASProject',
        on_delete=models.DO_NOTHING,
        related_name="assay",
        related_query_name="assays",
    )

    def iid(self):
        "Returns the sample's IID"
        return '%s^%s^%s' % (self.participant.name, self.barcode, self.project)

    def __str__(self):
        return self.iid().upper()

class GWASProject(Project):
    full_name = models.CharField(max_length=40)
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
                            max_length=1, choices=GROUPED_ARRAY_CHOICES, default='U'
                            )

    @classmethod
    def __str__(self):
        return self.full_name