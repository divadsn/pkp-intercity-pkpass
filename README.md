# pkp-pkpass

Zamień bilet PKP Intercity (PDF) na plik `.pkpass` do Apple Wallet i Google Wallet.

Convert a PKP Intercity ticket PDF into a `.pkpass` file for Apple Wallet and Google Wallet.

The app finds the UIC 918.3 Aztec barcode inside the ticket PDF (via
[ticket-decoder](https://github.com/user4223/ticket-decoder)), reads the route / train / seat details
from the PDF text, and packages everything into a Wallet pass. The original, signed barcode payload
is embedded verbatim, so the pass remains scannable by conductors.

Supported ticket layouts:

* **international** (CIV, bilingual PL/EN) — UIC 918.3 barcode, decoded via ticket-decoder;
* **domestic** e-tickets from intercity.pl / the app (`BILET NR WH … KOD …`), both the inline and
  the labelled-grid variant;
* **reseller** tickets (e.g. Etravel, `Bilet nr WL …`).

Domestic and reseller tickets carry PKP Intercity's own Aztec format rather than UIC 918.3; it is
embedded into the pass unchanged as well. `pkp-pkpass inspect ticket.pdf` shows the detected layout.

## Quick start / Szybki start

```bash
# requires uv (https://docs.astral.sh/uv/)
uv sync

# start the web app
uv run uvicorn pkp_pkpass.web.main:app --reload
# → open http://127.0.0.1:8000 and drop your ticket PDF

# or use the CLI
uv run pkp-pkpass inspect ticket.pdf     # show what can be extracted
uv run pkp-pkpass convert ticket.pdf -o ticket.pkpass

# run tests
uv run pytest

# format / lint
uv run ruff format .
uv run ruff check .
```

## Adding the pass to a phone / Dodanie do telefonu

* **Android / Google Wallet**: open the downloaded `.pkpass` file (e.g. from Files) — Google Wallet
  offers to import it. Alternatively use the *"Add to Google Wallet"* import flow on
  wallet.google.com. Unsigned passes are accepted for import.
* **Android / FossWallet**: [FossWallet](https://github.com/SeineEloquenz/fosswallet) is a free,
  open-source `.pkpass` wallet (Material Design 3) and a privacy-friendly alternative to Google
  Wallet — it imports unsigned passes and works fully offline. Get it on
  [F-Droid](https://f-droid.org/packages/nz.eloque.foss_wallet/) or
  [Google Play](https://play.google.com/store/apps/details?id=nz.eloque.foss_wallet).
* **iPhone / Apple Wallet**: opening a `.pkpass` file requires it to be **signed** by an Apple
  Pass Type ID certificate — see below. Once signed, just open the file on the iPhone.

## Apple signing setup / Konfiguracja podpisywania

Unsigned passes work for Google Wallet import and local testing. To make passes installable in
Apple Wallet:

1. Join the [Apple Developer Program](https://developer.apple.com/programs/) (paid).
2. In the [Certificates, IDs & Profiles](https://developer.apple.com/account/resources) section:
   * create a **Pass Type ID** (e.g. `pass.com.yourname.pkp-pkpass`),
   * create an associated certificate, download it and export the private key as `.p12`.
3. Convert both to PEM:

   ```bash
   openssl pkcs12 -in Certificates.p12 -clcerts -nokeys -out cert.pem
   openssl pkcs12 -in Certificates.p12 -nocerts -nodes -out key.pem
   ```

4. Download the **Apple WWDR intermediate certificate** (G4) in PEM form from
   [apple.com/certificateauthority](https://www.apple.com/certificateauthority/).
5. Configure the app (`.env` file or environment variables):

   ```dotenv
   APPLE_TEAM_ID=YOURTEAMID
   APPLE_PASS_TYPE_ID=pass.com.yourname.pkp-pkpass
   APPLE_CERT_PEM=certs/cert.pem      # path or inline PEM
   APPLE_KEY_PEM=certs/key.pem
   APPLE_WWDR_PEM=certs/wwdr-g4.pem
   ALLOW_UNSIGNED=false               # optional: fail instead of emitting unsigned passes
   ```

Restart the server — new passes will be signed and installable on iOS.

## Configuration / Konfiguracja

| Variable | Default | Purpose |
| --- | --- | --- |
| `APPLE_TEAM_ID` | *(empty)* | Apple Developer Team ID (required for signing) |
| `APPLE_PASS_TYPE_ID` | *(empty)* | Pass type identifier, e.g. `pass.com.example.pkp-pkpass` |
| `APPLE_CERT_PEM` | *(empty)* | Pass Type ID certificate (PEM content or file path) |
| `APPLE_KEY_PEM` | *(empty)* | Certificate private key (PEM content or file path) |
| `APPLE_WWDR_PEM` | *(empty)* | Apple WWDR intermediate certificate (recommended) |
| `ALLOW_UNSIGNED` | `true` | Emit unsigned passes when signing is not configured |
| `ICONS_DIR` | *(empty)* | Directory with custom `icon*.png` / `logo*.png` images overriding the packaged defaults |
| `MAX_UPLOAD_MB` | `10` | Upload size limit |

## Privacy / Prywatność

No uploads or passes are kept. The barcode decoder needs a file, so each PDF is written to a temporary
directory that is deleted right after decoding. The `ticket-decoder` library also writes diagnostic
messages to `ticketdecoder.log` in the working directory.

## Offline Tailwind (optional)

The UI loads Tailwind CSS v4 from a CDN. For fully offline use, precompile once with the
standalone CLI and swap the CDN script tag for `<link rel="stylesheet" href="/static/css/app.css">`:

```bash
npx @tailwindcss/cli -i pkp_pkpass/web/static/css/tailwind.css -o pkp_pkpass/web/static/css/app.css --minify
```

## Notes

* Unofficial hobby project — **not affiliated with PKP Intercity**. Keep the original PDF as proof
  of purchase; the pass is a convenience, not a replacement.
* Licensed as **GPL-3.0-or-later** (the `ticket-decoder` library it depends on is GPL-3.0).
