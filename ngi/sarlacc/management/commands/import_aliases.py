from collections import defaultdict

from django.core.management.base import BaseCommand
from django.db import transaction
from django.db.models import Count

from sarlacc.matrix import alias_components, parse_matrix, pick_canonical
from sarlacc.models import Participant

from ._common import read_table, write_issues


class Command(BaseCommand):
    help = ("Link participants who are the same person, using the cohort cross-reference columns at the "
            "end of the ID matrix (column header = cohort, cell = that cohort's ID). Participants must "
            "already exist (import_gwas_matrix). Groups that look like junk (too many 'people' sharing "
            "one ID, e.g. NIALOAD_1) are NOT merged and are listed for you to review.")

    def add_arguments(self, parser):
        parser.add_argument('path', help='ID matrix (.xlsx/.csv)')
        parser.add_argument('--prefer-cohorts', default='',
                            help='Comma-separated cohorts to favour as the main record, in order (e.g. ADNI,NIALOAD)')
        parser.add_argument('--max-group-size', type=int, default=4,
                            help='Larger groups are reported, not merged (default 4)')
        parser.add_argument('--update', action='store_true',
                            help='Re-point participants that already have a different alias (default: warn only)')
        parser.add_argument('--report', default='import_aliases_issues.csv')
        parser.add_argument('--dry-run', action='store_true')

    def handle(self, *args, **opts):
        parsed = parse_matrix(read_table(opts['path']))
        have = {p.unique_pheno_id.lower(): p for p in Participant.objects.all()}
        issues, resolved = [], []
        for a, b in parsed.alias_edges:
            pa, pb = have.get(a.lower()), have.get(b.lower())
            if pa and pb:
                resolved.append((pa.unique_pheno_id, pb.unique_pheno_id))
            else:
                issues.append(('id_not_in_database', '%s <-> %s (%s missing)' % (a, b, b if pa else a)))

        counts_by = dict(Participant.objects.annotate(n=Count('sample__assay')).values_list('unique_pheno_id', 'n'))
        prefer = [c.strip() for c in opts['prefer_cohorts'].split(',') if c.strip()]
        linked = already = repointed = differ = too_big = 0
        with transaction.atomic():
            for members in alias_components(resolved):
                if len(members) > opts['max_group_size']:
                    too_big += 1
                    issues.append(('group_too_large_not_merged', '%d IDs: %s' % (len(members), ', '.join(sorted(members)))))
                    continue
                canon_id = pick_canonical(members, counts_by, prefer)
                canon = have[canon_id.lower()]
                if canon.alias_id:
                    issues.append(('main_record_is_itself_an_alias', '%s -> %s; group %s'
                                   % (canon_id, canon.alias.unique_pheno_id, sorted(members))))
                    continue
                for upid in sorted(members - {canon_id}):
                    p = have[upid.lower()]
                    if p.alias_id == canon.pk:
                        already += 1
                    elif p.alias_id is None:
                        p.alias = canon
                        p.save()
                        linked += 1
                    elif opts['update']:
                        p.alias = canon
                        p.save()
                        repointed += 1
                    else:
                        differ += 1
                        issues.append(('alias_differs_not_changed', '%s is aliased to %s; file says %s'
                                       % (upid, p.alias.unique_pheno_id, canon_id)))
            if opts['dry_run']:
                transaction.set_rollback(True)
        wrote = write_issues(opts['report'], issues)
        prefix = '[DRY RUN, nothing saved] ' if opts['dry_run'] else ''
        self.stdout.write(self.style.SUCCESS(
            '%s%d aliases set, %d already set, %d re-pointed, %d differ (use --update), %d large group(s) not merged.'
            % (prefix, linked, already, repointed, differ, too_big)))
        if wrote:
            self.stdout.write(self.style.WARNING('%d item(s) to review are listed in %s' % (len(issues), opts['report'])))
