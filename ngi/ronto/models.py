from django.core.exceptions import ValidationError
from django.db import models

from sarlacc.models import Assay, AssayType, Ethnicity, GenomeBuild, Layer, Project, Race


class WXSProject(Project):
    seqcenter = models.CharField(max_length=10)
    WXS_CHOICES = [
        ('G', "WGS"), ('E', "WES"), ('B', "WGS_WES"), ('U', "Unknown"),
    ]
    wxs = models.CharField(max_length=1, choices=WXS_CHOICES, default='U')

    def build_full_name(self):
        "e.g. 2205_BROAD_G_MYPROJECT"
        return '%s_%s_%s_%s' % (
            self.start_date.strftime('%y%m'), self.seqcenter.upper(), self.wxs, self.name.upper())


class WXSAssay(Assay):
    LAYER = Layer.GENETICS
    PROJECT_ATTR = 'wxsproject'

    reference_genome = models.CharField(
        max_length=6, choices=GenomeBuild.choices, default=GenomeBuild.UNKNOWN)
    # Calculated from this assay's data (not a property of the participant).
    race = models.CharField(max_length=1, choices=Race.choices, default=Race.UNKNOWN)
    ethnicity = models.CharField(max_length=1, choices=Ethnicity.choices, default=Ethnicity.UNKNOWN)
    # Path to this sample's pipeline environment/outputs (plain text on purpose;
    # FilePathField validates against the local filesystem).
    env = models.CharField(max_length=500, blank=True)

    class Meta:
        verbose_name = 'WGS/WES assay'

    def clean(self):
        super().clean()
        if self.assay_type not in (AssayType.WGS, AssayType.WES):
            raise ValidationError({'assay_type': 'Choose WGS or WES for a sequencing assay.'})
