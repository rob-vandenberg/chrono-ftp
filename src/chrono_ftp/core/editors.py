"""The editors per file type (FN-03, D-121): an ordered list the person keeps in Settings, Editors. The first editor whose mask names a
file opens it; a file no mask names opens in the system's default program. Chrono FTP has no editor of its own and never reads or
converts the text of a file: that is the editor's business (the owner, Q155, Q157)."""

import os
import shlex
from collections.abc import Sequence
from dataclasses import dataclass

from chrono_ftp.core import masks

# --- Version ------------------------------------------------------------
__version__ = "editors.py 1.0.74"

# --- Version history ----------------------------------------------------
# v1.0.74: Initial: the editors per file type, the two Chrono FTP ships (text and images, both the system's default program), and the
#          command line of a program with the file in it (FN-03)

SYSTEM_DEFAULT: str = ""  # the command of an editor that is the system's default program for the file
FILE_FIELD: str = "%f"  # where the file goes in a command line; without it, the file goes at the end
MOST_EDITORS: int = 100
LONGEST_COMMAND: int = 2000
TEXT_MASK: str = "*.txt; *.md; *.log; *.csv; *.json; *.xml; *.yaml; *.yml; *.ini; *.conf; *.cfg; *.html; *.htm; *.css; *.js; *.php; *.py; *.sh"
IMAGES_MASK: str = "*.png; *.jpg; *.jpeg; *.gif; *.bmp; *.webp; *.svg; *.ico; *.tif; *.tiff"


@dataclass(frozen=True)
class Editor:
    """A file mask, and the program for the files it names: the system's default program (SYSTEM_DEFAULT) or a command line."""

    mask: str
    command: str = SYSTEM_DEFAULT


STANDARD_EDITORS: tuple[Editor, ...] = (Editor(TEXT_MASK), Editor(IMAGES_MASK))  # what Chrono FTP ships (the owner, Q156)


def editor_valid(mask: object, command: object) -> bool:
    """A mask that can be read, and a command line that can be split into words (or none: the system's default)."""
    if not isinstance(mask, str) or not isinstance(command, str) or not mask.strip() or len(mask) > masks.LONGEST_MASK or len(command) > LONGEST_COMMAND:
        return False
    if masks.problem(mask):
        return False
    return command == SYSTEM_DEFAULT or arguments(command, "file") is not None


def editor_for(editors: Sequence[Editor], name: str) -> Editor | None:
    """The first editor whose mask names the file; None: none does, and the system's default program opens it."""
    return next((editor for editor in editors if masks.matches(editor.mask, name, False)), None)


def command_for(editors: Sequence[Editor], name: str) -> str:
    editor = editor_for(editors, name)
    return editor.command if editor is not None else SYSTEM_DEFAULT


def arguments(command: str, path: str) -> list[str] | None:
    """The words of a command line with the file in it: in the place of %f, else at the end. The file is one word whatever it holds,
    never read by a shell. None for a line that can't be split (an open quote) or names no program."""
    try:
        words = shlex.split(command, posix=os.name != "nt")
    except ValueError:
        return None
    if os.name == "nt":
        words = [word[1:-1] if len(word) >= 2 and word[0] == word[-1] == '"' else word for word in words]
    if not words:
        return None
    if any(FILE_FIELD in word for word in words):
        return [word.replace(FILE_FIELD, path) for word in words]
    return [*words, path]


def program_name(command: str) -> str:
    """The program of a command line, as a person knows it: its file name without the folder."""
    words = arguments(command, "")
    if not words:
        return command
    return os.path.basename(words[0]) or words[0]
