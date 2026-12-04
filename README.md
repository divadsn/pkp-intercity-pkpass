<p align="center">
  <img src="docs/logo.png" alt="pkp-pkpass logo" width="300">
</p>

<h1 align="center">pkp-pkpass</h1>

<p align="center">
  Turn a PKP Intercity ticket PDF into a <code>.pkpass</code> file for your phone's wallet.
</p>

<p align="center">
  <img src="https://img.shields.io/badge/python-3.14%2B-blue" alt="Python 3.14+">
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-GPL--3.0--or--later-green" alt="License: GPL-3.0-or-later"></a>
  <a href="https://github.com/sponsors/divadsn"><img src="https://img.shields.io/badge/sponsor-%E2%9D%A4-ea4aaa" alt="Sponsor on GitHub"></a>
</p>

> [!NOTE]
> This is an unofficial hobby project, **not affiliated with PKP Intercity**. Keep the original PDF as
> proof of purchase: the pass is a convenience, not a replacement.

## Features

- **Web app and command line**: drop a PDF into the browser, or convert it from the terminal.
- **Original barcode**: the Aztec payload from your ticket is embedded unchanged.
- **Trip details on the pass**: stations, times, train, coach, seat and price, read from the PDF.
- **English and Polish**: both the web interface and the pass are localized.
- **Optional Apple signing**: bring your own Pass Type ID certificate.

## Supported tickets

| Layout | Description | Barcode |
| --- | --- | --- |
| International | CIV ticket, bilingual Polish and English | UIC 918.3 |
| Domestic | E-ticket from intercity.pl or the app (`BILET NR WH … KOD …`), both visual variants | PKP Intercity's own Aztec format |
| Reseller | For example Etravel (`Bilet nr WL …`) | PKP Intercity's own Aztec format |

## Quick start

You need [uv](https://docs.astral.sh/uv/) and Python 3.14 or newer.

```bash
git clone https://github.com/divadsn/pkp-intercity-pkpass.git
cd pkp-intercity-pkpass
uv sync
```

### Web app

```bash
uv run uvicorn pkp_pkpass.web.main:app
```

Open <http://127.0.0.1:8000>, drop in your ticket PDF and download the pass.

### Command line

```bash
# show what can be read from a ticket
uv run pkp-pkpass inspect ticket.pdf

# create a pass
uv run pkp-pkpass convert ticket.pdf -o ticket.pkpass
```

> [!CAUTION]
> A ticket, its pass and the output of `inspect` contain your personal data and a scannable barcode.
> Don't post them in issues or anywhere public.

## Adding the pass to your phone

| App | Unsigned pass | How |
| --- | --- | --- |
| [FossWallet](https://github.com/SeineEloquenz/fosswallet) (Android) | Works | Open the `.pkpass` file. Free, open source and works offline. Get it on [F-Droid](https://f-droid.org/packages/nz.eloque.foss_wallet/) or [Google Play](https://play.google.com/store/apps/details?id=nz.eloque.foss_wallet). |
| Google Wallet (Android) | Works | Open the `.pkpass` file and choose to import it. |
| Apple Wallet (iPhone) | Not accepted | [Set up signing](#apple-wallet-signing), then open the file on your iPhone. |

## Apple Wallet signing

Apple Wallet only installs signed passes.

1. Join the [Apple Developer Program](https://developer.apple.com/programs/) (paid).
2. In [Certificates, Identifiers & Profiles](https://developer.apple.com/account/resources), create a
   **Pass Type ID** (for example `pass.com.yourname.pkp-pkpass`) and a certificate for it. Export the
   certificate with its private key as a `.p12` file.
3. Convert it to PEM:

   ```bash
   mkdir -p certs
   openssl pkcs12 -in Certificates.p12 -clcerts -nokeys -out certs/cert.pem
   openssl pkcs12 -in Certificates.p12 -nocerts -nodes -out certs/key.pem
   ```

4. Download the **Apple WWDR intermediate certificate** (G4) from
   [Apple PKI](https://www.apple.com/certificateauthority/) and save it in PEM form as
   `certs/wwdr-g4.pem`.
5. Copy `.env.example` to `.env` and fill it in:

   ```dotenv
   APPLE_TEAM_ID=YOURTEAMID
   APPLE_PASS_TYPE_ID=pass.com.yourname.pkp-pkpass
   APPLE_CERT_PEM=certs/cert.pem
   APPLE_KEY_PEM=certs/key.pem
   APPLE_WWDR_PEM=certs/wwdr-g4.pem
   ```

6. Restart the app. New passes are now signed.

## Configuration

Set these as environment variables or in `.env`. All of them are optional.

| Variable | Default | Purpose |
| --- | --- | --- |
| `APPLE_TEAM_ID` | *(empty)* | Apple Developer Team ID, required for signing |
| `APPLE_PASS_TYPE_ID` | *(empty)* | Pass Type ID, required for signing |
| `APPLE_CERT_PEM` | *(empty)* | Pass Type ID certificate (file path or PEM content), required for signing |
| `APPLE_KEY_PEM` | *(empty)* | Unencrypted private key (file path or PEM content), required for signing |
| `APPLE_WWDR_PEM` | *(empty)* | Apple WWDR intermediate certificate, recommended |
| `ALLOW_UNSIGNED` | `true` | Set to `false` to fail instead of creating unsigned passes |
| `ICONS_DIR` | *(empty)* | Directory with your own `icon*.png` and `logo*.png` images |
| `MAX_UPLOAD_MB` | `10` | Server-side upload limit (the web page also stops files over 10 MB) |

## Privacy

Uploads and passes are not kept. The barcode decoder needs a file, so each PDF is written to a
temporary directory that is deleted right after decoding. The `ticket-decoder` library also writes
diagnostic messages to `ticketdecoder.log` in the working directory.

The web page loads Tailwind CSS from the jsDelivr CDN. To serve it yourself, build the stylesheet:

```bash
npx @tailwindcss/cli -i pkp_pkpass/web/static/css/tailwind.css -o pkp_pkpass/web/static/css/app.css --minify
```

Then, in `pkp_pkpass/web/templates/index.html`, replace the CDN `<script>` tag with
`<link rel="stylesheet" href="/static/css/app.css">`.

## Development

```bash
uv run pytest                              # tests
uv run ruff format .                       # format
uv run ruff check .                        # lint
uv run python scripts/generate_icons.py    # regenerate the logo and icons
```

Tests that need real tickets are skipped unless you add `ticket.pdf` or a `tickets/` folder. Both are
git-ignored.

## How it works

1. [ticket-decoder](https://github.com/user4223/ticket-decoder) finds and decodes the Aztec barcode in
   the PDF, with `zxing-cpp` as a fallback.
2. The PDF's text layer provides the route, train, seat and price.
3. Both are packaged into a boarding-pass style `.pkpass`, signed if you configured a certificate.

## Sponsors

If this project saves you some hassle, you can [sponsor me on GitHub](https://github.com/sponsors/divadsn).

Thank you to [Damian Fajfer](https://github.com/fajfer) for sponsoring me! ❤️

## License

[GPL-3.0-or-later](LICENSE). The `ticket-decoder` library this project depends on is GPL-3.0 licensed.
