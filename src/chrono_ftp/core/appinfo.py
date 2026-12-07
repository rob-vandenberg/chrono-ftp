"""Facts about the program itself: its version, its repository and its licence."""

import sys
import tomllib
from importlib import metadata
from pathlib import Path
from typing import cast
from chrono_ftp.core.language import _, N_

# --- Version ------------------------------------------------------------
__version__ = "appinfo.py 1.0.67"

# --- Version history ----------------------------------------------------
# v1.0.67: The licence file this copy was installed with, and its text without the hard line breaks inside sentences, for the About window
#          (D-116)
# v0.0.65: Every text is kept in US English and looked up where it is shown, so a change of language reaches it at once (D-115)
# v0.0.60: Every text the person sees is marked for translation and comes in the chosen language (D-112)
# v0.0.38: The repository's address, for the update check (FP-06), and the licence text as shipped, never retyped (FP-05); both from
#          the source tree, else from the installed package
# v0.0.35: Initial: the program version, for the About window (D-059)

PACKAGE_NAME: str = "chrono-ftp"
UNKNOWN_VERSION: str = "unknown"
REPOSITORY_LABEL: str = N_("Repository")
LINUX_LICENCE: Path = Path("/usr/share/doc/chrono-ftp/LICENSE")  # where the .deb and the .rpm put it
CENTRED: int = 10  # a line of the licence this far in or more is a centred heading: it keeps a line of its own
LICENCE_FILES: tuple[str, ...] = ("licenses/LICENSE", "LICENSE")  # where a wheel keeps it (PEP 639), and where older tools did


def _source_tree() -> Path:
    return Path(__file__).resolve().parents[3]


def _project() -> dict[str, object] | None:
    """The [project] table of pyproject.toml when this runs from the source tree of Chrono FTP; None otherwise."""
    try:
        project: object = tomllib.loads((_source_tree() / "pyproject.toml").read_text("utf-8")).get("project", {})
    except (OSError, ValueError):
        return None
    if isinstance(project, dict):
        table = cast(dict[str, object], project)
        if table.get("name") == PACKAGE_NAME:
            return table
    return None


def program_version() -> str:
    """From pyproject.toml when running from the source tree, the one place the version lives and always current (the record of a source
    install is not renewed when the version changes); otherwise from the installed package."""
    project = _project()
    version = project.get("version") if project is not None else None
    if isinstance(version, str):
        return version
    try:
        return metadata.version(PACKAGE_NAME)
    except metadata.PackageNotFoundError:
        return UNKNOWN_VERSION


def repository_url() -> str:
    """The address of the repository, as [project.urls] names it; empty when it can't be found."""
    project = _project()
    urls = project.get("urls") if project is not None else None
    if isinstance(urls, dict):
        found: object = cast(dict[str, object], urls).get(_(REPOSITORY_LABEL))
        if isinstance(found, str):
            return found
    try:
        lines = metadata.metadata(PACKAGE_NAME).get_all("Project-URL") or []
    except metadata.PackageNotFoundError:
        return ""
    for line in lines:
        label, _comma, address = str(line).partition(",")
        if label.strip() == _(REPOSITORY_LABEL):
            return address.strip()
    return ""


def licence_text() -> str | None:
    """The licence as shipped with the program: the LICENSE file of the source tree, else of the installed package; None when it is
    not there."""
    if _project() is not None:
        try:
            return (_source_tree() / "LICENSE").read_text("utf-8")
        except (OSError, UnicodeDecodeError):
            pass
    try:
        distribution = metadata.distribution(PACKAGE_NAME)
    except metadata.PackageNotFoundError:
        return None
    for name in LICENCE_FILES:
        try:
            text = distribution.read_text(name)
        except (OSError, UnicodeDecodeError):
            text = None
        if text:
            return text
    return None


def licence_file() -> Path:
    """The licence file this copy was installed with, never a copy of it: the .deb and the .rpm put it in the documentation folder, the
    Windows setup next to the program; a run from the source tree reads the project's own (D-116)."""
    if "__compiled__" in globals():  # Nuitka puts this name in every module it compiles: the installed program
        return Path(sys.executable).resolve().parent / "LICENSE" if sys.platform == "win32" else LINUX_LICENCE
    return _source_tree() / "LICENSE"


def unwrapped(text: str) -> str:
    """The licence without its hard line breaks inside sentences, so it wraps to the width of its field: the lines of a paragraph become
    one; a blank line still parts paragraphs, a centred heading keeps a line of its own, every line keeps its indent, and a line that ends
    in an address between < and > (a copyright line) too."""
    paragraphs: list[str] = []
    lines: list[str] = []
    for line in [*text.splitlines(), ""]:
        if not line.strip():
            if lines:
                paragraphs.append("\n".join(lines))
                lines = []
            continue
        centred = len(line) - len(line.lstrip()) >= CENTRED
        if lines and not centred and not lines[-1].endswith(">") and not lines[-1].endswith("\0"):
            lines[-1] = f"{lines[-1]} {line.strip()}"
        else:
            lines.append(line.rstrip() + ("\0" if centred else ""))
    return "\n\n".join(paragraph.replace("\0", "") for paragraph in paragraphs)
