from django.db import models

from sarlacc.models import (
    Apoe, Assay, AssayType, Datafreeze, GeneticAssayFields, Layer, Project,
    touch_freeze_on_membership_change,
)

GROUPED_ARRAY_CHOICES = [
    ('6', "660W"), ('G', "GSA"), ('O', "OmniEx"), ('H', "Human610-Quadv1"),
    ('A', "Axiom"), ('M', "MEGA"), ('N', "NeuroX2"), ('Q', "Omni1-Quad"),
    ('2', "Omni2.5M"), ('C', "CoreEx"), ('U', "Unknown"),
]


class GWASProject(Project):
    grouped_array = models.CharField(
        max_length=1, choices=GROUPED_ARRAY_CHOICES, default='U')
    dataset_name = models.CharField(
        max_length=60, unique=True, null=True, blank=True,
        help_text="The legacy dataset name used in FID/IID (e.g. 202103_GSAv3_SNOWMASS). When set, "
                  "it IS the project's full name. Leave empty to build one from date + short name.")

    def build_full_name(self):
        return self.dataset_name or super().build_full_name()

    def save(self, *args, **kwargs):
        if not self.dataset_name:
            self.dataset_name = None      # never '' (would collide on the unique index)
        super().save(*args, **kwargs)


class GWASAssay(GeneticAssayFields, Assay):
    LAYER = Layer.GENETICS
    ASSAY_TYPE = AssayType.ARRAY
    PROJECT_ATTR = 'gwasproject'

    grouped_array = models.CharField(
        max_length=1, choices=GROUPED_ARRAY_CHOICES, default='U')
    gwas_apoe = models.CharField(
        max_length=2, choices=Apoe.choices, blank=True,
        help_text="APOE genotype called from this array (can differ between assays of one person).")
    array_barcode = models.CharField(
        max_length=30, blank=True, help_text="Chip barcode / position, e.g. 2038495_R01C01")

    class Meta:
        verbose_name = 'genotyping array assay'


class GWASDatafreeze(Datafreeze):
    assays = models.ManyToManyField(GWASAssay, blank=True, related_name='datafreezes')


touch_freeze_on_membership_change(GWASDatafreeze)
