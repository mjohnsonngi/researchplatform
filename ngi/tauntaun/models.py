from django.db import models

from sarlacc.models import AbstractAssay, Project


class PROTProject(Project):
    """Proteomics project. Inherits full_name (yymm_NAME) from Project."""


class PROTAssay(AbstractAssay):
    layer = models.CharField(
        max_length=3, choices=AbstractAssay.LAYER_CHOICES, default='PRO')

    sample = models.ForeignKey(
        'sarlacc.Sample',
        on_delete=models.PROTECT,
        related_name='prot',
    )
    project = models.ForeignKey(
        'tauntaun.PROTProject',
        on_delete=models.PROTECT,
        related_name='assays',
    )

    PLATFORM_CHOICES = [
        ('Olink', (
            ('O', "Olink"),
        )),
        ('Alamar', (
            ('A1', "Alamar120"),
            ('A2', "Alamar220"),
        )),
        ('SomaScan', (
            ('S5', "SomaScan5k"),
            ('S7', "SomaScan7k"),
            ('S1', "SomaScan11k"),
        )),
        ('MassSpec', (
            ('M', "MassSpec"),
        )),
        ('Unknown', (
            ('U', "Unknown"),
        )),
    ]
    platform = models.CharField(
        max_length=2, choices=PLATFORM_CHOICES, default='U')
