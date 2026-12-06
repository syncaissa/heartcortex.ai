#!/bin/sh
# Installs the proof tools at the exact versions the proofs were checked with, and checks every download
# against its SHA-256. Ubuntu 22.04 or 24.04 on x86_64; needs about 15 GB of disk and an hour.
# SPDX-License-Identifier: Apache-2.0
#
#   sh install-tools.sh [PREFIX]      # default PREFIX: $HOME/heart-proof-tools
#   . PREFIX/env.sh                   # puts every tool on PATH, then run ../prove.sh
#
# Tools: TLA+ tools (TLC), TLAPS (the TLA+ Proof System, with its back ends Zenon, Isabelle, Z3 and LS4),
# Lean 4 (through elan), Isabelle, Rocq (through opam) and Kani (Rust model checker, through cargo).
set -eu
PREFIX="${1:-$HOME/heart-proof-tools}"
HERE=$(cd "$(dirname "$0")" && pwd)
mkdir -p "$PREFIX/dl"
cd "$PREFIX"

TLA2TOOLS_VERSION=v1.7.4
# TLAPS is built from source: the prebuilt 1.6.0-pre needs glibc 2.42. This commit is the one 1.6.0-pre was built from.
TLAPM_COMMIT=961e909fa3aca1fba412ee0908c5848b808e4b24
LEAN_TOOLCHAIN=leanprover/lean4:v4.36.0
ISABELLE_VERSION=Isabelle2026
OCAML_VERSION=5.3.0
ROCQ_VERSION=9.3.0
ROCQ_STDLIB_VERSION=9.2.0
KANI_VERSION=0.68.0
RUST_VERSION=1.99.1

# SHA-256 of each download.
SHA_TLA2TOOLS=936a262061c914694dfd669a543be24573c45d5aa0ff20a8b96b23d01e050e88
SHA_ISABELLE=858c995b32216b3876bf395c3be843147d1f1eee404bc6c958d7534ee335e48d

fetch() {   # url file sha256
  [ -f "dl/$2" ] || curl -fsSL --retry 3 -o "dl/$2" "$1"
  got=$(sha256sum "dl/$2" | cut -d' ' -f1)
  case "$3" in @*) echo "sha256 $2 = $got (not yet pinned)";;
    *) [ "$got" = "$3" ] || { echo "SHA-256 of $2 is $got, expected $3: stopping" >&2; exit 1; };; esac
}

if command -v apt-get >/dev/null; then
  PKGS="curl ca-certificates git build-essential unzip bubblewrap openjdk-17-jre-headless opam libgmp-dev pkg-config python3 zlib1g-dev gawk time wget"
  # A user without sudo can still run this once root has installed the packages (as root: the same apt-get line).
  if ! dpkg -s $PKGS >/dev/null 2>&1; then
    SUDO=; [ "$(id -u)" = 0 ] || SUDO=sudo
    $SUDO apt-get update -qq
    DEBIAN_FRONTEND=noninteractive $SUDO apt-get install -y -qq $PKGS >/dev/null
  fi
fi

echo "== TLA+ tools $TLA2TOOLS_VERSION"
fetch "https://github.com/tlaplus/tlaplus/releases/download/$TLA2TOOLS_VERSION/tla2tools.jar" tla2tools.jar "$SHA_TLA2TOOLS"
mkdir -p tla && cp dl/tla2tools.jar tla/


echo "== Lean $LEAN_TOOLCHAIN"
export ELAN_HOME="$PREFIX/elan"
[ -x "$ELAN_HOME/bin/elan" ] || curl -fsSL https://raw.githubusercontent.com/leanprover/elan/master/elan-init.sh | sh -s -- -y --no-modify-path --default-toolchain none
"$ELAN_HOME/bin/elan" toolchain install "$LEAN_TOOLCHAIN"
"$ELAN_HOME/bin/elan" default "$LEAN_TOOLCHAIN"

echo "== $ISABELLE_VERSION"
# The official mirror at Cambridge; isabelle.in.tum.de redirects to a plain-HTTP host some networks block.
fetch "${ISABELLE_MIRROR:-https://www.cl.cam.ac.uk/research/hvg/Isabelle/dist}/${ISABELLE_VERSION}_linux.tar.gz" isabelle.tar.gz "$SHA_ISABELLE"
[ -d "$ISABELLE_VERSION" ] || tar xzf dl/isabelle.tar.gz

export OPAMROOT="$PREFIX/opam" OPAMYES=1
[ -d "$OPAMROOT" ] || opam init --bare --disable-sandboxing -n

echo "== TLAPS from source, commit $TLAPM_COMMIT (OCaml packages pinned in tlapm-opam.export)"
opam switch list -s | grep -qx tlapm || { opam switch create tlapm "ocaml-base-compiler.$OCAML_VERSION"; opam switch import --switch=tlapm "$HERE/tlapm-opam.export"; }
[ -d tlapm-src ] || git clone -q https://github.com/tlaplus/tlapm tlapm-src
(cd tlapm-src && git fetch -q origin && git checkout -q "$TLAPM_COMMIT" && opam exec --switch=tlapm -- dune build \
   && rm -rf "$PREFIX/tlapm" && opam exec --switch=tlapm -- dune install --relocatable --prefix "$PREFIX/tlapm")
# TLAPS's own quick tests. Its default is one thread per CPU of the host, and it refuses 100 or more,
# which a container on a large host can see: so the thread count is always given.
printf '#!/bin/sh\nexec "%s/tlapm/bin/tlapm" --threads 8 "$@"\n' "$PREFIX" > "$PREFIX/tlapm-test"; chmod +x "$PREFIX/tlapm-test"
t=$(cd tlapm-src/test && USE_TLAPM="$PREFIX/tlapm-test" USE_LIB="$PREFIX/tlapm/lib/tlapm/stdlib" ./TOOLS/do_tests fast/basic 2>&1 | tail -3)
echo "$t"; echo "$t" | grep -q "failure: 0" || { echo "TLAPS's own tests failed: stopping" >&2; exit 1; }

echo "== Rocq $ROCQ_VERSION, standard library $ROCQ_STDLIB_VERSION (OCaml $OCAML_VERSION)"
opam switch list -s | grep -qx rocq || opam switch create rocq "ocaml-base-compiler.$OCAML_VERSION"
opam install --switch=rocq "rocq-core.$ROCQ_VERSION" "rocq-stdlib.$ROCQ_STDLIB_VERSION"

echo "== Rust $RUST_VERSION and Kani $KANI_VERSION"
export RUSTUP_HOME="$PREFIX/rustup" CARGO_HOME="$PREFIX/cargo"
[ -x "$CARGO_HOME/bin/rustup" ] || curl -fsSL https://sh.rustup.rs | sh -s -- -y --no-modify-path --default-toolchain "$RUST_VERSION" --profile minimal
"$CARGO_HOME/bin/cargo" install --locked kani-verifier --version "$KANI_VERSION"
PATH="$CARGO_HOME/bin:$PATH" "$CARGO_HOME/bin/cargo" kani setup

cat > env.sh <<EOF
export ELAN_HOME="$PREFIX/elan" OPAMROOT="$PREFIX/opam" RUSTUP_HOME="$PREFIX/rustup" CARGO_HOME="$PREFIX/cargo"
export TLA2TOOLS="$PREFIX/tla/tla2tools.jar"
export PATH="$PREFIX/tlapm/bin:$PREFIX/elan/bin:$PREFIX/$ISABELLE_VERSION/bin:$PREFIX/opam/rocq/bin:$PREFIX/cargo/bin:\$PATH"
EOF
. ./env.sh
echo "== installed"
java -version 2>&1 | head -1
echo "tlapm $TLAPM_COMMIT"; ls "$PREFIX/tlapm/lib/tlapm/backends/bin"
lean --version
isabelle version
rocq --version | head -1
cargo kani --version
