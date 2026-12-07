"""The update format, as civicpatch's publisher guide defines it, and the feed's Data Package."""

from datetime import date
from typing import Annotated, Literal

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, TypeAdapter, model_validator

SPECVERSION: Literal["1.0"] = "1.0"
DATASCHEMA_V1: Literal["https://civicpatch.org/schemas/updates/v1.json"] = (
    "https://civicpatch.org/schemas/updates/v1.json"
)
ORGANIZATION_ROSTER: Literal["org.civicpatch.organization_roster"] = "org.civicpatch.organization_roster"
PEOPLE_CHANGES: Literal["org.civicpatch.people_changes"] = "org.civicpatch.people_changes"
UPDATES_RESOURCE: Literal["updates"] = "updates"
JSONL: Literal["jsonl"] = "jsonl"
OCD_JURISDICTION_PATTERN = r"^ocd-jurisdiction/"

AgentType = Literal["human", "bot"]
HUMAN: AgentType = "human"
BOT: AgentType = "bot"


class Record(BaseModel):
    # Unknown fields are kept so each side can apply its own rule: the SDK refuses them, civicpatch reports them.
    model_config = ConfigDict(frozen=True, extra="allow")

    name: str = Field(min_length=1)
    label: str = Field(min_length=1)
    source_url: str = Field(min_length=1)
    organization_label: str | None = None
    phone: str | None = None
    email: str | None = None
    url: str | None = None
    image: str | None = None
    start_date: date | None = None
    end_date: date | None = None
    other_names: tuple[str, ...] = ()


def unknown_fields(record: Record) -> tuple[str, ...]:
    return tuple(sorted(record.model_extra or {}))


class Agent(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    type: AgentType = BOT
    id: str | None = None
    name: str | None = None
    model: str | None = None

    @model_validator(mode="after")
    def _fields_match_type(self) -> "Agent":
        if self.type == BOT and (self.id is not None or self.name is not None):
            raise ValueError("id and name are only for a human agent")
        if self.type == HUMAN and self.model is not None:
            raise ValueError("model is only for a bot agent")
        return self


class RosterData(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    organization_label: str = Field(min_length=1)
    agent: Agent | None = None
    records: tuple[Record, ...]

    @model_validator(mode="after")
    def _organization_named_once(self) -> "RosterData":
        if any(record.organization_label is not None for record in self.records):
            raise ValueError("a roster names its organization once, in data.organization_label, not in its records")
        return self


class PeopleChangesData(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    agent: Agent | None = None
    records: tuple[Record, ...] = Field(min_length=1)


class _Envelope(BaseModel):
    # CloudEvents allows extension attributes on the envelope.
    model_config = ConfigDict(frozen=True, extra="allow")

    specversion: Literal["1.0"] = SPECVERSION
    id: str = Field(min_length=1)
    source: str = Field(min_length=1)
    subject: str = Field(pattern=OCD_JURISDICTION_PATTERN)
    time: AwareDatetime
    dataschema: Literal["https://civicpatch.org/schemas/updates/v1.json"] = DATASCHEMA_V1


class OrganizationRoster(_Envelope):
    type: Literal["org.civicpatch.organization_roster"] = ORGANIZATION_ROSTER
    data: RosterData


class PeopleChanges(_Envelope):
    type: Literal["org.civicpatch.people_changes"] = PEOPLE_CHANGES
    data: PeopleChangesData


Update = Annotated[OrganizationRoster | PeopleChanges, Field(discriminator="type")]
UPDATE: TypeAdapter[OrganizationRoster | PeopleChanges] = TypeAdapter(Update)


class Contributor(BaseModel):
    model_config = ConfigDict(frozen=True, extra="allow")

    title: str = Field(min_length=1)
    email: str = Field(min_length=1)
    organization: str = Field(min_length=1)


class License(BaseModel):
    model_config = ConfigDict(frozen=True, extra="allow")

    name: str | None = None
    path: str | None = None

    @model_validator(mode="after")
    def _named_or_linked(self) -> "License":
        if self.name is None and self.path is None:
            raise ValueError("a license needs a name or a path")
        return self


class UpdatesResource(BaseModel):
    model_config = ConfigDict(frozen=True, extra="allow")

    name: Literal["updates"] = UPDATES_RESOURCE
    format: Literal["jsonl"] = JSONL
    path: tuple[str, ...] = Field(min_length=1)


class DataPackage(BaseModel):
    """Data Package v2 with the fields a civicpatch feed requires; the spec's other fields are allowed."""

    model_config = ConfigDict(frozen=True, extra="allow")

    name: str = Field(pattern=r"^[a-z0-9._-]+$")
    title: str = Field(min_length=1)
    description: str = Field(min_length=1)
    homepage: str = Field(min_length=1)
    contributors: tuple[Contributor, ...] = Field(min_length=1)
    licenses: tuple[License, ...] = ()
    resources: tuple[UpdatesResource] = Field(min_length=1, max_length=1)
