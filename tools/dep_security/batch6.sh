#!/bin/sh
# pilot batch 6: DTPhudu with the frozen toolchain after the fontTools>4.37.1 -> ufo2ft>=2.31.0
# coupling (and the gftools 0.9.10-0.9.20 protobuf<4 cap). Waits for batch 5.
cd /home/fsanches/compartilhado/gf-source-modernization || exit 1
until grep -q BATCH5-DONE /home/fsanches/compartilhado/tmp/dep-security-batch5.log 2>/dev/null; do sleep 60; done
python3 -I tools/dep_security/dep_bump.py run DTPhudu --freeze-core \
  --db /home/fsanches/compartilhado/gfonts-ai-usage-report/tools/fork-build-scripts/fork-build-scripts-2026-12-02.sqlite \
  --gf /home/fsanches/compartilhado/google/fonts --gf-ref 38f49ace7 --out logs/dep-security-2026-12-02 --clean 2>&1 | tail -1
uv cache prune --ci -q
echo BATCH6-DONE
