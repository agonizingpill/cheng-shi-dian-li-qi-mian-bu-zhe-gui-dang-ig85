from typing import Optional

from pydantic import BaseModel, ConfigDict, Field


class FlexibleModel(BaseModel):
    model_config = ConfigDict(extra='allow', populate_by_name=True)


class OpenBlindTest(FlexibleModel):
    code: Optional[str] = None
    sheet: Optional[str] = None
    flag: str
    measurer: Optional[str] = None


CreateBlindTest = OpenBlindTest
OpenBlindReview = OpenBlindTest
BlindTestCreate = OpenBlindTest
BlindReviewCreate = OpenBlindTest


class SubmitBlindReading(FlexibleModel):
    sheet: Optional[str] = None
    code: Optional[str] = None
    sample: Optional[str] = None
    measurer: Optional[str] = None
    reader: Optional[str] = None
    depth: float
    width: float
    lines: int
    slot: Optional[int] = None
    idempotency_key: Optional[str] = Field(default=None, alias='idempotencyKey')
    request_id: Optional[str] = None


SubmitReading = SubmitBlindReading
BlindReadingCreate = SubmitBlindReading
CaptureBlindReading = SubmitBlindReading


class SignBlindReading(FlexibleModel):
    sheet: Optional[str] = None
    sample: Optional[str] = None
    code: Optional[str] = None
    choice: Optional[str | int] = None
    slot: Optional[int] = None
    note: Optional[str] = None


SignReading = SignBlindReading
VerifyBlindReading = SignBlindReading
ChooseBlindReading = SignBlindReading
