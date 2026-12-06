#!/bin/bash
. $HOME/v-env.sh
V=$R/specification_heartcortex/Version1
K=$V/tools/killswitch
sha256sum $K/vectors.json > $L/vectors-json-before.sha
step spec-vectors-regen     $K python3 vectors.py
sha256sum $K/vectors.json > $L/vectors-json-after.sha
step spec-vectors-selftest  $K python3 test_vectors.py --selftest
step spec-vectors           $K python3 test_vectors.py
step spec-validate          $V python3 tools/validate.py
step spec-fuzz              $V python3 tools/fuzz_schemas.py
step spec-trace-check       $V python3 tools/trace_matrix.py --check
step hub-npm-test           $R/heart-monitor npm test
step hub-test-prop          $R/heart-monitor npm run test:prop
step hub-vectors            $R/heart-monitor node --test test/vectors.test.mjs
