from django.db import models

from sarlacc.models import Assay, AssayType, Layer, Project


class PROTProject(Project):
    """Proteomics project. Inherits full_name (yymm_NAME) from Project."""


class PROTAssay(Assay):
    LAYER = Layer.PROTEOMICS
    ASSAY_TYPE = AssayType.PROTEIN
    PROJECT_ATTR = 'protproject'

    PLATFORM_CHOICES = [
        ('Olink', (('O', "Olink"),)),
        ('Alamar', (('A1', "Alamar120"), ('A2', "Alamar220"))),
        ('SomaScan', (('S5', "SomaScan5k"), ('S7', "SomaScan7k"), ('S1', "SomaScan11k"))),
        ('MassSpec', (('M', "MassSpec"),)),
        ('Unknown', (('U', "Unknown"),)),
    ]
    platform = models.CharField(max_length=2, choices=PLATFORM_CHOICES, default='U')

    class Meta:
        verbose_name = 'proteomics assay'
