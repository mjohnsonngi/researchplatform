from django.db import models

from sarlacc.models import Assay, AssayType, Ethnicity, Layer, Project, Race


class GWASProject(Project):
    GROUPED_ARRAY_CHOICES = [
        ('6', "660W"), ('G', "GSA"), ('O', "OmniEx"), ('H', "Human610-Quadv1"),
        ('A', "Axiom"), ('M', "MEGA"), ('N', "NeuroX2"), ('Q', "Omni1-Quad"),
        ('2', "Omni2.5M"), ('U', "Unknown"),
    ]
    grouped_array = models.CharField(
        max_length=1, choices=GROUPED_ARRAY_CHOICES, default='U')


class GWASAssay(Assay):
    LAYER = Layer.GENETICS
    ASSAY_TYPE = AssayType.ARRAY
    PROJECT_ATTR = 'gwasproject'

    array = models.CharField(max_length=30, help_text="Chip / array name")
    array_barcode = models.CharField(
        max_length=30, blank=True, help_text="Chip barcode / position, e.g. 2038495_R01C01")
    # Calculated from this assay's data (not a property of the participant).
    race = models.CharField(max_length=1, choices=Race.choices, default=Race.UNKNOWN)
    ethnicity = models.CharField(max_length=1, choices=Ethnicity.choices, default=Ethnicity.UNKNOWN)

    class Meta:
        verbose_name = 'genotyping array assay'
