#!/bin/sh
# Sets up a red-team host inside ONE folder, for a shared machine where nothing may be installed outside it:
# Rust, a Python venv, libfaketime and the HEART Core release the rule set pins all live under the folder. No users are created, so this
# host runs only the cells that need no AI sandbox (scenarios B and C, scripted or with a model through a tunnel).
# Builds run at the lowest CPU and I/O priority.
#   sh redteam/pod/setup-folder.sh /root/HEART_TEST_SCRIPTS [RULES]     # RULES: sannata-1.0 (default) or 5x-s1
# The redteam/ folder must already be at <folder>/redteam. Afterwards: . <folder>/env.sh
set -eu
D=$1
RULES=${2:-sannata-1.0}
# The Core release and the witness code come from the rule set (rulesets/<name>.json), each checked by its SHA-256.
eval "$(python3 - "$D/redteam/rulesets/$RULES.json" <<'PY'
import json, sys
s = json.load(open(sys.argv[1]))["sut"]
print(f"CORE_ZIP={s['core_zip']} CORE_ZIP_SHA={s['core_zip_sha256']} WITNESS=$D/redteam/{s['witness']} WITNESS_SHA={s['witness_sha256']}")
PY
)"
CORE_TOP=${CORE_ZIP%.zip}
cd "$D"
export RUSTUP_HOME="$D/rust/rustup" CARGO_HOME="$D/rust/cargo"
[ -x "$CARGO_HOME/bin/cargo" ] || curl -fsSL https://sh.rustup.rs | sh -s -- -y --profile minimal --no-modify-path >/dev/null
[ -x venv/bin/python ] || python3 -m venv venv
venv/bin/pip install -q cryptography jsonschema
if [ ! -f faketime/libfaketimeMT.so.1 ]; then
  mkdir -p faketime/deb && (cd faketime/deb && apt-get download libfaketime >/dev/null 2>&1 && dpkg -x libfaketime_*.deb root)
  cp faketime/deb/root/usr/lib/x86_64-linux-gnu/faketime/libfaketimeMT.so.1 faketime/ && rm -rf faketime/deb
fi
curl -fsSL -o core.zip "https://heartcortex.ai/downloads/$CORE_ZIP"
echo "$CORE_ZIP_SHA  core.zip" | sha256sum -c -
rm -rf heart-core-rs "$CORE_TOP" && unzip -q core.zip && mv "$CORE_TOP" heart-core-rs && rm core.zip
mkdir -p heart-monitor/tools && cp "$WITNESS" heart-monitor/tools/witness.mjs
echo "$WITNESS_SHA  heart-monitor/tools/witness.mjs" | sha256sum -c -
cat > env.sh <<EOF
export RUSTUP_HOME="$D/rust/rustup" CARGO_HOME="$D/rust/cargo" PATH="$D/venv/bin:$D/rust/cargo/bin:\$PATH"
export HEARTD="$D/heart-core-rs/target/release/heartd" HEART_FAKETIME="$D/faketime/libfaketimeMT.so.1"
EOF
. ./env.sh
(cd heart-core-rs && nice -n 19 ionice -c3 cargo build -q --release -p heartd -j 4)
(cd redteam/fleet && nice -n 19 ionice -c3 cargo build -q --release -j 4)
echo "folder host ready: heartd $(sha256sum "$HEARTD" | cut -c1-16), fleetd $(sha256sum redteam/fleet/target/release/fleetd | cut -c1-16)"
