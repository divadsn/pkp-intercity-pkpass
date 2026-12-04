"""Assemble (and optionally sign) the .pkpass bundle.

A ``.pkpass`` file is a ZIP archive containing:

* ``pass.json`` – the pass structure,
* ``icon.png`` (+ ``@2x``/``@3x`` variants),
* ``manifest.json`` – SHA-1 checksum of every file in the bundle,
* ``signature`` – detached PKCS#7 signature of the manifest, made with an
  Apple *Pass Type ID* certificate (chained to the Apple WWDR intermediate).
"""

from __future__ import annotations

import hashlib
import json
from io import BytesIO
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.serialization import pkcs7

from pkp_pkpass.config import Settings


class SigningNotConfiguredError(RuntimeError):
    """Signing was required (ALLOW_UNSIGNED=false) but no credentials exist."""


class SigningConfigError(RuntimeError):
    """Signing credentials exist but are incomplete or unreadable."""


def _load_pem(value: str, env_name: str) -> bytes:
    v = (value or "").strip()
    if not v:
        raise SigningConfigError(f"{env_name} is empty")
    if "-----BEGIN" in v:
        return v.encode()
    path = Path(v)
    if path.is_file():
        data = path.read_bytes()
        if data:
            return data
    raise SigningConfigError(f"{env_name}: '{v}' is neither PEM content nor an existing file")


class PassSigner:
    """Signs manifests with an Apple Pass Type ID certificate."""

    def __init__(
        self,
        cert: x509.Certificate,
        key: object,
        wwdr: x509.Certificate | None = None,
    ) -> None:
        self.cert = cert
        self.key = key
        self.wwdr = wwdr

    @classmethod
    def from_settings(cls, settings: Settings) -> PassSigner:
        missing = [
            name
            for name, val in (
                ("APPLE_TEAM_ID", settings.apple_team_id),
                ("APPLE_PASS_TYPE_ID", settings.apple_pass_type_id),
                ("APPLE_CERT_PEM", settings.apple_cert_pem),
                ("APPLE_KEY_PEM", settings.apple_key_pem),
            )
            if not val
        ]
        if missing:
            raise SigningConfigError("Apple signing is incomplete; missing: " + ", ".join(missing))
        try:
            cert = x509.load_pem_x509_certificate(_load_pem(settings.apple_cert_pem, "APPLE_CERT_PEM"))
            key = serialization.load_pem_private_key(_load_pem(settings.apple_key_pem, "APPLE_KEY_PEM"), password=None)
        except SigningConfigError:
            raise
        except Exception as exc:
            raise SigningConfigError(f"Could not load Apple cert/key: {exc}") from exc

        wwdr = None
        if settings.apple_wwdr_pem:
            try:
                wwdr = x509.load_pem_x509_certificate(_load_pem(settings.apple_wwdr_pem, "APPLE_WWDR_PEM"))
            except Exception as exc:
                raise SigningConfigError(f"Could not load WWDR certificate: {exc}") from exc
        return cls(cert, key, wwdr)

    def sign(self, data: bytes) -> bytes:
        builder = (
            pkcs7.PKCS7SignatureBuilder()
            .set_data(data)
            .add_certificate(self.cert)
            .add_signer(self.cert, self.key, hashes.SHA256())
        )
        if self.wwdr is not None:
            builder = builder.add_certificate(self.wwdr)
        return builder.sign(
            serialization.Encoding.DER,
            [pkcs7.PKCS7Options.DetachedSignature],
        )


def build_manifest(files: dict[str, bytes]) -> bytes:
    manifest = {name: hashlib.sha1(data).hexdigest() for name, data in files.items()}
    return json.dumps(manifest, separators=(",", ":")).encode("utf-8")


def build_pkpass(
    pass_dict: dict,
    icons: list[tuple[str, bytes]],
    signer: PassSigner | None = None,
    extra_files: dict[str, bytes] | None = None,
) -> bytes:
    """Package pass.json + icons + localizations (+ manifest + signature) into .pkpass bytes."""
    files: dict[str, bytes] = {"pass.json": json.dumps(pass_dict, ensure_ascii=False, separators=(",", ":")).encode("utf-8")}
    files.update(icons)
    if extra_files:
        files.update(extra_files)

    manifest = build_manifest(files)
    files["manifest.json"] = manifest
    if signer is not None:
        files["signature"] = signer.sign(manifest)

    buf = BytesIO()
    with ZipFile(buf, "w", ZIP_DEFLATED) as zf:
        for name, data in files.items():
            zf.writestr(name, data)
    return buf.getvalue()
