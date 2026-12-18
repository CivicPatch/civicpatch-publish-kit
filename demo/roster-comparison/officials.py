from collections.abc import Iterable
from datetime import datetime
from uuid import UUID

from civic_schemas.person import Person
from civic_schemas.post import Post, PostClassificationEnum
from civic_schemas.shared.review import Review
from civic_schemas.shared.source import Source

import labels
from model import Field, Held, Official, Publisher, Vacancy, Value
from publishers.rosters import Roster

HIGH = "HIGH"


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


def _date(as_given: str | None, full: datetime | None = None) -> list[Value]:
    return [Value(as_given)] if as_given else _day(full)


def confidence_of(held: Held) -> str:
    extra = (held.membership.metadata.model_extra or {}) if held.membership.metadata else {}
    return str(extra.get("confidence", ""))


def citations(official: Official) -> list[Source]:
    sourced = [*(held.membership.sourcing for held in official.held), official.person.sourcing]
    return [source for sourcing in sourced for source in sourcing.sources.values()]


def _cited(source: Source) -> Value:
    read = f"read {source.retrieval_date.date().isoformat()}" if source.retrieval_date else ""
    said = ", ".join(part for part in (source.source_name, source.source_description) if part)
    return Value(said, str(source.source_url or ""), _word(source.source_type), read)


def _word(collected: object) -> str:
    return str(getattr(collected, "value", collected) or "")


def _checks(official: Official) -> list[Review]:
    reviewed = [official.person.reviews, *(held.membership.reviews for held in official.held)]
    return [review for reviews in reviewed for review in reviews if review.reviewer or review.reviewer_type]


def _checked(review: Review) -> Value:
    said = ", ".join(part for part in (review.field, review.description or review.code) if part)
    day = review.created_at.date().isoformat() if review.created_at else ""
    return Value(review.reviewer or "not named", str(review.url or ""), _word(review.reviewer_type),
                 " ".join(part for part in (day, said) if part))


def values(field: Field, person: Person, held: tuple[Held, ...]) -> tuple[Value, ...]:
    official, found = Official(person, held), list[Value]()
    match field:
        case "email":
            found = [Value(d.value) for d in person.contact_details if d.type == "email"]
        case "phone":
            found = [Value(d.value) for d in person.contact_details if d.type in ("voice", "cell", "text")]
        case "link":
            found = [Value(str(link.url), str(link.url)) for link in person.links]
        case "image":
            found = [Value(str(person.image.url), str(person.image.url))] if person.image else []
        case "start":
            found = [v for h in held for v in _date(h.membership.partial_valid_from, h.membership.valid_from)]
        case "term end":
            found = [v for h in held for v in _date(h.membership.partial_term_end_date)]
        case "left":
            found = [v for h in held for v in _date(h.membership.partial_valid_to, h.membership.valid_to)]
        case "confidence":
            found = [Value(said) for h in held if (said := confidence_of(h))]
        case "record changed":
            found = [v for moment in (person.updated_at, *(h.membership.updated_at for h in held)) for v in _day(moment)]
        case "verified":
            found = [v for h in held for v in _day(h.membership.accurate_asof)]
        case "checked by":
            found = [_checked(review) for review in _checks(official)]
        case "sources":
            found = [_cited(source) for source in citations(official)]
    return _distinct(found)


def vacancies(publisher: Publisher, rosters: list[Roster]) -> list[Vacancy]:
    return [Vacancy(publisher, post.label, roster.organization.name, empty)
            for roster in rosters for post in roster.organization.posts
            if (empty := (post.maximum_memberships or 1) - sum(m.post_id == post.id for m in roster.memberships)) > 0]
