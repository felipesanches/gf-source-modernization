#!/bin/sh
# Question answered: with a fork's planned requirements, which releases of one package (PKG,
# default ufo2ft; e.g. PKG=fonttools to vary fontTools against a fixed ufo2ft) let fontmake build
# the fork's .glyphs source? Prints one line per version: OK, or the last error line. A venv per version (CPython 3.11.15), the file installed --no-deps (pycairo
# left out), missing requirements filled as `uv pip check` lists them, then ufo2ft==V.
#   [PKG=fonttools] sh probes/ufo2ft_fonttools_build.sh <repo-archive mirror> <commit> <path to .glyphs> \
#       <requirements.txt.new> <version>...
# Measured 2026-12-03 on DTPhudu (Phudu.glyphs, fontmake 3.4.0, glyphsLib 6.0.7): see
# ufo2ft_fonttools_build-DTPhudu.txt.
set -u
PKG=${PKG:-ufo2ft}
M=$1; C=$2; G=$3; R=$4; shift 4
W=$(mktemp -d)
git clone -q --shared --no-checkout "$M" "$W/src" && git -C "$W/src" checkout -q "$C"
I=$(uv python find 3.11.15)
grep -v -i '^pycairo==' "$R" > "$W/req.txt"
for V in "$@"; do
  rm -rf -- "${W:?}/v" "${W:?}/out"
  "$I" -I -m venv "$W/v"
  export VIRTUAL_ENV="$W/v"
  uv pip install -q --no-deps -r "$W/req.txt" 2>/dev/null
  uv pip install -q --no-deps "$PKG==$V"
  for _ in 1 2 3; do
    miss=$(uv pip check 2>&1 | sed -n "s/.*requires \`\([A-Za-z0-9_.-]*[^\`;]*\)[^\`]*\`, but it's not installed.*/\1/p" | tr -d ' ' | grep -v -i '^pycairo')
    [ -z "$miss" ] && break
    uv pip install -q --no-deps $miss 2>/dev/null
  done
  out=$(cd "$W/src" && "$W/v/bin/fontmake" -g "$G" -o variable --output-dir "$W/out" 2>&1)
  [ $? -eq 0 ] && out=OK
  if [ "$out" = OK ]; then echo "$PKG $V: OK"; else echo "$PKG $V: FAIL $(echo "$out" | grep -E 'Error|error' | tail -1 | cut -c1-160)"; fi
done
unset VIRTUAL_ENV
rm -rf -- "${W:?}"
