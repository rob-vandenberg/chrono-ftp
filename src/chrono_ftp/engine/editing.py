"""What editing a server file needs outside the window (FN-02, FN-03, D-121): a temporary folder of its own that mirrors where the file is
on the server, and the program that opens it, started so Chrono FTP sees when it ends."""

import os
import subprocess
import tempfile

from chrono_ftp.connections.base import safe_name
from chrono_ftp.core.editors import arguments
from chrono_ftp.engine.cleanup import EDIT_FOLDER_PREFIX

# --- Version ------------------------------------------------------------
__version__ = "editing.py 1.0.74"

# --- Version history ----------------------------------------------------
# v1.0.74: Initial: the copy's folder mirrors the server's path; a program started for a file, and Windows' own Open With (FN-02, FN-03)

HANDED_OVER_SECONDS: float = 3.0  # a program that ends this soon handed the file to one already open: its end says nothing of the editing
LONGEST_WINDOWS_PATH: int = 260  # MAX_PATH: a longer path many Windows programs can't open
WINDOWS_OPEN_WITH: str = "rundll32.exe shell32.dll,OpenAs_RunDLL %f"  # Windows' own Open With window; it ends once a program is chosen


def mirrored_copy(host: str, folder: str, name: str) -> tuple[str, str]:
    """A new temporary folder, and in it the path the copy gets: below a folder of the server's name, the folders of its path on the server
    (so the editor's title says where the file comes from). A part that can't be a folder here is left out; where the folders can't be
    made, the copy goes straight into the temporary folder. Returns (the temporary folder, the copy's path)."""
    temporary = tempfile.mkdtemp(prefix=EDIT_FOLDER_PREFIX)
    parts = [part for part in [host, *folder.split("/")] if part and safe_name(part) and _usable_here(part)]
    place = os.path.join(temporary, *parts) if parts else temporary
    if os.name == "nt" and len(os.path.join(place, name)) >= LONGEST_WINDOWS_PATH:
        place = temporary  # a deep server path would pass what Windows' programs take: the copy goes where it always went
    try:
        os.makedirs(place, exist_ok=True)
    except OSError:
        place = temporary
    return temporary, os.path.join(place, name)


def _usable_here(part: str) -> bool:
    """A name this computer takes for a folder: on Windows none of its reserved characters, and no dot or space at the end."""
    if os.name != "nt":
        return True
    return not any(character in part for character in '<>:"|?*') and not part.endswith((".", " ")) and all(ord(character) >= 32 for character in part)


def start_program(command: str, path: str) -> subprocess.Popen[bytes] | None:
    """The program of a command line, started with the file in it, on its own (it outlives a crash of Chrono FTP); None when the command
    line can't be split or the program can't be started. The file is one word, never read by a shell."""
    words = arguments(command, path)
    if words is None:
        return None
    try:
        if os.name == "nt":
            return subprocess.Popen(words, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=subprocess.CREATE_NEW_PROCESS_GROUP)
        return subprocess.Popen(words, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
    except OSError:
        return None
