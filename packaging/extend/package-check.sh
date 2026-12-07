#!/usr/bin/env bash
# --- Version ------------------------------------------------------------
# package-check.sh 0.0.65

# --- Version history ----------------------------------------------------
# v0.0.65: Initial release: the Noto Sans fonts and their licence are in the installed package (D-114)

# Runs in every test container of build.sh, as an ordinary person, after the package is installed (G-18.7).
set -euo pipefail
FONTS=/opt/chrono-ftp/chrono_ftp/ui/resources/fonts
for file in NotoSans-Regular.ttf NotoSans-Bold.ttf NotoSansMono-Regular.ttf OFL.txt; do
    [[ -s "$FONTS/$file" ]] || { echo "package-check: $FONTS/$file is missing."; exit 1; }
done
echo "package-check: the three Noto Sans fonts and their licence are in the program folder."
[[ -s /usr/share/doc/chrono-ftp/OFL.txt ]] || { echo "package-check: /usr/share/doc/chrono-ftp/OFL.txt is missing."; exit 1; }
echo "package-check: the licence of the fonts is in /usr/share/doc/chrono-ftp."
