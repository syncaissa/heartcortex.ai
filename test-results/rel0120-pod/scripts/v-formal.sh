#!/bin/bash
# full prove.sh and check.sh from scratch; args: DATE (results file date)
. $HOME/v-env.sh
. $HOME/heart-proof-tools/env.sh
F=$R/heart-core-rs/formal; D=${1:?date}
what=$2
if [ "$what" = prove ]; then
  O=$L/prove-$D.txt
  { echo "# start $(date -u +%Y-%m-%dT%H:%M:%SZ)"; echo "# tools from proofs/install-tools.sh: TLAPS $(cd $HOME/heart-proof-tools/tlapm-src && git rev-parse --short HEAD) (built from source), $(lean --version | head -1), $(isabelle version), $(rocq --version | head -1), $(cargo kani --version 2>&1 | tail -1); $(java -version 2>&1 | head -1); $(nproc) cores; THREADS=${THREADS:-4} TLAPS_TIMEOUT=${TLAPS_TIMEOUT:-3600} TLAPS_STRETCH=${TLAPS_STRETCH:-1}; user $(id -un); Lean and Kani builds started clean (no .lake, no target)"; } > $O
  (cd $F && ./prove.sh) >> $O 2>&1; rc=$?
  echo "# exit $rc $(date -u +%Y-%m-%dT%H:%M:%SZ) load $(cut -d' ' -f1-3 /proc/loadavg)" >> $O
else
  O=$L/check-$D.txt; t=$SECONDS
  MD=${METADIR:-/dev/shm/tlcmeta}; mkdir -p $MD
  { echo "# ./check.sh, all configurations, started $(date -u +%Y-%m-%dT%H:%M:%SZ)"; echo "# tla2tools.jar sha256 $(sha256sum $TLA2TOOLS | cut -d' ' -f1); $(java -version 2>&1 | head -1); workers ${WORKERS:-2}; $(nproc) cores; METADIR $MD; user $(id -un)"; } > $O
  (cd $F && METADIR=$MD ./check.sh) >> $O 2>&1; rc=$?
  echo "# finished $(date -u +%Y-%m-%dT%H:%M:%SZ), exit $rc, $(( (SECONDS-t)/60 )) minutes" >> $O
fi
