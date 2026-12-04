"""Tests for .pkpass packaging (manifest, zip, signing)."""

from __future__ import annotations

import hashlib
import json
from io import BytesIO
from zipfile import ZipFile

from cryptography.hazmat.primitives.serialization import pkcs7

from pkp_pkpass.config import Settings
from pkp_pkpass.icons import get_icons
from pkp_pkpass.pass_json import build_pass, localization_files
from pkp_pkpass.pkpass import PassSigner, build_pkpass
from tests.test_pass_json import _ticket


def _minimal_pass() -> dict:
    return build_pass(_ticket(), Settings())


def test_unsigned_pkpass_bundle():
    blob = build_pkpass(_minimal_pass(), get_icons(None), signer=None, extra_files=localization_files())

    assert blob[:2] == b"PK"  # zip magic
    with ZipFile(BytesIO(blob)) as zf:
        names = set(zf.namelist())
        expected = {
            "pass.json",
            "manifest.json",
            # all images at the bundle root: icons + the header logo
            "icon.png",
            "icon@2x.png",
            "icon@3x.png",
            "logo.png",
            "logo@2x.png",
            "logo@3x.png",
            # localization folders carry the strings only
            "en.lproj/pass.strings",
            "pl.lproj/pass.strings",
        }
        assert expected <= names
        assert "signature" not in names
        assert not any(n.startswith(("en.lproj/logo", "pl.lproj/logo")) for n in names)

        # manifest checksums must match the bundled files
        manifest = json.loads(zf.read("manifest.json"))
        for name, sha1 in manifest.items():
            assert hashlib.sha1(zf.read(name)).hexdigest() == sha1

        pass_json = json.loads(zf.read("pass.json"))
        assert pass_json["boardingPass"]["transitType"] == "PKTransitTypeTrain"

        # .strings is UTF-16 with BOM (Apple requirement for non-ASCII)
        strings_raw = zf.read("pl.lproj/pass.strings")
        assert strings_raw[:2] == b"\xff\xfe"
        strings = strings_raw.decode("utf-16")
        assert '"DEPARTURE" = "Odjazd";' in strings


def test_signed_pkpass_bundle(test_signer_certs):
    cert_pem, key_pem = test_signer_certs
    settings = Settings(
        apple_team_id="TESTTEAM12",
        apple_pass_type_id="pass.com.example.pkp-pkpass-test",
        apple_cert_pem=cert_pem,
        apple_key_pem=key_pem,
        allow_unsigned=False,
    )
    signer = PassSigner.from_settings(settings)

    pass_dict = build_pass(_ticket(), settings)
    assert pass_dict["teamIdentifier"] == "TESTTEAM12"
    assert pass_dict["passTypeIdentifier"] == "pass.com.example.pkp-pkpass-test"

    blob = build_pkpass(pass_dict, get_icons(None), signer=signer, extra_files=localization_files())
    with ZipFile(BytesIO(blob)) as zf:
        assert "signature" in zf.namelist()
        signature = zf.read("signature")

    assert signature[:1] == b"0"  # ASN.1 SEQUENCE
    certs = pkcs7.load_der_pkcs7_certificates(signature)
    assert any("pkp-pkpass-test" in c.subject.rfc4514_string() for c in certs)


def test_signing_requires_credentials():
    import pytest

    from pkp_pkpass.pkpass import SigningConfigError

    with pytest.raises(SigningConfigError):
        PassSigner.from_settings(Settings())
