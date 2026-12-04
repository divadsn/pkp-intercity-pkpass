"""Domain models for a converted ticket."""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, Field

SEAT_MARKER_LABELS = {
    "o": "window",
    "ś": "middle",
    "k": "aisle",
    "m": "middle",
}


class TicketData(BaseModel):
    """Normalized view of one ticket, merged from barcode + PDF text layer."""

    # --- barcode (UIC 918.3 / PKP domestic) ----------------------------------
    raw_payload: bytes
    signature_key_id: str = ""
    signature_validated: bool = False
    barcode_count: int = 1

    # --- interpreted barcode fields ----------------------------------------
    issuer_name: str = ""
    issuer_pnr: str = ""
    currency: str = ""
    passengers: list[str] = Field(default_factory=list)

    # --- route / schedule (PDF text layer) ---------------------------------
    from_station: str = ""
    from_country: str = ""
    to_station: str = ""
    to_country: str = ""
    carriers: str = ""
    valid_from: datetime | None = None
    valid_until: datetime | None = None
    train_category: str = ""
    train_no: str = ""
    train_name: str = ""

    # --- accommodation ------------------------------------------------------
    travel_class: str = ""
    coach: str = ""
    seat: str = ""
    seat_marker: str = ""
    seat_attrs: list[str] = Field(default_factory=list)

    # --- commercial ---------------------------------------------------------
    tariff: str = ""
    ticket_no: str = ""
    reference_no: str = ""
    price_pln: str = ""
    price_eur: str = ""
    payment_method: str = ""
    payment_no: str = ""
    purchased: str = ""

    @property
    def seat_label(self) -> str:
        parts = [self.seat]
        if self.seat_marker:
            parts.append(SEAT_MARKER_LABELS.get(self.seat_marker, self.seat_marker))
        return " · ".join(p for p in parts if p)

    @property
    def price_label(self) -> str:
        parts = []
        if self.price_pln:
            parts.append(f"{self.price_pln} zł")
        if self.price_eur:
            parts.append(f"{self.price_eur} €")
        return " / ".join(parts)

    @property
    def validity_label(self) -> str:
        if not self.valid_from:
            return ""
        fmt = "%d.%m.%Y %H:%M"
        start = self.valid_from.strftime(fmt)
        end = self.valid_until.strftime(fmt) if self.valid_until else ""
        return f"{start} – {end}" if end else start
