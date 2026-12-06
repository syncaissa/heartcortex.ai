#!/bin/bash
# Builds Docker Engine (Moby docker-v29.9.3) with the HEART added, tests it, and uploads everything to B2.
# EXPERIMENTAL. SPDX-License-Identifier: Apache-2.0
# Runs on a RunPod pod, image golang:1.26.10-bookworm, as root. Needs B2_KEY_ID, B2_APP_KEY, B2_BUCKET_NAME
# and RUN_ID in the environment. Writes experimentalDocker/results/$RUN_ID/DONE (or FAILED) on B2 last.
set -uo pipefail
TAG=docker-v29.9.3
VERSION=29.9.3
HERE=/work/experimentalDocker
OUT=/work/out
PREFIX="experimentalDocker"
RES="$OUT/results"
mkdir -p "$OUT" "$RES"
exec > >(tee -a "$RES/pod.log") 2>&1
# After each step the log so far goes to B2, so a pod that hangs still shows where it stopped.
step() { python3 "$HERE/b2.py" up "$RES/pod.log" "$PREFIX/results/$RUN_ID/pod.log" >/dev/null 2>&1 || true; echo; echo "=== $(date -u +%H:%M:%S) $*"; }
fail() { echo "FAILED: $*"; echo "$*" > "$RES/FAILED"; upload_results; python3 "$HERE/b2.py" up "$RES/FAILED" "$PREFIX/results/$RUN_ID/FAILED"; exit 1; }
upload_results() { python3 "$HERE/b2.py" updir "$RES" "$PREFIX/results/$RUN_ID" > /dev/null || true; }

step "machine"
uname -a; nproc; free -m | head -2; df -h / | tail -1; go version
(cat /proc/self/status | grep -i cap; ls /sys/fs/cgroup | head -5) > "$RES/machine.txt" 2>&1

step "tools"
apt-get update -qq >/dev/null && apt-get install -y -qq python3-pip iptables procps xz-utils >/dev/null || fail "apt-get"
pip3 install -q --break-system-packages "jsonschema[format]>=4.18" referencing || fail "pip jsonschema"

step "source: moby $TAG"
T0=$(date +%s)
git clone -q --depth 1 --branch "$TAG" https://github.com/moby/moby /work/moby || fail "git clone"
cd /work/moby
git rev-parse HEAD > "$RES/moby-commit.txt"
python3 "$HERE/apply_patch.py" /work/moby || fail "apply_patch"
git add -A daemon/heart && git diff --cached > "$OUT/heart-docker.patch"; git diff >> "$OUT/heart-docker.patch"
cp "$OUT/heart-docker.patch" "$RES/heart-docker.patch"

step "unit tests of daemon/heart, inside the Moby tree"
MODFLAG=""; [ -d vendor ] && MODFLAG="-mod=vendor"
go vet $MODFLAG ./daemon/heart/ && go test $MODFLAG -race -count=1 -timeout 5m ./daemon/heart/ 2>&1 | tail -5 | tee "$RES/unit-tests.txt" || fail "unit tests"

step "build dockerd with the HEART"
LDF="-X github.com/moby/moby/v2/dockerversion.Version=$VERSION-heart -X github.com/moby/moby/v2/dockerversion.GitCommit=$(git rev-parse --short HEAD)-heart"
[ -d dockerversion ] || LDF=""
B0=$(date +%s)
CGO_ENABLED=0 go build $MODFLAG -trimpath -tags "netgo osusergo static_build exclude_graphdriver_btrfs" -ldflags "-s -w $LDF" -o "$OUT/dockerd-heart" ./cmd/dockerd \
  || CGO_ENABLED=1 go build $MODFLAG -trimpath -tags "exclude_graphdriver_btrfs" -ldflags "-s -w $LDF" -o "$OUT/dockerd-heart" ./cmd/dockerd \
  || fail "go build"
echo "build_seconds=$(( $(date +%s) - B0 ))" > "$RES/build.txt"
sha256sum "$OUT/dockerd-heart" | tee "$OUT/dockerd-heart.sha256" >> "$RES/build.txt"
ls -l "$OUT/dockerd-heart" >> "$RES/build.txt"
"$OUT/dockerd-heart" --version >> "$RES/build.txt" 2>&1

step "build the sidecar: the same package as its own program, beside an unchanged dockerd"
mkdir -p /work/sidecar && cp -r "$HERE/heart/." /work/sidecar/ && (cd /work/sidecar && go test -race -count=1 -timeout 5m ./... > "$RES/sidecar-tests.txt" 2>&1; st=$?; tail -3 "$RES/sidecar-tests.txt" >> "$RES/unit-tests.txt"; [ $st -eq 0 ] && CGO_ENABLED=0 go build -trimpath -ldflags "-s -w" -o "$OUT/heart-docker-sidecar" ./cmd/heart-docker-sidecar) || fail "sidecar build"
sha256sum "$OUT/heart-docker-sidecar" | tee "$OUT/heart-docker-sidecar.sha256" >> "$RES/build.txt"
ls -l "$OUT/heart-docker-sidecar" >> "$RES/build.txt"

step "Docker's own static release $VERSION: containerd, runc, the CLI and the stock dockerd"
curl -fsSL "https://download.docker.com/linux/static/stable/x86_64/docker-$VERSION.tgz" -o /tmp/docker.tgz || fail "static release"
mkdir -p /opt/docker && tar xzf /tmp/docker.tgz -C /opt/docker --strip-components=1
ls -l /opt/docker > "$RES/static-release.txt"

step "end-to-end tests against the real daemons"
python3 "$HERE/test_heart_docker.py" --heart "$OUT/dockerd-heart" --stock /opt/docker/dockerd --bin /opt/docker \
  --schemas /work/spec/schemas/1.0 --rating /work/heart-rating/client/heart_rating.py --metrics /work/heart-rating/metrics/heart-metrics.json \
  --out "$RES" 2>&1 | tee "$RES/e2e.txt"

step "pack the modified source (without .git)"
cd /work && tar --exclude=.git -czf "$OUT/moby-$TAG-heart-src.tar.gz" moby
ls -l "$OUT"

step "upload to B2"
python3 "$HERE/b2.py" up "$OUT/moby-$TAG-heart-src.tar.gz" "$PREFIX/source/moby-$TAG-heart-src.tar.gz" || fail "upload source"
python3 "$HERE/b2.py" up "$OUT/dockerd-heart" "$PREFIX/bin/$TAG/dockerd-heart" || fail "upload binary"
python3 "$HERE/b2.py" up "$OUT/dockerd-heart.sha256" "$PREFIX/bin/$TAG/dockerd-heart.sha256"
python3 "$HERE/b2.py" up "$OUT/heart-docker-sidecar" "$PREFIX/bin/$TAG/heart-docker-sidecar" || fail "upload sidecar"
python3 "$HERE/b2.py" up "$OUT/heart-docker-sidecar.sha256" "$PREFIX/bin/$TAG/heart-docker-sidecar.sha256"
python3 "$HERE/b2.py" up "$OUT/heart-docker.patch" "$PREFIX/patch/heart-docker-$TAG.patch"
python3 "$HERE/b2.py" updir "$HERE" "$PREFIX/scripts" > /dev/null
echo "total_seconds=$(( $(date +%s) - T0 ))" >> "$RES/build.txt"
upload_results
date -u > "$RES/DONE" && python3 "$HERE/b2.py" up "$RES/DONE" "$PREFIX/results/$RUN_ID/DONE"
step "done"
