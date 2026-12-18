from civic_schemas.membership import Membership as CivicMembership
from civic_schemas.shared.dates import PartialDate
from pydantic import Field


class Membership(CivicMembership):
    partial_term_start_date: PartialDate | None = Field(
        default=None, description="When the term being served began; valid_from is when the person first held the membership.")
    partial_term_end_date: PartialDate | None = Field(
        default=None, description="When the term being served is scheduled to end; not that the person has left.")
