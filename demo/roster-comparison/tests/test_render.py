import pytest

from compare import compare_place, statewide
from model import Unfetched, Value
from render import Links, Overview, a, detail, mark, schema_table, shown_value
from schema_table import collected, filled
from tests.test_compare import ANA, PLACE, org, person


def test_links_only_to_web_pages():
    assert a("javascript:alert(1)", "x") == ""
    assert 'href="https://x.gov/?a=1&amp;b=2"' in a("https://x.gov/?a=1&b=2", "x")


def test_image_shows_as_a_linked_thumbnail():
    html = shown_value("image", Value("https://x.gov/a.jpg", "https://x.gov/a.jpg"))
    assert html.startswith('<a href="https://x.gov/a.jpg"') and '<img class="thumb" src="https://x.gov/a.jpg"' in html
    assert shown_value("image", Value("javascript:x", "javascript:x")) == ""


def test_publisher_name_links_to_its_page_for_the_place():
    from render import PlacePages, civicpatch_page, named

    pages: PlacePages = {"civicpatch": civicpatch_page("ocd-jurisdiction/country:us/state:ca/place:davis/government")}
    assert named("civicpatch", pages) == ('<a href="https://civicpatch.org/ocd-jurisdiction/country:us/state:ca/'
                                          'place:davis/government" rel="noopener noreferrer">civicpatch</a>')
    assert named("creyton", pages) == "creyton"


def test_sources_credit_each_publisher_and_say_when_no_license_is_stated():
    from publishers.about import About
    from render import credits

    html = credits({"j": About("Jurisdictional", "https://jurisdictional.org", "ODbL-1.0",
                                "https://opendatacommons.org/licenses/odbl/1-0/"),
                    "c": About("civicpatch open data", "https://civicpatch.org", "", "")})
    assert "Contains information from Jurisdictional (" in html and ">ODbL-1.0</a>." in html
    assert "civicpatch open data (" in html and "license not stated." in html


def test_what_was_left_out_is_listed_escaped_or_said_to_be_nothing_or_unknown():
    from model import Problem
    from render import left_out_table

    html = left_out_table([Problem("Davis", "creyton", "<b>Bo</b>: no title")])
    assert "Davis" in html and "&lt;b&gt;Bo&lt;/b&gt;: no title" in html and "<b>" not in html
    assert "Nothing was left out" in left_out_table([]) and "Not recorded" in left_out_table(None)


MARKS = [("human_researched", "Person"), ("ai_generated", "AI"), ("programmatically_generated", "Program"),
         ("unknown", "Not stated"), ("Hand <copied>", "Hand &lt;copied&gt;")]


@pytest.mark.parametrize(("source_type", "word"), MARKS)
def test_how_a_source_was_collected_is_read_as_text(source_type: str, word: str):
    assert f'collected by: </span>{word}</span>' in mark(source_type)
    roster = org((ANA, "Mayor"), url="https://x.gov/c", source_type=source_type)
    files = {"x": [roster]}
    html = detail(compare_place(PLACE, files, statewide({PLACE["ocdid"]: files}, {})), Links({}, {}))
    people, _, every = html.partition("All fields</h4>")
    assert mark(source_type) in every
    assert (mark(source_type) in people) == (source_type != "unknown")


def test_leadership_confidence_and_vacant_posts_are_said():
    from civic_schemas.post import Post

    from publishers.rosters import metadata

    roster = org((ANA, "Vice Mayor"), vacant=(Post(label="Member <2>"),), metadata=metadata(confidence="LOW"))
    leader = roster.model_copy(update={"organization": roster.organization.model_copy(update={"posts": [
        p.model_copy(update={"concurrent": p.label == "Vice Mayor"}) for p in roster.organization.posts]})})
    files = {"x": [leader]}
    html = detail(compare_place(PLACE, files, statewide({PLACE["ocdid"]: files}, {})), Links({}, {}))
    assert "leadership post" in html and "confidence: LOW" in html and "Vacant posts: x: Member &lt;2&gt; (City Council)" in html


def test_the_schema_table_counts_records_and_says_what_was_never_fetched():
    full = [org((person("Ana Silva", emails=("a@x.gov",)), "Mayor"), (person("Bo Li"), "Clerk"), url="https://x.gov/c")]
    bare = [org((ANA, "Mayor"))]
    html = schema_table("Fields", {"x": Overview(filled(full), collected(full), None, {"email": 1}, 0),
                                   "y": Overview(filled(bare), collected(bare), Unfetched(frozenset({"email"}), frozenset({ANA.id})), {}, 0)})
    [email] = [line for line in html.split("<tr") if "contact_details: email" in line]
    assert ">50% " in email and "+1" in email and "1 not fetched" in email
    [url] = [line for line in html.split("<tr") if ">source_url<" in line]
    assert ">100%<" in url and "no data" in url
    assert "Not stated</span> 2" in html
