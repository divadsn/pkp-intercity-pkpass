"""Tests for pass.json generation."""

from __future__ import annotations

import hashlib
from datetime import datetime
from zoneinfo import ZoneInfo

from pkp_pkpass.config import Settings
from pkp_pkpass.models import TicketData
from pkp_pkpass.pass_json import build_pass, pass_serial

WARSAW = ZoneInfo("Europe/Warsaw")


def _ticket() -> TicketData:
    return TicketData(
        raw_payload=b"#UT02125110002\xc0,payload",
        issuer_pnr="WNEPA11111111",
        currency="PLN",
        passengers=["Jan Kowalski"],
        from_station="Kraków Gł.",
        from_country="PL",
        to_station="Berlin Gesundbrunnen",
        to_country="DE",
        valid_from=datetime(2026, 9, 23, 21, 35, tzinfo=WARSAW),
        valid_until=datetime(2026, 9, 24, 6, 37, tzinfo=WARSAW),
        train_no="430",
        train_name="Ursa",
        travel_class="2",
        coach="267",
        seat="52",
        seat_marker="o",
        seat_attrs=["place at a table"],
        tariff="1x SuperPromo International",
        ticket_no="WN 11111111",
        price_pln="174,76",
        price_eur="39,90",
        carriers="1080, 1251",
    )


def test_pass_serial_is_deterministic_hash_prefix():
    ticket = _ticket()
    expected = hashlib.sha256(ticket.raw_payload).hexdigest()[:16]

    assert pass_serial(ticket) == expected
    assert pass_serial(_ticket()) == expected  # stable across runs
    assert len(expected) == 16


def test_build_pass_structure():
    settings = Settings()
    p = build_pass(_ticket(), settings)

    assert p["formatVersion"] == 1
    assert p["boardingPass"]["transitType"] == "PKTransitTypeTrain"
    assert "logoText" not in p  # the logo image stands alone; text would crowd the header

    header = {f["key"]: f["value"] for f in p["boardingPass"]["headerFields"]}
    assert header["train"] == "430 Ursa"
    assert header["class"] == "2"

    primary = {f["key"]: f for f in p["boardingPass"]["primaryFields"]}
    # Apple boarding-pass convention: station names as labels (Wallet joins
    # them with "to"), short codes as the big values — here, departure and
    # arrival times.
    assert primary["origin"]["label"] == "Kraków Gł."
    assert primary["origin"]["value"] == "21:35"
    assert primary["destination"]["label"] == "Berlin Gesundbrunnen"
    assert primary["destination"]["value"] == "06:37"

    secondary = {f["key"]: f for f in p["boardingPass"]["secondaryFields"]}
    assert secondary["departure"]["value"] == "2026-09-23T21:35:00+02:00"
    assert secondary["departure"]["dateStyle"] == "PKDateStyleMedium"
    assert "timeStyle" not in secondary["departure"]  # times already in primary
    assert secondary["arrival"]["value"] == "2026-09-24T06:37:00+02:00"

    aux = {f["key"]: f["value"] for f in p["boardingPass"]["auxiliaryFields"]}
    assert aux["coach"] == "267"
    assert aux["seat"] == "52"
    assert aux["passenger"] == "Jan Kowalski"

    # Carriers back field maps RICS codes to names + tappable links.
    carriers = next(f for f in p["boardingPass"]["backFields"] if f["key"] == "carriers")
    assert carriers["value"] == "Deutsche Bahn, PKP Intercity"
    assert carriers["attributedValue"] == (
        '<a href="https://www.bahn.de">Deutsche Bahn</a>, <a href="https://www.intercity.pl">PKP Intercity</a>'
    )

    # Brand colors (navy / white / light orange).
    assert p["backgroundColor"] == "rgb(20, 36, 88)"
    assert p["foregroundColor"] == "rgb(255, 255, 255)"
    assert p["labelColor"] == "rgb(245, 143, 95)"

    assert p["description"] == "Train Ticket: Kraków Gł. to Berlin Gesundbrunnen"

    assert p["relevantDate"] == "2026-09-23T21:35:00+02:00"
    assert p["expirationDate"] == "2026-09-24T06:37:00+02:00"

    # Raw UIC payload round-trips through latin-1 byte-for-byte.
    barcode = p["barcodes"][0]
    assert barcode["format"] == "PKBarcodeFormatAztec"
    assert barcode["messageEncoding"] == "iso-8859-1"
    assert barcode["message"].encode("latin-1") == b"#UT02125110002\xc0,payload"
    assert barcode["altText"] == "WN 11111111"


def test_semantic_tags_for_train_boarding_pass():
    """Wallet semantic tags (the Apple-documented mechanism for boarding
    passes), incl. the train-specific keys."""
    p = build_pass(_ticket(), Settings())
    sem = p["boardingPass"]["semantics"]

    assert sem["transitProvider"] == "PKP Intercity"
    assert sem["vehicleNumber"] == "430"  # train number
    assert sem["vehicleName"] == "Ursa"
    assert sem["departureStationName"] == "Kraków Gł."
    assert sem["destinationStationName"] == "Berlin Gesundbrunnen"
    assert sem["departureLocationTimeZone"] == "Europe/Warsaw"
    assert sem["destinationLocationTimeZone"] == "Europe/Warsaw"
    assert sem["originalDepartureDate"] == "2026-09-23T21:35:00+02:00"
    assert sem["originalArrivalDate"] == "2026-09-24T06:37:00+02:00"
    assert sem["duration"] == 9 * 3600 + 2 * 60  # 21:35 -> 06:37
    assert sem["confirmationNumber"] == "WNEPA11111111"
    assert sem["carNumber"] == "267"  # train-specific coach key
    assert sem["seats"] == [{"seatNumber": "52"}]
    assert sem["passengerName"] == {"givenName": "Jan", "familyName": "Kowalski"}
    assert sem["totalPrice"] == {"amount": "174.76", "currencyCode": "PLN"}


def test_semantic_tags_omitted_when_unknown():
    """Optional tags are omitted (not emptied/null) when the ticket lacks
    the data — per Apple's pass.json rules for optional keys."""
    bare = _ticket().model_copy(
        update={
            "train_no": "",
            "train_name": "",
            "coach": "",
            "seat": "",
            "price_pln": "",
            "passengers": [],
        }
    )
    sem = build_pass(bare, Settings())["boardingPass"]["semantics"]
    for absent in ("vehicleNumber", "vehicleName", "carNumber", "seats", "passengerName", "totalPrice"):
        assert absent not in sem


def test_no_empty_optional_pass_keys():
    """Optional top-level/boardingPass keys must not appear empty or null."""
    p = build_pass(_ticket(), Settings())
    assert "beacons" not in p["boardingPass"]
    assert "locations" not in p["boardingPass"]
    assert "authenticationToken" not in p
    assert p["barcodes"][0]["altText"] == "WN 11111111"


def test_primary_fields_without_times_use_country_code():
    """No parsed times → primary values fall back to the country code, never
    duplicating the station name (label == value looks broken in Wallet)."""
    ticket = _ticket().model_copy(update={"valid_from": None, "valid_until": None})
    p = build_pass(ticket, Settings())
    primary = {f["key"]: f for f in p["boardingPass"]["primaryFields"]}
    assert primary["origin"]["value"] == "PL"
    assert primary["destination"]["value"] == "DE"
    # secondary date fields and date semantics simply don't render
    assert p["boardingPass"]["secondaryFields"] == []


def test_description_fallbacks():
    """Dynamic route description; static (localizable) fallback without a route."""
    one = _ticket().model_copy(update={"to_station": ""})
    assert build_pass(one, Settings())["description"] == "Train Ticket: Kraków Gł."
    bare = _ticket().model_copy(update={"from_station": "", "to_station": ""})
    assert build_pass(bare, Settings())["description"] == "PKP Intercity ticket"


def test_serial_number_is_deterministic():
    settings = Settings()
    s1 = build_pass(_ticket(), settings)["serialNumber"]
    s2 = build_pass(_ticket(), settings)["serialNumber"]
    assert s1 == s2
    assert len(s1) == 16


def test_back_fields_english_and_localizable():
    p = build_pass(_ticket(), Settings())
    labels = {f["label"] for f in p["boardingPass"]["backFields"]}
    assert any("Price" in label for label in labels)
    assert any("Ticket no" in label for label in labels)
    values = {f["key"]: f["value"] for f in p["boardingPass"]["backFields"]}
    assert values["price"] == "174,76 zł / 39,90 €"
    assert values["pnr"] == "WNEPA11111111"
    # seat description uses the fixed enumeration that localizes via .strings
    assert values["seat_details"] == "window, place at a table"


def test_polish_localization_files():
    from pkp_pkpass.pass_json import POLISH_TRANSLATIONS, localization_files

    files = localization_files()
    assert set(files) == {"en.lproj/pass.strings", "pl.lproj/pass.strings"}
    content = files["pl.lproj/pass.strings"].decode("utf-16")  # UTF-16 with BOM per Apple docs
    assert '"TRAIN" = "Pociąg";' in content
    assert '"Seat details" = "Szczegóły miejsca";' in content
    assert '"window, place at a table" = "okno, miejsce przy stoliku";' in content

    # English (dev language) maps every key to itself
    english = files["en.lproj/pass.strings"].decode("utf-16")
    assert '"TRAIN" = "TRAIN";' in english
    assert set(english.splitlines()) <= set(content.splitlines()) | set(english.splitlines())

    # every fixed English string emitted into the pass must have a Polish
    # entry; the dynamic description embeds station names (not localizable,
    # Wallet .strings keys match literal strings only) and carrier names are
    # proper nouns — both are data, not UI chrome. Primary field labels are
    # ticket DATA (station names), so they are excluded from the check.
    p = build_pass(_ticket(), Settings())
    emitted = set()
    for section in ("headerFields", "secondaryFields", "auxiliaryFields", "backFields"):
        emitted.update(f["label"] for f in p["boardingPass"][section])
    seat_field = next(f for f in p["boardingPass"]["backFields"] if f["key"] == "seat_details")
    emitted.add(seat_field["value"])
    untranslatable = emitted - POLISH_TRANSLATIONS.keys()
    assert not untranslatable, f"strings lacking Polish translation: {untranslatable}"


def test_train_category_and_multiple_seats():
    ticket = _ticket().model_copy(
        update={"train_category": "EIP", "train_no": "1304", "train_name": "", "seat": "84, 86", "seat_marker": ""}
    )
    p = build_pass(ticket, Settings())
    header = {f["key"]: f["value"] for f in p["boardingPass"]["headerFields"]}
    assert header["train"] == "EIP 1304"
    assert p["boardingPass"]["semantics"]["seats"] == [{"seatNumber": "84"}, {"seatNumber": "86"}]
    back = {f["key"]: f["value"] for f in p["boardingPass"]["backFields"]}
    assert back["seat_details"] == "place at a table"


def test_every_seat_details_combination_is_translated():
    from pkp_pkpass.pass_json import POLISH_TRANSLATIONS
    from pkp_pkpass.pdf_text import SEAT_ATTRIBUTES

    attrs = list(SEAT_ATTRIBUTES)
    ticket = _ticket().model_copy(update={"seat_marker": "ś", "seat_attrs": [attrs[1], attrs[2], attrs[3]]})
    back = {f["key"]: f["value"] for f in build_pass(ticket, Settings())["boardingPass"]["backFields"]}
    assert back["seat_details"] == "middle, compartment, open coach, quiet zone"
    assert POLISH_TRANSLATIONS[back["seat_details"]] == "środek, wagon przedziałowy, wagon bez przedziałów, strefa ciszy"
