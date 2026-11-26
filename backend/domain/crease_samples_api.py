from fastapi import APIRouter, Depends, Header, Query

from core.auth import actor, allow
from core.audit import record
from core.db import transaction
from domain import crease_samples_service as service
from domain.crease_samples_schemas import CaptureCrease, VerifyCrease

router = APIRouter()

@router.get('/crease_samples')
def list_crease_samples(user=Depends(actor), measurer: str | None = Query(default=None),
                        reader: str | None = Query(default=None)):
    with transaction() as conn:
        return service.list_crease_samples(conn, user, measurer or reader)


@router.post('/crease_samples/capture-crease')
@router.post('/crease_samples')
def capture_crease(
    data: CaptureCrease,
    user=Depends(actor),
    idempotency_key: str | None = Header(default=None, alias='Idempotency-Key'),
    x_idempotency_key: str | None = Header(default=None),
):
    allow(user, ('operator', 'reviewer'))
    header_key = idempotency_key or x_idempotency_key
    if header_key and not data.idempotency_key:
        data.idempotency_key = header_key
    with transaction() as conn:
        output = service.capture_crease(conn, user, data)
        record(conn, user, 'crease_samples.capture_crease')
        return output


@router.post('/crease_samples/verify-crease')
def verify_crease(data: VerifyCrease, user=Depends(actor)):
    allow(user, ('reviewer',))
    with transaction() as conn:
        output = service.verify_crease(conn, user, data)
        record(conn, user, 'crease_samples.verify_crease')
        return output
