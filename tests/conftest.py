"""Shared test fixtures."""

from __future__ import annotations

import datetime
from pathlib import Path

import pytest
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.x509.oid import NameOID

TICKET_PDF = Path(__file__).resolve().parent.parent / "ticket.pdf"

requires_ticket = pytest.mark.skipif(
    not TICKET_PDF.is_file(),
    reason="ticket.pdf fixture (real ticket) is not present",
)


@pytest.fixture(autouse=True)
def _isolated_settings(monkeypatch):
    """Keep tests independent of the developer's local signing setup: ignore
    the ``.env`` file and any APPLE_* / ALLOW_UNSIGNED environment variables.
    """
    from pkp_pkpass.config import Settings, get_settings

    monkeypatch.setitem(Settings.model_config, "env_file", None)
    for name in ("APPLE_TEAM_ID", "APPLE_PASS_TYPE_ID", "APPLE_CERT_PEM", "APPLE_KEY_PEM", "APPLE_WWDR_PEM", "ALLOW_UNSIGNED"):
        monkeypatch.delenv(name, raising=False)
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


# International ticket, first page. Real text layer (pypdf output) with
# personal data and numbers replaced.
SAMPLE_TEXT = """CIV 1251
Kraków Gł.
 Berlin Gesundbrunnen
PRZEWOŹNICY / CARRIERS 1251,1080
BILET / TICKET
WNEPA 11111111 1111
FCB
ważny / valid: 23.09.2026 21:35 - 24.09.2026 06:37
PASAŻEROWIE / PASSENGERS
Jan Kowalski
1x Podróżny / Person
SUMA / TOTAL
174,76 zł / 39,90 €
Kraków Gł.(PL)
 Berlin Gesundbrunnen(DE)
21:35
 06:37
 23.09.2026 śr. / wed
 Pociąg: 430 Ursa
267, 2 Klasa / Class, Miejsce przy stoliku / A place at the table
52 o
o - okno / window
Szczegóły / Details
Liczba biletów /
ticket amounts
Taryfa /
Tariff
Oferta /
Offer
Zwrot do /
refund to
Wymiana do /
Exchange to
1x SuperPromo International 47 bez wymiany i zwrotu / no exchange & refund
Cena / Price Nr biletu / Ticket no
Bilet + rezerwacja / Ticket + reservation 174,76 zł / 39,90 € WN 11111111
Nr referencyjny / Reference no
510000000011
Sposób płatności / Payment method
Blik (P24)
Zakupiono / Purchased
17.09.2026 20:59
Nr płatności / Payment no
50000011
1 of 2 pages"""


@pytest.fixture()
def sample_text() -> str:
    return SAMPLE_TEXT


# Second international ticket (personal data and numbers replaced) whose layout
# differs subtly: comma after the validity date, a single date for a same-day
# trip, a middle-seat marker ("ś ś - środek"), and a different offer number.
SAMPLE_TEXT_2 = """CIV 1251
Berlin Gesundbrunnen
Kraków Gł.
PRZEWOŹNICY / CARRIERS 1080,1251
BILET / TICKET
WNEPA 22222222 2222
FCB
ważny / valid: 27.09.2026, 16:44-23:43
PASAŻEROWIE / PASSENGERS
Jan Kowalski
1x Podróżny / Person
SUMA / TOTAL
243,21 zł / 54,90 €
Berlin Gesundbrunnen(DE)
Kraków Gł.(PL)
16:44
23:43
27.09.2026 niedz. / sun
Pociąg: 55 Odra
267, 2 Klasa / Class, Miejsce przy stoliku / A place at the table
57 ś
ś - środek / middle
Szczegóły / Details
Liczba biletów /
ticket amounts
Taryfa /
Tariff
Oferta /
Offer
Zwrot do /
refund to
Wymiana do /
Exchange to
1x SuperPromo International 66 bez wymiany i zwrotu / no exchange & refund
Cena / Price Nr biletu / Ticket no
Bilet + rezerwacja / Ticket + reservation 243,21 zł / 54,90 € WN 22222222
Nr referencyjny / Reference no
510000000012
Sposób płatności / Payment method
Karta / Card
Zakupiono / Purchased
23.09.2026 04:11
Nr płatności / Payment no
50000012
1 of 2 pages"""


@pytest.fixture()
def sample_text_2() -> str:
    return SAMPLE_TEXT_2


# Domestic e-ticket, inline variant ("Data odjazdu / przyjazdu: …"). Real
# text layer (page 1) with personal data and numbers replaced.
SAMPLE_DOMESTIC_TEXT = """BILET NR WH 11111111 KOD 1111
PODRÓŻNY
Jan Kowalski
CENA
19,00 zł
BILET
1x Bilet normalny
Warszawa Centr.
 Poznań Gł.
Data odjazdu / przyjazdu: 14.04.2026
 14.04.2026
Godzina odjazdu / przyjazdu: 09:32
 12:14 Czas: 2g 42min
Pociąg:
 1812 Podlasiak
Wagon: 11, klasa 2
Miejsca: 68
  ś Przy stoliku
ś - środek
Składowe ceny
PRZEJAZD TAM  (1)
B-Promo IX
Bilet
1x Bilet normalny
VAT (zł)
8% 1,41
Razem
Kwota (zł)
19,00 zł
19,00 zł
Data i godzina zakupu
19.03.2026 11:25
Sposób płatności
Blik (P24)
Nr płatności: 50000001
Numer referencyjny
510000000001
Odległość taryfowa
305 km
Kompensacja CO₂
Wybierając pociąg emitujesz tylko 10,1 kg CO₂ na pasażera. To ponad 4 razy mniej niż samochód (43,6 kg)
i blisko 5 razy mniej niż samolot (48,8 kg). Więcej informacji intercity.pl/ekopodroz
Przewoźnik/sprzedawca
PKP Intercity
Bilet ważny wyłącznie w pociągach Spółki PKP Intercity. Bilet nie jest fakturą VAT.
1 z 2 stron"""


@pytest.fixture()
def sample_domestic_text() -> str:
    return SAMPLE_DOMESTIC_TEXT


# Domestic e-ticket, labelled-grid variant ("ODJAZD … DATA …"), two seats and a
# free child ticket. Real text layer with personal data and numbers replaced.
SAMPLE_DOMESTIC_GRID_TEXT = """BILET NR WH 22222222 KOD 2222
PODRÓŻNY
Jan Kowalski
BILET
1x BEZPŁ.
Ulga 100%
1x Bilet normalny
CENA
64,00 zł
Warszawa Centr.
 Grajewo
ODJAZD
17:57
DATA
29.01.2026
CZAS
3g 1min
POCIĄG
6520
Słowacki
WAGON
3
klasa 2
PRZYJAZD
20:58
DATA
29.01.2026
MIEJSCA
82
 o,  Osoba z
dzieckiem
88
 śOsoba z
dzieckiem
o - okno, ś - środek
DATA I GODZINA ZAKUPU
23.01.2026 00:37
PŁATNOŚĆ
Kartą (P24)
Nr płatności: 50000002
SKŁADOWE CENY
PRZEJAZD TAM  (1)
A-Cena bazowa
Bilet 64,00 zł
w tym 4,74 zł PTU (8%)
NUMER REFERENCYJNY
510000000002
ODLEGŁOŚĆ TARYFOWA
267 km
EKO PODRÓŻ
Wybierając pociąg emitujesz tylko 8,8 kg CO₂ na pasażera. To ponad 4 razy mniej niż samochód (38,2 kg) i blisko
5 razy mniej niż samolot (42,7 kg). Więcej informacji intercity.pl/ekopodroz
PRZEWOŹNIK/SPRZEDAWCA
PKP INTERCITY
Bilet ważny wyłącznie w pociągach Spółki PKP Intercity, a także wraz z dokumentem ze zdjęciem potwierdzającym tożsamość.
W pociągach oznaczonych     rezerwacja jest obowiązkowa.
Bilet nie jest fakturą VAT.
DODATKOWE INFORMACJE
Informacje o twojej podróży mogą ulec zmianie. Prosimy sprawdź informacje o zmianach na stronie.
https://www.intercity.pl/sk"""


@pytest.fixture()
def sample_domestic_grid_text() -> str:
    return SAMPLE_DOMESTIC_GRID_TEXT


# Reseller (Etravel) ticket with an itinerary table. Real text layer with
# personal data and numbers replaced.
SAMPLE_ETRAVEL_TEXT = """Bilet jest ważny wraz z dokumentem ze zdjęciem potwierdzającym
tożsamość. Na każde żądanie organu kontrolnego w pociągu bilet
należy przedstawić do kontroli.
Bilet zakupiono: 05.10.2026 09:40:18
Nr referencyjny: 510000000003
Kod awaryjny: 3333
Wystawca: Etravel Services Sp. z o.o.
Sprzedawca: PKP Intercity S.A.
Sposób płatności: przelew
Bilet
 nr
WL 33333333
Informacje o podróży
Jan Kowalski
 to Twój plan podróży:
relacja
przew.
poc.
kl.
wagon
miejsca
Warszawa Centr.
 ->
Kraków Gł.
10:40
 -
12:57
23.10.2026
PKP IC
EIP
1304
2
2 Miejsce przy stoliku
(wagon bezprzedziałowy)
43
środek
Informacje rozliczeniowe
Usługa
Liczba
Ulga
Oferta
VAT (zł)
Należność (zł)
Warszawa Centr. -> Kraków Gł. (293 km)
Przejazd osób
1
—
1 G-Promo VI
8%
98.02
Razem
w tym VAT
98.02zł
7.26zł"""


@pytest.fixture()
def sample_etravel_text() -> str:
    return SAMPLE_ETRAVEL_TEXT


@pytest.fixture(scope="session")
def test_signer_certs():
    """A self-signed certificate + key usable by PassSigner in tests."""
    key = ec.generate_private_key(ec.SECP256R1())
    name = x509.Name(
        [
            x509.NameAttribute(NameOID.COMMON_NAME, "pass.com.example.pkp-pkpass-test"),
            x509.NameAttribute(NameOID.ORGANIZATION_NAME, "pkp-pkpass tests"),
        ]
    )
    now = datetime.datetime.now(datetime.UTC)
    cert = (
        x509.CertificateBuilder()
        .subject_name(name)
        .issuer_name(name)
        .public_key(key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(now - datetime.timedelta(days=1))
        .not_valid_after(now + datetime.timedelta(days=365))
        .add_extension(x509.BasicConstraints(ca=False, path_length=None), critical=True)
        .sign(key, hashes.SHA256())
    )
    cert_pem = cert.public_bytes(serialization.Encoding.PEM).decode()
    key_pem = key.private_bytes(
        serialization.Encoding.PEM,
        serialization.PrivateFormat.PKCS8,
        serialization.NoEncryption(),
    ).decode()
    return cert_pem, key_pem
