import csv
import json

from django.contrib.auth.decorators import login_required, permission_required
from django.core.paginator import Paginator
from django.db.models import Count, Max
from django.http import Http404, HttpResponse, JsonResponse
from django.shortcuts import render
from django.utils import timezone

from sarlacc.models import Assay, Participant, Phenotype

from . import data, exports
from .logic import TYPE_LABEL, TYPE_ORDER, TYPE_SHORT, Filters
from .models import ExportLog

PAGE_SIZE = 50
guard = lambda view: login_required(permission_required('finder.use_finder', raise_exception=True)(view))


@guard
def find(request):
    f = Filters.from_query(request.GET)
    res = data.build(f)
    opts = data.reference_options()
    rows = res.pairs if f.mode == 'pairs' else res.people
    page = Paginator(rows, PAGE_SIZE).get_page(request.GET.get('page'))

    qs = f.urlencode()
    coverage = []
    biggest = max([n for _, n in res.coverage] or [1])
    for combo, n in res.coverage:
        coverage.append({'combo': combo, 'n': n, 'pct': round(100 * n / biggest, 1),
                         'label': ' + '.join(TYPE_SHORT[t] for t in combo) if combo else 'No data yet',
                         'href': f.urlencode(has=list(combo)) if combo else None,
                         'on': set(f.has) <= set(combo)})
    ctx = {
        'f': f, 'res': res, 'opts': opts, 'page': page, 'qs': qs, 'coverage': coverage,
        'qs_allqc': f.urlencode(qc='all'), 'qs_people': f.urlencode(mode='people'), 'qs_pairs': f.urlencode(mode='pairs'),
        'types': [(t, TYPE_LABEL[t]) for t in TYPE_ORDER],
        'genetic_types': [(t, TYPE_LABEL[t]) for t in TYPE_ORDER if t != 'PROT'],
        'n_shown': len(rows), 'n_people': len(res.people), 'type_short': TYPE_SHORT,
        'cohorts': res.cohorts,
        'projects': _project_options(),
        'can_export': bool(rows),
    }
    return render(request, 'finder/find.html', ctx)


def _project_options():
    from sarlacc.models import Project
    return list(Project.objects.order_by('full_name').values('id', 'full_name'))


@guard
def export(request):
    f = Filters.from_query(request.GET)
    grain = request.GET.get('grain', 'pair' if f.mode == 'pairs' else 'person')
    if grain not in exports.TABLES:
        raise Http404
    if grain == 'pair':
        f.mode = 'pairs'
    elif f.mode == 'pairs':
        f.mode = 'people'
    res = data.build(f)
    head, rows = exports.TABLES[grain](res, f)

    snap = Assay.objects.aggregate(n=Count('id'), latest=Max('last_modified'))
    now = timezone.now()
    log = ExportLog.objects.create(
        user=request.user, grain=grain, querystring=f.urlencode(), n_rows=len(rows),
        n_people=len(res.people), filename='pending',
        recipe={
            'created': now.isoformat(), 'user': request.user.get_username(), 'grain': grain,
            'filters': f.as_dict(), 'rows': len(rows), 'people': len(res.people),
            'assays_hidden_by_qc': res.hidden_qc,
            'database_state': {
                'assays': snap['n'], 'latest_assay_modified': snap['latest'].isoformat() if snap['latest'] else None,
                'participants': Participant.objects.count(), 'phenotype_records': Phenotype.objects.count()},
        })
    log.filename = 'ngi_export_%04d_%s.csv' % (log.pk, grain)
    log.recipe['export_id'] = log.pk
    log.save(update_fields=['filename', 'recipe'])

    resp = HttpResponse(content_type='text/csv')
    resp['Content-Disposition'] = 'attachment; filename="%s"' % log.filename
    w = csv.writer(resp)
    w.writerow(head)
    w.writerows([['' if v is None else v for v in row] for row in rows])
    return resp


@guard
def exports_list(request):
    qs = ExportLog.objects.select_related('user')
    if not request.user.is_superuser:
        qs = qs.filter(user=request.user)
    return render(request, 'finder/exports.html', {'logs': qs[:200]})


@guard
def recipe(request, pk):
    try:
        log = ExportLog.objects.get(pk=pk)
    except ExportLog.DoesNotExist:
        raise Http404
    if not (request.user.is_superuser or log.user_id == request.user.pk):
        raise Http404
    resp = JsonResponse(log.recipe, json_dumps_params={'indent': 2})
    resp['Content-Disposition'] = 'attachment; filename="%s"' % log.filename.replace('.csv', '.recipe.json')
    return resp
