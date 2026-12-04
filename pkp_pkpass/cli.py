"""Command line interface: ``pkp-pkpass inspect|convert``."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from pkp_pkpass import __version__
from pkp_pkpass.config import get_settings
from pkp_pkpass.extract import NoBarcodeError, extract_from_path
from pkp_pkpass.pdf_text import parse_pdf_bytes
from pkp_pkpass.pkpass import SigningConfigError, SigningNotConfiguredError
from pkp_pkpass.service import build_ticket_data, convert_pdf_to_pkpass


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="pkp-pkpass",
        description="Convert PKP Intercity ticket PDFs to Apple/Google Wallet .pkpass files.",
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    sub = parser.add_subparsers(dest="command", required=True)

    p_inspect = sub.add_parser("inspect", help="show what can be extracted from a ticket PDF")
    p_inspect.add_argument("pdf", type=Path)

    p_convert = sub.add_parser("convert", help="convert a ticket PDF to .pkpass")
    p_convert.add_argument("pdf", type=Path)
    p_convert.add_argument("-o", "--output", type=Path, default=Path("ticket.pkpass"))

    args = parser.parse_args(argv)
    if args.command == "inspect":
        return _cmd_inspect(args.pdf)
    return _cmd_convert(args.pdf, args.output)


def _cmd_inspect(pdf: Path) -> int:
    if not pdf.is_file():
        print(f"error: no such file: {pdf}", file=sys.stderr)
        return 2

    barcodes = extract_from_path(pdf)
    parsed = parse_pdf_bytes(pdf.read_bytes())
    ticket = build_ticket_data(barcodes, parsed) if barcodes else None

    ticket_dump = None
    if ticket:
        import base64 as _b64

        ticket_dump = ticket.model_dump()
        ticket_dump["raw_payload"] = _b64.b64encode(ticket.raw_payload).decode("ascii")
        ticket_dump["valid_from"] = str(ticket_dump.get("valid_from"))
        ticket_dump["valid_until"] = str(ticket_dump.get("valid_until"))

    summary: dict = {
        "pdf": str(pdf),
        "barcodes_found": len(barcodes),
        "barcodes": [
            {
                "origin": b.origin,
                "payload_length": len(b.raw_payload),
                "payload_prefix_hex": b.raw_payload[:16].hex(),
                "interpretation": b.interpretation.get("records", {}),
                "validated": b.interpretation.get("validated"),
                "signature_key_id": b.interpretation.get("signatureKeyId"),
            }
            for b in barcodes
        ],
        "pdf_text_fields": parsed.model_dump(),
        "merged_ticket": ticket_dump,
    }
    print(json.dumps(summary, indent=2, ensure_ascii=False, default=str))
    return 0


def _cmd_convert(pdf: Path, output: Path) -> int:
    if not pdf.is_file():
        print(f"error: no such file: {pdf}", file=sys.stderr)
        return 2

    try:
        result = convert_pdf_to_pkpass(pdf.read_bytes(), get_settings())
    except NoBarcodeError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    except SigningNotConfiguredError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 3
    except SigningConfigError as exc:
        print(f"error: signing configuration problem: {exc}", file=sys.stderr)
        return 3

    if output.parent and not output.parent.exists():
        output.parent.mkdir(parents=True, exist_ok=True)
    output.write_bytes(result.pkpass_bytes)
    state = "signed" if result.signed else "unsigned (see README to enable Apple signing)"
    print(f"Wrote {output} ({len(result.pkpass_bytes)} bytes, {state})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
