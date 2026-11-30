#!/bin/bash
# Daily: pull the RISC-V Unified Database + riscv-opcodes, fetch a new spec PDF release if any,
# and rebuild the site only when something changed.   ./update.sh [--force]
# Settings (environment, or a local.env file next to this script):
#   RISCVREF_PDF_DIR=./pdfs   where spec PDFs are kept         RISCVREF_FETCH_PDFS=0  don't download PDFs
#   POPPLER_IMAGE=...         docker image with pdftotext if it isn't installed
#   MANUALS_NOTE="..."        extra sentence on the manuals page
set -euo pipefail
cd "$(dirname "$0")"
if [ -f local.env ]; then set -a; . ./local.env; set +a; fi
LOG=update.log
log() { echo "$(date '+%F %T') $*" | tee -a "$LOG"; }
changed=0

pull() {   # pull <dir> <url>
  if [ ! -d "$1/.git" ]; then git clone --quiet --depth 1 "$2" "$1"; changed=1; log "cloned $1"; return; fi
  local before after
  before=$(git -C "$1" rev-parse HEAD)
  git -C "$1" fetch --quiet --depth 1 origin
  after=$(git -C "$1" rev-parse FETCH_HEAD)
  if [ "$before" != "$after" ]; then git -C "$1" reset --quiet --hard FETCH_HEAD; changed=1; log "$1: $(git -C "$1" log -1 --format='%h %cs %s' | cut -c1-90)"; fi
}
pull udb https://github.com/riscv/riscv-unified-db.git
pull opcodes https://github.com/riscv/riscv-opcodes.git

# Spec PDF: latest riscv-isa-manual release (CC-BY-4.0) into $SPEC; text cached for section page links
SPEC=$(realpath -m "${RISCVREF_PDF_DIR:-pdfs}")
mkdir -p "$SPEC" pdf
if [ "${RISCVREF_FETCH_PDFS:-1}" != 0 ]; then
  rel=$(curl -fsSL https://api.github.com/repos/riscv/riscv-isa-manual/releases/latest || true)
  tag=$(echo "$rel" | python3 -c 'import json,sys; print(json.load(sys.stdin)["tag_name"])' 2>/dev/null || true)
  url=$(echo "$rel" | python3 -c 'import json,sys; print([a["browser_download_url"] for a in json.load(sys.stdin)["assets"] if a["name"]=="riscv-spec.pdf"][0])' 2>/dev/null || true)
  if [ -n "$tag" ] && [ -n "$url" ] && [ ! -f "$SPEC/RISC-V ISA Manual ($tag).pdf" ]; then
    if curl -fsSL -o "$SPEC/.new.pdf" "$url" && head -c 5 "$SPEC/.new.pdf" | grep -q '%PDF'; then
      find "$SPEC" -maxdepth 1 -name 'RISC-V ISA Manual (*).pdf' -delete
      mv "$SPEC/.new.pdf" "$SPEC/RISC-V ISA Manual ($tag).pdf"
      log "spec: $tag"; changed=1
    else
      rm -f "$SPEC/.new.pdf"; log "spec: download of $tag failed; keeping the old one"
    fi
  fi
fi
pdf=$(ls "$SPEC"/RISC-V\ ISA\ Manual\ \(*\).pdf 2>/dev/null | tail -1 || true)
if [ -n "$pdf" ] && { [ ! -f pdf/spec.txt ] || [ "$pdf" -nt pdf/spec.txt ]; }; then
  if command -v pdftotext >/dev/null; then pdftotext -layout "$pdf" pdf/spec.txt && changed=1
  elif [ -n "${POPPLER_IMAGE:-}" ]; then
    docker run --rm --user "$(id -u):$(id -g)" -v "$SPEC:$SPEC:ro" -v "$PWD/pdf:$PWD/pdf" "$POPPLER_IMAGE" \
      pdftotext -layout "$pdf" "$PWD/pdf/spec.txt" && changed=1
  else log "pdftotext not found (install poppler-utils): no spec page links"; fi
fi

# Non-ISA specs (AIA, debug, trace, SBI, psABI, profiles, ...): latest GitHub release PDFs
if [ "${RISCVREF_FETCH_PDFS:-1}" != 0 ]; then
  specout=$(python3 specs.py 2>&1); echo "$specout" | tee -a "$LOG" | tail -1
  if echo "$specout" | grep -q "downloaded"; then changed=1; fi
fi

if [ "$changed" = 1 ] || [ "${1:-}" = "--force" ] || [ ! -f site/build-info.json ]; then
  python3 build.py 2>&1 | tee -a "$LOG"
else
  log "up to date (udb $(git -C udb log -1 --format=%h), opcodes $(git -C opcodes log -1 --format=%h))"
fi
