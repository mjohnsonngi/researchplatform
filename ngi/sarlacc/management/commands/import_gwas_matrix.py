from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from bantha.models import GROUPED_ARRAY_CHOICES, GWASAssay, GWASDatafreeze, GWASProject
from sarlacc.matrix import parse_matrix
from sarlacc.models import (
    Ancestry, FullStatus, GenomeBuild, Participant, Phenotype, Sample, SimpleStatus, Tissue,
)

from ._common import read_table, write_issues

BATCH = 2000


class Command(BaseCommand):
    help = ("Load a GWAS ID matrix: participants, samples, array assays, phenotype records, and a "
            "data freeze holding those assays. Projects must already exist (import_gwas_projects) and "
            "so must the statuses (import_status_map). Safe to re-run: existing rows are left alone "
            "unless --update.")

    def add_arguments(self, parser):
        parser.add_argument('path', help='ID matrix (.xlsx/.csv)')
        parser.add_argument('--freeze-name', required=True, help='Name of the GWAS data freeze to create/extend')
        parser.add_argument('--freeze-date', help='YYYY-MM-DD (only used when the freeze is created or --update)')
        parser.add_argument('--freeze-description', default='')
        parser.add_argument('--tissue', default='Unknown', help='Tissue for the samples (the matrix has none)')
        parser.add_argument('--reference-genome', default='GRCh38',
                            choices=[c for c, _ in GenomeBuild.choices])
        parser.add_argument('--mark-qc-pass', action='store_true',
                            help='Set qc_pass on every assay in the file (use when the matrix is post-QC)')
        parser.add_argument('--backfill-statuses', action='store_true',
                            help="Create statuses the lookup lacks, using the matrix's own Simple_Status")
        parser.add_argument('--skip-conflicts', action='store_true',
                            help='Skip rows whose barcode belongs to two participants (default: stop)')
        parser.add_argument('--update', action='store_true',
                            help='Overwrite existing assays/phenotypes that differ (default: warn only)')
        parser.add_argument('--report', default='import_gwas_matrix_issues.csv')
        parser.add_argument('--dry-run', action='store_true')

    # ------------------------------------------------------------------
    def handle(self, *args, **opts):
        parsed = parse_matrix(read_table(opts['path']))
        issues = []
        if parsed.problems:
            write_issues(opts['report'], [('problem', p) for p in parsed.problems])
            raise CommandError('%d problem(s) in the file, nothing saved (all listed in %s). First few:\n  %s'
                               % (len(parsed.problems), opts['report'], '\n  '.join(parsed.problems[:8])))

        # --- barcode conflicts ------------------------------------------------
        conflict_barcodes = set(parsed.barcode_conflicts)
        for barcode, owners in parsed.barcode_conflicts.items():
            issues.append(('barcode_in_file_belongs_to_several_participants', '%s: %s' % (barcode, ', '.join(owners))))
        known = {s.barcode: s.participant.unique_pheno_id.lower()
                 for s in Sample.objects.exclude(barcode__isnull=True).select_related('participant')}
        for rec in parsed.assays:
            owner = known.get(rec['barcode']) if rec['barcode'] else None
            if owner and owner != rec['upid'].lower() and rec['barcode'] not in conflict_barcodes:
                conflict_barcodes.add(rec['barcode'])
                issues.append(('barcode_in_database_belongs_to_another_participant',
                               '%s: file says %s, database says %s' % (rec['barcode'], rec['upid'], owner)))
        if conflict_barcodes and not opts['skip_conflicts']:
            write_issues(opts['report'], issues)
            raise CommandError('%d barcode(s) belong to more than one participant (see %s). Fix the file, '
                               'or re-run with --skip-conflicts to leave those rows out.'
                               % (len(conflict_barcodes), opts['report']))
        rows = [r for r in parsed.assays if not (r['barcode'] and r['barcode'] in conflict_barcodes)]
        skipped_rows = len(parsed.assays) - len(rows)
        people_needed = {r['upid'] for r in rows}

        for upid, field, values in parsed.attribute_conflicts:
            issues.append(('participant_values_disagree_first_used', '%s %s: %s' % (upid, field, values)))

        # --- lookups that must already exist ------------------------------------
        projects = {p.dataset_name: p for p in GWASProject.objects.exclude(dataset_name__isnull=True)}
        missing = sorted(d for d in {r['dataset'] for r in rows} if d not in projects)
        if missing:
            raise CommandError('%d dataset(s) have no project yet: %s. Run make_project_sheet / '
                               'import_gwas_projects first.' % (len(missing), ', '.join(missing[:8])))
        ancestry = {a.code: a for a in Ancestry.objects.all()}
        codes = {r[k] for r in rows for k in ('pc_race', 'adm_race') if r[k]}
        bad = sorted(c for c in codes if c not in ancestry)
        if bad:
            raise CommandError('Ancestry code(s) not in the Ancestry table: %s. Run seed_vocab.' % bad)
        tissues = Tissue.objects.filter(name__iexact=opts['tissue'])
        if tissues.count() != 1:
            raise CommandError("Tissue '%s' matched %d rows. Run seed_vocab, or add it in the admin."
                               % (opts['tissue'], tissues.count()))
        tissue = tissues.get()
        label_to_code = {label.lower(): code for code, label in GROUPED_ARRAY_CHOICES}
        bad_arrays = sorted({r['array_label'] for r in rows if r['array_label'] and r['array_label'].lower() not in label_to_code})
        if bad_arrays:
            raise CommandError('Unknown array type(s) in Grouped_Array: %s' % bad_arrays)

        statuses_needed = {parsed.people[u]['status'] for u in people_needed if parsed.people[u]['status']}
        have = set(FullStatus.objects.filter(name__in=statuses_needed).values_list('name', flat=True))
        absent = sorted(statuses_needed - have)
        if absent and not opts['backfill_statuses']:
            raise CommandError(
                '%d status(es) are not in the status table (e.g. %s). Load the lookup with import_status_map, '
                'then re-run with --backfill-statuses to add the rest using this matrix.'
                % (len(absent), '; '.join(absent[:3])))

        counts = dict(participants=0, samples=0, assays_new=0, assays_updated=0, assays_differ=0,
                      assays_same=0, pheno_new=0, pheno_updated=0, pheno_differ=0, pheno_same=0,
                      pheno_linked=0, freeze_added=0, statuses_backfilled=0)
        with transaction.atomic():
            self._backfill_statuses(parsed, absent, counts, issues)
            status_ids = dict(FullStatus.objects.filter(name__in=statuses_needed).values_list('name', 'pk'))

            participant_ids = self._participants(people_needed, counts)
            sample_ids = self._samples(rows, participant_ids, tissue, counts)
            assay_ids = self._assays(rows, projects, sample_ids, participant_ids, ancestry,
                                     label_to_code, opts, counts, issues)
            self._phenotypes(parsed, people_needed, participant_ids, status_ids, opts, counts, issues)
            self._freeze(assay_ids, opts, counts)
            if opts['dry_run']:
                transaction.set_rollback(True)

        if parsed.status_blank_with_simple:
            issues.append(('rows_with_simple_status_but_no_status', str(parsed.status_blank_with_simple)))
        wrote = write_issues(opts['report'], issues)
        prefix = '[DRY RUN, nothing saved] ' if opts['dry_run'] else ''
        out = self.stdout.write
        out(self.style.SUCCESS('%sDone. %d assay rows read (%d exact duplicate row dropped, %d barcodes had their '
                               'leading zeros restored from the IID).'
                               % (prefix, len(parsed.assays), parsed.duplicates_dropped, parsed.barcodes_zero_restored)))
        out('  participants created: %(participants)d    samples created: %(samples)d' % counts)
        out('  assays: %(assays_new)d new, %(assays_updated)d updated, %(assays_same)d unchanged, '
            '%(assays_differ)d differ (not changed without --update)' % counts)
        out('  phenotype records: %(pheno_new)d new, %(pheno_updated)d updated, %(pheno_same)d unchanged, '
            '%(pheno_differ)d differ (not changed without --update), %(pheno_linked)d linked to a participant' % counts)
        out('  statuses backfilled from the matrix: %(statuses_backfilled)d    freeze: %(freeze_added)d assays added' % counts)
        if skipped_rows:
            out(self.style.WARNING('  %d row(s) skipped because of barcode conflicts.' % skipped_rows))
        if wrote:
            out(self.style.WARNING('  %d item(s) to review are listed in %s' % (len(issues), opts['report'])))

    # ------------------------------------------------------------------
    def _backfill_statuses(self, parsed, absent, counts, issues):
        for name in absent:
            simples = sorted(parsed.statuses.get(name, ()))
            simple = None
            if len(simples) == 1:
                simple = SimpleStatus.objects.filter(code__iexact=simples[0]).first() or \
                    SimpleStatus.objects.create(code=simples[0], label=simples[0])
            else:
                issues.append(('status_left_unmapped', '%s (matrix gives: %s)' % (name, simples or 'nothing')))
            FullStatus.objects.create(name=name, simple_status=simple)
            counts['statuses_backfilled'] += 1
            issues.append(('status_backfilled', '%s -> %s' % (name, simples[0] if simple else 'UNMAPPED')))

    def _participants(self, needed, counts):
        have = {p.unique_pheno_id.lower(): p.pk for p in Participant.objects.only('pk', 'unique_pheno_id')}
        new = [Participant(unique_pheno_id=u) for u in sorted(needed) if u.lower() not in have]
        Participant.objects.bulk_create(new, batch_size=BATCH)
        counts['participants'] = len(new)
        have = {p.unique_pheno_id.lower(): p.pk for p in Participant.objects.only('pk', 'unique_pheno_id')}
        return {u: have[u.lower()] for u in needed}

    def _samples(self, rows, participant_ids, tissue, counts):
        by_barcode = {s.barcode: s.pk for s in Sample.objects.exclude(barcode__isnull=True).only('pk', 'barcode')}
        stubs = {}
        for s in Sample.objects.filter(barcode__isnull=True, tissue=tissue, physical_sample=False).only('pk', 'participant'):
            stubs.setdefault(s.participant_id, s.pk)
        new, seen_b, seen_s = [], set(), set()
        for r in rows:
            pid = participant_ids[r['upid']]
            if r['barcode']:
                if r['barcode'] not in by_barcode and r['barcode'] not in seen_b:
                    seen_b.add(r['barcode'])
                    new.append(Sample(participant_id=pid, barcode=r['barcode'], tissue=tissue, physical_sample=True))
            elif pid not in stubs and pid not in seen_s:
                seen_s.add(pid)
                new.append(Sample(participant_id=pid, barcode=None, tissue=tissue, physical_sample=False))
        Sample.objects.bulk_create(new, batch_size=BATCH)
        counts['samples'] = len(new)
        by_barcode = {s.barcode: s.pk for s in Sample.objects.exclude(barcode__isnull=True).only('pk', 'barcode')}
        stubs = {}
        for s in Sample.objects.filter(barcode__isnull=True, tissue=tissue, physical_sample=False).only('pk', 'participant'):
            stubs.setdefault(s.participant_id, s.pk)
        return {'barcode': by_barcode, 'stub': stubs}

    def _assays(self, rows, projects, sample_ids, participant_ids, ancestry, label_to_code, opts, counts, issues):
        existing = {(a.sample_id, a.project_id): a
                    for a in GWASAssay.objects.filter(project__in=[p.pk for p in projects.values()])}
        assay_ids, examples = [], []
        for n, r in enumerate(rows, start=1):
            sample_pk = sample_ids['barcode'][r['barcode']] if r['barcode'] else sample_ids['stub'][participant_ids[r['upid']]]
            project = projects[r['dataset']]
            wanted = dict(
                reference_genome=opts['reference_genome'],
                grouped_array=label_to_code.get((r['array_label'] or 'unknown').lower(), 'U'),
                PC_race_id=ancestry[r['pc_race']].pk if r['pc_race'] else None,
                ADM_race_id=ancestry[r['adm_race']].pk if r['adm_race'] else None,
                gwas_apoe=r['gwas_apoe'])
            if opts['mark_qc_pass']:
                wanted['qc_pass'] = True
            assay = existing.get((sample_pk, project.pk))
            if assay is None:
                assay = GWASAssay(sample_id=sample_pk, project_id=project.pk, **wanted)
                assay.skip_history_when_saving = True      # initial bulk load: no per-row history
                assay.save()
                existing[(sample_pk, project.pk)] = assay
                counts['assays_new'] += 1
            else:
                changes = [k for k, v in wanted.items() if getattr(assay, k) != v]
                if not changes:
                    counts['assays_same'] += 1
                elif opts['update']:
                    for k in changes:
                        setattr(assay, k, wanted[k])
                    assay.save()
                    counts['assays_updated'] += 1
                else:
                    counts['assays_differ'] += 1
                    if len(examples) < 5:
                        examples.append('%s differs in %s' % (r['iid'], ', '.join(changes)))
                    issues.append(('assay_differs_not_updated', '%s: %s' % (r['iid'], ', '.join(changes))))
            assay_ids.append(assay.pk)
            if n % 5000 == 0:
                self.stdout.write('  ... %d / %d assays' % (n, len(rows)))
        if counts['assays_differ']:
            self.stdout.write(self.style.WARNING(
                '%d existing assay(s) differ from the file and were NOT changed (use --update). e.g. %s'
                % (counts['assays_differ'], '; '.join(examples))))
        return assay_ids

    def _phenotypes(self, parsed, needed, participant_ids, status_ids, opts, counts, issues):
        existing = {(p.cohort, p.id_name): p for p in Phenotype.objects.filter(date_effective__isnull=True)}
        new, examples = [], []
        for upid in sorted(needed):
            p = parsed.people[upid]
            wanted = dict(final_cc_status_id=status_ids.get(p['status']), sex=p['sex'], amyloid=p['amyloid'],
                          apoe=p['apoe'], age_onset=p['aao'], age_at_last=p['ala'])
            current = existing.get((p['cohort'], p['id_name']))
            if current is None:
                new.append(Phenotype(cohort=p['cohort'], id_name=p['id_name'], participant_id=participant_ids[upid], **wanted))
                continue
            if current.participant_id is None:           # filling an empty link never overwrites anything
                current.participant_id = participant_ids[upid]
                current.save()
                counts['pheno_linked'] += 1
            changes = [k for k, v in wanted.items() if getattr(current, k) != v]
            if not changes:
                counts['pheno_same'] += 1
            elif opts['update']:
                for k in changes:
                    setattr(current, k, wanted[k])
                current.save()
                counts['pheno_updated'] += 1
            else:
                counts['pheno_differ'] += 1
                if len(examples) < 5:
                    examples.append('%s differs in %s' % (upid, ', '.join(changes)))
                issues.append(('phenotype_differs_not_updated', '%s: %s' % (upid, ', '.join(changes))))
        Phenotype.objects.bulk_create(new, batch_size=BATCH)
        counts['pheno_new'] = len(new)
        if counts['pheno_differ']:
            self.stdout.write(self.style.WARNING(
                '%d existing phenotype record(s) differ from the file and were NOT changed (use --update). e.g. %s'
                % (counts['pheno_differ'], '; '.join(examples))))

    def _freeze(self, assay_ids, opts, counts):
        freeze, created = GWASDatafreeze.objects.get_or_create(
            name=opts['freeze_name'],
            defaults=dict(freeze_date=opts['freeze_date'] or None, description=opts['freeze_description']))
        if not created and opts['update']:
            if opts['freeze_date']:
                freeze.freeze_date = opts['freeze_date']
            if opts['freeze_description']:
                freeze.description = opts['freeze_description']
            freeze.save()
        members = set(freeze.assays.values_list('pk', flat=True))
        todo = [a for a in dict.fromkeys(assay_ids) if a not in members]
        for i in range(0, len(todo), 5000):
            freeze.assays.add(*todo[i:i + 5000])
        counts['freeze_added'] = len(todo)
