"""End-to-end conversion pipeline shared by the CLI and the web app."""

from __future__ import annotations

import re
from typing import NamedTuple

from pkp_pkpass.config import Settings, get_settings
from pkp_pkpass.extract import NoBarcodeError, extract_from_bytes
from pkp_pkpass.icons import get_icons
from pkp_pkpass.models import TicketData
from pkp_pkpass.pass_json import build_pass, localization_files, pass_serial
from pkp_pkpass.pdf_text import ParsedPdf, parse_pdf_bytes
from pkp_pkpass.pkpass import PassSigner, SigningNotConfiguredError, build_pkpass


class ConversionResult(NamedTuple):
    """Outcome of a PDF → .pkpass conversion."""

    pkpass_bytes: bytes
    signed: bool
    filename: str


def _filename_slug(value: str) -> str:
    """Collapse everything that is not alphanumeric into single dashes."""
    return re.sub(r"[^0-9A-Za-z]+", "-", value).strip("-")


def pkpass_filename(ticket: TicketData) -> str:
    """Human-friendly .pkpass download filename based on the ticket number.

    Falls back to the booking reference (from the barcode) and finally to
    the deterministic pass serial when the PDF text layer yielded nothing
    usable — so the name is always present and unique per ticket.
    """
    stem = _filename_slug(ticket.ticket_no or ticket.issuer_pnr) or pass_serial(ticket)
    return f"pkp-intercity-{stem}.pkpass"


def build_ticket_data(barcodes, parsed: ParsedPdf) -> TicketData:
    """Merge the first barcode's interpretation with parsed PDF text fields."""
    barcode = barcodes[0]
    travelers = barcode.travelers or ([parsed.passengers_raw] if parsed.passengers_raw else [])
    issuing = ((barcode.interpretation.get("records") or {}).get("U_FLEX") or {}).get("issuingDetail") or {}

    return TicketData(
        raw_payload=barcode.raw_payload,
        signature_key_id=str(barcode.interpretation.get("signatureKeyId") or ""),
        signature_validated=barcode.interpretation.get("validated") == "true",
        barcode_count=len(barcodes),
        issuer_name=issuing.get("issuerName") or "",
        issuer_pnr=barcode.issuer_pnr,
        currency=issuing.get("currency") or "",
        passengers=travelers,
        from_station=parsed.from_station,
        from_country=parsed.from_country,
        to_station=parsed.to_station,
        to_country=parsed.to_country,
        carriers=parsed.carriers,
        valid_from=parsed.valid_from,
        valid_until=parsed.valid_until,
        train_category=parsed.train_category,
        train_no=parsed.train_no,
        train_name=parsed.train_name,
        travel_class=parsed.travel_class,
        coach=parsed.coach,
        seat=parsed.seat,
        seat_marker=parsed.seat_marker,
        seat_attrs=parsed.seat_attrs,
        tariff=parsed.tariff,
        ticket_no=parsed.ticket_no,
        reference_no=parsed.reference_no,
        price_pln=parsed.price_pln,
        price_eur=parsed.price_eur,
        payment_method=parsed.payment_method,
        payment_no=parsed.payment_no,
        purchased=parsed.purchased,
    )


def convert_pdf_to_pkpass(pdf_bytes: bytes, settings: Settings | None = None) -> ConversionResult:
    """Convert ticket PDF bytes into .pkpass bytes.

    Returns a :class:`ConversionResult` with the pass bytes, whether they are
    signed, and a unique download filename. Raises :class:`NoBarcodeError`
    when no ticket barcode was found and :class:`SigningNotConfiguredError` when
    signing is required but not configured.
    """
    settings = settings or get_settings()

    barcodes = extract_from_bytes(pdf_bytes)
    if not barcodes:
        raise NoBarcodeError("No ticket barcode found in the PDF")

    ticket = build_ticket_data(barcodes, parse_pdf_bytes(pdf_bytes))
    pass_dict = build_pass(ticket, settings)

    signer: PassSigner | None = None
    if settings.signing_configured:
        signer = PassSigner.from_settings(settings)
    elif not settings.allow_unsigned:
        raise SigningNotConfiguredError(
            "Pass signing is required (ALLOW_UNSIGNED=false) but Apple credentials "
            "are not configured; see the README for the certificate setup."
        )

    return ConversionResult(
        pkpass_bytes=build_pkpass(pass_dict, get_icons(settings.icons_dir), signer, localization_files()),
        signed=signer is not None,
        filename=pkpass_filename(ticket),
    )
