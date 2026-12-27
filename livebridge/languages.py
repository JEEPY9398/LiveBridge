"""All 70+ languages supported by Gemini 4 Live Translate (BCP-47 codes)."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class LanguageInfo:
    code: str
    name: str
    native_name: str
    badge: str


# Official Gemini Live Translate supported language catalog (70+ languages)
SUPPORTED_LANGUAGES: tuple[LanguageInfo, ...] = (
    LanguageInfo("af", "Afrikaans", "Afrikaans", "AF"),
    LanguageInfo("ak", "Akan", "Akan", "AK"),
    LanguageInfo("sq", "Albanian", "Shqip", "SQ"),
    LanguageInfo("am", "Amharic", "አማርኛ", "AM"),
    LanguageInfo("ar", "Arabic", "العربية", "AR"),
    LanguageInfo("hy", "Armenian", "Հայերեն", "HY"),
    LanguageInfo("az", "Azerbaijani", "Azərbaycanca", "AZ"),
    LanguageInfo("eu", "Basque", "Euskara", "EU"),
    LanguageInfo("be", "Belarusian", "Беларуская", "BE"),
    LanguageInfo("bn", "Bengali", "বাংলা", "BN"),
    LanguageInfo("bg", "Bulgarian", "Български", "BG"),
    LanguageInfo("my", "Burmese", "မြန်မာ", "MY"),
    LanguageInfo("ca", "Catalan", "Català", "CA"),
    LanguageInfo("zh-Hans", "Chinese (Simplified)", "简体中文", "ZH"),
    LanguageInfo("zh-Hant", "Chinese (Traditional)", "繁體中文", "ZH-T"),
    LanguageInfo("hr", "Croatian", "Hrvatski", "HR"),
    LanguageInfo("cs", "Czech", "Čeština", "CS"),
    LanguageInfo("da", "Danish", "Dansk", "DA"),
    LanguageInfo("nl", "Dutch", "Nederlands", "NL"),
    LanguageInfo("en", "English", "English", "EN"),
    LanguageInfo("et", "Estonian", "Eesti", "ET"),
    LanguageInfo("fil", "Filipino", "Filipino", "FIL"),
    LanguageInfo("fi", "Finnish", "Suomi", "FI"),
    LanguageInfo("fr", "French", "Français", "FR"),
    LanguageInfo("gl", "Galician", "Galego", "GL"),
    LanguageInfo("ka", "Georgian", "ქართული", "KA"),
    LanguageInfo("de", "German", "Deutsch", "DE"),
    LanguageInfo("el", "Greek", "Ελληνικά", "EL"),
    LanguageInfo("gu", "Gujarati", "ગુજરાતી", "GU"),
    LanguageInfo("ha", "Hausa", "Hausa", "HA"),
    LanguageInfo("he", "Hebrew", "עברית", "HE"),
    LanguageInfo("hi", "Hindi", "हिन्दी", "HI"),
    LanguageInfo("hu", "Hungarian", "Magyar", "HU"),
    LanguageInfo("is", "Icelandic", "Íslenska", "IS"),
    LanguageInfo("id", "Indonesian", "Bahasa Indonesia", "ID"),
    LanguageInfo("it", "Italian", "Italiano", "IT"),
    LanguageInfo("ja", "Japanese", "日本語", "JA"),
    LanguageInfo("jv", "Javanese", "Basa Jawa", "JV"),
    LanguageInfo("kn", "Kannada", "ಕನ್ನಡ", "KN"),
    LanguageInfo("kk", "Kazakh", "Қазақша", "KK"),
    LanguageInfo("km", "Khmer", "ខ្មែរ", "KM"),
    LanguageInfo("rw", "Kinyarwanda", "Kinyarwanda", "RW"),
    LanguageInfo("ko", "Korean", "한국어", "KO"),
    LanguageInfo("lo", "Lao", "ລາວ", "LO"),
    LanguageInfo("lv", "Latvian", "Latviešu", "LV"),
    LanguageInfo("lt", "Lithuanian", "Lietuvių", "LT"),
    LanguageInfo("mk", "Macedonian", "Македонски", "MK"),
    LanguageInfo("ms", "Malay", "Bahasa Melayu", "MS"),
    LanguageInfo("ml", "Malayalam", "മലയാളം", "ML"),
    LanguageInfo("mr", "Marathi", "मराठी", "MR"),
    LanguageInfo("mn", "Mongolian", "Монгол", "MN"),
    LanguageInfo("ne", "Nepali", "नेपाली", "NE"),
    LanguageInfo("no", "Norwegian", "Norsk", "NO"),
    LanguageInfo("fa", "Persian", "فارسی", "FA"),
    LanguageInfo("pl", "Polish", "Polski", "PL"),
    LanguageInfo("pt-BR", "Portuguese (Brazil)", "Português (BR)", "PT-BR"),
    LanguageInfo("pt-PT", "Portuguese (Portugal)", "Português (PT)", "PT"),
    LanguageInfo("pa", "Punjabi", "ਪੰਜਾਬੀ", "PA"),
    LanguageInfo("ro", "Romanian", "Română", "RO"),
    LanguageInfo("ru", "Russian", "Русский", "RU"),
    LanguageInfo("sr", "Serbian", "Српски", "SR"),
    LanguageInfo("sd", "Sindhi", "سنڌي", "SD"),
    LanguageInfo("si", "Sinhala", "සිංහල", "SI"),
    LanguageInfo("sk", "Slovak", "Slovenčina", "SK"),
    LanguageInfo("sl", "Slovenian", "Slovenščina", "SL"),
    LanguageInfo("es", "Spanish", "Español", "ES"),
    LanguageInfo("su", "Sundanese", "Basa Sunda", "SU"),
    LanguageInfo("sw", "Swahili", "Kiswahili", "SW"),
    LanguageInfo("sv", "Swedish", "Svenska", "SV"),
    LanguageInfo("ta", "Tamil", "தமிழ்", "TA"),
    LanguageInfo("te", "Telugu", "తెలుగు", "TE"),
    LanguageInfo("th", "Thai", "ไทย", "TH"),
    LanguageInfo("tr", "Turkish", "Türkçe", "TR"),
    LanguageInfo("uk", "Ukrainian", "Українська", "UK"),
    LanguageInfo("ur", "Urdu", "اردو", "UR"),
    LanguageInfo("uz", "Uzbek", "Oʻzbek", "UZ"),
    LanguageInfo("vi", "Vietnamese", "Tiếng Việt", "VI"),
    LanguageInfo("zu", "Zulu", "isiZulu", "ZU"),
)

_BY_CODE: dict[str, LanguageInfo] = {lang.code: lang for lang in SUPPORTED_LANGUAGES}


def get_language(code: str) -> LanguageInfo:
    if code in _BY_CODE:
        return _BY_CODE[code]
    cleaned = (code or "en").strip()
    return LanguageInfo(cleaned, cleaned.upper(), cleaned.upper(), cleaned.upper()[:5])


def format_language_label(lang: LanguageInfo) -> str:
    if lang.native_name and lang.native_name.lower() != lang.name.lower():
        return f"{lang.name} — {lang.native_name} ({lang.code})"
    return f"{lang.name} ({lang.code})"


def search_languages(query: str) -> list[LanguageInfo]:
    q = query.strip().lower()
    if not q:
        return list(SUPPORTED_LANGUAGES)
    return [
        lang
        for lang in SUPPORTED_LANGUAGES
        if q in lang.name.lower() or q in lang.native_name.lower() or q in lang.code.lower()
    ]
