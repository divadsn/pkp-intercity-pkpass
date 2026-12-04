"""Parse human-readable display fields from the PKP Intercity PDF text layer.

PKP Intercity issues tickets in several PDF layouts. Each has its own parser;
:func:`detect_layout` picks the right one from stable marker phrases:

``international``
    Bilingual (PL/EN) CIV ticket for cross-border trips. Every label is
    printed as a ``polski / english`` pair (``ważny / valid:``,
    ``Nr biletu / Ticket no`` …). Carries a UIC 918.3 barcode.
``domestic``
    Polish-only e-ticket bought on intercity.pl / the app
    (``BILET NR WH 12345678 KOD 1234``). Exists in two visual variants: an
    inline one (``Data odjazdu / przyjazdu: …``, ``Wagon: 11, klasa 2``) and a
    labelled grid (``ODJAZD 17:57 DATA 29.01.2026 … POCIĄG 6520 …``).
``etravel``
    Ticket sold through a reseller (Etravel, ``Bilet nr WL 12345678``) with an
    itinerary table ``relacja | przew. | poc. | kl. | wagon | miejsca``.

Most regexes run over the whitespace-normalized single-line text; a few
fields that have no reliable textual anchor (station names in the domestic
layout, ticket types) are read line by line. All parsers are fault-tolerant:
a failing anchor just leaves the corresponding field empty.
"""

from __future__ import annotations

import re
from datetime import datetime, timedelta
from io import BytesIO
from zoneinfo import ZoneInfo

from pydantic import BaseModel, Field
from pypdf import PdfReader

WARSAW = ZoneInfo("Europe/Warsaw")

# RICS code of PKP Intercity, used as the carrier of domestic tickets so the
# back of the pass shows "PKP Intercity" (with link) like international ones.
PKP_INTERCITY_RICS = "1251"

_WS_RE = re.compile(r"\s+")
_L = "A-Za-zĄąĆćĘęŁłŃńÓóŚśŻżŹź"
_LOWER = "a-ząćęłńóśźż"
_DATE = r"\d{2}\.\d{2}\.\d{4}"
_TIME = r"\d{2}:\d{2}"
_TICKET_NO = r"[A-Z]{2}\s?\d{6,}"
_COUNTRY = r"(?:PL|DE|CZ|SK|AT|HU|LT|UA|NL|BE|FR|IT|CH|DK|SE|NO|FI|EE|LV|BG|RO|SI|HR|RS|MD|LU|IE|PT|ES|GR)"
_STATION = rf"[{_L}][{_L}\.\-'’ ]*?\({_COUNTRY}\)"

# Seat position words → the single-letter markers printed next to seat numbers.
POSITION_MARKERS = {"okno": "o", "środek": "ś", "korytarz": "k"}

# Seat / coach attributes: canonical English value (the localization key, see
# pass_json.POLISH_TRANSLATIONS) → the phrases that announce it in any layout.
# Order here is the order attributes are reported in.
SEAT_ATTRIBUTES: dict[str, re.Pattern[str]] = {
    "place at a table": re.compile(r"przy stoliku|place at the table", re.I),
    "compartment": re.compile(r"wagon przedziałowy|compartment", re.I),
    "open coach": re.compile(r"wagon bez przedziałów|wagon bezprzedziałowy|open coach", re.I),
    "quiet zone": re.compile(r"strefa ciszy|quiet zone", re.I),
    "travelling with a child": re.compile(r"osoba z dzieckiem", re.I),
}

# A seat number followed by its position marker ("52 o", "57 ś", "88 śOsoba z
# dzieckiem"). The marker must not run into a lowercase letter, so words such
# as "okno" are not mistaken for markers.
_SEAT_TOKEN_RE = re.compile(rf"(\d{{1,3}})\s*([ośkm])(?![{_LOWER}])")
# The legend that closes the seat block: "o - okno", "ś - środek, o - okno".
_SEAT_LEGEND_RE = re.compile(r"\s[ośkm]\s*-\s*(?:okno|środek|korytarz)")


class ParsedPdf(BaseModel):
    """Display fields parsed from the PDF text layer (best effort)."""

    layout: str = ""
    from_station: str = ""
    from_country: str = ""
    to_station: str = ""
    to_country: str = ""
    valid_from: datetime | None = None
    valid_until: datetime | None = None
    train_category: str = ""
    train_no: str = ""
    train_name: str = ""
    travel_class: str = ""
    coach: str = ""
    seat: str = ""
    seat_marker: str = ""
    seat_attrs: list[str] = Field(default_factory=list)
    passengers_raw: str = ""
    tariff: str = ""
    ticket_no: str = ""
    reference_no: str = ""
    price_pln: str = ""
    price_eur: str = ""
    payment_method: str = ""
    payment_no: str = ""
    purchased: str = ""
    carriers: str = ""


def normalize(text: str) -> str:
    """Collapse all whitespace (incl. newlines) into single spaces."""
    return _WS_RE.sub(" ", text).strip()


def detect_layout(text: str) -> str:
    """Return ``international``, ``etravel``, ``domestic`` or ``""`` (unknown)."""
    s = normalize(text)
    if re.search(r"PRZEWOŹNICY\s*/\s*CARRIERS|ważny\s*/\s*valid:", s):
        return "international"
    if re.search(r"to Twój plan podróży|Wystawca:", s) or re.search(rf"\bBilet nr\s+{_TICKET_NO}", s):
        return "etravel"
    if re.search(rf"\bBILET NR\s+{_TICKET_NO}", s):
        return "domestic"
    return ""


def parse_text(text: str) -> ParsedPdf:
    """Parse the text layer of any supported ticket layout."""
    layout = detect_layout(text)
    parser = {"etravel": _parse_etravel, "domestic": _parse_domestic}.get(layout, _parse_international)
    out = parser(text)
    out.layout = layout
    return out


def parse_pdf_bytes(pdf_bytes: bytes) -> ParsedPdf:
    try:
        reader = PdfReader(BytesIO(pdf_bytes))
        text = "\n".join(filter(None, (page.extract_text() or "" for page in reader.pages)))
    except Exception:
        return ParsedPdf()
    return parse_text(text)


# --------------------------------------------------------------------------
# International (CIV, bilingual PL/EN)
# --------------------------------------------------------------------------

ROUTE_RE = re.compile(rf"({_STATION})\s+({_STATION})")
# Validity comes in two shapes: cross-midnight tickets repeat the end date
# ("23.09.2026 21:35 - 24.09.2026 06:37"), same-day tickets print a single
# date with a trailing comma ("27.09.2026, 16:44-23:43"). The end date is
# therefore optional; when absent the start date is reused.
VALIDITY_RE = re.compile(rf"ważny\s*/\s*valid:\s*({_DATE}),?\s+({_TIME})\s*-\s*(?:({_DATE}),?\s+)?({_TIME})")
# Train names may contain spaces and dashes ("Berlin-Warszawa Express"); the
# name ends where the coach line ("272, 1 Klasa / Class") starts.
TRAIN_RE = re.compile(rf"Pociąg:\s*(\d+)(?:\s+([{_L}][{_L}\-'’ ]*?))?(?=\s+\d)")
COACH_CLASS_RE = re.compile(r"(\d{1,5}),\s*(\d)\s*Klasa\s*/\s*Class(.*?)(?=\s\d{1,3}\s*[ośkm]\s)")
# The seat line prints the position marker twice — the bare letter followed
# by the same letter starting the position word: "52 o o - okno / window",
# "57 ś ś - środek / middle", "k k - korytarz / aisle".
SEAT_RE = re.compile(r"(\d{1,3})\s+([ośkm])\s+\2\s*-\s*[" + _L + r"]+\s*/\s*(window|middle|aisle)")
# The tariff table row runs together in the text layer as
# "<amount> <tariff name> <offer no> <refund/exchange policy> ... Cena / Price"
# (e.g. "1x SuperPromo International 66 bez wymiany i zwrotu / ..."). Only the
# amount + tariff name belong in the field; stop at the offer number followed
# by the policy ("bez ...", "z <date>", a bare date) or the next header.
TARIFF_RE = re.compile(
    rf"Wymiana do\s*/\s*Exchange to\s+(\d+x\s+[{_L}][{_L}\-\'’ ]*?)"
    r"(?=\s+(?:\d{1,4}\s+)?(?:bez\s|z\s\d|\d{2}\.\d{2}\.\d{4}|Cena\s*/\s*Price))"
)
TOTAL_RE = re.compile(r"SUMA\s*/\s*TOTAL\s+([\d ,\.]+?)\s*zł(?:\s*/\s*([\d ,\.]+?)\s*€)?")
TICKET_NO_RE = re.compile(
    r"Nr biletu\s*/\s*Ticket no\s+Bilet\s*\+\s*rezerwacja\s*/\s*Ticket\s*\+\s*reservation"
    rf"\s+[\d ,\.]+?zł(?:\s*/\s*[\d ,\.]+?€)?\s+({_TICKET_NO})"
)
REF_RE = re.compile(r"Nr referencyjny\s*/\s*Reference no\s+(\d+)")
PAYMENT_RE = re.compile(r"Sposób płatności\s*/\s*Payment method\s+(.*?)\s+Zakupiono\s*/\s*Purchased")
PAYMENT_NO_RE = re.compile(r"Nr płatności\s*/\s*Payment no\s+(\d+)")
PURCHASED_RE = re.compile(rf"Zakupiono\s*/\s*Purchased\s+({_DATE})\s+({_TIME})")
CARRIERS_RE = re.compile(r"PRZEWOŹNICY\s*/\s*CARRIERS\s+([\d ,]+?)\s+BILET\s*/\s*TICKET")
PAX_RE = re.compile(r"PASAŻEROWIE\s*/\s*PASSENGERS\s+(.*?)\s+SUMA\s*/\s*TOTAL")
PAX_COUNT_RE = re.compile(r"\s*\d+\s*[x×]\s+[" + _L + r"]+\s*/\s*[" + _L + r"]+\s*$")


def _parse_international(text: str) -> ParsedPdf:
    out = ParsedPdf()
    s = normalize(text)

    if m := ROUTE_RE.search(s):
        out.from_station, out.from_country = _split_station(m.group(1))
        out.to_station, out.to_country = _split_station(m.group(2))

    if m := VALIDITY_RE.search(s):
        _set_schedule(out, m.group(1), m.group(2), m.group(3), m.group(4))

    if m := TRAIN_RE.search(s):
        out.train_no = m.group(1)
        out.train_name = (m.group(2) or "").strip()

    if m := COACH_CLASS_RE.search(s):
        out.coach = m.group(1)
        out.travel_class = m.group(2)
        out.seat_attrs = _seat_attrs(m.group(3))

    if m := SEAT_RE.search(s):
        out.seat = m.group(1)
        out.seat_marker = m.group(2) or ""

    if m := TOTAL_RE.search(s):
        out.price_pln = m.group(1).strip()
        out.price_eur = (m.group(2) or "").strip()

    if m := TARIFF_RE.search(s):
        out.tariff = m.group(1).strip()

    if m := TICKET_NO_RE.search(s):
        out.ticket_no = _ticket_no(m.group(1))

    if m := REF_RE.search(s):
        out.reference_no = m.group(1)

    if m := PAYMENT_RE.search(s):
        out.payment_method = m.group(1).strip()

    if m := PAYMENT_NO_RE.search(s):
        out.payment_no = m.group(1)

    if m := PURCHASED_RE.search(s):
        out.purchased = f"{m.group(1)} {m.group(2)}"

    if m := CARRIERS_RE.search(s):
        out.carriers = re.sub(r"\s*,\s*", ", ", m.group(1).strip())

    if m := PAX_RE.search(s):
        out.passengers_raw = PAX_COUNT_RE.sub("", m.group(1)).strip(" ,")

    return out


# --------------------------------------------------------------------------
# Domestic (intercity.pl e-ticket, both inline and labelled-grid variants)
# --------------------------------------------------------------------------

DOM_TICKET_NO_RE = re.compile(rf"BILET NR\s+({_TICKET_NO})")
DOM_PAX_RE = re.compile(r"PODRÓŻNY\s+(.+?)\s+(?:CENA|BILET)\b")
DOM_PRICE_RE = re.compile(r"\bCENA\s+([\d ]+,\d{2})\s*zł")
# Inline variant.
DOM_DATES_RE = re.compile(rf"Data odjazdu\s*/\s*przyjazdu:\s*({_DATE})\s+({_DATE})?")
DOM_TIMES_RE = re.compile(rf"Godzina odjazdu\s*/\s*przyjazdu:\s*({_TIME})\s+({_TIME})")
DOM_TRAIN_RE = re.compile(r"Pociąg:\s*(\d+)(?:\s+([^\d:]+?))?\s+Wagon:\s*(\d+),\s*klasa\s*(\d)")
# Labelled-grid variant.
DOM_GRID_DEP_RE = re.compile(rf"\bODJAZD\s+({_TIME})\s+DATA\s+({_DATE})")
DOM_GRID_ARR_RE = re.compile(rf"\bPRZYJAZD\s+({_TIME})\s+DATA\s+({_DATE})")
DOM_GRID_TRAIN_RE = re.compile(r"\bPOCIĄG\s+(\d+)(?:\s+([^\d:]+?))?\s+WAGON\s+(\d+)\s+klasa\s*(\d)")
# Shared.
DOM_SEATS_RE = re.compile(r"(?:Miejsca:|\bMIEJSCA)\s+(.*?)(?=" + _SEAT_LEGEND_RE.pattern + r"|Składowe ceny|$)", re.I)
DOM_OFFER_RE = re.compile(r"PRZEJAZD (?:TAM|POWRÓT)\s*(?:\(\d+\)\s*)?(.+?)\s+Bilet\b")
DOM_PAYMENT_RE = re.compile(r"(?:Sposób płatności|PŁATNOŚĆ)\s+(.+?)\s+Nr płatności:\s*(\d+)")
DOM_PURCHASED_RE = re.compile(rf"Data i godzina zakupu\s+({_DATE})\s+({_TIME})", re.I)
DOM_REF_RE = re.compile(r"Numer referencyjny\s+(\d+)", re.I)


def _parse_domestic(text: str) -> ParsedPdf:
    out = ParsedPdf()
    s = normalize(text)
    lines = _lines(text)

    if m := DOM_TICKET_NO_RE.search(s):
        out.ticket_no = _ticket_no(m.group(1))

    if m := DOM_PAX_RE.search(s):
        out.passengers_raw = m.group(1).strip()

    if m := DOM_PRICE_RE.search(s):
        out.price_pln = m.group(1).strip()

    # Station names have no label: they are the two lines right before the
    # schedule block ("Data odjazdu …" inline, "ODJAZD" in the grid variant).
    anchor = _find_line(lines, lambda ln: ln.startswith("Data odjazdu") or ln == "ODJAZD")
    if anchor is not None and anchor >= 2:
        out.from_station, out.to_station = lines[anchor - 2], lines[anchor - 1]

    if (dates := DOM_DATES_RE.search(s)) and (times := DOM_TIMES_RE.search(s)):
        _set_schedule(out, dates.group(1), times.group(1), dates.group(2), times.group(2))
    elif (dep := DOM_GRID_DEP_RE.search(s)) and (arr := DOM_GRID_ARR_RE.search(s)):
        _set_schedule(out, dep.group(2), dep.group(1), arr.group(2), arr.group(1))

    if m := DOM_TRAIN_RE.search(s) or DOM_GRID_TRAIN_RE.search(s):
        out.train_no = m.group(1)
        out.train_name = (m.group(2) or "").strip()
        out.coach = m.group(3)
        out.travel_class = m.group(4)

    if m := DOM_SEATS_RE.search(s):
        _set_seats(out, m.group(1))

    ticket_types = _ticket_types(lines)
    offer = m.group(1).strip() if (m := DOM_OFFER_RE.search(s)) else ""
    out.tariff = ", ".join([*ticket_types, offer] if offer else ticket_types)

    if m := DOM_PAYMENT_RE.search(s):
        out.payment_method = m.group(1).strip()
        out.payment_no = m.group(2)

    if m := DOM_PURCHASED_RE.search(s):
        out.purchased = f"{m.group(1)} {m.group(2)}"

    if m := DOM_REF_RE.search(s):
        out.reference_no = m.group(1)

    if re.search(r"Przewoźnik\s*/\s*sprzedawca\s+PKP Intercity", s, re.I):
        out.carriers = PKP_INTERCITY_RICS

    return out


def _ticket_types(lines: list[str]) -> list[str]:
    """Ticket types listed under the ``BILET`` heading, e.g.
    ``["1x BEZPŁ. Ulga 100%", "1x Bilet normalny"]``. A discount line
    (``Ulga …``) belongs to the ticket type above it.
    """
    start = _find_line(lines, lambda ln: ln == "BILET")
    if start is None:
        return []
    types: list[str] = []
    for line in lines[start + 1 :]:
        if re.match(r"\d+\s*x\s", line):
            types.append(line)
        elif line.startswith("Ulga") and types:
            types[-1] = f"{types[-1]} {line}"
        else:
            break
    return types


# --------------------------------------------------------------------------
# Etravel reseller ticket
# --------------------------------------------------------------------------

ET_TICKET_NO_RE = re.compile(rf"\bBilet\s+nr\s+({_TICKET_NO})")
ET_PAX_RE = re.compile(r"Informacje o podróży\s+(.+?)\s+to Twój plan podróży")
ET_ROUTE_RE = re.compile(r"Należność \(zł\)\s+(.+?)\s*->\s*(.+?)\s+\(\d+\s*km\)")
# Itinerary row: "10:00 - 12:30 01.01.2026 PKP IC TLK 12345 1 11 Wagon
# przedziałowy 86 okno". The coach description between coach and seat number
# is optional.
ET_TIMES_RE = re.compile(rf"({_TIME})\s*-\s*({_TIME})\s+({_DATE})")
ET_RIDE_RE = re.compile(
    rf"{_TIME}\s*-\s*{_TIME}\s+{_DATE}\s+(.+?)\s+([A-Z]{{2,4}})\s+(\d+)\s+(\d)\s+(\d+)\s+(.*?)\s*(\d{{1,3}})\s+(okno|środek|korytarz)\b"
)
ET_OFFER_RE = re.compile(r"Przejazd osób\s+(\d+)\s+(.+?)\s+(?:\d+\s+)?([A-Z]-.+?)\s+\d+%")
ET_PRICE_RE = re.compile(r"Razem\s+w tym VAT\s+([\d ]+[.,]\d{2})\s*zł")
ET_PAYMENT_RE = re.compile(r"Sposób płatności:\s*(.+?)\s+Bilet\s+nr\b")
ET_PURCHASED_RE = re.compile(rf"Bilet zakupiono:\s*({_DATE})\s+({_TIME})")
ET_REF_RE = re.compile(r"Nr referencyjny:\s*(\d+)")


def _parse_etravel(text: str) -> ParsedPdf:
    out = ParsedPdf()
    s = normalize(text)

    if m := ET_TICKET_NO_RE.search(s):
        out.ticket_no = _ticket_no(m.group(1))

    if m := ET_PAX_RE.search(s):
        out.passengers_raw = m.group(1).strip()

    # The itinerary table wraps long station names onto several lines; the
    # billing row repeats the route on a single line, so read it from there.
    if m := ET_ROUTE_RE.search(s):
        out.from_station, out.to_station = m.group(1).strip(), m.group(2).strip()

    if m := ET_TIMES_RE.search(s):
        _set_schedule(out, m.group(3), m.group(1), None, m.group(2))

    if m := ET_RIDE_RE.search(s):
        if m.group(1).strip() in ("PKP IC", "PKP Intercity"):
            out.carriers = PKP_INTERCITY_RICS
        out.train_category = m.group(2)
        out.train_no = m.group(3)
        out.travel_class = m.group(4)
        out.coach = m.group(5)
        out.seat_attrs = _seat_attrs(m.group(6))
        out.seat = m.group(7)
        out.seat_marker = POSITION_MARKERS[m.group(8)]

    if m := ET_OFFER_RE.search(s):
        discount = m.group(2).strip()
        parts = [f"{m.group(1)}x {m.group(3).strip()}"]
        if discount not in ("—", "-", "–"):
            parts.append(discount)
        out.tariff = ", ".join(parts)

    if m := ET_PRICE_RE.search(s):
        out.price_pln = m.group(1).strip().replace(".", ",")

    if m := ET_PAYMENT_RE.search(s):
        out.payment_method = m.group(1).strip()

    if m := ET_PURCHASED_RE.search(s):
        out.purchased = f"{m.group(1)} {m.group(2)}"

    if m := ET_REF_RE.search(s):
        out.reference_no = m.group(1)

    return out


# --------------------------------------------------------------------------
# Helpers
# --------------------------------------------------------------------------


def _lines(text: str) -> list[str]:
    return [line.strip() for line in text.splitlines() if line.strip()]


def _find_line(lines: list[str], predicate) -> int | None:
    return next((i for i, line in enumerate(lines) if predicate(line)), None)


def _ticket_no(value: str) -> str:
    """Normalize ``WH12345678`` / ``WH 12345678`` to ``WH 12345678``."""
    m = re.match(r"([A-Z]{2})\s*(\d+)", value)
    return f"{m.group(1)} {m.group(2)}" if m else value.strip()


def _set_seats(out: ParsedPdf, block: str) -> None:
    """Fill seat fields from a seat block such as ``84 ś, 86 o Osoba z
    dzieckiem``. Several seats are joined with ``", "``; the position marker
    is kept only when it is the same for every seat.
    """
    seats = _SEAT_TOKEN_RE.findall(block)
    if seats:
        out.seat = ", ".join(number for number, _ in seats)
        markers = {marker for _, marker in seats}
        out.seat_marker = markers.pop() if len(markers) == 1 else ""
    out.seat_attrs = _seat_attrs(block)


def _seat_attrs(value: str) -> list[str]:
    return [attr for attr, pattern in SEAT_ATTRIBUTES.items() if pattern.search(value)]


def _set_schedule(out: ParsedPdf, dep_date: str, dep_time: str, arr_date: str | None, arr_time: str) -> None:
    """Set departure/arrival. Without an arrival date the departure date is
    reused, rolling over to the next day when the arrival time is earlier.
    """
    out.valid_from = _localize(dep_date, dep_time)
    out.valid_until = _localize(arr_date or dep_date, arr_time)
    if not arr_date and out.valid_until < out.valid_from:
        out.valid_until += timedelta(days=1)


def _split_station(value: str) -> tuple[str, str]:
    value = value.strip()
    m = re.search(r"\(([A-Z]{2})\)$", value)
    code = m.group(1) if m else ""
    name = re.sub(r"\s*\([A-Z]{2}\)$", "", value).strip()
    return name, code


def _localize(date: str, time: str) -> datetime:
    return datetime.strptime(f"{date} {time}", "%d.%m.%Y %H:%M").replace(tzinfo=WARSAW)
