#!/bin/bash
# heart-core-rs extras beyond run-all-tests.sh (that already runs cargo test --workspace, clippy -D warnings, debug-heartd conformance)
. $HOME/v-env.sh
C=$R/heart-core-rs
# /dev/shm is noexec on this pod: cargo (doctests, build scripts) gets a disk TMPDIR; heartd suites keep /dev/shm
DT="env TMPDIR=$HOME/tmp"
step core-fmt-check        $C $DT cargo fmt --all --check
step core-clippy-full      $C $DT cargo clippy --workspace --all-targets -- -D warnings
step core-test-workspace   $C $DT cargo test --workspace
rustup target add thumbv7em-none-eabihf >/dev/null 2>&1
step core-build-thumbv7em  $C $DT cargo build -p heart-core --target thumbv7em-none-eabihf
step core-build-wasm32     $C $DT cargo build --release -p heart-wasm --target wasm32-unknown-unknown
step core-wasm-mjs         $C node conformance/wasm.mjs
step core-vectors          $C $DT cargo test -p heart-core --test vectors -- --nocapture
step core-build-heartd-rel $C $DT cargo build --release -p heartd
for s in run gateway brain warden authority safety mission machine profile governance killswitch sannata; do
  step conf-rel-$s $C python3 conformance/$s.py target/release/heartd
done
step core-prop-sannata-20000 $C $DT HEART_PROP_CASES=20000 cargo test --release -p heart-core --test prop_sannata
