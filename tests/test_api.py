"""API tests for the FastAPI web app."""

from __future__ import annotations

import re
import zipfile
from io import BytesIO

from fastapi.testclient import TestClient

from pkp_pkpass.models import TicketData
from pkp_pkpass.pass_json import pass_serial
from pkp_pkpass.service import pkpass_filename
from pkp_pkpass.web.main import app
from tests.conftest import TICKET_PDF, requires_ticket

client = TestClient(app)


def test_index_page():
    response = client.get("/")
    assert response.status_code == 200
    assert "dropzone" in response.text


def test_health():
    assert client.get("/health").json() == {"status": "ok"}


def test_favicon_served():
    response = client.get("/favicon.ico")
    assert response.status_code == 200
    assert response.headers["content-type"] == "image/x-icon"
    assert response.content[:4] == b"\x00\x00\x01\x00"  # ICO magic


def test_convert_rejects_non_pdf():
    response = client.post(
        "/api/convert",
        files={"file": ("ticket.txt", b"hello world", "text/plain")},
    )
    assert response.status_code == 400
    assert response.json()["detail"] == "not_a_pdf"


def test_convert_rejects_pdf_without_barcode():
    # Starts with the PDF magic but contains no real PDF/barcode structure.
    response = client.post(
        "/api/convert",
        files={"file": ("fake.pdf", b"%PDF-1.4 not really a pdf", "application/pdf")},
    )
    assert response.status_code == 400
    assert response.json()["detail"] == "no_barcode"


def test_pkpass_filename_uses_ticket_no():
    ticket = TicketData(raw_payload=b"payload-a", ticket_no="WN 11111111", issuer_pnr="WNEPA11111111")
    assert pkpass_filename(ticket) == "pkp-intercity-WN-11111111.pkpass"


def test_pkpass_filename_sanitizes_and_falls_back():
    # non-alphanumerics collapse to single dashes
    dirty = TicketData(raw_payload=b"x", ticket_no="wn / 11 11--11.11??")
    assert pkpass_filename(dirty) == "pkp-intercity-wn-11-11-11-11.pkpass"

    # no ticket number → booking reference from the barcode
    pnr = TicketData(raw_payload=b"x", issuer_pnr="WNEPA11111111")
    assert pkpass_filename(pnr) == "pkp-intercity-WNEPA11111111.pkpass"

    # nothing usable → deterministic pass serial, unique per payload
    a = TicketData(raw_payload=b"payload-a")
    b = TicketData(raw_payload=b"payload-b")
    assert pkpass_filename(a) == f"pkp-intercity-{pass_serial(a)}.pkpass"
    assert pkpass_filename(b) != pkpass_filename(a)


@requires_ticket
def test_convert_real_ticket():
    response = client.post(
        "/api/convert",
        files={"file": ("ticket.pdf", TICKET_PDF.read_bytes(), "application/pdf")},
    )
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("application/vnd.apple.pkpass")
    # The API dictates a unique, ticket-number-based download filename.
    assert re.fullmatch(
        r'attachment; filename="pkp-intercity-[^"/\\]+\.pkpass"',
        response.headers["content-disposition"],
    )

    with zipfile.ZipFile(BytesIO(response.content)) as zf:
        names = zf.namelist()
        assert "pass.json" in names
        assert "manifest.json" in names
