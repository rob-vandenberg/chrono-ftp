#!/usr/bin/env bash
# --- Version ------------------------------------------------------------
# update_translations.sh 0.0.60
# --- Version history ----------------------------------------------------
# v0.0.60: Initial: the template of every text of the program, and the compiled form of each translation (D-112)
#
# Makes src/chrono_ftp/translations/chrono-ftp.pot from the code: every text marked with _(), N_(), ngettext() or
# Plural(), in US English, the language the program is written in. A translator opens it in PoEdit (File, New From POT),
# saves the language as src/chrono_ftp/translations/<code>.po (nl.po, de.po, pt_BR.po) and PoEdit writes <code>.mo
# beside it, which the program reads. Run this script after texts changed; it also compiles every .po again and updates
# each .po with the texts that are new, so PoEdit shows them as untranslated. Needs GNU gettext (xgettext, msgmerge,
# msgfmt): sudo apt install gettext.
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
FOLDER="$ROOT/src/chrono_ftp/translations"
TEMPLATE="$FOLDER/chrono-ftp.pot"

for tool in xgettext msgmerge msgfmt; do
    command -v "$tool" >/dev/null || { echo "$tool is not installed. Install GNU gettext with: sudo apt install gettext" >&2; exit 1; }
done
mkdir -p "$FOLDER"
cd "$ROOT/src"
find chrono_ftp -name '*.py' | LC_ALL=C sort | xgettext --language=Python --from-code=UTF-8 --keyword=_ --keyword=N_ \
    --keyword=ngettext:1,2 --keyword=Plural:1,2 --add-comments=Translators: --sort-by-file --package-name="Chrono FTP" \
    --msgid-bugs-address="https://github.com/rob-vandenberg/chrono-ftp/issues" --output="$TEMPLATE" --files-from=-
sed -i -e 's/^"Content-Type: text\/plain; charset=CHARSET\\n"$/"Content-Type: text\/plain; charset=UTF-8\\n"/' \
    -e '1s/.*/# Chrono FTP: every text of the program in US English, the base of every translation./' \
    -e "2s/.*/# Copyright (C) $(date +%Y) Rob Vandenberg/" "$TEMPLATE"
echo "Made $TEMPLATE with $(grep -c '^msgid "' "$TEMPLATE") texts."
shopt -s nullglob
for po in "$FOLDER"/*.po; do
    msgmerge --quiet --update --backup=none "$po" "$TEMPLATE"
    msgfmt --check --output-file="${po%.po}.mo" "$po"
    echo "Compiled $(basename "${po%.po}.mo")."
done
