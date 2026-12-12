import shlex
import shutil
from pathlib import Path

from chrono_ftp.core import colours, platforms
from chrono_ftp.core.connection import Connection
from chrono_ftp.engine.hold import hold_command
from chrono_ftp.core.language import _, N_, Later

# --- Version ------------------------------------------------------------
__version__ = "terminal.py 1.0.75"

# --- Version history ----------------------------------------------------
# v1.0.75: The command line of the console: it runs in the console's folder, with what it says on both streams, and tells the folder
#          it ended in, so a cd holds for the next command (FO-02, FO-03)
# v0.0.65: Every text is kept in US English and looked up where it is shown, so a change of language reaches it at once (D-115)
# v0.0.60: Every text the person sees is marked for translation and comes in the chosen language (D-112)
# v0.0.57: ssh runs under the program's own hold, so a login that fails leaves its window open with the reason (D-109)
# v0.0.56: Windows opens a terminal too: ssh in a console window of its own, with no shell in between to quote the server command
#          wrongly; what is missing is named either way (D-108, FW-08)
# v0.0.54: A computer that could have the terminal reads which one is missing; one that cannot reads that Chrono FTP has none for it yet (FW-04, OR-22)
# v0.0.38: The folder of the colour schemes is known outside, so Clean Up can list them (FP-04)
# v0.0.37: The terminal opens in the folder on the screen; a folder it can't enter leaves it open in the home folder with a calm line,
#          instead of closing at once; without a folder yet it opens in the home folder (FM-12)
# v0.0.9: A connection without a colour opens with the normal terminal colours
# v0.0.6: The terminal has the colour of its connection (D-007)
# v0.0.5: Initial: a terminal on the server, in the folder shown (D-018)

KONSOLE: str = "konsole"
SSH_PROGRAM: str = "ssh"
# Which program must be there for the terminal to open. Windows brings a terminal of its own and the ssh of OpenSSH, so Chrono FTP
# starts ssh in a console window of its own instead of carrying a terminal; elsewhere it is konsole that brings the window (D-108).
TERMINAL_PROGRAM: str = SSH_PROGRAM if platforms.WINDOWS else KONSOLE
# CREATE_NEW_CONSOLE. Chrono FTP has no console of its own on Windows, so ssh would have nowhere to show itself; the number is named
# here because `subprocess` only has it on Windows, and this file is read on both computers (OR-17).
NEW_CONSOLE: int = 0x00000010
CANT_ENTER_TEXT: str = N_("Chrono FTP: this folder could not be entered, so the terminal starts in your home folder:")
# What a person can act on: which program this computer has not. Naming it is the one thing they can do something about (OR-22).
NO_TERMINAL_TEXT: Later = (
    Later(lambda: _("There is no {program} on this computer, and Chrono FTP opens the terminal with it. The OpenSSH Client of Windows brings it.").format(program=SSH_PROGRAM)
    if platforms.WINDOWS
    else _("There is no {program} on this computer, which is the terminal Chrono FTP opens.").format(program=KONSOLE))
)


def terminal_available() -> bool:
    return shutil.which(TERMINAL_PROGRAM) is not None


def scheme_folder() -> Path:
    return platforms.data_folder() / "konsole"


def _channels(colour: str) -> str:
    text = colour.lstrip("#")
    return ",".join(str(int(text[start : start + 2], 16)) for start in (0, 2, 4))


def scheme_for(colour: str) -> str:
    """The terminal's colour scheme of this connection colour: its name. The terminal only takes colours from a scheme file."""
    name = f"chrono-ftp-{colour.lstrip('#').lower()}"
    text = colours.readable_text(colour)
    lines = ["[General]", f"Description=Chrono FTP {colour}", "Opacity=1"]
    for part, value in (("Background", colour), ("BackgroundIntense", colour), ("Foreground", text), ("ForegroundIntense", text)):
        lines += [f"[{part}]", f"Color={_channels(value)}"]
    folder = scheme_folder()
    folder.mkdir(parents=True, exist_ok=True)
    (folder / f"{name}.colorscheme").write_text("\n".join(lines) + "\n", encoding="utf-8")
    return name


def terminal_arguments(connection: Connection, folder: str) -> list[str]:
    login = f"{connection.user}@{connection.host}" if connection.user else connection.host
    ssh = ["ssh", "-t", "-p", str(connection.port)]
    if connection.key_file:
        ssh += ["-i", connection.key_file]
    # ssh runs under the program's own hold, which keeps the window open when ssh could not get through (D-109); it takes the
    # words as a list, so nothing reads the command for the server a second time (D-108)
    on_the_server = [*hold_command(), *ssh, "--", login, shell_start(folder)]
    if platforms.WINDOWS:
        return on_the_server  # the window is the console Windows opens for it (NEW_CONSOLE); the colour of a connection is konsole's
    colours_of_terminal = ["-p", f"ColorScheme={scheme_for(connection.colour)}"] if connection.colour else []
    return [KONSOLE, *colours_of_terminal, "-e", *on_the_server]


def shell_start(folder: str) -> str:
    """What the server runs first: into the folder, then the person's own shell. A folder that can't be entered (gone meanwhile, no
    rights) is said in one line, and the shell opens in the home folder all the same (FM-12)."""
    if not folder:
        return 'exec "$SHELL" -l'
    quoted = shlex.quote(folder)
    return f"cd {quoted} || echo {shlex.quote(_(CANT_ENTER_TEXT))} {quoted}; exec \"$SHELL\" -l"


CONSOLE_FOLDER_MARK: str = "@@chrono-ftp-folder@@"  # the last line of a console command: the folder it ended in (FO-02)


def console_command(folder: str, typed: str) -> str:
    """What the console runs for a typed command: in its folder, with the errors among the output, and the folder it ended in told last,
    so a cd holds for the next command although each command has a channel of its own. A folder that is gone runs nothing: the shell's
    own words say so, and no folder is told, so the console stays where it was. The folder goes through shlex.quote (OR-19)."""
    return f"if cd {shlex.quote(folder)} 2>&1; then {{ {typed}\n}} 2>&1; printf '%s%s\\n' {shlex.quote(CONSOLE_FOLDER_MARK)} \"$(pwd)\"; fi"


def console_line(line: str) -> tuple[str, str | None]:
    """One line of a console command's output: the text to show, and the folder it ended in where this is the last line."""
    shown, mark, folder = line.partition(CONSOLE_FOLDER_MARK)
    return (shown, folder) if mark else (line, None)
