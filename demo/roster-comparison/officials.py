from collections.abc import Iterable
from datetime import datetime
from uuid import UUID

from civic_schemas.person import Person
from civic_schemas.post import Post, PostClassificationEnum
from civic_schemas.shared.review import Review
from civic_schemas.shared.source import Source

import labels
from model import Field, Held, Official, Publisher, Vacancy, Value
from publishers.membership import Membership
from publishers.rosters import Roster


def officials(rosters: list[Roster]) -> list[Official]:
    people: dict[UUID | None, Person] = {}
    held: dict[UUID | None, list[Held]] = {}
    for roster in rosters:
        posts = {post.id: post for post in roster.organization.posts}
        people |= {p.id: p for p in roster.people if p.id not in people}
        for m in roster.memberships:
            held.setdefault(m.person_id, []).append(
                Held(m, roster.organization, posts.get(m.post_id) if m.post_id else None))
    return [Official(person, tuple(held.get(key, []))) for key, person in people.items()]


def label_of(held: Held) -> str:
    return held.membership.label or (held.post.label if held.post else "") or held.membership.role or ""


def title_of(held: Held) -> str:
    return labels.title(label_of(held))


def _division_words(division_id: str) -> str:
    kind, _, value = division_id.rsplit("/", 1)[-1].partition(":")
    return f"{kind.split('_')[-1].title()} {value}" if value else ""


def district_of(held: Held) -> str:
    said = labels.district(held.membership.label or "")
    if said or held.post is None:
        return said
    return labels.district(held.post.label) or _division_words(str(held.post.division_id or ""))


def at_large(post: Post | None) -> bool:
    return post is not None and not post.concurrent and post.classification is PostClassificationEnum.AT_LARGE


def districts(official: Official) -> tuple[Value, ...]:
    return _distinct(Value(named) for held in official.held if (named := district_of(held)))


def _distinct(values: Iterable[Value]) -> tuple[Value, ...]:
    return tuple(dict.fromkeys(values))


def _day(moment: datetime | None) -> list[Value]:
    return [Value(moment.date().isoformat())] if moment else []


def _as_given(partial: str | None) -> list[Value]:
    return [Value(partial)] if partial else []


def _cited(source: Source) -> Value:
    read = f"read {source.retrieval_date.date().isoformat()}" if source.retrieval_date else ""
    said = ", ".join(part for part in (source.source_name, source.source_description) if part)
    return Value(said, str(source.source_url or ""), _word(source.source_type), read)


def _word(collected: object) -> str:
    return str(getattr(collected, "value", collected) or "")


def _checked(review: Review) -> Value:
    said = ", ".join(part for part in (review.field, review.description or review.code) if part)
    day = review.created_at.date().isoformat() if review.created_at else ""
    return Value(review.reviewer or "not named", str(review.url or ""), _word(review.reviewer_type),
                 " ".join(part for part in (day, said) if part))


def _reviews(record: Person | Membership) -> list[Value]:
    return [_checked(review) for review in record.reviews if review.reviewer or review.reviewer_type]


def _sources(record: Person | Membership) -> list[Value]:
    return [_cited(source) for source in record.sourcing.sources.values()]


def person_values(field: Field, person: Person) -> list[Value]:
    match field:
        case "Person.contact_details: email":
            return [Value(d.value) for d in person.contact_details if d.type == "email"]
        case "Person.contact_details: voice":
            return [Value(d.value) for d in person.contact_details if d.type == "voice"]
        case "Person.links":
            return [Value(str(link.url), str(link.url)) for link in person.links]
        case "Person.image":
            return [Value(str(person.image.url), str(person.image.url))] if person.image else []
        case "Person.updated_at":
            return _day(person.updated_at)
        case "Person.reviews":
            return _reviews(person)
        case "Person.sourcing":
            return _sources(person)
        case _:
            return []


def membership_values(field: Field, membership: Membership) -> list[Value]:
    match field:
        case "Membership.valid_from":
            return _day(membership.valid_from)
        case "Membership.valid_to":
            return _day(membership.valid_to)
        case "Membership.partial_term_start_date":
            return _as_given(membership.partial_term_start_date)
        case "Membership.partial_term_end_date":
            return _as_given(membership.partial_term_end_date)
        case "Membership.updated_at":
            return _day(membership.updated_at)
        case "Membership.accurate_asof":
            return _day(membership.accurate_asof)
        case "Membership.reviews":
            return _reviews(membership)
        case "Membership.sourcing":
            return _sources(membership)
        case _:
            return []


def values(field: Field, person: Person, held: tuple[Held, ...]) -> tuple[Value, ...]:
    return _distinct([*person_values(field, person), *(v for h in held for v in membership_values(field, h.membership))])


def vacancies(publisher: Publisher, rosters: list[Roster]) -> list[Vacancy]:
    return [Vacancy(publisher, post.label, roster.organization.name, empty)
            for roster in rosters for post in roster.organization.posts
            if (empty := (post.maximum_memberships or 1) - sum(m.post_id == post.id for m in roster.memberships)) > 0]
