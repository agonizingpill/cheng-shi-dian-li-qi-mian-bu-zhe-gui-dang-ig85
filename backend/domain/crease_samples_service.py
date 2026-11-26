from core.records import get, insert, need, update
from domain import blind_tests_service
from domain.crease_samples_model import crease_samples
from domain.flag_archive_model import flag_archive


def _data_dict(data):
    if hasattr(data, 'model_dump'):
        return data.model_dump(exclude_none=True)
    return dict(data)


def _blind_sheet_key(payload):
    for key in (
        'sheet', 'sheet_code', 'ticket', 'order', 'blind_test', 'blind_review',
        'blind_sheet', 'review', 'group', 'pair', 'batch',
    ):
        if payload.get(key):
            return payload[key]
    return None


def capture_crease(conn, user, data):
    payload = _data_dict(data)
    sheet_key = _blind_sheet_key(payload)
    if sheet_key:
        payload.setdefault('sheet', sheet_key)
        return blind_tests_service.submit_reading(conn, user, payload)

    asset = get(conn, flag_archive, payload['flag'], lock=True)
    need(not asset['displayed'], '旗面仍在仪典现场')
    need(0 < payload['depth'] <= 20 and 0 < payload['width'] <= 100 and 1 <= payload['lines'] <= 20,
         '折痕读数越界')
    ordinary = {key: payload[key] for key in ('code', 'flag', 'depth', 'width', 'lines')}
    return insert(conn, crease_samples, **ordinary, signed=False)


def list_crease_samples(conn, user, measurer=None):
    return blind_tests_service.list_crease_samples_for_user(conn, user, measurer)


def verify_crease(conn, user, data):
    payload = _data_dict(data)
    sample_code = payload.get('sample') or payload.get('code')
    linked = blind_tests_service.reading_row(conn, sample_code)
    if linked or _blind_sheet_key(payload):
        payload.setdefault('sample', sample_code)
        return blind_tests_service.sign_reading(conn, user, payload)

    row = get(conn, crease_samples, sample_code, lock=True)
    need(not get(conn, flag_archive, row['flag'])['displayed'], '旗面仍在仪典现场')
    return update(conn, crease_samples, sample_code, signed=True)
