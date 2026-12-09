#!/bin/sh
# Question answered: in which googlefonts repositories we pushed (push_log.tsv, last row per
# repository) do the .glyphs sources mark masters and layers inactive (`active = 0`)?
# Reads the repo archive's bare mirror googlefonts/<name>.git at the pushed commit; no network.
#   SHARE=/path/to/compartilhado sh investigations/carlito-glyphs-app-2026-12-09/scan_inactive.sh push_log.tsv
ARC=${SHARE:?set SHARE}/upstream_repos/repo_archive
awk -F'\t' '{last[$1]=$3"\t"$4} END{for (r in last) print r"\t"last[r]}' "$1" | sort | while IFS="$(printf '\t')" read -r repo commit url; do
  name=$(basename "$url" .git); m=$ARC/googlefonts/$name.git
  [ -d "$m" ] || { printf '%s\tno-mirror\n' "$repo"; continue; }
  git -C "$m" cat-file -e "$commit^{commit}" 2>/dev/null || { printf '%s\tcommit-not-in-mirror\n' "$repo"; continue; }
  n=$(git -C "$m" grep -c '^active = 0;' "$commit" -- '*.glyphs' '*.glyphspackage/*' 2>/dev/null | awk -F: '{s+=$NF} END{print s+0}')
  printf '%s\t%s\n' "$repo" "$n"
done
