from render import a


def test_links_only_to_web_pages():
    assert a("javascript:alert(1)", "x") == ""
    assert 'href="https://x.gov/?a=1&amp;b=2"' in a("https://x.gov/?a=1&b=2", "x")


def test_image_shows_as_a_linked_thumbnail():
    from render import shown_value

    html = shown_value("image", "https://x.gov/a.jpg")
    assert html.startswith('<a href="https://x.gov/a.jpg"') and '<img class="thumb" src="https://x.gov/a.jpg"' in html
    assert shown_value("image", "javascript:x") == ""


def test_publisher_name_links_to_its_page_for_the_place():
    from render import PlacePages, civicpatch_page, named

    pages: PlacePages = {"civicpatch": civicpatch_page("ocd-jurisdiction/country:us/state:ca/place:davis/government")}
    assert named("civicpatch", pages) == ('<a href="https://civicpatch.org/ocd-jurisdiction/country:us/state:ca/'
                                          'place:davis/government" rel="noopener noreferrer">civicpatch</a>')
    assert named("creyton", pages) == "creyton"


def test_sources_credit_each_feed_and_say_when_no_license_is_stated():
    from feed.package import Credit
    from render import credits

    html = credits({"j": Credit("Jurisdictional", "https://jurisdictional.org", "ODbL-1.0",
                                "https://opendatacommons.org/licenses/odbl/1-0/"),
                    "c": Credit("civicpatch open data", "https://civicpatch.org", "", "")})
    assert "Contains information from Jurisdictional (" in html and ">ODbL-1.0</a>." in html
    assert "civicpatch open data (" in html and "license not stated." in html


def test_what_was_left_out_is_listed_escaped_or_said_to_be_nothing_or_unknown():
    from model import Problem
    from render import left_out_table

    html = left_out_table([Problem("Davis", "creyton", "<b>Bo</b>: no title")])
    assert "Davis" in html and "&lt;b&gt;Bo&lt;/b&gt;: no title" in html and "<b>" not in html
    assert "Nothing was left out" in left_out_table([]) and "Not recorded" in left_out_table(None)
