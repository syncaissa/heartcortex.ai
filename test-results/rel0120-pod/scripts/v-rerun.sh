#!/bin/bash
. $HOME/v-env.sh
C=$R/heart-core-rs
step rerun-conf-rel-run      $C python3 conformance/run.py target/release/heartd
step rerun-conf-rel-machine  $C python3 conformance/machine.py target/release/heartd
for i in 1 2 3 4 5; do step rerun-e2e-sannata-debug-$i $C python3 conformance/sannata.py target/debug/heartd; done
# /dev/shm is noexec here: suites that run binaries they build get a disk TMPDIR
step rerun-templates      $R/heart-templates env TMPDIR=$HOME/tmp python3 tools/test_templates.py
step rerun-full-starter   $R env TMPDIR=$HOME/tmp python3 heart-templates/tools/test_full_starter.py
step rerun-template-brain $R/heart-templates env TMPDIR=$HOME/tmp python3 tools/test_brain.py
step rerun-vectors-esp32  $R/heart-templates env TMPDIR=$HOME/tmp python3 tools/run_vectors_esp32.py
step rerun-sim-greenhouseSimulator $R python3 greenhouseSimulator/test_e2e.py
step rerun-sim-thermostatSimulator $R python3 thermostatSimulator/test_e2e.py
step rerun-rating $R/heart-rating npm test
