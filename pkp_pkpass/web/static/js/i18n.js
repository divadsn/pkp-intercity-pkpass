/* Bilingual (EN/PL) UI strings. */
"use strict";

const I18N = {
  en: {
    title: "PKP Intercity → Wallet",
    subtitle: "Turn your Intercity ticket PDF into a .pkpass pass for Apple Wallet and Google Wallet.",
    drop: "Drop your ticket PDF here",
    browse: "or click to browse — max 10 MB",
    convert: "Convert to .pkpass",
    converting: "Converting…",
    success: "Done! The .pkpass file has been downloaded — open it to add the pass to your wallet.",
    wallet_apps_title: "Adding the pass to your phone",
    wallet_android: "On Android, import the .pkpass with Google Wallet or FossWallet — a free, open-source wallet for .pkpass passes that works fully offline and needs no Google account:",
    wallet_ios: "On iPhone, open the downloaded .pkpass to add it to Apple Wallet (a signed pass is required — see the README).",
    unsigned_note: "Apple signing certificates are not configured, so generated passes will be unsigned. That is fine for Google Wallet import and testing, but Apple Wallet requires a signed pass — see the README for the certificate setup.",
    privacy: "Your PDF is only used to create the pass — it is not kept or shared.",
    disclaimer: "Unofficial tool, not affiliated with PKP Intercity. Always keep the original PDF as proof.",
    errors: {
      not_a_pdf: "That doesn’t look like a PDF file. Please drop the Intercity ticket PDF.",
      file_too_large: "The file is too large (max 10 MB).",
      no_barcode: "No Intercity ticket barcode was found in this PDF. Make sure you upload the original ticket PDF.",
      signing_not_configured: "Pass signing is required but not configured on the server.",
      signing_invalid: "Server-side Apple signing configuration is invalid.",
      network: "Could not reach the server. Please try again.",
      error_generic: "Something went wrong. Please try again."
    }
  },
  pl: {
    title: "PKP Intercity → Wallet",
    subtitle: "Zamień swój bilet Intercity (PDF) na plik .pkpass do Apple Wallet i Google Wallet.",
    drop: "Przeciągnij tutaj plik PDF z biletem",
    browse: "albo kliknij, aby wybrać — maks. 10 MB",
    convert: "Konwertuj na .pkpass",
    converting: "Konwertowanie…",
    success: "Gotowe! Plik .pkpass został pobrany — otwórz go, aby dodać bilet do portfela.",
    wallet_apps_title: "Dodawanie biletu do telefonu",
    wallet_android: "Na Androidzie zaimportujesz plik .pkpass do Google Wallet lub FossWallet — darmowego, otwartoźródłowego portfela na pliki .pkpass, który działa w pełni offline i nie wymaga konta Google:",
    wallet_ios: "Na iPhonie otwórz pobrany plik .pkpass, aby dodać go do Apple Wallet (wymagany jest podpisany plik — szczegóły w README).",
    unsigned_note: "Certyfikaty podpisywania Apple nie są skonfigurowane, więc wygenerowane pliki będą niepodpisane. Do importu w Google Wallet i testów to wystarczy; Apple Wallet wymaga podpisanego pliku — instrukcja konfiguracji jest w README.",
    privacy: "Plik PDF służy wyłącznie do utworzenia biletu — nie przechowujemy go ani nie udostępniamy.",
    disclaimer: "Narzędzie nieoficjalne, niepowiązane z PKP Intercity. Zawsze zachowaj oryginalny PDF jako dowód.",
    errors: {
      not_a_pdf: "To nie wygląda na plik PDF. Przeciągnij oryginalny plik PDF z biletem Intercity.",
      file_too_large: "Plik jest za duży (maks. 10 MB).",
      no_barcode: "W tym pliku PDF nie znaleziono kodu biletu Intercity. Upewnij się, że wgrywasz oryginalny PDF biletu.",
      signing_not_configured: "Podpisywanie jest wymagane, ale nie zostało skonfigurowane na serwerze.",
      signing_invalid: "Konfiguracja podpisywania Apple na serwerze jest nieprawidłowa.",
      network: "Nie udało się połączyć z serwerem. Spróbuj ponownie.",
      error_generic: "Coś poszło nie tak. Spróbuj ponownie."
    }
  }
};

let lang = "en";

function detectLang() {
  const saved = localStorage.getItem("lang");
  if (saved === "en" || saved === "pl") return saved;
  return (navigator.language || "en").toLowerCase().startsWith("pl") ? "pl" : "en";
}

function t(key) {
  return (I18N[lang] && I18N[lang][key]) || I18N.en[key] || key;
}

function errorText(code) {
  const clean = String(code || "").replace(/^signing_invalid:.*$/, "signing_invalid");
  const errors = (I18N[lang] && I18N[lang].errors) || I18N.en.errors;
  return errors[clean] || errors.error_generic;
}

function applyLang(next) {
  lang = next;
  localStorage.setItem("lang", lang);
  document.documentElement.lang = lang;
  document.querySelectorAll("[data-i18n]").forEach((el) => {
    el.textContent = t(el.dataset.i18n);
  });
  for (const code of ["en", "pl"]) {
    document.getElementById("lang-" + code).classList.toggle("lang-active", code === lang);
  }
  document.querySelectorAll("[data-i18n]").forEach((el) => el.classList.add("fade-in"));
}

document.getElementById("lang-en").addEventListener("click", () => applyLang("en"));
document.getElementById("lang-pl").addEventListener("click", () => applyLang("pl"));

applyLang(detectLang());
