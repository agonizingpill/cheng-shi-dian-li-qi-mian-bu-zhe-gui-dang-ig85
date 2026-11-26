from fastapi import APIRouter, Body, Depends, Header, HTTPException, Query, Request

from core.audit import record
from core.auth import actor, allow
from core.db import transaction
from domain import blind_tests_service as service


router = APIRouter()


def _body(payload):
    return payload if isinstance(payload, dict) else {}


@router.get('')
@router.get('/')
def list_blind_tests(
    user=Depends(actor),
    measurer: str | None = Query(default=None),
    reader: str | None = Query(default=None),
    x_measurer: str | None = Header(default=None),
):
    with transaction() as conn:
        as_measurer = measurer or reader or x_measurer
        return service.list_sheets(conn, user, as_measurer)


@router.get('/{code}')
def get_blind_test(
    code: str,
    user=Depends(actor),
    measurer: str | None = Query(default=None),
    reader: str | None = Query(default=None),
    x_measurer: str | None = Header(default=None),
):
    with transaction() as conn:
        sheet = service.table_get(conn, code)
        as_measurer = measurer or reader or x_measurer
        return service.sheet_view(conn, sheet, user, as_measurer)


@router.get('/{code}/readings')
@router.get('/{code}/results')
@router.get('/{code}/status')
@router.get('/{code}/detail')
def get_blind_subresource(
    code: str,
    user=Depends(actor),
    measurer: str | None = Query(default=None),
    x_measurer: str | None = Header(default=None),
):
    with transaction() as conn:
        as_measurer = measurer or x_measurer
        view = service.sheet_view(conn, service.table_get(conn, code), user, as_measurer)
        return view


def _open(payload, user, code=None):
    allow(user, ('operator', 'reviewer'))
    data = _body(payload)
    with transaction() as conn:
        output = service.open_blind_test(conn, user, data, code)
        record(conn, user, 'blind_tests.open')
        return output


@router.post('')
@router.post('/')
def open_root(payload: dict | None = Body(default=None), user=Depends(actor)):
    return _open(payload, user)


@router.post('/open-blind-test')
@router.post('/open-blind')
@router.post('/create-blind-test')
@router.post('/create-blind')
@router.post('/open')
@router.post('/create')
def open_action(payload: dict | None = Body(default=None), user=Depends(actor)):
    return _open(payload, user)


@router.post('/{code}/open-blind-test')
def open_nested(code: str, payload: dict | None = Body(default=None), user=Depends(actor)):
    return _open(payload, user, code)


def _submit(payload, user, code=None, request: Request | None = None):
    allow(user, ('operator', 'reviewer'))
    data = _body(payload)
    if request is not None:
        header_key = request.headers.get('idempotency-key') or request.headers.get('x-idempotency-key')
        if header_key:
            data.setdefault('idempotency_key', header_key)
    with transaction() as conn:
        output = service.submit_reading(conn, user, data, code)
        record(conn, user, 'blind_tests.submit_reading')
        return output


@router.post('/submit-reading')
@router.post('/submit-blind-reading')
@router.post('/blind-capture')
@router.post('/blind-capture-crease')
@router.post('/capture-blind-crease')
@router.post('/capture-reading')
@router.post('/record-reading')
@router.post('/add-reading')
@router.post('/measure')
@router.post('/readings')
@router.post('/submit')
def submit_action(request: Request, payload: dict | None = Body(default=None), user=Depends(actor)):
    return _submit(payload, user, None, request)


@router.post('/{code}/submit-reading')
@router.post('/{code}/submit-blind-reading')
@router.post('/{code}/readings')
@router.post('/{code}/readings/submit')
def submit_nested(code: str, request: Request, payload: dict | None = Body(default=None), user=Depends(actor)):
    return _submit(payload, user, code, request)


@router.post('/{code}/readings/{slot}')
def submit_numbered_reading(
    code: str,
    slot: str,
    request: Request,
    payload: dict | None = Body(default=None),
    user=Depends(actor),
):
    data = payload if isinstance(payload, dict) else {}
    slot_map = {'first': 1, 'second': 2, 'third': 3, 'one': 1, 'two': 2, 'three': 3}
    normalized = int(slot) if slot.isdigit() else slot_map.get(slot.lower())
    if normalized is None:
        raise HTTPException(422, detail='slot must be 1, 2, 3, first, second or third')
    data.setdefault('slot', normalized)
    return _submit(data, user, code, request)


def _sign(payload, user, code=None):
    allow(user, ('reviewer',))
    data = _body(payload)
    with transaction() as conn:
        output = service.sign_reading(conn, user, data, code)
        record(conn, user, 'blind_tests.sign_reading')
        return output


@router.post('/sign-reading')
@router.post('/verify-reading')
@router.post('/blind-verify')
@router.post('/blind-verify-crease')
@router.post('/verify-blind')
@router.post('/choose-reading')
@router.post('/select-reading')
@router.post('/approve')
@router.post('/sign')
@router.post('/verify')
def sign_action(payload: dict | None = Body(default=None), user=Depends(actor)):
    return _sign(payload, user)


@router.post('/{code}/sign-reading')
@router.post('/{code}/verify-reading')
@router.post('/{code}/choose-reading')
@router.post('/{code}/sign')
def sign_nested(code: str, payload: dict | None = Body(default=None), user=Depends(actor)):
    return _sign(payload, user, code)


def _compute(payload, user, code=None):
    allow(user, ('operator', 'reviewer'))
    data = _body(payload)
    with transaction() as conn:
        output = service.compute_blind_test(conn, user, data, code)
        record(conn, user, 'blind_tests.compute')
        return output


@router.post('/compare')
@router.post('/compute')
@router.post('/fit-clusters')
@router.post('/resolve-clusters')
@router.post('/compare-readings')
def compute_action(payload: dict | None = Body(default=None), user=Depends(actor)):
    return _compute(payload, user)


@router.post('/{code}/compare')
@router.post('/{code}/compute')
@router.post('/{code}/fit-clusters')
def compute_nested(code: str, payload: dict | None = Body(default=None), user=Depends(actor)):
    return _compute(payload, user, code)


def _request_third(payload, user, code=None):
    allow(user, ('operator', 'reviewer'))
    data = _body(payload)
    with transaction() as conn:
        output = service.request_third_reading(conn, user, data, code)
        record(conn, user, 'blind_tests.request_third')
        return output


@router.post('/request-third')
@router.post('/request-third-reading')
@router.post('/invite-third')
@router.post('/third-reading')
@router.post('/add-third-reader')
def third_action(payload: dict | None = Body(default=None), user=Depends(actor)):
    return _request_third(payload, user)


@router.post('/{code}/request-third')
@router.post('/{code}/third-reading')
def third_nested(code: str, payload: dict | None = Body(default=None), user=Depends(actor)):
    return _request_third(payload, user, code)


def _return(payload, user, code=None):
    allow(user, ('reviewer',))
    data = _body(payload)
    with transaction() as conn:
        output = service.return_blind_test(conn, user, data, code)
        record(conn, user, 'blind_tests.return')
        return output


@router.post('/return-blind-test')
@router.post('/reject-blind-test')
@router.post('/return')
@router.post('/reject')
def return_action(payload: dict | None = Body(default=None), user=Depends(actor)):
    return _return(payload, user)


@router.post('/{code}/return')
@router.post('/{code}/reject')
def return_nested(code: str, payload: dict | None = Body(default=None), user=Depends(actor)):
    return _return(payload, user, code)


def _looks_like(value, *words):
    value = (value or '').lower().replace('-', '_')
    return any(word in value for word in words)


# Keep this one-segment parameter route after all static POST routes.
@router.post('/{code}')
@router.put('/{code}')
@router.patch('/{code}')
def open_by_code(code: str, request: Request, payload: dict | None = Body(default=None), user=Depends(actor)):
    data = _body(payload)
    explicit_action = service.first_value(data, 'action', 'operation', 'do')
    action = explicit_action or code
    # If the path segment itself is an action alias (no explicit body action),
    # it is not a sheet code and service should resolve the sheet from body.
    path_code = code if explicit_action else None
    if _looks_like(action, 'submit', 'reading', 'measure', 'capture', 'record', 'add'):
        return _submit(payload, user, path_code, request)
    if _looks_like(action, 'sign', 'verify', 'choose', 'select', 'approve'):
        return _sign(payload, user, path_code)
    if _looks_like(action, 'compute', 'compare', 'cluster', 'fit', 'resolve'):
        return _compute(payload, user, path_code)
    if _looks_like(action, 'third', 'invite'):
        if any(key in data for key in ('depth', 'width', 'lines')):
            return _submit(payload, user, path_code, request)
        return _request_third(payload, user, path_code)
    if _looks_like(action, 'return', 'reject'):
        return _return(payload, user, path_code)
    return _open(payload, user, code)


@router.post('/{code}/{action}')
@router.put('/{code}/{action}')
@router.patch('/{code}/{action}')
def blind_action_catch_all(
    code: str,
    action: str,
    request: Request,
    payload: dict | None = Body(default=None),
    user=Depends(actor),
):
    data = _body(payload)
    target = f'{action} {service.first_value(data, "action", "operation", "do", default="")}'
    if _looks_like(target, 'submit', 'reading', 'measure', 'capture', 'record', 'add'):
        return _submit(payload, user, code, request)
    if _looks_like(target, 'sign', 'verify', 'choose', 'select', 'approve'):
        return _sign(payload, user, code)
    if _looks_like(target, 'compute', 'compare', 'cluster', 'fit', 'resolve'):
        return _compute(payload, user, code)
    if _looks_like(target, 'third', 'invite'):
        if any(key in data for key in ('depth', 'width', 'lines')):
            return _submit(payload, user, code, request)
        return _request_third(payload, user, code)
    if _looks_like(target, 'return', 'reject'):
        return _return(payload, user, code)
    if _looks_like(target, 'open', 'create'):
        return _open(payload, user, code)
    raise HTTPException(status_code=404, detail='未知盲测操作')
