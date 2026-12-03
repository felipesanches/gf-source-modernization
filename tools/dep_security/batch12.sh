#!/bin/sh
# pilot batch 12: DTPhudu frozen with fontTools 4.43.0 AND ufo2ft held at its pin 2.28.0: is the
# remaining DFLT/MAH difference ufo2ft 2.31's, and does ufo2ft 2.28 build with fontTools 4.43.0 (the
# GlyphName coupling was measured with 4.60.2)? Then the probe for that pair. Waits for batch 11.
cd /home/fsanches/compartilhado/gf-source-modernization || exit 1
until grep -q BATCH11-DONE /home/fsanches/compartilhado/tmp/dep-security-batch11.log 2>/dev/null; do sleep 60; done
python3 -I tools/dep_security/dep_bump.py run DTPhudu --freeze-core --hold fonttools==4.43.0 --hold ufo2ft==2.28.0 \
  --db /home/fsanches/compartilhado/gfonts-ai-usage-report/tools/fork-build-scripts/fork-build-scripts-2026-12-02.sqlite \
  --gf /home/fsanches/compartilhado/google/fonts --gf-ref 38f49ace7 --out logs/dep-security-2026-12-02 --clean 2>&1 | tail -1
uv cache prune --ci -q
echo BATCH12-DONE
