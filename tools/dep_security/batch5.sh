#!/bin/sh
# pilot batch 5: after the per-attempt couplings fix and the gftools 0.9.10-0.9.20 protobuf<4 cap:
# Calistoga (full plan), instrument-sans and Fruktur (frozen toolchain; their frozen plans had
# failed only on the couplings ordering bug).
cd /home/fsanches/compartilhado/gf-source-modernization || exit 1
DB=/home/fsanches/compartilhado/gfonts-ai-usage-report/tools/fork-build-scripts/fork-build-scripts-2026-12-02.sqlite
run() {
  python3 -I tools/dep_security/dep_bump.py run "$@" --db "$DB" \
    --gf /home/fsanches/compartilhado/google/fonts --gf-ref 38f49ace7 --out logs/dep-security-2026-12-02 --clean 2>&1 | tail -1
  uv cache prune --ci -q
}
run Calistoga
run instrument-sans --freeze-core
run Fruktur --freeze-core
echo BATCH5-DONE
