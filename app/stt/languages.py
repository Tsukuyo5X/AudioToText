"""Whisper's multilingual inventory, plus MMS adapter codes for the optional backend.

Every entry is a multilingual Whisper language. English-only model codes are not used.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Language:
    code: str
    english: str
    native: str
    rtl: bool = False
    mms: str = ""


def _lang(
    code: str,
    english: str,
    native: str,
    mms: str,
    rtl: bool = False,
) -> Language:
    return Language(code=code, english=english, native=native, rtl=rtl, mms=mms)


LANGUAGES: tuple[Language, ...] = (
    _lang("en", "English", "English", "eng"),
    _lang("zh", "Chinese (Mandarin)", "中文", "cmn"),
    _lang("de", "German", "Deutsch", "deu"),
    _lang("es", "Spanish", "Español", "spa"),
    _lang("ru", "Russian", "Русский", "rus"),
    _lang("ko", "Korean", "한국어", "kor"),
    _lang("fr", "French", "Français", "fra"),
    _lang("ja", "Japanese", "日本語", "jpn"),
    _lang("pt", "Portuguese", "Português", "por"),
    _lang("tr", "Turkish", "Türkçe", "tur"),
    _lang("pl", "Polish", "Polski", "pol"),
    _lang("ca", "Catalan", "Català", "cat"),
    _lang("nl", "Dutch", "Nederlands", "nld"),
    _lang("ar", "Arabic", "العربية", "ara", rtl=True),
    _lang("sv", "Swedish", "Svenska", "swe"),
    _lang("it", "Italian", "Italiano", "ita"),
    _lang("id", "Indonesian", "Bahasa Indonesia", "ind"),
    _lang("hi", "Hindi", "हिन्दी", "hin"),
    _lang("fi", "Finnish", "Suomi", "fin"),
    _lang("vi", "Vietnamese", "Tiếng Việt", "vie"),
    _lang("he", "Hebrew", "עברית", "heb", rtl=True),
    _lang("uk", "Ukrainian", "Українська", "ukr"),
    _lang("el", "Greek", "Ελληνικά", "ell"),
    _lang("ms", "Malay", "Bahasa Melayu", "msa"),
    _lang("cs", "Czech", "Čeština", "ces"),
    _lang("ro", "Romanian", "Română", "ron"),
    _lang("da", "Danish", "Dansk", "dan"),
    _lang("hu", "Hungarian", "Magyar", "hun"),
    _lang("ta", "Tamil", "தமிழ்", "tam"),
    _lang("no", "Norwegian", "Norsk", "nor"),
    _lang("th", "Thai", "ไทย", "tha"),
    _lang("ur", "Urdu", "اردو", "urd", rtl=True),
    _lang("hr", "Croatian", "Hrvatski", "hrv"),
    _lang("bg", "Bulgarian", "Български", "bul"),
    _lang("lt", "Lithuanian", "Lietuvių", "lit"),
    _lang("la", "Latin", "Latina", "lat"),
    _lang("mi", "Māori", "Māori", "mri"),
    _lang("ml", "Malayalam", "മലയാളം", "mal"),
    _lang("cy", "Welsh", "Cymraeg", "cym"),
    _lang("sk", "Slovak", "Slovenčina", "slk"),
    _lang("te", "Telugu", "తెలుగు", "tel"),
    _lang("fa", "Persian", "فارسی", "fas", rtl=True),
    _lang("lv", "Latvian", "Latviešu", "lav"),
    _lang("bn", "Bengali", "বাংলা", "ben"),
    _lang("sr", "Serbian", "Српски", "srp"),
    _lang("az", "Azerbaijani", "Azərbaycan", "aze"),
    _lang("sl", "Slovenian", "Slovenščina", "slv"),
    _lang("kn", "Kannada", "ಕನ್ನಡ", "kan"),
    _lang("et", "Estonian", "Eesti", "est"),
    _lang("mk", "Macedonian", "Македонски", "mkd"),
    _lang("br", "Breton", "Brezhoneg", "bre"),
    _lang("eu", "Basque", "Euskara", "eus"),
    _lang("is", "Icelandic", "Íslenska", "isl"),
    _lang("hy", "Armenian", "Հայերեն", "hye"),
    _lang("ne", "Nepali", "नेपाली", "nep"),
    _lang("mn", "Mongolian", "Монгол", "khk"),
    _lang("bs", "Bosnian", "Bosanski", "bos"),
    _lang("kk", "Kazakh", "Қазақша", "kaz"),
    _lang("sq", "Albanian", "Shqip", "sqi"),
    _lang("sw", "Swahili", "Kiswahili", "swh"),
    _lang("gl", "Galician", "Galego", "glg"),
    _lang("mr", "Marathi", "मराठी", "mar"),
    _lang("pa", "Punjabi", "ਪੰਜਾਬੀ", "pan"),
    _lang("si", "Sinhala", "සිංහල", "sin"),
    _lang("km", "Khmer", "ខ្មែរ", "khm"),
    _lang("sn", "Shona", "chiShona", "sna"),
    _lang("yo", "Yoruba", "Yorùbá", "yor"),
    _lang("so", "Somali", "Soomaali", "som"),
    _lang("af", "Afrikaans", "Afrikaans", "afr"),
    _lang("oc", "Occitan", "Occitan", "oci"),
    _lang("ka", "Georgian", "ქართული", "kat"),
    _lang("be", "Belarusian", "Беларуская", "bel"),
    _lang("tg", "Tajik", "Тоҷикӣ", "tgk"),
    _lang("sd", "Sindhi", "سنڌي", "snd", rtl=True),
    _lang("gu", "Gujarati", "ગુજરાતી", "guj"),
    _lang("am", "Amharic", "አማርኛ", "amh"),
    _lang("yi", "Yiddish", "ייִדיש", "yid", rtl=True),
    _lang("lo", "Lao", "ລາວ", "lao"),
    _lang("uz", "Uzbek", "Oʻzbek", "uzb"),
    _lang("fo", "Faroese", "Føroyskt", "fao"),
    _lang("ht", "Haitian Creole", "Kreyòl ayisyen", "hat"),
    _lang("ps", "Pashto", "پښتو", "pus", rtl=True),
    _lang("tk", "Turkmen", "Türkmen", "tuk"),
    _lang("nn", "Norwegian Nynorsk", "Nynorsk", "nno"),
    _lang("mt", "Maltese", "Malti", "mlt"),
    _lang("sa", "Sanskrit", "संस्कृतम्", "san"),
    _lang("lb", "Luxembourgish", "Lëtzebuergesch", "ltz"),
    _lang("my", "Myanmar", "မြန်မာ", "mya"),
    _lang("bo", "Tibetan", "བོད་སྐད་", "bod"),
    _lang("tl", "Tagalog", "Tagalog", "tgl"),
    _lang("mg", "Malagasy", "Malagasy", "mlg"),
    _lang("as", "Assamese", "অসমীয়া", "asm"),
    _lang("tt", "Tatar", "Татарча", "tat"),
    _lang("haw", "Hawaiian", "ʻŌlelo Hawaiʻi", "haw"),
    _lang("ln", "Lingala", "Lingála", "lin"),
    _lang("ha", "Hausa", "Hausa", "hau"),
    _lang("ba", "Bashkir", "Башҡортса", "bak"),
    _lang("jw", "Javanese", "Basa Jawa", "jav"),
    _lang("su", "Sundanese", "Basa Sunda", "sun"),
    _lang("yue", "Cantonese", "粵語", "yue"),
)

BY_CODE: dict[str, Language] = {lang.code: lang for lang in LANGUAGES}
RTL_CODES = frozenset(lang.code for lang in LANGUAGES if lang.rtl)


def get_language(code: str | None) -> Language | None:
    if not code or code == "auto":
        return None
    return BY_CODE.get(code.lower())


def sorted_languages() -> list[Language]:
    return sorted(LANGUAGES, key=lambda lang: lang.english.casefold())


def search_languages(query: str) -> list[Language]:
    needle = query.strip().casefold()
    if not needle:
        return sorted_languages()
    matches = []
    for lang in sorted_languages():
        haystack = f"{lang.code} {lang.english} {lang.native} {lang.mms}".casefold()
        if needle in haystack:
            matches.append(lang)
    return matches


def language_label(code: str | None) -> str:
    if not code or code == "auto":
        return "Auto-detect"
    lang = get_language(code)
    if lang is None:
        return code
    return f"{lang.english} · {lang.native}"


def badge_code(code: str | None) -> str:
    if not code:
        return ""
    return code.upper()


def is_rtl(code: str | None) -> bool:
    return bool(code) and code.lower() in RTL_CODES


def mms_code(code: str | None) -> str | None:
    if not code or code == "auto":
        return None
    lang = get_language(code)
    if lang is not None:
        return lang.mms
    cleaned = code.strip().lower()
    if len(cleaned) == 3 and cleaned.isalpha():
        return cleaned
    return None
