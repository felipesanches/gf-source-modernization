#!/bin/sh
# Question answered: how does GitHub spell each googlefonts fork, what is its parent and default
# branch, and, when the parent is not the source URL google/fonts records, where does that URL
# redirect? Reads "<source URL>\t<fork URL>" lines (verify_forks.py "ok" rows) on stdin; writes
# "source, fork owner/name, parent owner/name, default branch, redirect" (TSV) on stdout.
# Reads each fork's github.com page (octolytics meta tags), one per second; no API token needed.
#   awk -F'\t' 'NR>1 && $3=="ok"{print $1"\t"$2}' forks-verified-<date>.tsv | sh forks/fetch_canon.sh > forks/canon-<date>.tsv
while IFS="$(printf '\t')" read -r src fork; do
  h=$(curl -s -A "Mozilla/5.0" "$fork")
  meta() { printf '%s' "$h" | grep -o "octolytics-dimension-repository_$1\" content=\"[^\"]*\"" | head -1 | sed 's/.*content="//;s/"$//'; }
  nwo=$(meta nwo); par=$(meta parent_nwo)
  def=$(printf '%s' "$h" | grep -o '"defaultBranch":"[^"]*"' | head -1 | sed 's/.*:"//;s/"$//')
  sp=$(echo "$src" | cut -d/ -f4-5)
  r=""
  if [ "$(echo "$sp" | tr A-Z a-z)" != "$(echo "$par" | tr A-Z a-z)" ]; then
    r=$(curl -s -o /dev/null -w '%{redirect_url}' -A "Mozilla/5.0" "$src")
  fi
  printf '%s\t%s\t%s\t%s\t%s\n' "$src" "${nwo:-?}" "${par:-?}" "${def:-?}" "$r"
  sleep 1
done
