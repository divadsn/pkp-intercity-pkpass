"""Tests for the PDF text layer parser."""

from __future__ import annotations

from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest

from pkp_pkpass.pdf_text import SEAT_ATTRIBUTES, detect_layout, normalize, parse_pdf_bytes, parse_text
from tests.conftest import TICKET_PDF, requires_ticket

WARSAW = ZoneInfo("Europe/Warsaw")
TICKETS_DIR = Path(__file__).resolve().parent.parent / "tickets"


def test_parse_sample_ticket(sample_text):
    parsed = parse_text(sample_text)

    assert parsed.from_station == "Kraków Gł."
    assert parsed.from_country == "PL"
    assert parsed.to_station == "Berlin Gesundbrunnen"
    assert parsed.to_country == "DE"

    assert parsed.valid_from == datetime(2026, 9, 23, 21, 35, tzinfo=ZoneInfo("Europe/Warsaw"))
    assert parsed.valid_until == datetime(2026, 9, 24, 6, 37, tzinfo=ZoneInfo("Europe/Warsaw"))

    assert parsed.train_no == "430"
    assert parsed.train_name == "Ursa"
    assert parsed.coach == "267"
    assert parsed.travel_class == "2"
    assert parsed.seat == "52"
    assert parsed.seat_marker == "o"
    assert parsed.seat_attrs == ["place at a table"]

    # The tariff field carries only the amount + tariff name; the offer number
    # and the refund/exchange policy stay out of it.
    assert parsed.tariff == "1x SuperPromo International"
    assert parsed.ticket_no == "WN 11111111"
    assert parsed.reference_no == "510000000011"
    assert parsed.price_pln == "174,76"
    assert parsed.price_eur == "39,90"
    assert parsed.payment_method == "Blik (P24)"
    assert parsed.payment_no == "50000011"
    assert parsed.purchased == "17.09.2026 20:59"
    assert parsed.carriers == "1251, 1080"
    assert parsed.passengers_raw == "Jan Kowalski"


def test_parse_sample_ticket_2(sample_text_2):
    """Second real layout: same-day validity with a comma, middle seat."""
    parsed = parse_text(sample_text_2)

    assert parsed.from_station == "Berlin Gesundbrunnen"
    assert parsed.from_country == "DE"
    assert parsed.to_station == "Kraków Gł."
    assert parsed.to_country == "PL"

    # "ważny / valid: 27.09.2026, 16:44-23:43" — single (start) date, reused
    # for the arrival on this same-day trip.
    assert parsed.valid_from == datetime(2026, 9, 27, 16, 44, tzinfo=ZoneInfo("Europe/Warsaw"))
    assert parsed.valid_until == datetime(2026, 9, 27, 23, 43, tzinfo=ZoneInfo("Europe/Warsaw"))

    assert parsed.train_no == "55"
    assert parsed.train_name == "Odra"
    assert parsed.coach == "267"
    assert parsed.travel_class == "2"
    assert parsed.seat == "57"
    assert parsed.seat_marker == "ś"
    assert parsed.seat_attrs == ["place at a table"]

    assert parsed.tariff == "1x SuperPromo International"
    assert parsed.ticket_no == "WN 22222222"
    assert parsed.reference_no == "510000000012"
    assert parsed.price_pln == "243,21"
    assert parsed.price_eur == "54,90"
    assert parsed.payment_method == "Karta / Card"
    assert parsed.payment_no == "50000012"
    assert parsed.purchased == "23.09.2026 04:11"
    assert parsed.carriers == "1080, 1251"
    assert parsed.passengers_raw == "Jan Kowalski"


@requires_ticket
def test_parse_real_ticket_pdf():
    parsed = parse_text(TICKET_PDF.read_bytes().decode("latin-1", errors="ignore"))
    # Decoding the raw bytes as text is lossy; the parser must not blow up.
    assert parsed.from_station in ("", "Kraków Gł.")


def test_normalize_collapses_whitespace():
    assert normalize("foo\n\t  bar   baz") == "foo bar baz"


def test_parse_empty_text_is_safe():
    parsed = parse_text("")
    assert parsed.from_station == ""
    assert parsed.valid_from is None


def test_detect_layout(sample_text, sample_domestic_text, sample_domestic_grid_text, sample_etravel_text):
    assert detect_layout(sample_text) == "international"
    assert detect_layout(sample_domestic_text) == "domestic"
    assert detect_layout(sample_domestic_grid_text) == "domestic"
    assert detect_layout(sample_etravel_text) == "etravel"
    assert detect_layout("") == ""


def test_parse_international_layout_name(sample_text):
    assert parse_text(sample_text).layout == "international"


def test_parse_international_multiword_train_and_compartment(sample_text):
    text = sample_text.replace("Pociąg: 430 Ursa", "Pociąg: 48 Berlin-Warszawa Express").replace(
        "Miejsce przy stoliku / A place at the table", "Wagon przedziałowy / Compartment wagon"
    )
    parsed = parse_text(text)
    assert parsed.train_no == "48"
    assert parsed.train_name == "Berlin-Warszawa Express"
    assert parsed.seat_attrs == ["compartment"]


def test_parse_domestic_inline(sample_domestic_text):
    parsed = parse_text(sample_domestic_text)

    assert parsed.layout == "domestic"
    assert parsed.ticket_no == "WH 11111111"
    assert parsed.passengers_raw == "Jan Kowalski"
    assert parsed.from_station == "Warszawa Centr."
    assert parsed.to_station == "Poznań Gł."
    assert parsed.valid_from == datetime(2026, 4, 14, 9, 32, tzinfo=WARSAW)
    assert parsed.valid_until == datetime(2026, 4, 14, 12, 14, tzinfo=WARSAW)
    assert parsed.train_no == "1812"
    assert parsed.train_name == "Podlasiak"
    assert parsed.coach == "11"
    assert parsed.travel_class == "2"
    assert parsed.seat == "68"
    assert parsed.seat_marker == "ś"
    assert parsed.seat_attrs == ["place at a table"]
    assert parsed.tariff == "1x Bilet normalny, B-Promo IX"
    assert parsed.price_pln == "19,00"
    assert parsed.price_eur == ""
    assert parsed.payment_method == "Blik (P24)"
    assert parsed.payment_no == "50000001"
    assert parsed.purchased == "19.03.2026 11:25"
    assert parsed.reference_no == "510000000001"
    assert parsed.carriers == "1251"


def test_parse_domestic_train_without_name(sample_domestic_text):
    """Some trains have only a number; the coach label must not become the name."""
    parsed = parse_text(sample_domestic_text.replace("1812 Podlasiak", "5304"))
    assert parsed.train_no == "5304"
    assert parsed.train_name == ""
    assert parsed.coach == "11"


def test_parse_domestic_grid_with_two_seats(sample_domestic_grid_text):
    parsed = parse_text(sample_domestic_grid_text)

    assert parsed.layout == "domestic"
    assert parsed.ticket_no == "WH 22222222"
    assert parsed.passengers_raw == "Jan Kowalski"
    assert parsed.from_station == "Warszawa Centr."
    assert parsed.to_station == "Grajewo"
    assert parsed.valid_from == datetime(2026, 1, 29, 17, 57, tzinfo=WARSAW)
    assert parsed.valid_until == datetime(2026, 1, 29, 20, 58, tzinfo=WARSAW)
    assert parsed.train_no == "6520"
    assert parsed.train_name == "Słowacki"
    assert parsed.coach == "3"
    assert parsed.travel_class == "2"
    # Two seats with different positions: no single marker.
    assert parsed.seat == "82, 88"
    assert parsed.seat_marker == ""
    assert parsed.seat_attrs == ["travelling with a child"]
    assert parsed.tariff == "1x BEZPŁ. Ulga 100%, 1x Bilet normalny, A-Cena bazowa"
    assert parsed.price_pln == "64,00"
    assert parsed.payment_method == "Kartą (P24)"
    assert parsed.payment_no == "50000002"
    assert parsed.purchased == "23.01.2026 00:37"
    assert parsed.reference_no == "510000000002"


def test_parse_etravel(sample_etravel_text):
    parsed = parse_text(sample_etravel_text)

    assert parsed.layout == "etravel"
    assert parsed.ticket_no == "WL 33333333"
    assert parsed.passengers_raw == "Jan Kowalski"
    assert parsed.from_station == "Warszawa Centr."
    assert parsed.to_station == "Kraków Gł."
    assert parsed.valid_from == datetime(2026, 10, 23, 10, 40, tzinfo=WARSAW)
    assert parsed.valid_until == datetime(2026, 10, 23, 12, 57, tzinfo=WARSAW)
    assert parsed.train_category == "EIP"
    assert parsed.train_no == "1304"
    assert parsed.travel_class == "2"
    assert parsed.coach == "2"
    assert parsed.seat == "43"
    assert parsed.seat_marker == "ś"
    assert parsed.seat_attrs == ["place at a table", "open coach"]
    assert parsed.tariff == "1x G-Promo VI"
    assert parsed.price_pln == "98,02"
    assert parsed.payment_method == "przelew"
    assert parsed.purchased == "05.10.2026 09:40"
    assert parsed.reference_no == "510000000003"
    assert parsed.carriers == "1251"


def test_single_date_overnight_rolls_over_to_next_day(sample_etravel_text):
    parsed = parse_text(sample_etravel_text.replace("10:40", "22:40").replace("12:57", "06:15"))
    assert parsed.valid_from == datetime(2026, 10, 23, 22, 40, tzinfo=WARSAW)
    assert parsed.valid_until == datetime(2026, 10, 24, 6, 15, tzinfo=WARSAW)


# Real ticket PDFs (personal data, git-ignored) — when present, every one of
# them must yield the core fields regardless of its layout.
_TICKET_PDFS = sorted(TICKETS_DIR.glob("*.pdf")) if TICKETS_DIR.is_dir() else []


@pytest.mark.skipif(not _TICKET_PDFS, reason="no real ticket PDFs in tickets/")
@pytest.mark.parametrize("pdf", _TICKET_PDFS, ids=lambda p: p.name)
def test_real_ticket_pdfs_parse(pdf):
    parsed = parse_pdf_bytes(pdf.read_bytes())
    assert parsed.layout in ("international", "domestic", "etravel")
    for field in ("from_station", "to_station", "train_no", "travel_class", "coach", "seat", "ticket_no", "price_pln"):
        assert getattr(parsed, field), f"{field} missing"
    assert parsed.valid_from and parsed.valid_until and parsed.valid_until > parsed.valid_from
    assert set(parsed.seat_attrs) <= set(SEAT_ATTRIBUTES)
