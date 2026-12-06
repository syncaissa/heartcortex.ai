#!/bin/sh
# Copies the published spec data into this repository.
# Usage: scripts/sync-spec.sh /path/to/heartpaper/specification_heartcortex/Version1
set -eu
SPEC="${1:?usage: sync-spec.sh <spec dir>}"
DEST="$(dirname "$0")/../spec/1.0"
mkdir -p "$DEST/conformance" "$DEST/schemas"
cp "$SPEC"/core/api-index-1.0.json "$SPEC"/core/privacy-table-1.0.json \
   "$SPEC"/core/understanding-cases.json "$DEST/"
cp "$SPEC"/core/conformance/*.json "$DEST/conformance/"
cp "$SPEC"/schemas/1.0/*.json "$DEST/schemas/"
mkdir -p "$DEST/profiles"
cp "$SPEC"/profiles/1.0/*.json "$DEST/profiles/"
