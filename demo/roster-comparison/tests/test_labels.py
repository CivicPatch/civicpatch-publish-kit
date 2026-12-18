from labels import district, normal, title, words_in_common


def test_titles_compare_without_case_spacing_or_punctuation_only():
    assert normal("Council  Member, Mayor") == normal("council member - mayor")
    assert normal("Member") != normal("Council Member")


def test_a_label_is_a_title_and_a_district():
    for label in ("Council Member, District 3", "Council Member - District 3", "Council Member District 3",
                  "Council Member (District 3)", "Council Member, District 3, District 3"):
        assert (title(label), district(label)) == ("Council Member", "District 3")
    assert (title("Mayor, Council Member, Ward 5"), district("Mayor, Council Member, Ward 5")) == ("Mayor, Council Member", "Ward 5")
    assert (title("City Clerk"), district("City Clerk")) == ("City Clerk", "")


def test_a_label_that_only_names_a_district_is_still_a_title():
    assert (title("District 3"), district("District 3")) == ("District 3", "District 3")


def test_words_in_common():
    assert words_in_common("Mayor", "mayor") == 1
    assert words_in_common("Member, Mayor", "Mayor") > words_in_common("Member, Mayor", "Council Member") > 0
    assert words_in_common("Mayor", "City Clerk") == words_in_common("", "") == 0
