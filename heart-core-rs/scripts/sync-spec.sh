#!/bin/sh
# Copies the published spec data into this repository.
# Usage: scripts/sync-spec.sh /path/to/heartpaper/specification_heartcortex/Version1
set -eu
SPEC="${1:?usage: sync-spec.sh <spec dir>}"
# The destination stays spec/1.0/ (its file names are the spec's own, still
# "-1.0"): the code includes these files by path, so keeping the folder means
# no code change. Since HEART-CORTEX 1.1 its content is the 1.1 data, and the
# schemas come from schemas/1.1/ (their $id is /schemas/1.1/).
DEST="$(dirname "$0")/../spec/1.0"
mkdir -p "$DEST/conformance" "$DEST/schemas"
cp "$SPEC"/core/api-index-1.0.json "$SPEC"/core/privacy-table-1.0.json \
   "$SPEC"/core/understanding-cases.json "$DEST/"
cp "$SPEC"/core/conformance/*.json "$DEST/conformance/"
cp "$SPEC"/schemas/1.1/*.json "$SPEC"/schemas/1.1/approval-action.txt "$DEST/schemas/"
mkdir -p "$DEST/profiles"
cp "$SPEC"/profiles/1.0/*.json "$DEST/profiles/"
