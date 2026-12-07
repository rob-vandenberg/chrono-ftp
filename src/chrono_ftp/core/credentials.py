from typing import Protocol

import keyring
import keyring.errors

from chrono_ftp.core.errors import CredentialError
from chrono_ftp.core.language import _, N_

# --- Version ------------------------------------------------------------
__version__ = "credentials.py 0.0.65"

# --- Version history ----------------------------------------------------
# v0.0.65: Every text is kept in US English and looked up where it is shown, so a change of language reaches it at once (D-115)
# v0.0.60: Every text the person sees is marked for translation and comes in the chosen language (D-112)
# v0.0.53: A connection may have a password for its proxy and one for its jump host as well as its own; each is stored under a name of
#          its own, and all three move, are copied and go away together (FK-03, FK-04, OR-19)
# v0.0.5: Initial: the thin door to the credential store (OR-19)

SERVICE_NAME: str = "chrono-ftp"
PROXY: str = "proxy"  # the password of the proxy this connection goes through (FK-03)
JUMP: str = "jump"  # the password of the jump host this connection goes through (FK-04)
SEPARATOR: str = "\x1f"  # between the name of a connection and which of its passwords this is; no name a person types holds it
EXTRAS: tuple[str, ...] = (PROXY, JUMP)
UNREACHABLE_TEXT: str = N_("The password store is not available right now, so the password was not stored.")


class CredentialStore(Protocol):
    def read(self, name: str) -> str | None: ...

    def write(self, name: str, password: str) -> None: ...

    def remove(self, name: str) -> None: ...


class KeyringStore:
    """The operating system's store, through keyring (KWallet on KDE)."""

    def read(self, name: str) -> str | None:
        try:
            return keyring.get_password(SERVICE_NAME, name)
        except keyring.errors.KeyringError as error:
            raise CredentialError(_(UNREACHABLE_TEXT)) from error

    def write(self, name: str, password: str) -> None:
        try:
            keyring.set_password(SERVICE_NAME, name, password)
        except keyring.errors.KeyringError as error:
            raise CredentialError(_(UNREACHABLE_TEXT)) from error

    def remove(self, name: str) -> None:
        try:
            keyring.delete_password(SERVICE_NAME, name)
        except keyring.errors.PasswordDeleteError:
            pass  # nothing was stored
        except keyring.errors.KeyringError as error:
            raise CredentialError(_(UNREACHABLE_TEXT)) from error


store: CredentialStore = KeyringStore()  # the tests put a stand-in here


def extra_key(name: str, what: str) -> str:
    """The name one of a connection's other passwords is stored under: its own name and which password it is (FK-03, FK-04)."""
    return f"{name}{SEPARATOR}{what}"


def keys_of(name: str) -> tuple[str, ...]:
    """Every name a password of this connection may be stored under: its own password first, then the others."""
    return (name, *(extra_key(name, what) for what in EXTRAS))


def moved(old: str, new: str) -> None:
    """Every password of a connection that is being renamed follows the new name. A store that can't be reached raises, as it does for
    one password (OR-19)."""
    for was, becomes in zip(keys_of(old), keys_of(new), strict=True):
        held = store.read(was)
        if held is not None:
            store.write(becomes, held)
            store.remove(was)


def copied(old: str, new: str) -> None:
    """Every password of a connection that is being copied is copied too, so the copy logs in as the first one does."""
    for was, becomes in zip(keys_of(old), keys_of(new), strict=True):
        held = store.read(was)
        if held is not None:
            store.write(becomes, held)


def removed(name: str) -> None:
    """Every password of a connection that is going away goes with it: nothing of it is left in the store."""
    for key in keys_of(name):
        store.remove(key)
