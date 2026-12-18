from django.db import models

from sarlacc.models import (
    Assay, AssayType, Datafreeze, GeneticAssayFields, Layer, Project,
    touch_freeze_on_membership_change,
)

GROUPED_ARRAY_CHOICES = [
    ('6', "660W"), ('G', "GSA"), ('O', "OmniEx"), ('H', "Human610-Quadv1"),
    ('A', "Axiom"), ('M', "MEGA"), ('N', "NeuroX2"), ('Q', "Omni1-Quad"),
    ('2', "Omni2.5M"), ('U', "Unknown"),
]


class GWASProject(Project):
    grouped_array = models.CharField(
        max_length=1, choices=GROUPED_ARRAY_CHOICES, default='U')


class GWASAssay(GeneticAssayFields, Assay):
    LAYER = Layer.GENETICS
    ASSAY_TYPE = AssayType.ARRAY
    PROJECT_ATTR = 'gwasproject'

    grouped_array = models.CharField(
        max_length=1, choices=GROUPED_ARRAY_CHOICES, default='U')
    array_barcode = models.CharField(
        max_length=30, blank=True, help_text="Chip barcode / position, e.g. 2038495_R01C01")

    class Meta:
        verbose_name = 'genotyping array assay'


class GWASDatafreeze(Datafreeze):
    assays = models.ManyToManyField(GWASAssay, blank=True, related_name='datafreezes')


touch_freeze_on_membership_change(GWASDatafreeze)
