#!/usr/bin/env bash
# --- Version ------------------------------------------------------------
# package-check.sh 1.0.67

# --- Version history ----------------------------------------------------
# v1.0.67: The licence the About window shows is in /usr/share/doc/chrono-ftp, and jeepney, which installs an update, is in the program (D-116, D-117)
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
[[ -s /usr/share/doc/chrono-ftp/LICENSE ]] || { echo "package-check: /usr/share/doc/chrono-ftp/LICENSE is missing."; exit 1; }
echo "package-check: the licence the About window shows is in /usr/share/doc/chrono-ftp."
grep -q -a "jeepney.io.blocking" /opt/chrono-ftp/chrono-ftp || { echo "package-check: jeepney, which installs an update, is not in the program."; exit 1; }
echo "package-check: jeepney, which installs an update, is in the program."
