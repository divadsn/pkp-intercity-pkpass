"""Tests for the RICS carrier map."""

from pkp_pkpass.carriers import CARRIERS, carrier_links, carrier_names


def test_known_codes_map_to_names():
    assert carrier_names("1080, 1251") == "Deutsche Bahn, PKP Intercity"
    assert carrier_names("1181") == "ÖBB"


def test_unknown_codes_pass_through():
    assert carrier_names("9999") == "9999"
    assert carrier_names("1080, 9999") == "Deutsche Bahn, 9999"


def test_alias_codes_share_names():
    assert CARRIERS[80] == CARRIERS[1080] == CARRIERS[1180]
    assert CARRIERS[1088] == CARRIERS[1188]


def test_empty_input():
    assert carrier_names("") == ""
    assert carrier_links("") is None
    assert carrier_names(" , ") == ""


def test_links_html():
    assert carrier_links("1080, 1251") == (
        '<a href="https://www.bahn.de">Deutsche Bahn</a>, <a href="https://www.intercity.pl">PKP Intercity</a>'
    )
    # unknown codes render as plain digits inside the joined string
    assert carrier_links("9999, 1251") == '9999, <a href="https://www.intercity.pl">PKP Intercity</a>'
