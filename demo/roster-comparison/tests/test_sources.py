from publishers import civicpatch, creyton, jurisdictional


def test_creyton_label_adds_leadership_and_division():
    assert creyton.label("Council Member", ["Mayor Pro Tem"], "District 2") == "Council Member, Mayor Pro Tem, District 2"
    assert creyton.label("Mayor", ["Mayor"], "") == "Mayor"


def test_creyton_division_prefers_the_ocd_id():
    assert creyton.seat_division({"division_type": "district", "name": "Seat 3",
                                  "ocd_division_id": "ocd-division/country:us/state:ca/place:x/district:3"}) == "District 3"
    assert creyton.seat_division({"division_type": "municipality", "name": "X"}) == ""


def test_civicpatch_records_keep_only_the_sample():
    row: dict[str, object] = {"geoid": "1", "name": "Ana Silva", "label": "Mayor", "organization_name": "Council",
                              "source_url": None, "email": None, "phone": None, "url": None, "image": None,
                              "start_date": None, "end_date": None}
    assert set(civicpatch.records([row, {**row, "geoid": "2"}], {"1"})) == {"1"}


def test_jurisdictional_open_seat_is_skipped():
    assert jurisdictional.record({"label": "Seat 1"}, {}) is None


def seat(tenure: dict[str, object]) -> dict[str, object]:
    return {"label": "Mayor", "page_url": "https://jurisdictional.org/seat/1", "body": {"id": 9, "name": "City Council"},
            "current_tenure": {"person": {"id": 5, "full_name": "Ana Silva"}, **tenure}}


def test_jurisdictional_cites_its_own_source_else_the_persons_page():
    found = jurisdictional.record(seat({"source_url": "https://x.gov/council"}), {})
    assert found is not None and found.source_url == "https://x.gov/council"
    found = jurisdictional.record(seat({}), {})
    assert found is not None and found.source_url == "https://jurisdictional.org/people/5"
    assert found.url == ""


def test_jurisdictional_never_cites_the_seat_page():
    found = jurisdictional.record({"label": "Mayor", "page_url": "https://jurisdictional.org/seat/1",
                                   "current_tenure": {"person": {"full_name": "Ana Silva"}}}, {})
    assert found is not None and found.source_url == ""  # so the feed leaves it out, and says so


def test_creyton_source_is_the_terms_evidence_before_the_persons():
    evidence = {"src-term": "https://x.gov/term", "src-person": "https://x.gov/person", "src-blank": ""}
    assert creyton.source_url(evidence, "src-blank; src-term", "src-person") == "https://x.gov/term"
    assert creyton.source_url(evidence, None, "src-person") == "https://x.gov/person"
    assert creyton.source_url(evidence, None, None) == ""


def test_jurisdictional_reads_wrapped_and_bare_rows():
    assert jurisdictional.data({"data": [{"id": 1}]}) == [{"id": 1}]
    assert jurisdictional.data({"data": {"id": 1}}) == [{"id": 1}]
    assert jurisdictional.data([{"id": 1}, "junk"]) == [{"id": 1}]


def test_creyton_official_with_no_body_belongs_to_the_places_government():
    assert creyton.government_name({"municipal_type": "City", "name": "Vacaville"}) == "City of Vacaville"
    assert creyton.government_name({"municipal_type": None, "name": "Vacaville"}) == "Vacaville"


def test_division_from_ocd_id():
    assert creyton.division_text("ocd-division/country:us/state:ca/place:vacaville/council_district:3") == "District 3"
    assert creyton.division_text("ocd-division/country:us/state:ca/place:vacaville") == ""


def test_division_from_text():
    assert creyton.division_in("Vacaville City Council District 3") == "District 3"
    assert creyton.division_in("City Council") == ""
