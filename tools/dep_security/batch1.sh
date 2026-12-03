#!/bin/sh
# pilot batch 1: one fork per large cluster of identical vulnerable requirements files
cd /home/fsanches/compartilhado/gf-source-modernization || exit 1
for f in Kite-One Calistoga DTPhudu instrument-sans Alata agdasima-fonts; do
  python3 -I tools/dep_security/dep_bump.py run "$f" \
    --db /home/fsanches/compartilhado/gfonts-ai-usage-report/tools/fork-build-scripts/fork-build-scripts-2026-12-02.sqlite \
    --gf /home/fsanches/compartilhado/google/fonts --gf-ref 38f49ace7 --out logs/dep-security-2026-12-02 --clean 2>&1 | tail -1
  uv cache prune --ci -q   # the root disk is small (19 GB): drop downloaded wheels, keep locally built ones
done
echo BATCH-DONE
