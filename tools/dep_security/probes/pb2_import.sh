#!/bin/sh
# Question answered: does <package>==<version> import under protobuf <pversion>? (generated _pb2
# code from an old protoc refuses newer protobuf runtimes: "your generated code is out of date
# and must be regenerated with protoc >= 3.19.0")
#   sh probes/pb2_import.sh gflanguages 0.4.0 5.29.6
# Measured 2026-12-03, CPython 3.11.15, --no-deps: gflanguages 0.4.0, 0.5.0, 0.5.10, 0.6.0, 0.6.5,
# 0.7.0-0.7.7, 0.8.9 and 5.0.4 fail under protobuf 5.29.6; axisregistry 0.2.0 imports. Declared
# (PyPI requires_dist): gflanguages 0.4.0 `protobuf` (no cap: the bug), 0.5.0-0.7.7 and 0.8.9
# `protobuf<4`, 0.7.8+ `gfmetadata` (which needs protobuf>=6.33.0).
# -> dep_bump.py IMPLIES: protobuf > 3.20.3 needs gflanguages >= 0.7.8 (Calistoga: gftools 0.9.10's
#    builder imports gftools.packager -> gflanguages).
set -eu
D=$(mktemp -d)
I=$(uv python find 3.11.15)
"$I" -I -m venv "$D/v"
VIRTUAL_ENV="$D/v" uv pip install -q --no-deps "$1==$2" "protobuf==$3"
"$D/v/bin/python" -I -c "import $1; print('import OK')" 2>&1 | tail -1
rm -rf -- "${D:?}"
