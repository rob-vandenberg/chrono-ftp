import sys

# --- Version ------------------------------------------------------------
__version__ = "chrono_ftp_main.py 0.0.57"

# --- Version history ----------------------------------------------------
# v0.0.57: Given the hold argument it is the terminal's hold around ssh, not the window (D-109)
# v0.0.48: Initial: the start of the packaged program. Nuitka compiles this file into the chrono-ftp executable, so the
#          program folder needs no Python of the system and no pyproject.toml beside it.

if __name__ == "__main__":
    from chrono_ftp.engine.hold import HOLD_ARGUMENT

    if sys.argv[1:2] == [HOLD_ARGUMENT]:  # the terminal's hold around ssh: no window, no Qt (D-109)
        from chrono_ftp.engine import hold

        sys.exit(hold.main())
    from chrono_ftp.ui import main

    sys.exit(main())
