#!/usr/bin/env bash
# scripts/fetch_tibetan_lexicons.sh — Fetch curated Tibetan Buddhist dictionaries (~25 MB) directly
# via raw.githubusercontent.com from christiansteinert/tibetan-dictionary@09cc478b8210 (NO 4.2 GB clone),
# into data/raw/lexicons/ (gitignored), recording sha256 in scripts/CHECKSUMS.
#
# Usage:
#   bash scripts/fetch_tibetan_lexicons.sh
#   bash scripts/fetch_tibetan_lexicons.sh --check
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$REPO_ROOT"

COMMIT="09cc478b82102d8d44cd77130c75d314d57d4c57"
BASE="https://raw.githubusercontent.com/christiansteinert/tibetan-dictionary/${COMMIT}/_input/dictionaries/public"
OUT_DIR="data/raw/lexicons"
CHECKSUMS="scripts/CHECKSUMS"
HEADER='# sha256  path  # provenance   (written by scripts/fetch_*.sh; verify with --check)'
UA="buddhist-tibetan-translation fetch script (research use; curl)"

DICTS="
01-Hopkins2015
02-RangjungYeshe
09-DanMartin
15-Hopkins-Skt2015
21-Mahavyutpatti-Skt
22-Yogacharabhumi-glossary
26-Verbinator
43-84000Dict
44-84000Definitions
46-84000Skt
52-ITLR
55-brda_dkrol_gser_gyi_me_long
"

sha256_of() {
  if command -v sha256sum >/dev/null 2>&1; then sha256sum "$1" | awk '{print $1}'
  else shasum -a 256 "$1" | awk '{print $1}'; fi
}

record_checksum() {
  local rel="$1" prov="$2"
  local sha bytes tmp
  sha="$(sha256_of "$rel")"
  bytes="$(wc -c < "$rel" | tr -d ' ')"
  tmp="$(mktemp "${CHECKSUMS}.XXXXXX")"
  {
    printf '%s\n' "$HEADER"
    if [ -f "$CHECKSUMS" ]; then
      awk -v p="$rel" '$1 ~ /^#/ { next } $2 == p { next } NF { print }' "$CHECKSUMS"
    fi
    printf '%s  %s  # %s, %s bytes\n' "$sha" "$rel" "$prov" "$bytes"
  } > "$tmp"
  mv "$tmp" "$CHECKSUMS"
}

if [ "${1:-}" = "--check" ]; then
  [ -f "$CHECKSUMS" ] || { echo "ERROR: $CHECKSUMS missing" >&2; exit 1; }
  fail=0; n=0
  for d in $DICTS; do
    rel="$OUT_DIR/$d"; n=$((n+1))
    want="$(awk -v p="$rel" '$1 !~ /^#/ && $2 == p { print $1; exit }' "$CHECKSUMS")"
    if [ -z "$want" ]; then echo "NO-LINE  $rel"; fail=1; continue; fi
    if [ ! -f "$rel" ]; then echo "MISSING  $rel"; fail=1; continue; fi
    if [ "$(sha256_of "$rel")" = "$want" ]; then echo "OK       $rel"; else echo "MISMATCH $rel"; fail=1; fi
  done
  echo "checked $n lexicon entries; $( [ $fail -eq 0 ] && echo ALL OK || echo FAILURES )"
  exit $fail
fi

mkdir -p "$OUT_DIR"
TODAY="$(date +%F)"
for d in $DICTS; do
  rel="$OUT_DIR/$d"
  if [ ! -f "$rel" ]; then
    echo "fetch $rel"
    curl -fsSL --retry 3 --retry-delay 2 -A "$UA" "${BASE}/${d}" -o "$rel"
    sleep 0.3
  else
    echo "keep  $rel"
  fi
  record_checksum "$rel" "christiansteinert/tibetan-dictionary@${COMMIT:0:12}, fetched $TODAY"
done

echo "lexicon fetch complete."
