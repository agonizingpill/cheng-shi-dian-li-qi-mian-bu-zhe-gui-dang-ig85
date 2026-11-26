from typing import Annotated, Optional

from pydantic import BaseModel, ConfigDict, FiniteFloat, model_validator, StringConstraints


class CaptureCrease(BaseModel):
    model_config = ConfigDict(extra="forbid")
    code: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=160)]
    flag: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=160)]
    depth: FiniteFloat
    width: FiniteFloat
    lines: int

    # Optional blind-ticket extensions.  Ordinary capture requests omit all
    # of these and retain the original behavior.
    sheet: Optional[Annotated[str, StringConstraints(strip_whitespace=True, max_length=160)]] = None
    sheet_code: Optional[Annotated[str, StringConstraints(strip_whitespace=True, max_length=160)]] = None
    ticket: Optional[Annotated[str, StringConstraints(strip_whitespace=True, max_length=160)]] = None
    order: Optional[Annotated[str, StringConstraints(strip_whitespace=True, max_length=160)]] = None
    blind_test: Optional[Annotated[str, StringConstraints(strip_whitespace=True, max_length=160)]] = None
    blind_review: Optional[Annotated[str, StringConstraints(strip_whitespace=True, max_length=160)]] = None
    blind_sheet: Optional[Annotated[str, StringConstraints(strip_whitespace=True, max_length=160)]] = None
    review: Optional[Annotated[str, StringConstraints(strip_whitespace=True, max_length=160)]] = None
    group: Optional[Annotated[str, StringConstraints(strip_whitespace=True, max_length=160)]] = None
    pair: Optional[Annotated[str, StringConstraints(strip_whitespace=True, max_length=160)]] = None
    batch: Optional[Annotated[str, StringConstraints(strip_whitespace=True, max_length=160)]] = None
    measurer: Optional[Annotated[str, StringConstraints(strip_whitespace=True, max_length=160)]] = None
    reader: Optional[Annotated[str, StringConstraints(strip_whitespace=True, max_length=160)]] = None
    surveyor: Optional[Annotated[str, StringConstraints(strip_whitespace=True, max_length=160)]] = None
    tester: Optional[Annotated[str, StringConstraints(strip_whitespace=True, max_length=160)]] = None
    author: Optional[Annotated[str, StringConstraints(strip_whitespace=True, max_length=160)]] = None
    slot: Optional[int] = None
    round: Optional[int] = None
    idempotency_key: Optional[Annotated[str, StringConstraints(strip_whitespace=True, max_length=160)]] = None
    request_id: Optional[Annotated[str, StringConstraints(strip_whitespace=True, max_length=160)]] = None
    submission_id: Optional[Annotated[str, StringConstraints(strip_whitespace=True, max_length=160)]] = None
    retry_key: Optional[Annotated[str, StringConstraints(strip_whitespace=True, max_length=160)]] = None


class VerifyCrease(BaseModel):
    model_config = ConfigDict(extra="forbid")
    sample: Optional[Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=160)]] = None
    sheet: Optional[Annotated[str, StringConstraints(strip_whitespace=True, max_length=160)]] = None
    ticket: Optional[Annotated[str, StringConstraints(strip_whitespace=True, max_length=160)]] = None
    blind_test: Optional[Annotated[str, StringConstraints(strip_whitespace=True, max_length=160)]] = None
    blind_review: Optional[Annotated[str, StringConstraints(strip_whitespace=True, max_length=160)]] = None
    code: Optional[Annotated[str, StringConstraints(strip_whitespace=True, max_length=160)]] = None
    approve: Optional[bool] = None
    note: Optional[Annotated[str, StringConstraints(strip_whitespace=True, max_length=255)]] = None

    @model_validator(mode='after')
    def require_sample_or_code(self):
        if not (self.sample or self.code):
            raise ValueError('sample 或 code 必须提供一个')
        return self
