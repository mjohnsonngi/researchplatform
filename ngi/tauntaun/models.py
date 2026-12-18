from django.db import models
from django.contrib.postgres.fields import ArrayField
from sarlacc.models import Project, AbstractAssay

# Create your models here.


class PROTAssay(AbstractAssay):
    sample = models.ForeignKey(
        'Sample',
        on_delete=models.DO_NOTHING,
        related_name="prot",
    )

    project = models.ForeignKey(
        'PROTProject',
        on_delete=models.DO_NOTHING,
        related_name="assay",
        related_query_name="assays",
    )

    PLATFORM_CHOICES = [
                    ('Olink', (
                        ('O', "Olink"),
                    )),
                    ('Alamar', (
                        ('A1', "Alamar120"),
                        ('A2', "Alamar220"),
                    ))
                    ('SomaScan', (
                        ('S5', "SomaScan5k"),
                        ('S7', "SomaScan7k"),
                        ('S1', "SomaScan11k"),
                    ))
                    ('MassSpec', (
                        ('M', "MassSpec")
                    ))
                    ('Unknown', (
                        ('U', "Unknown")
                    ))
            ]
    platform = models.CharField(
                            max_length=2, choices=PLATFORM_CHOICES, default='U'
                            )

    @classmethod   
    def name(self):
        return self.sample.participant.phenotype.uniquePhenoID()

    def barcode(self):
        return self.sample.barcode()

    def full_sample_id(self):
        "Returns the sample's full sample ID (FULLSMID)"
        return '%s^%s^%s' % (self.name.upper(), self.barcode.upper(), self.project)

    def __str__(self):
        return self.full_sample_id


class PROTProject(Project):

    @classmethod
    def full_name(self):
        "Returns the project's full name"
        return '%s_%s_%s_%s' % (self.start_date.strftime("%y%m"), self.center.upper(), self.wxs, self.name.upper())

    def __str__(self):
        return self.full_name()

