"""Extract the raw ticket barcode payload (and its interpretation) from a PDF.

International tickets carry a UIC 918.3 Aztec code (``#UT…``), which
ticket-decoder interprets. Domestic and reseller tickets carry PKP
Intercity's own Aztec format (hex-encoded ASCII, e.g. ``33323137…``); it has
no interpretation but is embedded into the pass verbatim all the same.

Primary path: ``ticket_decoder.DecoderFacade.decode_files`` (renders the PDF and
reads the Aztec code). Fallback path: render with pypdfium2 + decode with
zxing-cpp, then interpret via ``DecoderFacade.decode_base64``.
"""

from __future__ import annotations

import base64
import json
import logging
import tempfile
from dataclasses import dataclass, field
from pathlib import Path

from ticket_decoder import DecoderFacade

logger = logging.getLogger(__name__)

# UIC 918.3 raw payload magics: legacy blocks start with '@' (or '#UT' for the
# newer compact envelope used by PKP Intercity).
UIC_MAGICS = (b"#UT", b"@")


class NoBarcodeError(Exception):
    """Raised when no ticket barcode could be found in the PDF."""


@dataclass
class Barcode:
    """One extracted Aztec payload plus whatever ticket-decoder made of it."""

    origin: str
    raw_payload: bytes
    interpretation: dict = field(default_factory=dict)

    @property
    def issuer_pnr(self) -> str:
        uflex = (self.interpretation.get("records") or {}).get("U_FLEX") or {}
        return (uflex.get("issuingDetail") or {}).get("issuerPNR", "")

    @property
    def travelers(self) -> list[str]:
        uflex = (self.interpretation.get("records") or {}).get("U_FLEX") or {}
        out: list[str] = []
        for tr in (uflex.get("travelerDetail") or {}).get("traveler") or []:
            name = " ".join(x for x in (tr.get("firstName"), tr.get("lastName")) if x)
            if name:
                out.append(name)
        return out


def extract_from_bytes(pdf_bytes: bytes) -> list[Barcode]:
    """Extract barcodes from PDF content held in memory."""
    with tempfile.TemporaryDirectory(prefix="pkp-pkpass-") as tmp:
        path = Path(tmp) / "ticket.pdf"
        path.write_bytes(pdf_bytes)
        return extract_from_path(path)


def extract_from_path(path: Path) -> list[Barcode]:
    """Extract barcodes from a PDF file on disk."""
    if not _is_readable_pdf(path):
        return []

    facade = DecoderFacade()
    results: dict[str, str] = {}
    try:
        results = facade.decode_files(str(path)) or {}
    except Exception as exc:  # pragma: no cover - defensive
        logger.warning("decode_files failed for %s: %s", path, exc)

    barcodes: list[Barcode] = []
    for origin, payload_json in sorted(results.items()):
        try:
            data = json.loads(payload_json)
        except TypeError, ValueError:
            continue
        raw_b64 = data.get("raw")
        if not raw_b64:
            continue
        try:
            raw = base64.b64decode(raw_b64)
        except TypeError, ValueError:
            continue
        barcodes.append(Barcode(origin=origin, raw_payload=raw, interpretation=data))

    if not barcodes:
        for raw in _zxing_fallback(path):
            interpretation: dict = {}
            try:
                interpreted = facade.decode_base64(base64.b64encode(raw).decode("ascii"))
                interpretation = json.loads(interpreted)
            except Exception as exc:
                logger.warning("decode_base64 fallback failed: %s", exc)
            barcodes.append(Barcode(origin="zxing", raw_payload=raw, interpretation=interpretation))

    return barcodes


def _is_readable_pdf(path: Path) -> bool:
    """Sanity-check the PDF with pypdf before handing it to the native decoder.

    ``DecoderFacade.decode_files`` can segfault on malformed input, so we only
    call it once the file parses as a structurally sound PDF.
    """
    try:
        from pypdf import PdfReader

        PdfReader(str(path))
        return True
    except Exception:
        return False


def _zxing_fallback(path: Path) -> list[bytes]:
    """Render PDF pages and read Aztec codes directly (deduplicated)."""
    try:
        import pypdfium2 as pdfium
        import zxingcpp
    except ImportError as exc:  # pragma: no cover - hard deps in practice
        logger.warning("zxing fallback unavailable: %s", exc)
        return []

    found: list[bytes] = []
    try:
        pdf = pdfium.PdfDocument(str(path))
        for page in pdf:
            for scale in (3, 4):
                try:
                    image = page.render(scale=scale).to_pil()
                    codes = zxingcpp.read_barcodes(image)
                except Exception as exc:
                    logger.debug("render/decode at scale %s failed: %s", scale, exc)
                    continue
                aztec = [c.bytes for c in codes if str(c.format) == "Aztec" and c.bytes]
                # Prefer a UIC 918.3 payload; otherwise take PKP's domestic format.
                payload = next((b for b in aztec if b.startswith(UIC_MAGICS)), aztec[0] if aztec else None)
                if payload and payload not in found:
                    found.append(payload)
                if found:
                    break
            if found:
                break
    except Exception as exc:
        logger.warning("zxing fallback failed for %s: %s", path, exc)
    return found
