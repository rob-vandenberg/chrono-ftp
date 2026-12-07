"""The language the program is shown in (D-112): a translation that is there is used, every text of the program comes out in it, a
language without a file or with a broken one gives US English, and the template holds the texts of the program."""

import ast
import json
import os
import struct
import subprocess
import sys
from collections.abc import Generator
from pathlib import Path

import pytest

from chrono_ftp.config import settings as saved_settings
from chrono_ftp.core import language, platforms
from chrono_ftp.core.language import Plural, _, ngettext

# --- Version ------------------------------------------------------------
__version__ = "test_language.py 0.0.65"

# --- Version history ----------------------------------------------------
# v0.0.65: No text of the program is fixed when its module loads (D-115)
# v0.0.60: Initial: a translation used, a missing or broken one giving US English, the setting kept and checked, every text of a module
#          in the chosen language, and the template holding every marked text of the program (D-112)

SOURCE: Path = Path(__file__).resolve().parent.parent / "src" / "chrono_ftp"
TEMPLATE: Path = SOURCE / "translations" / "chrono-ftp.pot"
DUTCH: dict[str, str | tuple[str, ...]] = {
    "Connections": "Verbindingen",
    "Plural-test {count} file": ("{count} bestand", "{count} bestanden"),
}
PLURAL_HEADER: str = "Content-Type: text/plain; charset=UTF-8\nPlural-Forms: nplurals=2; plural=(n != 1);\n"


def write_mo(path: Path, texts: dict[str, str | tuple[str, ...]], header: str = PLURAL_HEADER) -> None:
    """A compiled translation as msgfmt writes one, so the test needs no gettext tools (Windows has none). A key with a tab holds a
    plural: the one-form, then the many-form, as gettext keeps them."""
    entries: list[tuple[bytes, bytes]] = [(b"", header.encode())]
    for original, translated in texts.items():
        if isinstance(translated, tuple):
            one = original
            many = original.replace(" file", " files")
            entries.append(((one + "\0" + many).encode(), "\0".join(translated).encode()))
        else:
            entries.append((original.encode(), translated.encode()))
    entries.sort()
    count = len(entries)
    keys_start = 28
    values_start = keys_start + count * 8
    data_start = values_start + count * 8
    table_keys = b""
    table_values = b""
    data = b""
    for original, _translated in entries:
        table_keys += struct.pack("<II", len(original), data_start + len(data))
        data += original + b"\0"
    for _original, translated in entries:
        table_values += struct.pack("<II", len(translated), data_start + len(data))
        data += translated + b"\0"
    path.write_bytes(struct.pack("<IIIIIII", 0x950412DE, 0, count, keys_start, values_start, 0, 0) + table_keys + table_values + data)


@pytest.fixture(autouse=True)
def english_again() -> Generator[None]:
    """Every test here changes the language of this run: afterwards it is US English again, as for every other test."""
    yield
    language.start(language.DEFAULT_LANGUAGE)


def test_a_language_with_a_translation_shows_its_texts(tmp_path: Path) -> None:
    write_mo(tmp_path / "nl.mo", DUTCH)
    assert language.start("nl", tmp_path) == "nl" and language.in_use() == "nl"
    assert _("Connections") == "Verbindingen"
    assert _("A text the translation does not hold") == "A text the translation does not hold"  # untranslated: its US English


def test_a_sentence_with_a_number_takes_the_form_the_language_gives_for_that_number(tmp_path: Path) -> None:
    write_mo(tmp_path / "nl.mo", DUTCH)
    language.start("nl", tmp_path)
    files = Plural("Plural-test {count} file", "Plural-test {count} files")
    assert files.of(1).format(count=1) == "1 bestand"
    assert files.of(3).format(count=3) == "3 bestanden"
    assert ngettext("Plural-test {count} file", "Plural-test {count} files", 0) == "{count} bestanden"


def test_us_english_has_one_form_for_one_and_another_for_every_other_number() -> None:
    language.start(language.DEFAULT_LANGUAGE)
    files = Plural("{count} file", "{count} files")
    assert [files.of(count).format(count=count) for count in (0, 1, 2)] == ["0 files", "1 file", "2 files"]


def test_a_language_without_a_file_gives_us_english_calmly(tmp_path: Path) -> None:
    assert language.start("de", tmp_path) == language.DEFAULT_LANGUAGE
    assert language.in_use() == language.DEFAULT_LANGUAGE and _("Connections") == "Connections"


@pytest.mark.parametrize("content", [b"", b"not a translation at all", struct.pack("<IIIII", 0x950412DE, 0, 5, 28, 9999)])
def test_a_broken_translation_gives_us_english_and_never_stops_the_program(tmp_path: Path, content: bytes) -> None:
    (tmp_path / "nl.mo").write_bytes(content)  # empty, garbage, and one cut short whose tables point past its end
    assert language.start("nl", tmp_path) == language.DEFAULT_LANGUAGE
    assert _("Connections") == "Connections"


def test_a_language_code_can_never_name_a_file_elsewhere(tmp_path: Path) -> None:
    write_mo(tmp_path / "nl.mo", DUTCH)
    for code in ("../nl", "nl/../../x", "NL", "", "nl.mo", "a" * 40):
        assert not language.valid_code(code)
        assert language.start(code, tmp_path / "sub") == language.DEFAULT_LANGUAGE


def test_the_languages_offered_are_us_english_and_those_that_have_a_translation(tmp_path: Path) -> None:
    write_mo(tmp_path / "nl.mo", DUTCH)
    write_mo(tmp_path / "pt_BR.mo", DUTCH)
    (tmp_path / "de.po").write_text("not compiled", encoding="utf-8")  # a .po alone is not read: PoEdit writes the .mo beside it
    assert language.available(tmp_path) == [language.DEFAULT_LANGUAGE, "nl", "pt_BR"]
    assert language.available(tmp_path / "gone") == [language.DEFAULT_LANGUAGE]


def test_the_chosen_language_is_read_from_the_settings_and_a_bad_one_gives_us_english(private_folders: Path) -> None:
    del private_folders  # the settings of this test go to its own folders
    path = platforms.config_folder() / platforms.SETTINGS_FILE_NAME
    path.parent.mkdir(parents=True, exist_ok=True)
    assert language.chosen() == language.DEFAULT_LANGUAGE  # no settings file yet
    for data, wanted in ((json.dumps({"language": "nl"}), "nl"), (json.dumps({"language": "../x"}), language.DEFAULT_LANGUAGE),
                         (json.dumps({"language": 7}), language.DEFAULT_LANGUAGE), ("{broken", language.DEFAULT_LANGUAGE), ("[]", language.DEFAULT_LANGUAGE)):
        path.write_text(data, encoding="utf-8")
        assert language.chosen() == wanted


def test_the_language_setting_is_kept_and_a_bad_one_gives_us_english(private_folders: Path) -> None:
    del private_folders
    assert saved_settings.load().language == language.DEFAULT_LANGUAGE  # US English until another is chosen
    saved_settings.save(saved_settings.Settings(language="nl"))
    assert saved_settings.load().language == "nl" and language.chosen() == "nl"
    path = saved_settings.settings_path()
    data = json.loads(path.read_text(encoding="utf-8"))
    data["language"] = "../../elsewhere"
    path.write_text(json.dumps(data), encoding="utf-8")
    assert saved_settings.load().language == language.DEFAULT_LANGUAGE


def test_every_text_of_the_program_comes_out_in_the_chosen_language_named_texts_included(tmp_path: Path) -> None:
    """A fresh program with Dutch chosen: the named text constant of the connections window, kept in US English and looked up where it
    is shown (D-115), comes out Dutch. Run apart, so the language is the one a fresh start reads from the settings."""
    write_mo(tmp_path / "nl.mo", DUTCH)
    config = tmp_path / "config"
    folder = config / (platforms.FOLDER_NAME)
    folder.mkdir(parents=True)
    (folder / platforms.SETTINGS_FILE_NAME).write_text(json.dumps({"language": "nl"}), encoding="utf-8")
    environment = dict(os.environ, APPDATA=str(config)) if platforms.WINDOWS else dict(os.environ, XDG_CONFIG_HOME=str(config))
    environment["QT_QPA_PLATFORM"] = "offscreen"
    program = ("from pathlib import Path; from chrono_ftp.core import language; language.TRANSLATIONS_FOLDER = Path(r'" + str(tmp_path) + "'); "
               "from chrono_ftp.ui import connectionlist; print(language._(connectionlist.WINDOW_TITLE), language.in_use())")
    done = subprocess.run([sys.executable, "-c", program], capture_output=True, text=True, env=environment, timeout=15, check=False)
    assert done.stdout.split() == ["Verbindingen", "nl"], done.stderr


def _marked_texts() -> set[str]:
    """Every text the code marks for translation, as xgettext reads it: the literal inside _(), N_(), ngettext() and Plural()."""
    found: set[str] = set()
    for path in SOURCE.rglob("*.py"):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id in ("_", "N_", "ngettext", "Plural"):
                found.update(argument.value for argument in node.args[:2] if isinstance(argument, ast.Constant) and isinstance(argument.value, str))
    return found


def _template_texts() -> set[str]:
    """Every msgid and msgid_plural of the template, joined as gettext joins its lines."""
    texts: set[str] = set()
    current: list[str] | None = None
    for line in TEMPLATE.read_text(encoding="utf-8").splitlines() + [""]:
        if line.startswith(("msgid ", "msgid_plural ")):
            if current is not None:
                texts.add("".join(current))
            current = [ast.literal_eval(line.split(" ", 1)[1])]
        elif line.startswith('"') and current is not None:
            current.append(ast.literal_eval(line))
        else:
            if current is not None:
                texts.add("".join(current))
            current = None
    return texts


def test_the_template_holds_every_text_the_program_marks_for_translation() -> None:
    """OR-32, D-112: a translator works from the template, so a text missing from it stays in US English in every language. Run
    packaging/update_translations.sh after texts change."""
    missing = _marked_texts() - _template_texts()
    assert not missing, sorted(missing)[:10]
    assert "Connections" in _marked_texts()  # the program's texts are found, not none at all


def test_no_text_of_the_program_is_fixed_when_its_module_loads() -> None:
    """OR-32, D-115: a text is looked up where it is used, so a change of language reaches it. A text constant is marked with N_ and
    kept in US English; one put together from texts is a Later; nothing calls _ while a module loads (module level, class bodies)."""
    fixed: list[str] = []
    for path in sorted(SOURCE.rglob("*.py")):
        for statement in ast.parse(path.read_text(encoding="utf-8")).body:
            parts = statement.body if isinstance(statement, ast.ClassDef) else [statement]
            for part in parts:
                if isinstance(part, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef, ast.If)):
                    continue  # runs when called; an if at module level only chooses which functions there are
                for node in ast.walk(part):
                    if isinstance(node, ast.Lambda):
                        continue
                    if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "_" and not _inside_lambda(part, node):
                        fixed.append(f"{path.relative_to(SOURCE)}:{node.lineno}")
    assert fixed == []


def _inside_lambda(root: ast.AST, target: ast.AST) -> bool:
    return any(target in ast.walk(node) for node in ast.walk(root) if isinstance(node, ast.Lambda))
