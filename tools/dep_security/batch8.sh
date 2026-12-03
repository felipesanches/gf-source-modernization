#!/bin/sh
# pilot batch 8: instrument-sans with the toolchain frozen and fontTools held at 4.43.0 (fixes the
# high-rated XXE advisory, leaves the moderate varLib one): does the aalt difference of
# fontTools 4.60.2 go away? Then Fruktur the same way (its 5 hinting / 1 word changes).
# Waits for batch 7.
cd /home/fsanches/compartilhado/gf-source-modernization || exit 1
until grep -q BATCH7-DONE /home/fsanches/compartilhado/tmp/dep-security-batch7.log 2>/dev/null; do sleep 60; done
DB=/home/fsanches/compartilhado/gfonts-ai-usage-report/tools/fork-build-scripts/fork-build-scripts-2026-12-02.sqlite
for f in instrument-sans Fruktur; do
  python3 -I tools/dep_security/dep_bump.py run "$f" --freeze-core --hold fonttools==4.43.0 --db "$DB" \
    --gf /home/fsanches/compartilhado/google/fonts --gf-ref 38f49ace7 --out logs/dep-security-2026-12-02 --clean 2>&1 | tail -1
  uv cache prune --ci -q
done
echo BATCH8-DONE
