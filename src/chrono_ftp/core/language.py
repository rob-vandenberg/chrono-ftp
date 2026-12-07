"""The language every text of Chrono FTP is shown in (D-112). The chosen language's translation is loaded once, the first time any text is
asked for. Every text constant is kept in US English (N_) and goes through _ where it is used, so a change of language (start) shows in
every text asked for from then on; the window puts the texts it already shows into the new language itself (ui/languageswitch, D-115).

The translations are gettext files, which PoEdit edits: `translations/chrono-ftp.pot` holds every text of the program in US English,
the language the program is written in, and `translations/<code>.po` with its compiled `<code>.mo` is one language. US English needs no
file. A language that has no file, or whose file can't be read, gives US English, calmly (OR-15)."""

import gettext
from collections.abc import Callable, Mapping
from typing import override
import json
import re
import struct
from dataclasses import dataclass
from pathlib import Path

from chrono_ftp.core import platforms

# --- Version ------------------------------------------------------------
__version__ = "language.py 0.0.66"

# --- Version history ----------------------------------------------------
# v0.0.66: A text from _ or ngettext is a Text that knows where it came from and is made from _ again after a change of language; the list
#          of texts asked for is gone (D-115)
# v0.0.65: Every text constant is kept in US English and translated where it is used (_ takes a Later too, translated() a table), and every
#          text asked for is noted, so the language can change while the program runs (D-115)
# v0.0.60: Initial: the chosen language read from the settings at the first text, its translation loaded, US English when there is
#          none or it can't be read (D-112)

DEFAULT_LANGUAGE: str = "en_US"  # the language the program is written in: it needs no file
SETTING: str = "language"  # its name in settings.json
DOMAIN: str = "chrono-ftp"  # the name of the template, chrono-ftp.pot
COMPILED: str = ".mo"
TRANSLATIONS_FOLDER: Path = Path(__file__).resolve().parent.parent / "translations"  # inside the package: found from source and shipped
LANGUAGE_CODE: re.Pattern[str] = re.compile(r"[a-z]{2,3}(_[A-Za-z0-9]{2,8})?")  # nl, de, pt_BR: a code can never name a path

_catalogue: gettext.NullTranslations | None = None
_in_use: str = DEFAULT_LANGUAGE


class Later:
    """A text put together from texts (a sum of texts, or a text with a field filled in by the program), made in the language in use
    each time it is asked for, with _ (D-115)."""

    def __init__(self, make: Callable[[], str]) -> None:
        self.make: Callable[[], str] = make

    @override
    def __str__(self) -> str:
        return self.make()


class Text(str):
    """A text that came from _ or ngettext, as it reads in the language in use, that knows where it came from: again() makes it from
    _ once more, in the language in use then. A window sets a text it got from _ again this way after a change of language, and
    never touches any other text (D-115). A text filled in with format() keeps that too, with its fields: a field that is a Text
    is made again, any other field (a name, a number) stays exactly as it was. A sum or an f-string of texts is a plain str."""

    make: Callable[[], str]

    def __new__(cls, shown: str, make: Callable[[], str]) -> "Text":
        text = super().__new__(cls, shown)
        text.make = make
        return text

    def again(self) -> "Text":
        """Made from _ once more, in the language in use now; it knows where it came from as well."""
        return Text(self.make(), self.make)

    @override
    def format(self, *args: object, **kwargs: object) -> "Text":
        source = self.make
        return Text(str.format(self, *args, **kwargs),
                    lambda: str.format(source(), *(_again(value) for value in args), **{name: _again(value) for name, value in kwargs.items()}))


def _again(value: object) -> object:
    return value.again() if isinstance(value, Text) else value


def _(text: str | Later) -> Text:
    """The text in the language in use. A text constant is kept in US English (N_) and goes through here where it is used, so it
    always comes in the language in use, also after the language changed (D-115)."""
    if isinstance(text, Later):
        return Text(text.make(), text.make)  # made whole again in the new language
    msgid = str(text)
    return Text(_loaded().gettext(msgid), lambda: _(msgid))


def translated[K](texts: Mapping[K, str]) -> dict[K, str]:
    """A table of texts kept in US English, in the language in use: for a list of choices made where it is shown (D-115)."""
    return {key: _(text) for key, text in texts.items()}


def N_(text: str) -> str:
    """Marks a text for the template and gives it back as it is: for a value that is also kept or compared (the name of a state), and
    is translated with _ where it is shown."""
    return text


def ngettext(one: str, many: str, count: int) -> Text:
    """The sentence that goes with count, in the chosen language: a language decides itself how many forms it has and which count takes
    which, so a sentence with a number is never "1 files"."""
    return Text(_loaded().ngettext(one, many, count), lambda: ngettext(one, many, count))


@dataclass(frozen=True)
class Plural:
    """A sentence with a number, kept as its US English form for one and for more; of(count) gives the form for that count in the chosen
    language. The forms name the number as a field ({count}), so a language with more forms than two gets the number in each."""

    one: str
    many: str

    def of(self, count: int) -> Text:
        return ngettext(self.one, self.many, count)


def in_use() -> str:
    """The code of the language the texts come out in: the chosen one when its translation loaded, else US English."""
    _loaded()
    return _in_use


def valid_code(code: object) -> bool:
    return isinstance(code, str) and LANGUAGE_CODE.fullmatch(code) is not None


def chosen() -> str:
    """The language named in settings.json; US English when there is none, or the file or the value can't be used (OR-15). Read here and
    not through the settings module, because the settings module and everything below it hold texts too, and those must already come
    out in this language."""
    try:
        data: object = json.loads((platforms.config_folder() / platforms.SETTINGS_FILE_NAME).read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, ValueError):
        return DEFAULT_LANGUAGE
    code = data.get(SETTING) if isinstance(data, dict) else None
    return code if isinstance(code, str) and valid_code(code) else DEFAULT_LANGUAGE


def available(folder: Path | None = None) -> list[str]:
    """US English and every language there is a compiled translation for, in the order of their codes."""
    folder = TRANSLATIONS_FOLDER if folder is None else folder
    try:
        found = {path.stem for path in folder.glob("*" + COMPILED) if valid_code(path.stem)}
    except OSError:
        found = set[str]()
    return [DEFAULT_LANGUAGE, *sorted(found - {DEFAULT_LANGUAGE})]


def load(code: str, folder: Path | None = None) -> gettext.NullTranslations | None:
    """The translation of one language, or None when it has no file or its file can't be read: that language then gives US English."""
    folder = TRANSLATIONS_FOLDER if folder is None else folder
    if code == DEFAULT_LANGUAGE or not valid_code(code):
        return None
    try:
        with (folder / (code + COMPILED)).open("rb") as file:
            return gettext.GNUTranslations(file)
    except (OSError, ValueError, struct.error, IndexError, UnicodeError):  # missing, not a translation, cut short or garbled
        return None


def start(code: str | None = None, folder: Path | None = None) -> str:
    """Loads the language: the chosen one when code is None. Returns the code in use. Called by the first text asked for; a test calls
    it again to try a language of its own."""
    global _catalogue, _in_use
    wanted = chosen() if code is None else code
    translation = load(wanted, folder)
    _catalogue = translation if translation is not None else gettext.NullTranslations()
    _in_use = wanted if translation is not None else DEFAULT_LANGUAGE
    return _in_use


def _loaded() -> gettext.NullTranslations:
    if _catalogue is None:
        start()
    assert _catalogue is not None
    return _catalogue
