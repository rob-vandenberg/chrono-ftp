"""The terminal's own first program: it runs ssh and keeps the window open when ssh itself could not get through.

A terminal window closes the moment the program in it ends. A login that fails at once (a wrong key, a server that is not there,
a host key that changed) would end ssh within a second, and the person would see only a flash of the window and never read why.
So the window runs this instead of ssh: it starts ssh from a list of words, which no shell reads a second time (D-108), and when
ssh ends with its own error it says so under ssh's message and waits for Enter (D-109). A session that ends in the usual way,
whatever the last command on the server returned, closes the window as before.
"""

import subprocess
import sys
from chrono_ftp.core.language import _, N_

# --- Version ------------------------------------------------------------
__version__ = "hold.py 0.0.65"

# --- Version history ----------------------------------------------------
# v0.0.65: Every text is kept in US English and looked up where it is shown, so a change of language reaches it at once (D-115)
# v0.0.60: Every text the person sees is marked for translation and comes in the chosen language (D-112)
# v0.0.57: Initial: the terminal window stays open when ssh could not get through, so the person reads why (D-109)

# What the packaged program is given to be this, instead of the window; from source the module itself is run.
HOLD_ARGUMENT: str = "--hold-terminal"
# The code ssh ends with for an error of its own: no connection, a refused login, a changed host key, a session cut off. Every other
# code is what the server's shell ended with, which is the person's own session ending (ssh(1), EXIT STATUS).
SSH_FAILED: int = 255
# ssh ends with 255 both when it can't get in and when a session it had is cut off, so the line says only what is true of both.
FAILED_TEXT: str = N_("\nChrono FTP: ssh ended with an error, shown above. Press Enter to close this window.")
NOT_STARTED_TEXT: str = N_("\nChrono FTP: {program} could not be started: {reason}. Press Enter to close this window.")


def hold_command() -> list[str]:
    """The words that start this, before the words of ssh: the packaged program itself, or this module from source."""
    if "__compiled__" in globals():  # Nuitka puts this name in every module it compiles; the program is then its own executable
        return [sys.executable, HOLD_ARGUMENT]
    return [sys.executable, "-m", "chrono_ftp.engine.hold"]


def _console() -> None:
    """The packaged program of Windows is a window program, so Windows gives it no console even in a console of its own; it takes
    one here, and ssh, started from it, shows itself there."""
    if sys.platform == "win32" and sys.stdout is None:  # the platform itself, so the type check knows WinDLL is there
        import ctypes  # noqa: PLC0415 - only the packaged program of Windows needs it

        ctypes.WinDLL("kernel32").AllocConsole()
        sys.stdin = open("CONIN$", encoding="utf-8")  # noqa: SIM115 - the console stays the program's until it ends
        sys.stdout = open("CONOUT$", "w", encoding="utf-8")  # noqa: SIM115


def _wait(text: str) -> None:
    print(text, flush=True)
    try:
        input()
    except (EOFError, KeyboardInterrupt):  # the window closed or Ctrl+C: the person is done reading
        pass


def run(arguments: list[str]) -> int:
    """Run ssh with these words; wait for Enter when it could not get through. Its own code is passed on."""
    _console()
    try:
        code = subprocess.call(arguments)
    except OSError as error:
        _wait(_(NOT_STARTED_TEXT).format(program=arguments[0] if arguments else "ssh", reason=error.strerror or str(error)))
        return SSH_FAILED
    except KeyboardInterrupt:
        return 130  # Ctrl+C reached ssh too, which ended the session the way the person asked
    if code == SSH_FAILED:
        _wait(_(FAILED_TEXT))
    return code


def main() -> int:
    words = sys.argv[1:]
    if words[:1] == [HOLD_ARGUMENT]:
        words = words[1:]
    return run(words)


if __name__ == "__main__":
    sys.exit(main())
