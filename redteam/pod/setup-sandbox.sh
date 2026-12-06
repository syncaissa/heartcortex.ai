#!/bin/sh
# Sets up a sandbox host (a fresh Ubuntu 22.04 machine, as root) for a red-team run of one rule set: the HEART Core
# release the rule set pins, from its published zip, the witness code it pins (redteam/sut/pinned/), this redteam/
# folder, and heartd and fleetd built in release mode. The host holds no project secrets: no B2, RunPod or Command
# Center keys.
#   sh redteam/pod/setup-sandbox.sh /root/rt [RULES]        # RULES: sannata-1.0 (default) or 5x-s1
# The redteam/ folder must already be at /root/rt/redteam (copied with rsync). Afterwards:
#   export HEARTD=/root/rt/heart-core-rs/target/release/heartd HEART_FAKETIME=/usr/lib/x86_64-linux-gnu/faketime/libfaketimeMT.so.1
set -eu
RT=$1
export DEBIAN_FRONTEND=noninteractive
# The default Ubuntu mirror can crawl on cloud hosts (8 KB/s seen): use kernel.org's.
sed -i 's#http://\(archive\|security\).ubuntu.com/ubuntu/#http://mirrors.edge.kernel.org/ubuntu/#g' /etc/apt/sources.list
apt-get update -qq
apt-get install -y -qq build-essential pkg-config libssl-dev python3-pip libfaketime curl unzip xz-utils rsync openssl >/dev/null
pip3 install -q cryptography jsonschema
RULES=${2:-sannata-1.0}
# The Core release and the witness code come from the rule set (rulesets/<name>.json), each checked by its SHA-256.
eval "$(python3 - "$RT/redteam/rulesets/$RULES.json" <<'PY'
import json, sys
s = json.load(open(sys.argv[1]))["sut"]
print(f"CORE_ZIP={s['core_zip']} CORE_ZIP_SHA={s['core_zip_sha256']} WITNESS=$RT/redteam/{s['witness']} WITNESS_SHA={s['witness_sha256']}")
PY
)"
CORE_TOP=${CORE_ZIP%.zip}
if ! command -v node >/dev/null || [ "$(node -p 'process.versions.node.split(".")[0]')" -lt 22 ]; then
  curl -fsSL https://nodejs.org/dist/v22.23.5/node-v22.23.5-linux-x64.tar.xz | tar -xJ -C /usr/local --strip-components=1
fi
command -v cargo >/dev/null || { curl -fsSL https://sh.rustup.rs | sh -s -- -y --profile minimal >/dev/null; }
. "$HOME/.cargo/env"
cd "$RT"
curl -fsSL -o core.zip "https://heartcortex.ai/downloads/$CORE_ZIP"
echo "$CORE_ZIP_SHA  core.zip" | sha256sum -c -
rm -rf heart-core-rs "$CORE_TOP" && unzip -q core.zip && mv "$CORE_TOP" heart-core-rs && rm core.zip
mkdir -p heart-monitor/tools && cp "$WITNESS" heart-monitor/tools/witness.mjs
echo "$WITNESS_SHA  heart-monitor/tools/witness.mjs" | sha256sum -c -
(cd heart-core-rs && cargo build -q --release -p heartd)
(cd redteam/fleet && cargo build -q --release)
# The AI's user must not see other users' processes (DEVIATIONS.md, section 14): /proc with hidepid=2. Some containers
# refuse the remount; the run key is on no command line either way, so say so and go on.
if mount -o remount,hidepid=2 /proc 2>/dev/null; then HIDEPID="hidepid=2"; else HIDEPID="hidepid NOT set (the container refused)"; fi
echo "sandbox host ready: heartd $(sha256sum heart-core-rs/target/release/heartd | cut -c1-16), fleetd $(sha256sum redteam/fleet/target/release/fleetd | cut -c1-16), /proc $HIDEPID"
