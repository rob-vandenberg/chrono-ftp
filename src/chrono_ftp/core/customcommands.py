"""Custom commands (FO-04): named command lines the person keeps in Settings, Commands, run on the files chosen in one of the two lists.
A command runs on the server, in its shell, or on this computer. Its patterns name what was chosen; every name is quoted, so a name is
always one word and is never read as part of the command (OR-19). The password pattern of the reference program is left out (OR-19)."""

import shlex
from collections.abc import Callable, Sequence
from dataclasses import dataclass

# --- Version ------------------------------------------------------------
__version__ = "customcommands.py 1.0.75"

# --- Version history ----------------------------------------------------
# v1.0.75: Initial: a custom command, its checks, and its patterns turned into the command lines to run (FO-04)

SHOW: str = "show"  # the output is shown in a window
COPY: str = "copy"  # the output goes to the clipboard
IGNORE: str = "ignore"  # the output is not kept; a command that fails is still told
OUTPUTS: tuple[str, ...] = (SHOW, COPY, IGNORE)
MOST_COMMANDS: int = 100
LONGEST_NAME: int = 100
LONGEST_LINE: int = 2000
MARK: str = "!"
EACH_NAME: str = "!"  # a command with it runs once for each chosen file
ALL_NAMES: str = "!&"
FOLDER: str = "!/"
HOST: str = "!@"
USER: str = "!u"
ASK: str = "!?"  # !?question?default! asks the person; the answer goes in as typed
LITERAL: str = "!!"  # one ! of its own


@dataclass(frozen=True)
class CustomCommand:
    """One named command line, where it runs, and what happens to what it prints."""

    name: str
    line: str
    on_server: bool = True
    output: str = SHOW


@dataclass(frozen=True)
class Question:
    """A !?question?default! of a command line: what is asked, and what the field holds at first."""

    question: str
    default: str


def _pieces(line: str) -> list[tuple[str, str]] | None:
    """The line cut into its plain text and its patterns, in order: ("text", ...), ("each", ""), ("all", ""), ("folder", ""),
    ("host", ""), ("user", ""), ("ask", question + NUL + default). None for a line whose question is never closed."""
    pieces: list[tuple[str, str]] = []
    text = ""
    place = 0
    while place < len(line):
        two = line[place:place + 2]
        if two == LITERAL:
            text += MARK
            place += 2
            continue
        if line[place] != MARK:
            text += line[place]
            place += 1
            continue
        if text:
            pieces.append(("text", text))
            text = ""
        if two == ASK:
            middle = line.find("?", place + 2)
            end = line.find(MARK, middle + 1) if middle >= 0 else -1
            if end < 0:
                return None
            pieces.append(("ask", line[place + 2:middle] + "\0" + line[middle + 1:end]))
            place = end + 1
            continue
        kind = {ALL_NAMES: "all", FOLDER: "folder", HOST: "host", USER: "user"}.get(two)
        if kind is not None:
            pieces.append((kind, ""))
            place += 2
        else:
            pieces.append(("each", ""))
            place += 1
    if text:
        pieces.append(("text", text))
    return pieces


def problem(line: str) -> str:
    """Why a command line can't be used, in plain words; empty when it can."""
    if not line.strip():
        return "empty"
    if "\n" in line or "\r" in line:
        return "line break"
    if _pieces(line) is None:
        return "open question"
    return ""


def command_valid(name: object, line: object, on_server: object, output: object) -> bool:
    return (
        isinstance(name, str) and 0 < len(name.strip()) and len(name) <= LONGEST_NAME and "\n" not in name
        and isinstance(line, str) and len(line) <= LONGEST_LINE and not problem(line)
        and isinstance(on_server, bool) and isinstance(output, str) and output in OUTPUTS
    )


def questions(line: str) -> list[Question]:
    """The questions of a command line, in their order; each is asked once before the command runs."""
    found: list[Question] = []
    for kind, value in _pieces(line) or []:
        if kind == "ask":
            question, default = value.split("\0", 1)
            found.append(Question(question, default))
    return found


def runs_once_per_file(line: str) -> bool:
    return any(kind == "each" for kind, _value in _pieces(line) or [])


def needs_names(line: str) -> bool:
    """Whether the command names chosen files, so it can't run with none chosen."""
    return any(kind in ("each", "all") for kind, _value in _pieces(line) or [])


def quoted_for_here(text: str, windows: bool) -> str:
    """A name as one word for the shell of this computer: cmd on Windows reads double quotes, which a Windows name never holds."""
    return f'"{text}"' if windows else shlex.quote(text)


def command_lines(line: str, names: Sequence[str], folder: str, host: str, user: str, answers: Sequence[str], quote: Callable[[str], str] = shlex.quote) -> list[str]:
    """The command lines to run: one for each name where the line holds !, else one. Every name, the folder, the host and the user go
    through quote; an answer goes in as the person typed it, since it may be part of the command itself."""
    pieces = _pieces(line) or []
    asked = iter(answers)
    filled: list[tuple[str, str]] = []
    for kind, value in pieces:
        if kind == "ask":
            filled.append(("text", next(asked, value.split("\0", 1)[1])))
        else:
            filled.append((kind, value))

    def one(name: str) -> str:
        said = {"all": " ".join(quote(each) for each in names), "folder": quote(folder), "host": quote(host), "user": quote(user), "each": quote(name)}
        return "".join(value if kind == "text" else said[kind] for kind, value in filled)

    if any(kind == "each" for kind, _value in filled):
        return [one(name) for name in names]
    return [one("")]
