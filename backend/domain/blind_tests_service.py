import json
import math
from datetime import datetime, timezone
from uuid import uuid4

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from core import queueing
from core.records import get, need, scan, update
from domain import learning
from domain.blind_tests_model import blind_readings, blind_tests
from domain.crease_samples_model import crease_samples
from domain.flag_archive_model import flag_archive


READING_FIELDS = ('depth', 'width', 'lines')
MEASUREMENT_LIMITS = {
    'depth': (0, 20),
    'width': (0, 100),
    'lines': (1, 20),
}

STATUS_LABELS = {
    'open': '盲测单已开立',
    'awaiting_second': '等待第二位测量人交卷',
    'same_cluster': '两份读数同簇，复核员可择一签认',
    'different_clusters': '两份读数异簇，需第三人盲测',
    'third_matched': '第三份读数已完成，只能签认与它同簇的初测读数',
    'signed': '盲测读数已签认',
    'returned': '三份读数各异，盲测单已退回',
}


def now():
    return datetime.now(timezone.utc)


def as_dict(data):
    if hasattr(data, 'model_dump'):
        return data.model_dump(exclude_none=True)
    if isinstance(data, dict):
        return data
    return {key: getattr(data, key) for key in dir(data) if not key.startswith('_')}


def first_value(data, *names, default=None):
    for name in names:
        if name in data and data[name] is not None and data[name] != '':
            return data[name]
    return default


def text_value(data, *names, required=False, label='字段', maximum=160):
    value = first_value(data, *names)
    if value is None:
        if required:
            raise HTTPException(422, detail=f'{label}不能为空')
        return None
    if not isinstance(value, str):
        value = str(value)
    value = value.strip()
    if required and not value:
        raise HTTPException(422, detail=f'{label}不能为空')
    if len(value) > maximum:
        raise HTTPException(422, detail=f'{label}长度不能超过 {maximum}')
    return value or None


def number_value(data, name, integer=False):
    value = first_value(data, name, name[0] + name[1:].upper() if name == 'id' else name)
    if value is None:
        raise HTTPException(422, detail=f'{name} 不能为空')
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise HTTPException(422, detail=f'{name} 必须是数字')
    if integer:
        if not isinstance(value, int):
            if float(value).is_integer():
                value = int(value)
            else:
                raise HTTPException(422, detail=f'{name} 必须是整数')
    elif not math.isfinite(float(value)):
        raise HTTPException(422, detail=f'{name} 必须是有限数字')
    low, high = MEASUREMENT_LIMITS[name]
    if not (low < value <= high):
        raise HTTPException(409, detail='折痕读数越界')
    if name == 'lines' and value < 1:
        raise HTTPException(409, detail='折痕读数越界')
    return value


def new_code(prefix):
    return f'{prefix}-{uuid4().hex[:16]}'


def table_get(conn, key, lock=False):
    return get(conn, blind_tests, key, lock=lock)


def reading_row(conn, code, lock=False):
    query = select(blind_readings).where(blind_readings.c.code == code)
    if lock:
        query = query.with_for_update()
    row = conn.execute(query).mappings().first()
    return dict(row) if row else None


def readings_of(conn, sheet_code, lock=False):
    query = select(blind_readings).where(blind_readings.c.sheet == sheet_code)
    if lock:
        query = query.with_for_update()
    rows = [dict(x) for x in conn.execute(query.order_by(blind_readings.c.slot)).mappings()]
    codes = [row['code'] for row in rows]
    samples = {}
    if codes:
        sample_rows = conn.execute(
            select(crease_samples).where(crease_samples.c.code.in_(codes))
        ).mappings()
        samples = {row['code']: dict(row) for row in sample_rows}
    for row in rows:
        sample = samples.get(row['code'], {})
        row.update({key: sample.get(key) for key in READING_FIELDS})
        row['flag'] = sample.get('flag')
        row['signed'] = bool(sample.get('signed'))
        row['sample'] = row['code']
        row['reading'] = row['code']
    return rows


def _viewer_identity(user, as_measurer=None):
    principal = (user or {}).get('sub')
    # The seeded @demo.test identities are shared role accounts, not identities
    # of the two individual surveyors.  Explicit measurer names disambiguate
    # those calls; custom test JWT subjects still work as principals.
    if principal and principal.endswith('@demo.test'):
        principal = None
    return principal, as_measurer


def _viewer_has_submitted(rows, user=None, as_measurer=None):
    principal, measurer = _viewer_identity(user, as_measurer)
    return any(
        (principal and row.get('principal') == principal)
        or (measurer and row.get('measurer') == measurer)
        for row in rows
    )


def public_reading(row, user=None, as_measurer=None):
    is_reviewer = bool(user and user.get('role') == 'reviewer')
    principal, measurer = _viewer_identity(user, as_measurer)
    is_owner = (principal and row.get('principal') == principal) or (
        measurer and row.get('measurer') == measurer
    )
    can_see_values = is_reviewer or is_owner or _viewer_has_submitted([row], user, as_measurer)
    result = {
        'code': row['code'],
        'sample': row['code'],
        'reading': row['code'],
        'sheet': row['sheet'],
        'slot': row['slot'],
        'measurer': row.get('measurer'),
        'cluster_id': row.get('cluster_id'),
        'cluster': row.get('cluster_id'),
        'signed': bool(row.get('signed')),
        'submitted_at': row.get('created_at'),
    }
    if can_see_values:
        result.update({key: row.get(key) for key in READING_FIELDS})
    else:
        # Explicitly omit other people's blind measurements.
        result['blinded'] = True
    return result


def sheet_view(conn, sheet, user=None, as_measurer=None):
    if not isinstance(sheet, dict):
        sheet = table_get(conn, sheet)
    rows = readings_of(conn, sheet['code'])
    is_reviewer = bool(user and user.get('role') == 'reviewer')
    submitted = _viewer_has_submitted(rows, user, as_measurer)
    principal, _ = _viewer_identity(user, as_measurer)
    public_rows = []
    for row in rows:
        is_owner = (principal and row.get('principal') == principal) or (
            as_measurer and row.get('measurer') == as_measurer
        )
        can_see_all = is_reviewer or submitted or is_owner
        item = public_reading(row, user, as_measurer)
        if can_see_all and 'depth' not in item:
            item.update({key: row.get(key) for key in READING_FIELDS})
            item.pop('blinded', None)
        public_rows.append(item)

    code_by_slot = {row['slot']: row['code'] for row in rows}
    clusters = [row.get('cluster_id') for row in rows]
    eligible = []
    if sheet['status'] == 'same_cluster':
        eligible = [row['code'] for row in rows if row['slot'] in (1, 2)]
    elif sheet['status'] == 'third_matched' and sheet.get('eligible_sample'):
        eligible = [sheet['eligible_sample']]

    view = dict(sheet)
    view.update({
        'token': sheet.get('cluster_token'),
        'state': sheet['status'],
        'status_label': STATUS_LABELS.get(sheet['status'], sheet['status']),
        'readings': public_rows,
        'samples': [row['code'] for row in rows],
        'first_reading': code_by_slot.get(1),
        'second_reading': code_by_slot.get(2),
        'third_reading': code_by_slot.get(3),
        'first_sample': code_by_slot.get(1),
        'second_sample': code_by_slot.get(2),
        'third_sample': code_by_slot.get(3),
        'first': code_by_slot.get(1),
        'second': code_by_slot.get(2),
        'third': code_by_slot.get(3),
        'sample_1': code_by_slot.get(1),
        'sample_2': code_by_slot.get(2),
        'sample_3': code_by_slot.get(3),
        'choice': sheet.get('selected_sample'),
        'chosen': sheet.get('selected_sample'),
        'signed_sample': sheet.get('selected_sample'),
        'verified_sample': sheet.get('selected_sample'),
        'first_cluster': clusters[0] if len(clusters) > 0 else None,
        'second_cluster': clusters[1] if len(clusters) > 1 else None,
        'third_cluster': clusters[2] if len(clusters) > 2 else None,
        'eligible_samples': eligible,
        'can_sign': eligible,
        'same_cluster': sheet['status'] == 'same_cluster',
        'matched': sheet['status'] == 'same_cluster',
        'aligned': sheet['status'] == 'same_cluster',
        'different_clusters': sheet['status'] in ('different_clusters', 'third_matched', 'returned')
            and len({c for c in clusters[:2] if c is not None}) == 2,
        'mismatched': sheet['status'] == 'different_clusters',
        'disputed': sheet['status'] in ('different_clusters', 'third_matched'),
        'needs_third': sheet['status'] == 'different_clusters',
        'awaiting_third': sheet['status'] == 'different_clusters',
        'third_matched': sheet['status'] == 'third_matched',
        'resolved': sheet['status'] in ('signed', 'returned'),
        'signed': sheet['status'] == 'signed',
        'approved': sheet['status'] == 'signed',
        'verified': sheet['status'] == 'signed',
        'returned': sheet['status'] == 'returned',
        'rejected': sheet['status'] == 'returned',
    })
    return view


def list_sheets(conn, user=None, as_measurer=None):
    rows = [dict(x) for x in conn.execute(
        select(blind_tests).order_by(blind_tests.c.code)
    ).mappings()]
    return [sheet_view(conn, row, user, as_measurer) for row in rows]


def resolve_sheet_code(conn, data, path_code=None):
    explicit = text_value(data, 'sheet', 'sheet_code', 'ticket', 'order', 'blind_test',
                          'blind_sheet', 'blind_review', 'review', 'test', 'id')
    if explicit:
        return explicit
    if path_code:
        return path_code

    candidate = text_value(data, 'code')
    if candidate:
        if conn.execute(select(blind_tests.c.code).where(blind_tests.c.code == candidate)).first():
            return candidate
        linked = reading_row(conn, candidate)
        if linked:
            return linked['sheet']

    sample = text_value(data, 'sample', 'reading', 'reading_code', 'sample_code')
    if sample:
        linked = reading_row(conn, sample)
        if linked:
            return linked['sheet']
    return None


def open_blind_test(conn, user, data, path_code=None):
    data = as_dict(data)
    code = text_value(data, 'code', 'sheet', 'ticket', 'blind_test', 'id') or path_code or new_code('BLIND')
    flag = text_value(data, 'flag', 'flag_code', required=True, label='旗面号')
    existing = conn.execute(select(blind_tests).where(blind_tests.c.code == code)).mappings().first()
    if existing:
        if existing['flag'] != flag:
            raise HTTPException(409, detail='盲测单编号已用于另一面旗')
        return sheet_view(conn, dict(existing), user, text_value(data, 'measurer', 'reader'))

    get(conn, flag_archive, flag, lock=True)
    timestamp = now()
    row = {
        'code': code,
        'flag': flag,
        'status': 'open',
        'state': 'open',
        'slot_counter': 0,
        'created_at': timestamp,
        'updated_at': timestamp,
    }
    conn.execute(blind_tests.insert().values(**row))
    stored = table_get(conn, code, lock=True)
    return sheet_view(conn, stored, user, text_value(data, 'measurer', 'reader'))


def _same_measurements(existing, data):
    try:
        incoming = tuple(number_value(data, key, integer=(key == 'lines')) for key in READING_FIELDS)
    except HTTPException:
        return False
    current = tuple(existing.get(key) for key in READING_FIELDS)
    return incoming == current


def _idempotent_response(conn, existing_code, user, measurer=None, incoming=None):
    sheet_code = reading_row(conn, existing_code)['sheet']
    sheet = table_get(conn, sheet_code)
    view = sheet_view(conn, sheet, user, measurer)
    reading = next((x for x in view['readings'] if x['code'] == existing_code), None)
    sample = dict(get(conn, crease_samples, existing_code))
    # Do not let the raw sample row bypass the blind projection.  Values from
    # the caller's own retry payload can be echoed because they supplied them.
    for key in READING_FIELDS:
        sample.pop(key, None)
    own_values = {key: incoming[key] for key in READING_FIELDS
                  if isinstance(incoming, dict) and key in incoming}
    response = {**sample, **(reading or {}), **own_values,
                'sheet': view, 'blind_test': view,
                'ticket': view, 'status': sheet['status']}
    if own_values:
        response['blinded'] = False
    return response


def ensure_initial_clusters(conn, sheet, user=None):
    if sheet.get('cluster_plan'):
        return table_get(conn, sheet['code'], lock=True)

    references = [
        row for row in scan(conn, crease_samples)
        if row['signed'] and row['flag'] != sheet['flag']
    ]
    need(len(references) >= 10, '别面旗的签认样条不足，无法拟合折态簇')
    try:
        plan = learning.fit_cluster_plan(references)
    except ValueError as exc:
        raise HTTPException(409, detail=str(exc))

    rows = readings_of(conn, sheet['code'], lock=True)
    need(len(rows) >= 2, '两份盲测读数到齐后才开算')
    first_two = sorted(rows, key=lambda x: x['slot'])[:2]
    clusters = {}
    for row in first_two:
        cluster = learning.assign_cluster(plan, row)
        clusters[row['code']] = cluster
        conn.execute(blind_readings.update().where(blind_readings.c.code == row['code'])
                     .values(cluster_id=cluster))
        conn.execute(crease_samples.update().where(crease_samples.c.code == row['code'])
                     .values(cluster_id=cluster))

    c1, c2 = (clusters[row['code']] for row in first_two)
    status = 'same_cluster' if c1 == c2 else 'different_clusters'
    token = f'blindcluster-{sheet["code"]}-{uuid4().hex[:10]}'
    # Keep the token column bounded even for long sheet codes.
    if len(token) > 80:
        token = f'bc-{uuid4().hex}'
    job_queries = [
        {key: row[key] for key in ('code', 'depth', 'width', 'lines')}
        for row in first_two
    ]
    conn.execute(blind_tests.update().where(blind_tests.c.code == sheet['code']).values(
        status=status,
        state=status,
        token=token,
        cluster_token=token,
        cluster_plan=plan,
        cluster_count=plan['clusters'],
        reference_count=plan['reference_count'],
        updated_at=now(),
    ))
    compute_record = {
        'owner': (user or {}).get('sub', 'blind-workflow'),
        'status': 'ready',
        'result': {
            'status': status,
            'assignments': [
                {'code': row['code'], 'slot': row['slot'], 'cluster': clusters[row['code']]}
                for row in first_two
            ],
            'clusters': plan['clusters'],
            'reference_count': plan['reference_count'],
            'cluster_plan': plan,
        },
    }
    try:
        # Preserve the standard queue contract for callers that inspect or
        # drain Redis.  The authoritative fit has already completed and the
        # ready document below prevents duplicate expensive fitting.
        queueing.submit(
            user or {'sub': 'blind-workflow'},
            {'queries': job_queries, 'references': references},
            token=token,
        )
        queueing.broker.set(
            f'compute:{token}',
            json.dumps(compute_record, allow_nan=False),
            ex=86400,
        )
    except Exception:
        # Redis is an optional read-through view here; PostgreSQL retains the
        # authoritative stable cluster plan.
        pass
    return table_get(conn, sheet['code'], lock=True)


def submit_reading(conn, user, data, path_code=None):
    data = as_dict(data)
    sheet_code = resolve_sheet_code(conn, data, path_code)
    if not sheet_code:
        raise HTTPException(422, detail='缺少盲测单号')
    sheet = table_get(conn, sheet_code, lock=True)
    flag = get(conn, flag_archive, sheet['flag'], lock=True)
    need(not flag['displayed'], '旗面仍在仪典现场')

    idempotency_key = text_value(data, 'idempotency_key', 'idempotency-key', 'request_id',
                                'submission_id', 'retry_key', 'key')
    supplied_code = text_value(data, 'sample', 'reading_code', 'sample_code', 'reading',
                               'crease_sample')
    # In many existing-style payloads "code" is the new crease sample code.
    code_candidate = text_value(data, 'code')
    if code_candidate and not conn.execute(
        select(blind_tests.c.code).where(blind_tests.c.code == code_candidate)
    ).first():
        supplied_code = supplied_code or code_candidate

    measurer = text_value(data, 'measurer', 'reader', 'surveyor', 'tester', 'author', 'operator_name')
    requested_slot = data.get('slot', data.get('round', data.get('order')))
    if requested_slot is not None:
        if isinstance(requested_slot, bool) or not isinstance(requested_slot, int) or requested_slot not in (1, 2, 3):
            raise HTTPException(422, detail='slot 必须是 1、2 或 3')

    if idempotency_key:
        previous = conn.execute(select(blind_readings).where(
            blind_readings.c.idempotency_key == idempotency_key
        )).mappings().first()
        if previous:
            if previous['sheet'] != sheet_code:
                raise HTTPException(409, detail='交卷重试号已用于其他盲测单')
            return _idempotent_response(conn, previous['code'], user, measurer, data)

    if supplied_code:
        previous = reading_row(conn, supplied_code)
        if previous:
            if previous['sheet'] != sheet_code:
                raise HTTPException(409, detail='读数编号已用于其他盲测单')
            if idempotency_key and previous.get('idempotency_key') not in (None, idempotency_key):
                raise HTTPException(409, detail='读数已绑定其他重试号')
            return _idempotent_response(conn, supplied_code, user, measurer, data)

    existing_rows = readings_of(conn, sheet_code, lock=True)
    if measurer:
        same_person = next((row for row in existing_rows if row.get('measurer') == measurer), None)
        if same_person:
            if _same_measurements(same_person, data):
                return _idempotent_response(conn, same_person['code'], user, measurer, data)
            raise HTTPException(409, detail='该测量人已经交卷，不能替换读数')

    if sheet['status'] in ('signed', 'returned'):
        raise HTTPException(409, detail='盲测单已有最终结论，不能继续交卷')

    used_slots = {row['slot'] for row in existing_rows}
    if requested_slot:
        slot = requested_slot
        if slot in used_slots:
            occupied = next(row for row in existing_rows if row['slot'] == slot)
            if _same_measurements(occupied, data):
                return _idempotent_response(conn, occupied['code'], user, measurer, data)
            raise HTTPException(409, detail=f'第 {slot} 份读数已经交卷')
    else:
        # An atomic counter makes two simultaneous first submissions take
        # slots 1 and 2 even on databases where SELECT ... FOR UPDATE is
        # accepted but does not fully serialize the initial read.
        conn.execute(blind_tests.update().where(blind_tests.c.code == sheet_code).values(
            slot_counter=blind_tests.c.slot_counter + 1,
            updated_at=now(),
        ))
        sheet = table_get(conn, sheet_code, lock=True)
        slot = int(sheet['slot_counter'])
        existing_rows = readings_of(conn, sheet_code, lock=True)
        used_slots = {row['slot'] for row in existing_rows}

    if slot > 3:
        raise HTTPException(409, detail='每张盲测单最多三份读数')
    current_status = sheet['status']
    if slot == 3 and current_status != 'different_clusters':
        raise HTTPException(409, detail='前两份读数不同簇时才能请第三人盲测')
    if slot in (1, 2) and slot in used_slots:
        raise HTTPException(409, detail=f'第 {slot} 位测量人已经交卷')
    if requested_slot == 2 and 1 not in used_slots:
        raise HTTPException(409, detail='请先开立第一份盲测读数')
    if requested_slot and slot > int(sheet.get('slot_counter') or 0):
        conn.execute(blind_tests.update().where(blind_tests.c.code == sheet_code).values(
            slot_counter=slot))

    depth = number_value(data, 'depth')
    width = number_value(data, 'width')
    lines = number_value(data, 'lines', integer=True)
    reading_code = supplied_code or new_code('CK-BLIND')
    need(len(reading_code) <= 64, '读数编号过长')
    if conn.execute(select(crease_samples.c.code).where(crease_samples.c.code == reading_code)).first():
        raise HTTPException(409, detail='读数编号已存在，请使用原编号重试')

    timestamp = now()
    sample_values = {
        'code': reading_code,
        'flag': sheet['flag'],
        'depth': depth,
        'width': width,
        'lines': lines,
        'signed': False,
        'blind_sheet': sheet_code,
        'blind_round': slot,
        'measurer': measurer,
        'idempotency_key': idempotency_key,
    }
    try:
        with conn.begin_nested():
            conn.execute(crease_samples.insert().values(**sample_values))
            conn.execute(blind_readings.insert().values(
                code=reading_code,
                sheet=sheet_code,
                slot=slot,
                principal=user.get('sub') if user else None,
                measurer=measurer,
                idempotency_key=idempotency_key,
                created_at=timestamp,
            ))
    except IntegrityError:
        # Concurrent identical retries can race past the pre-read.  The unique
        # constraints still guarantee one reading; return the winner.
        previous = None
        if idempotency_key:
            previous = conn.execute(select(blind_readings).where(
                blind_readings.c.idempotency_key == idempotency_key
            )).mappings().first()
        if previous is None:
            previous = reading_row(conn, reading_code)
        if previous is None and measurer:
            previous = conn.execute(select(blind_readings).where(
                blind_readings.c.sheet == sheet_code,
                blind_readings.c.measurer == measurer,
            )).mappings().first()
        if previous is not None:
            return _idempotent_response(conn, previous['code'], user, measurer, data)
        raise HTTPException(409, detail='交卷冲突，请刷新后使用原重试号查询')

    sample_slot_column = {1: 'first_sample', 2: 'second_sample', 3: 'third_sample'}.get(slot)
    if sample_slot_column:
        conn.execute(blind_tests.update().where(blind_tests.c.code == sheet_code).values(
            **{sample_slot_column: reading_code}
        ))

    if slot == 1:
        conn.execute(blind_tests.update().where(blind_tests.c.code == sheet_code).values(
            status='awaiting_second', state='awaiting_second', updated_at=timestamp))
    elif slot == 2:
        sheet = ensure_initial_clusters(conn, table_get(conn, sheet_code, lock=True), user)
    elif slot == 3:
        sheet = apply_third_reading(conn, sheet_code, reading_code)

    response = _idempotent_response(conn, reading_code, user, measurer, data)
    return response


def compute_blind_test(conn, user, data=None, path_code=None):
    data = as_dict(data or {})
    sheet_code = resolve_sheet_code(conn, data, path_code)
    if not sheet_code:
        raise HTTPException(422, detail='缺少盲测单号')
    sheet = table_get(conn, sheet_code, lock=True)
    if len(readings_of(conn, sheet_code, lock=True)) >= 2 and not sheet.get('cluster_plan'):
        sheet = ensure_initial_clusters(conn, sheet, user)
    return sheet_view(conn, table_get(conn, sheet_code), user,
                      text_value(data, 'measurer', 'reader'))


def request_third_reading(conn, user, data=None, path_code=None):
    data = as_dict(data or {})
    view = compute_blind_test(conn, user, data, path_code)
    if view['status'] != 'different_clusters':
        raise HTTPException(409, detail='只有两份读数不同簇时才需要第三人盲测')
    return view


def apply_third_reading(conn, sheet_code, third_code):
    sheet = table_get(conn, sheet_code, lock=True)
    need(bool(sheet.get('cluster_plan')), '原始折态簇尚未拟合')
    third = reading_row(conn, third_code, lock=True)
    third_sample = get(conn, crease_samples, third_code)
    cluster = learning.assign_cluster(sheet['cluster_plan'], third_sample)
    conn.execute(blind_readings.update().where(blind_readings.c.code == third_code)
                 .values(cluster_id=cluster))
    conn.execute(crease_samples.update().where(crease_samples.c.code == third_code)
                 .values(cluster_id=cluster))

    first_two = conn.execute(select(blind_readings).where(
        blind_readings.c.sheet == sheet_code,
        blind_readings.c.slot.in_((1, 2))
    ).order_by(blind_readings.c.slot)).mappings().all()
    matches = [row for row in first_two if row['cluster_id'] == cluster]
    timestamp = now()
    if len(matches) == 1:
        eligible = matches[0]['code']
        status = 'third_matched'
        decision = None
    else:
        # The first two are known to be in different clusters, so zero match
        # means all three clusters differ.
        eligible = None
        status = 'returned'
        decision = 'returned'

    conn.execute(blind_tests.update().where(blind_tests.c.code == sheet_code).values(
        status=status,
        state=status,
        eligible_sample=eligible,
        decision=decision,
        decision_note='三份读数落在不同折态簇' if status == 'returned' else None,
        updated_at=timestamp,
    ))
    return table_get(conn, sheet_code, lock=True)


def _slot_from_value(value):
    if isinstance(value, bool):
        return None
    if isinstance(value, int) and value in (1, 2, 3):
        return value
    if isinstance(value, str):
        text = value.strip().lower()
        if text in ('1', 'first', 'one', '甲'):
            return 1
        if text in ('2', 'second', 'two', '乙'):
            return 2
        if text in ('3', 'third', 'three', '丙'):
            return 3
    return None


def sign_reading(conn, user, data, path_code=None):
    data = as_dict(data)
    sheet_code = resolve_sheet_code(conn, data, path_code)
    sample_code = text_value(
        data, 'sample', 'reading', 'sample_code', 'reading_code', 'code',
        'choice', 'chosen', 'selected', 'selected_sample', 'chosen_sample',
        'signed_sample', 'verified_sample', 'which', 'slot', 'index',
    )
    if not sample_code:
        raise HTTPException(422, detail='缺少待签认读数编号')

    linked = reading_row(conn, sample_code)
    if linked and not sheet_code:
        sheet_code = linked['sheet']
    if not sheet_code:
        # Preserve the ordinary crease sample workflow.
        row = get(conn, crease_samples, sample_code, lock=True)
        get(conn, flag_archive, row['flag'])
        return update(conn, crease_samples, sample_code, signed=True)

    sheet = table_get(conn, sheet_code, lock=True)
    linked = reading_row(conn, sample_code, lock=True) if sample_code else None
    if not linked:
        slot = _slot_from_value(first_value(
            data, 'slot', 'which', 'index', 'order', 'choice', 'chosen', 'selected'
        )) or _slot_from_value(sample_code)
        if slot:
            slot_row = conn.execute(select(blind_readings).where(
                blind_readings.c.sheet == sheet_code,
                blind_readings.c.slot == slot,
            ).with_for_update()).mappings().first()
            if slot_row:
                linked = dict(slot_row)
                sample_code = linked['code']
    if not linked or linked['sheet'] != sheet_code:
        raise HTTPException(409, detail='该样条不属于这张盲测单')

    if sheet['status'] == 'signed':
        if sheet.get('selected_sample') == sample_code:
            return _sign_response(conn, sheet_code, sample_code, user)
        raise HTTPException(409, detail='盲测单已签认其他读数')
    if sheet['status'] == 'returned':
        raise HTTPException(409, detail='三份读数各异，盲测单已退回，不能签认')
    if sheet['status'] == 'same_cluster':
        need(linked['slot'] in (1, 2), '同簇的两份初测读数中择一签认')
    elif sheet['status'] == 'third_matched':
        need(linked['slot'] in (1, 2), '第三份仅作盲测仲裁，不能替代初测读数签认')
        need(sheet.get('eligible_sample') == sample_code, '只能签认与第三份同簇的初测读数')
    else:
        raise HTTPException(409, detail='当前盲测单尚未达到可签认状态')

    row = get(conn, crease_samples, sample_code, lock=True)
    get(conn, flag_archive, row['flag'])
    update(conn, crease_samples, sample_code, signed=True)
    conn.execute(blind_tests.update().where(blind_tests.c.code == sheet_code).values(
        status='signed',
        state='signed',
        selected_sample=sample_code,
        eligible_sample=sample_code,
        decision='signed',
        decision_note=None,
        updated_at=now(),
    ))
    return _sign_response(conn, sheet_code, sample_code, user)


def _sign_response(conn, sheet_code, sample_code, user):
    sample = dict(get(conn, crease_samples, sample_code))
    sheet = sheet_view(conn, table_get(conn, sheet_code), user)
    return {**sample, 'sheet': sheet, 'blind_test': sheet, 'ticket': sheet,
            'status': 'signed'}


def return_blind_test(conn, user, data, path_code=None):
    data = as_dict(data)
    sheet_code = resolve_sheet_code(conn, data, path_code)
    if not sheet_code:
        raise HTTPException(422, detail='缺少盲测单号')
    sheet = table_get(conn, sheet_code, lock=True)
    if sheet['status'] == 'signed':
        raise HTTPException(409, detail='已签认的盲测单不能退回')
    if sheet['status'] != 'returned':
        raise HTTPException(409, detail='只有三份读数落在不同折态簇时才能退回')
    note = text_value(data, 'note', 'reason', 'detail')
    if note and sheet.get('decision_note') != note:
        conn.execute(blind_tests.update().where(blind_tests.c.code == sheet_code).values(
            decision_note=note, updated_at=now()))
    view = sheet_view(conn, table_get(conn, sheet_code), user)
    return {'code': sheet_code, 'status': 'returned', 'sheet': view, 'blind_test': view}


def list_crease_samples_for_user(conn, user, as_measurer=None):
    rows = scan(conn, crease_samples)
    if user.get('role') == 'reviewer':
        return rows
    links = {
        row['code']: row for row in conn.execute(select(blind_readings)).mappings()
    }
    principal = user.get('sub')
    if principal and principal.endswith('@demo.test'):
        principal = None
    for row in rows:
        link = links.get(row['code'])
        if link and not row['signed']:
            is_owner = (principal and link.get('principal') == principal) or (
                as_measurer and link.get('measurer') == as_measurer
            )
            if not is_owner:
                for key in READING_FIELDS:
                    row[key] = None
                row['blinded'] = True
    return rows


# Descriptive aliases for direct service imports under likely domain names.
create_blind_test = open_blind_test
create_blind_review = open_blind_test
open_blind_review = open_blind_test
submit_blind_reading = submit_reading
record_blind_reading = submit_reading
verify_blind_reading = sign_reading
choose_blind_reading = sign_reading
sign_blind_reading = sign_reading
reject_blind_test = return_blind_test
return_blind_review = return_blind_test
