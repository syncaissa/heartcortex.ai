#!/usr/bin/env bash
# Runs every HEART test suite, one at a time, and writes a summary.
# SPDX-License-Identifier: Apache-2.0
#
#   ./run-all-tests.sh            # everything (about 40-60 minutes on a 2-core machine)
#   ./run-all-tests.sh core site  # only some groups: core, spec, site, templates, simulators, rating
#   ./run-all-tests.sh paper      # extra checks behind numbers in the paper (not run by default; about 30 minutes)
#   ./run-all-tests.sh measure    # the paper's footprint and speed figures, on a release build (not run by default)
#
# Each suite's full output goes to test-results/logs/<suite>.txt, and a one-line result per suite to
# test-results/SUMMARY.txt. The script never stops at a failure: it runs everything and lists the
# failures at the end. Exit code 0 means every suite that ran passed.
#
# See TESTING.md for what each suite checks, what it needs installed, and how to read the results.
# Suites that open network ports run one after another on purpose: never run two of them at once.
set -uo pipefail
ROOT="$(cd "$(dirname "$0")" && pwd)"
OUT="$ROOT/test-results"
LOGS="$OUT/logs"
mkdir -p "$LOGS"
SUMMARY="$OUT/SUMMARY.txt"
GROUPS_WANTED="${*:-core spec site templates simulators rating}"
# The WebAssembly-text template needs wabt (TESTING.md, Step 1): use ~/wabt when WABT_DIR is not set.
[ -z "${WABT_DIR:-}" ] && [ -d "$HOME/wabt/node_modules/wabt" ] && export WABT_DIR="$HOME/wabt"
want() { [[ " $GROUPS_WANTED " == *" $1 "* ]]; }
FAILED=()

{
  echo "HEART test round, $(date -u +%Y-%m-%dT%H:%M:%SZ)"
  echo "Machine: $(uname -srm); $(nproc) cores"
  echo "Tools: $(rustc --version 2>/dev/null || echo 'no rustc'); node $(node --version 2>/dev/null || echo none); $(python3 --version 2>&1)"
  echo "Groups: $GROUPS_WANTED"
  echo
} > "$SUMMARY"

# run <suite name> <directory> <command...>
run() {
  local name=$1 dir=$2; shift 2
  local start=$SECONDS
  printf '%-28s ' "$name" | tee -a "$SUMMARY"
  (cd "$ROOT/$dir" && "$@") > "$LOGS/$name.txt" 2>&1
  local rc=$?
  local took=$((SECONDS - start))
  if [ $rc -eq 0 ]; then
    echo "PASS  (${took}s)  $(result_line "$name")" | tee -a "$SUMMARY"
  else
    echo "FAIL  (${took}s, exit $rc)  $(result_line "$name")  see test-results/logs/$name.txt" | tee -a "$SUMMARY"
    FAILED+=("$name")
  fi
}

# The most useful line of a suite's output: its own count of passed tests, if it prints one.
result_line() {
  local f="$LOGS/$1.txt"
  if [ "$1" = cargo-test ]; then
    grep -h "test result" "$f" | awk '{p+=$4; q+=$6} END {if (NR) printf "%d passed, %d failed", p, q}'
    return
  fi
  grep -E "^[0-9]+/[0-9]+ passed|passed|ALL CHECKS PASSED|ℹ pass|ℹ fail|checks pass" "$f" 2>/dev/null | tail -2 | tr '\n' ' ' | cut -c1-110
}

# ---- core: the Rust reference implementation and its end-to-end suites
if want core; then
  run cargo-test       heart-core-rs cargo test --workspace -q
  run clippy           heart-core-rs cargo clippy --workspace --all-targets -q -- -D warnings
  run heartd-build     heart-core-rs cargo build -q -p heartd
  if rustup target list --installed 2>/dev/null | grep -q wasm32-unknown-unknown; then
    run wasm-build     heart-core-rs cargo build -q --release --target wasm32-unknown-unknown -p heart-wasm
  else
    echo "wasm-build                   SKIP  (rustup target add wasm32-unknown-unknown)" | tee -a "$SUMMARY"
  fi
  run e2e-heartd       heart-core-rs python3 conformance/run.py target/debug/heartd
  run e2e-gateway      heart-core-rs python3 conformance/gateway.py target/debug/heartd
  run e2e-brain-switch heart-core-rs python3 conformance/brain.py target/debug/heartd
  run e2e-warden       heart-core-rs python3 conformance/warden.py target/debug/heartd
  run e2e-authority    heart-core-rs python3 conformance/authority.py target/debug/heartd
  run e2e-safety       heart-core-rs python3 conformance/safety.py target/debug/heartd
  run e2e-mission      heart-core-rs python3 conformance/mission.py target/debug/heartd
  run e2e-machine      heart-core-rs python3 conformance/machine.py target/debug/heartd
  run e2e-profile      heart-core-rs python3 conformance/profile.py target/debug/heartd
  run e2e-governance   heart-core-rs python3 conformance/governance.py target/debug/heartd
  run e2e-killswitch   heart-core-rs python3 conformance/killswitch.py target/debug/heartd
  run e2e-sannata     heart-core-rs python3 conformance/sannata.py target/debug/heartd
  run trace-check      heart-core-rs sh formal/trace/run.sh
  run frost-root       heart-monitor python3 tools/frost.py selftest
fi

# ---- spec: schemas, examples, OpenAPI, the API Index, fault codes, and schema fuzzing
if want spec; then
  run spec-validate    specification_heartcortex/Version1 python3 tools/validate.py
  run spec-fuzz        specification_heartcortex/Version1 python3 tools/fuzz_schemas.py 50
  run spec-killswitch  specification_heartcortex/Version1/tools/killswitch python3 test_vectors.py
  run spec-recall      specification_heartcortex/Version1 python3 tools/recall_check.py
fi

# ---- site: heartcortex.ai (one Worker) and HEART Hub
if want site; then
  run site-build       . node website/build.mjs
  run site-tests       . node --test website/
  # hub-tests includes the JavaScript kill-switch vector runner (heart-monitor/test/vectors.test.mjs)
  run hub-tests        heart-monitor env HEART_WORKER=FrontEnd/worker.js node --test test/
  # Sannata: a random many-key attacker against the Command Center and three witnesses; the log shows the case count
  run hub-sannata-prop heart-monitor npm run --silent test:prop
  run own-hub-server   . python3 ownMonitorServer/test_e2e.py
fi

# ---- templates: every starter template, the ESP32 Full starter and the template brain
if want templates; then
  run templates        heart-templates python3 tools/test_templates.py
  run full-starter     . python3 heart-templates/tools/test_full_starter.py
  run template-brain   heart-templates python3 tools/test_brain.py
  # the shared kill-switch vectors against each template's own judge (0 failures; the rest counted by reason)
  run vectors-python   heart-templates python3 tools/run_vectors_python.py
  run vectors-esp32    heart-templates python3 tools/run_vectors_esp32.py
fi

# ---- simulators: the eleven simulated devices, each against a local HEART Hub
if want simulators; then
  for s in "$ROOT"/*Simulator; do
    n=$(basename "$s")
    [ -f "$s/test_e2e.py" ] && run "sim-$n" . python3 "$n/test_e2e.py"
  done
  run vectors-greenhouse . python3 greenhouseSimulator/run_vectors.py
fi

# ---- rating: the HEART-Rating service, metrics and client
if want rating; then
  run rating           heart-rating npm test
fi

# ---- paper (only when named): the remaining checks behind numbers in the paper. See REPRODUCE.md.
if want paper; then
  want core || run heartd-build heart-core-rs cargo build -q -p heartd
  run prop-20000       heart-core-rs env HEART_PROP_CASES=20000 cargo test -q -p heart-core --test prop_gate --test prop_trials --test prop_valve --test prop_robust
  run spec-fuzz-400    specification_heartcortex/Version1 python3 tools/fuzz_schemas.py 400
  run case-ac          heart-core-rs python3 conformance/case_ac_controller.py target/debug/heartd
  run rate-reference   heart-core-rs python3 conformance/rate_reference.py target/debug/heartd
  if [ -f "$ROOT/heart-core-rs/target/wasm32-unknown-unknown/release/heart_wasm.wasm" ]; then
    run case-photo     heart-core-rs node conformance/case_photo_editor.mjs
  else
    echo "case-photo                   SKIP  (build the WebAssembly module first: see TESTING.md, Step 2)" | tee -a "$SUMMARY"
  fi
  run hub-e2e          . python3 heart-monitor/test/e2e.py
  run hub-e2e-asan     . env HEART_E2E_ASAN=1 python3 heart-monitor/test/e2e.py
  run iot-examples     . python3 iot-examples/test_iot_examples.py
  if [ -n "${TLA2TOOLS:-}" ] && command -v java >/dev/null; then
    run formal-tla     heart-core-rs/formal ./check.sh
  else
    echo "formal-tla                   SKIP  (needs java and TLA2TOOLS=/path/to/tla2tools.jar: see REPRODUCE.md)" | tee -a "$SUMMARY"
  fi
fi

# ---- measure (only when named): footprint and speed on a release build, as in the paper
if want measure; then
  run measure          heart-core-rs python3 conformance/measure.py --run
fi

# The Docker tests need Docker Engine, root and a HEART build of dockerd, so they are not run here:
# see experimentalDocker/REPLICATE.md.

echo >> "$SUMMARY"
if [ ${#FAILED[@]} -eq 0 ]; then
  echo "ALL SUITES PASSED" | tee -a "$SUMMARY"
  exit 0
else
  echo "FAILED: ${FAILED[*]}" | tee -a "$SUMMARY"
  exit 1
fi
