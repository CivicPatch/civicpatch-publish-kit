from labels import normal, without_division


def test_labels_compare_without_case_spacing_or_punctuation_only():
    assert normal("Council  Member, District 3") == normal("council member - district 3") == normal("Council Member District 3")
    assert normal("Member, District 3") != normal("Council Member, District 3")  # no subset matching
    assert normal("Member") != normal("Member, Ward 5")  # a missing division is a difference


def test_a_label_without_its_division():
    assert without_division("Council Member, District 3") == without_division("council member - Ward 5") == "council member"
    assert without_division("City Clerk") == "city clerk"
