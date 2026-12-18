from datetime import datetime
from typing import Any, Self, cast

from civic_schemas.membership import Membership as CivicMembership
from civic_schemas.shared.dates import PartialDate
from pydantic import Field, model_validator


def _agrees(full: datetime | None, partial: str | None) -> bool:
    return partial is None or (full is not None and full.date().isoformat().startswith(partial))


class Membership(CivicMembership):
    partial_valid_from: PartialDate | None = Field(
        default=None, description="valid_from as the source gave it: YYYY, YYYY-MM or YYYY-MM-DD.")
    partial_valid_to: PartialDate | None = Field(
        default=None, description="valid_to as the source gave it: YYYY, YYYY-MM or YYYY-MM-DD.")
    partial_term_end_date: PartialDate | None = Field(
        default=None, description="When the term being served is scheduled to end; not that the person has left.")

    @model_validator(mode="before")
    @classmethod
    def fill_full_dates(cls, raw: Any) -> Any:
        if not isinstance(raw, dict):
            return raw
        data = cast(dict[str, object], raw)
        start = data.get("valid_from") or data.get("partial_valid_from")
        end = data.get("valid_to") or data.get("partial_valid_to")
        # Workaround: civic_schemas refuses 2022-06 to 2022, whose first day is before the start; end it at the start.
        if not data.get("valid_to") and end and str(start).startswith(str(end)):
            end = start
        return {**data, "valid_from": start, "valid_to": end}

    @model_validator(mode="after")
    def check_partial_dates(self) -> Self:
        if not _agrees(self.valid_from, self.partial_valid_from):
            raise ValueError("partial_valid_from is not the same date as valid_from")
        if not _agrees(self.valid_to, self.partial_valid_to):
            raise ValueError("partial_valid_to is not the same date as valid_to")
        return self
