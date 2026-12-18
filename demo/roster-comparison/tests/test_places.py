from places import level_of, state_of

SUBJECT = "ocd-jurisdiction/country:us/state:ca/place:x/government"


def test_state_of_an_ocd_id():
    assert state_of(SUBJECT) == "ca"
    assert state_of("ocd-jurisdiction/country:us/government") == ""


def test_level_of_an_ocd_id():
    assert level_of(SUBJECT) == "local"
    assert level_of("ocd-jurisdiction/country:us/state:ca/county:solano/government") == "county"
    assert level_of("ocd-jurisdiction/country:us/state:ca/county:solano/place:vacaville/government") == "local"
    assert level_of("ocd-jurisdiction/country:us/state:ca/government") == "state"
