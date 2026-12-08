#!/usr/bin/env bash
# --- Version ------------------------------------------------------------
# package_linux.sh 1.0.71
# --- Version history ----------------------------------------------------
# v1.0.71: The application icon is art/chrono-ftp.svg (G-51): every build makes the package's copy and the Windows icon from it
# v0.0.64: The file names use hyphens: chrono-ftp-<version>-amd64.deb, -x86_64.rpm and -x64-setup.exe (the master scripts)
# v0.0.48: Initial: the .deb and .rpm from the program folder
#
# Makes dist/chrono-ftp-<version>-amd64.deb and dist/chrono-ftp-<version>-x86_64.rpm from the program folder that
# packaging/build_linux.sh built (it runs that first when the folder is missing or --build is given). Needs nfpm.
# The version is the one in pyproject.toml. See packaging/PACKAGING.md.
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"
# The application icon is art/chrono-ftp.svg (G-51): the package's copy is made from it at every build, never kept in git.
cp art/chrono-ftp.svg src/chrono_ftp/ui/resources/chrono-ftp.svg
VERSION="$(sed -n 's/^version = "\(.*\)"/\1/p' pyproject.toml 2>/dev/null | head -1 || true)"
export VERSION
[[ -n "$VERSION" ]] || { echo "No line of the form version = \"x.y.z\" was found in $ROOT/pyproject.toml, so the packages would have no version. Nothing is made." >&2; exit 1; }
command -v nfpm >/dev/null || { echo "nfpm makes the packages and is not installed. Get its _amd64.deb from https://github.com/goreleaser/nfpm/releases, check its checksum, and install it with: sudo apt install ./nfpm_<version>_amd64.deb" >&2; exit 1; }

# The program folder is built again unless the one lying here is this version's: a folder left by an earlier version
# would otherwise be packed under the new version's name, and the About window would show the old one.
if [[ "${1:-}" == "--build" || ! -x build/linux/chrono-ftp.dist/chrono-ftp \
      || ! -d "build/linux/chrono-ftp.dist/chrono_ftp-${VERSION}.dist-info" ]]; then
    packaging/build_linux.sh
fi

mkdir -p dist
nfpm package --config packaging/nfpm.yaml --packager deb --target "dist/chrono-ftp-${VERSION}-amd64.deb"
nfpm package --config packaging/nfpm.yaml --packager rpm --target "dist/chrono-ftp-${VERSION}-x86_64.rpm"
ls -lh dist/chrono-ftp-"${VERSION}"-*
