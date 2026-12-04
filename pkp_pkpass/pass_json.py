"""Build the Apple Wallet ``pass.json`` structure from :class:`TicketData`.

The pass is written in English (the development language); Polish is provided
through proper Wallet localization files (``pl.lproj/pass.strings``) generated
by :func:`localization_files`. Wallet matches the literal English strings in
``pass.json`` against the ``.strings`` keys of the device language.
"""

from __future__ import annotations

import hashlib
from datetime import datetime
from decimal import Decimal, InvalidOperation
from itertools import combinations

from pkp_pkpass.carriers import carrier_links, carrier_names
from pkp_pkpass.config import Settings
from pkp_pkpass.models import SEAT_MARKER_LABELS, TicketData
from pkp_pkpass.pdf_text import SEAT_ATTRIBUTES

# Brand palette (matches the icon): navy #142458, orange #f2652a.
BG_COLOR = "rgb(20, 36, 88)"
FG_COLOR = "rgb(255, 255, 255)"
LABEL_COLOR = "rgb(245, 143, 95)"

DESCRIPTION = "PKP Intercity ticket"


def pass_serial(ticket: TicketData) -> str:
    """Deterministic pass serial: 16 hex chars of the barcode payload hash.

    The same ticket always maps to the same serial, distinct tickets (almost
    surely) to distinct ones — which also makes it usable for unique
    download filenames.
    """
    return hashlib.sha256(ticket.raw_payload).hexdigest()[:16]


# Development-language (English) user-visible strings → Polish translations.
# Keys must match the strings emitted into pass.json exactly.
POLISH_TRANSLATIONS: dict[str, str] = {
    # top level
    DESCRIPTION: "Bilet PKP Intercity",
    # header / secondary / auxiliary labels
    "TRAIN": "Pociąg",
    "CLASS": "Klasa",
    "DEPARTURE": "Odjazd",
    "ARRIVAL": "Przyjazd",
    "COACH": "Wagon",
    "SEAT": "Miejsce",
    "PASSENGER": "Pasażer",
    # back field labels
    "Passengers": "Pasażerowie",
    "Tariff": "Taryfa",
    "Price": "Cena",
    "Ticket no": "Nr biletu",
    "Booking reference": "Kod rezerwacji",
    "Reference no": "Nr referencyjny",
    "Payment": "Płatność",
    "Purchased": "Zakupiono",
    "Carriers": "Przewoźnicy",
    "Valid": "Ważny",
    "Seat details": "Szczegóły miejsca",
    "Barcodes": "Kody",
    "Signature": "Podpis",
    # localized values (fixed enumerations)
    "verified": "zweryfikowany",
}

# Seat details are a fixed enumeration too: an optional position followed by
# seat attributes in the canonical SEAT_ATTRIBUTES order. Wallet localizes
# whole values only, so every combination gets its own translation.
SEAT_POSITION_TRANSLATIONS = {"window": "okno", "middle": "środek", "aisle": "korytarz"}
SEAT_ATTRIBUTE_TRANSLATIONS = {
    "place at a table": "miejsce przy stoliku",
    "compartment": "wagon przedziałowy",
    "open coach": "wagon bez przedziałów",
    "quiet zone": "strefa ciszy",
    "travelling with a child": "osoba z dzieckiem",
}
assert list(SEAT_ATTRIBUTE_TRANSLATIONS) == list(SEAT_ATTRIBUTES), "keep seat attribute order in sync"


def _seat_detail_translations() -> dict[str, str]:
    out: dict[str, str] = {}
    positions = [None, *SEAT_POSITION_TRANSLATIONS]
    attrs = list(SEAT_ATTRIBUTE_TRANSLATIONS)
    for size in range(len(attrs) + 1):
        for combo in combinations(attrs, size):
            for position in positions:
                parts = ([position] if position else []) + list(combo)
                if parts:
                    en = ", ".join(parts)
                    pl = ", ".join({**SEAT_POSITION_TRANSLATIONS, **SEAT_ATTRIBUTE_TRANSLATIONS}[p] for p in parts)
                    out[en] = pl
    return out


POLISH_TRANSLATIONS.update(_seat_detail_translations())


def _strings_file(translations: dict[str, str]) -> bytes:
    """Render a Cocoa ``.strings`` file (quoted keys and values).

    Encoded as UTF-16 with BOM, per Apple's documentation for pass string
    files containing non-ASCII characters.
    """

    def esc(value: str) -> str:
        return value.replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n").replace("\r", "\\r")

    lines = [f'"{esc(key)}" = "{esc(value)}";' for key, value in sorted(translations.items())]
    return ("\n".join(lines) + "\n").encode("utf-16")


def localization_files() -> dict[str, bytes]:
    """Return the ``.lproj`` localization files to embed in the pass bundle.

    English is the development language, so ``en.lproj/pass.strings`` maps
    every localizable key to itself; Polish provides the actual translations.
    """
    english = {key: key for key in POLISH_TRANSLATIONS}
    return {
        "en.lproj/pass.strings": _strings_file(english),
        "pl.lproj/pass.strings": _strings_file(POLISH_TRANSLATIONS),
    }


def _field(key: str, label: str, value: str, **extra: object) -> dict:
    out: dict[str, object] = {"key": key, "label": label, "value": value}
    out.update(extra)
    return out


def _date_field(key: str, label: str, value: object) -> dict | None:
    if not value:
        return None
    return _field(key, label, value.isoformat(), dateStyle="PKDateStyleMedium")


def _description(ticket: TicketData) -> str:
    """Route-aware pass description: ``Train Ticket: <origin> to <destination>``.

    Falls back to the static — and therefore Polish-localizable — DESCRIPTION
    when no route was parsed; dynamic station names cannot be localized
    because Wallet ``.strings`` keys match literal strings only.
    """
    if ticket.from_station and ticket.to_station:
        return f"Train Ticket: {ticket.from_station} to {ticket.to_station}"
    if ticket.from_station or ticket.to_station:
        return f"Train Ticket: {ticket.from_station or ticket.to_station}"
    return DESCRIPTION


def _tz_name(value: datetime) -> str | None:
    """IANA time-zone name of a tz-aware datetime, when available."""
    key = getattr(value.tzinfo, "key", None)  # zoneinfo.ZoneInfo exposes .key
    return key if isinstance(key, str) else None


def _person_name(full_name: str) -> dict[str, str]:
    """Split a display name into a SemanticTagType.PersonNameComponents."""
    parts = full_name.strip().split()
    if not parts:
        return {}
    if len(parts) == 1:
        return {"givenName": parts[0]}
    return {"givenName": " ".join(parts[:-1]), "familyName": parts[-1]}


def _total_price(ticket: TicketData) -> dict[str, str] | None:
    """SemanticTagType.CurrencyAmount for the PLN price, when parseable."""
    raw = (ticket.price_pln or "").replace("\xa0", "").replace(" ", "").replace(",", ".")
    try:
        amount = Decimal(raw)
    except InvalidOperation:
        return None
    return {"amount": str(amount), "currencyCode": ticket.currency or "PLN"}


def _semantic_tags(ticket: TicketData) -> dict[str, object]:
    """Wallet semantic tags for a train ``boardingPass`` (Apple docs:
    "Use the boarding pass type for transit passes like airline boarding
    passes, train tickets, and bus tickets"). Only tags backed by ticket
    data are emitted; optional tags are omitted rather than emptied.
    """
    semantics: dict[str, object] = {"transitProvider": "PKP Intercity"}

    if ticket.train_no:
        semantics["vehicleNumber"] = ticket.train_no
    if ticket.train_name:
        semantics["vehicleName"] = ticket.train_name
    if ticket.from_station:
        semantics["departureStationName"] = ticket.from_station
    if ticket.to_station:
        semantics["destinationStationName"] = ticket.to_station

    if ticket.valid_from:
        semantics["originalDepartureDate"] = ticket.valid_from.isoformat()
        if tz := _tz_name(ticket.valid_from):
            semantics["departureLocationTimeZone"] = tz
    if ticket.valid_until:
        semantics["originalArrivalDate"] = ticket.valid_until.isoformat()
        if tz := _tz_name(ticket.valid_until):
            semantics["destinationLocationTimeZone"] = tz
    if ticket.valid_from and ticket.valid_until:
        semantics["duration"] = int((ticket.valid_until - ticket.valid_from).total_seconds())

    if ticket.issuer_pnr:
        semantics["confirmationNumber"] = ticket.issuer_pnr
    if ticket.coach:
        semantics["carNumber"] = ticket.coach
    if ticket.seat:
        semantics["seats"] = [{"seatNumber": seat.strip()} for seat in ticket.seat.split(",") if seat.strip()]
    if ticket.passengers:
        name = _person_name(ticket.passengers[0])
        if name:
            semantics["passengerName"] = name
    if price := _total_price(ticket):
        semantics["totalPrice"] = price

    return semantics


def build_pass(ticket: TicketData, settings: Settings) -> dict:
    """Map ticket data to a ``boardingPass``-style pass dictionary."""
    train_value = " ".join(x for x in (ticket.train_category, ticket.train_no, ticket.train_name) if x)

    header_fields = [
        f
        for f in (
            _field("train", "TRAIN", train_value) if train_value else None,
            _field("class", "CLASS", ticket.travel_class) if ticket.travel_class else None,
        )
        if f
    ]

    # Apple's boarding-pass convention (PassKit PG listing 4-2): primary labels
    # carry the place names and the values a short code — Wallet renderers join
    # the labels with "to" ("Kraków Gł. to Berlin Gesundbrunnen"), so the big
    # values carry the departure/arrival times instead. Without a parsed time,
    # fall back to the country code (still short); the station name is the last
    # resort so the value never just duplicates the label.
    dep_time = ticket.valid_from.strftime("%H:%M") if ticket.valid_from else ""
    arr_time = ticket.valid_until.strftime("%H:%M") if ticket.valid_until else ""

    primary_fields = [
        f
        for f in (
            (
                _field("origin", ticket.from_station, dep_time or ticket.from_country or ticket.from_station)
                if ticket.from_station
                else None
            ),
            (
                _field("destination", ticket.to_station, arr_time or ticket.to_country or ticket.to_station)
                if ticket.to_station
                else None
            ),
        )
        if f
    ]

    # Dates only (times are the primary values; the full validity window is on
    # the back of the pass).
    secondary_fields = [
        f
        for f in (
            _date_field("departure", "DEPARTURE", ticket.valid_from),
            _date_field("arrival", "ARRIVAL", ticket.valid_until),
        )
        if f
    ]

    auxiliary_fields = [
        f
        for f in (
            _field("coach", "COACH", ticket.coach) if ticket.coach else None,
            _field("seat", "SEAT", ticket.seat) if ticket.seat else None,
            _field("passenger", "PASSENGER", ticket.passengers[0]) if ticket.passengers else None,
        )
        if f
    ]

    back_fields = _back_fields(ticket)

    # Optional keys (beacons, locations, authenticationToken, webServiceURL)
    # are omitted entirely when unused — per the pass.json reference they must
    # not appear empty, and `authenticationToken` is a string (never null).
    boarding_pass: dict[str, object] = {
        "transitType": "PKTransitTypeTrain",
        "headerFields": header_fields,
        "primaryFields": primary_fields,
        "secondaryFields": secondary_fields,
        "auxiliaryFields": auxiliary_fields,
        "backFields": back_fields,
    }
    semantics = _semantic_tags(ticket)
    if semantics:
        boarding_pass["semantics"] = semantics

    barcode: dict[str, object] = {
        "format": "PKBarcodeFormatAztec",
        # The raw UIC 918.3 payload is binary; latin-1 maps bytes 1:1
        # and `messageEncoding: iso-8859-1` restores them on scan.
        "message": ticket.raw_payload.decode("latin-1"),
        "messageEncoding": "iso-8859-1",
    }
    alt_text = ticket.ticket_no or ticket.issuer_pnr
    if alt_text:
        barcode["altText"] = alt_text

    pass_dict: dict[str, object] = {
        "formatVersion": 1,
        "serialNumber": pass_serial(ticket),
        "description": _description(ticket),
        "organizationName": "PKP Intercity",
        "sharingProhibited": True,
        "foregroundColor": FG_COLOR,
        "backgroundColor": BG_COLOR,
        "labelColor": LABEL_COLOR,
        "boardingPass": boarding_pass,
        "barcodes": [barcode],
    }

    if settings.apple_team_id:
        pass_dict["teamIdentifier"] = settings.apple_team_id
    if settings.apple_pass_type_id:
        pass_dict["passTypeIdentifier"] = settings.apple_pass_type_id
    if ticket.valid_from:
        pass_dict["relevantDate"] = ticket.valid_from.isoformat()
    if ticket.valid_until:
        pass_dict["expirationDate"] = ticket.valid_until.isoformat()

    return pass_dict


def _back_fields(t: TicketData) -> list[dict]:
    fields: list[dict] = []

    def add(key: str, label: str, value: object) -> None:
        if value:
            fields.append(_field(key, label, str(value)))

    add("passengers", "Passengers", "\n".join(t.passengers))
    add("tariff", "Tariff", t.tariff)
    add("price", "Price", t.price_label)
    add("ticket_no", "Ticket no", t.ticket_no)
    add("pnr", "Booking reference", t.issuer_pnr)
    add("reference_no", "Reference no", t.reference_no)
    add("payment", "Payment", " · ".join(x for x in (t.payment_method, t.payment_no) if x))
    add("purchased", "Purchased", t.purchased)
    if t.carriers:
        carrier_field = _field("carriers", "Carriers", carrier_names(t.carriers))
        if links := carrier_links(t.carriers):
            carrier_field["attributedValue"] = links
        fields.append(carrier_field)
    add("validity", "Valid", t.validity_label)

    # Fixed enumeration of seat descriptions so the whole value can be
    # localized via pass.strings (see POLISH_TRANSLATIONS).
    parts = [SEAT_MARKER_LABELS.get(t.seat_marker, ""), *t.seat_attrs]
    seat_details = ", ".join(p for p in parts if p)
    if seat_details:
        add("seat_details", "Seat details", seat_details)

    if t.barcode_count > 1:
        add("barcode_note", "Barcodes", f"{t.barcode_count}")
    if t.signature_validated:
        add("signature", "Signature", "verified")
    return fields
