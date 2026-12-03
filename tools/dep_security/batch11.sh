#!/bin/sh
# pilot batch 11: Fruktur frozen with fontTools held at 4.58.0 (its fontmake 3.9.0 needs a newer
# fontTools than 4.43.0; 4.58.0 is the last release before fontTools 4.58.1's aalt change; its old
# pins already run 4.51.0, past the 4.48.0 one). Waits for batch 10.
cd /home/fsanches/compartilhado/gf-source-modernization || exit 1
until grep -q BATCH10-DONE /home/fsanches/compartilhado/tmp/dep-security-batch10.log 2>/dev/null; do sleep 60; done
python3 -I tools/dep_security/dep_bump.py run Fruktur --freeze-core --hold fonttools==4.58.0 \
  --db /home/fsanches/compartilhado/gfonts-ai-usage-report/tools/fork-build-scripts/fork-build-scripts-2026-12-02.sqlite \
  --gf /home/fsanches/compartilhado/google/fonts --gf-ref 38f49ace7 --out logs/dep-security-2026-12-02 --clean 2>&1 | tail -1
uv cache prune --ci -q
echo BATCH11-DONE
