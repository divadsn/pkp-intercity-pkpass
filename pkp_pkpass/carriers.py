"""RICS carrier-code mapping for the ``Carriers`` back field.

PKP Intercity international tickets list the participating carriers as RICS
organization codes (e.g. ``1080, 1251``) in the PDF text layer. This module
maps the codes relevant to PKP's international connections to their names and
websites so the pass can show ``Deutsche Bahn, PKP Intercity`` with tappable
links instead of raw numbers.

Codes verified against the zuegli project's carrier/logo tables
(https://github.com/TheEnbyperor/zuegli); unknown codes pass through as digits.
"""

from __future__ import annotations

# RICS organization code → (carrier name, website URL).
CARRIERS: dict[int, tuple[str, str]] = {
    80: ("Deutsche Bahn", "https://www.bahn.de"),
    1080: ("Deutsche Bahn", "https://www.bahn.de"),
    1180: ("Deutsche Bahn", "https://www.bahn.de"),
    1251: ("PKP Intercity", "https://www.intercity.pl"),
    1181: ("ÖBB", "https://www.oebb.at"),
    1154: ("České dráhy", "https://www.cd.cz"),
    1155: ("MÁV", "https://www.mav.hu"),
    1156: ("ZSSK", "https://www.slovakrail.sk"),
    1088: ("SNCB", "https://www.belgiantrain.be"),
    1188: ("SNCB", "https://www.belgiantrain.be"),
    1187: ("SNCF", "https://www.sncf.com"),
}


def carrier_names(carriers: str) -> str:
    """Map a raw carriers string like ``"1080, 1251"`` to display names.

    Unknown codes pass through unchanged (as digits), so no information is
    ever lost. Returns an empty string for empty input.
    """
    parts: list[str] = []
    for token in (t.strip() for t in carriers.split(",")):
        if not token:
            continue
        if token.isdigit() and (entry := CARRIERS.get(int(token))):
            parts.append(entry[0])
        else:
            parts.append(token)
    return ", ".join(parts)


def carrier_links(carriers: str) -> str | None:
    """Render Apple-Maps-style HTML links for the carriers back field.

    Every carrier is rendered as ``<a href="...">Name</a>`` when its website
    is known; unknown codes render as plain digits. Returns ``None`` when the
    input is empty, so callers can omit ``attributedValue`` entirely.
    """
    parts: list[str] = []
    for token in (t.strip() for t in carriers.split(",")):
        if not token:
            continue
        if token.isdigit() and (entry := CARRIERS.get(int(token))):
            name, url = entry
            parts.append(f'<a href="{url}">{name}</a>')
        else:
            parts.append(token)
    if not parts:
        return None
    return ", ".join(parts)
