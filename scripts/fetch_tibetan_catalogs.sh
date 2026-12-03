#!/usr/bin/env bash
# scripts/fetch_tibetan_catalogs.sh — Fetch Tibetan canonical catalogs, translated-works inventories,
# OpenPecha work indexes, and MITRA-parallel bo2en evaluation data, pinned to exact commits,
# into data/raw/ (gitignored), recording sha256 in scripts/CHECKSUMS.
#
# Usage:
#   bash scripts/fetch_tibetan_catalogs.sh
#   bash scripts/fetch_tibetan_catalogs.sh --check
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$REPO_ROOT"

CHECKSUMS="scripts/CHECKSUMS"
HEADER='# sha256  path  # provenance   (written by scripts/fetch_*.sh; verify with --check)'
UA="buddhist-tibetan-translation fetch script (research use; curl)"

C_84000_TEI="bdfc81c9aecdfaf93e084ab64a885577de773046"
C_84000_RDF="c40f02614313d4772319ffb0173766dbaf0764cf"
C_DM_CAT="2e57b95fe2a95187b4dbda19f54ce368b1f14777"
C_OP_P1="b4e83b4ef7a189037111a6d4ecbd6c394b5942ca"
C_OP_P2="1b35acfb108e3573a7329c79cc13d151e2c11727"
C_KANGYUR="a582cf471b7c85a101035071078032f106a8e536"
C_TENGYUR="174653137d62af481f53c6ae3dc842bf8629323e"
C_MITRA="0a770d98283b826134da0d8ec4d75259350faaa0"
MITRA_BO_SHA="14819028b9de9826aedd47c598860199abf689dd9f274765e98d9c467df4bc9d"

sha256_of() {
  if command -v sha256sum >/dev/null 2>&1; then sha256sum "$1" | awk '{print $1}'
  else shasum -a 256 "$1" | awk '{print $1}'; fi
}

record_checksum() {
  local rel="$1" prov="$2"
  local sha bytes
  sha="$(sha256_of "$rel")"
  bytes="$(wc -c < "$rel" | tr -d ' ')"
  local tmp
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

RAW_FILES="
https://raw.githubusercontent.com/dharmamitra/dharmamitra-translation-catalogs/${C_DM_CAT}/catalogs/english.json|data/raw/catalogs/dm-english.json|dharmamitra-translation-catalogs@${C_DM_CAT:0:12}
https://raw.githubusercontent.com/dharmamitra/dharmamitra-translation-catalogs/${C_DM_CAT}/catalogs/english.tsv|data/raw/catalogs/dm-english.tsv|dharmamitra-translation-catalogs@${C_DM_CAT:0:12}
https://raw.githubusercontent.com/84000/data-tei/${C_84000_TEI}/sections/002_0000-0000-translated_texts.xml|data/raw/84000/002_translated_texts.xml|84000/data-tei@${C_84000_TEI:0:12}
https://raw.githubusercontent.com/OpenPecha-Data/P000001/${C_OP_P1}/P000001.opf/index.yml|data/raw/openpecha/P000001_index.yml|OpenPecha-Data/P000001@${C_OP_P1:0:12}
https://raw.githubusercontent.com/OpenPecha-Data/P000001/${C_OP_P1}/P000001.opf/meta.yml|data/raw/openpecha/P000001_meta.yml|OpenPecha-Data/P000001@${C_OP_P1:0:12}
https://raw.githubusercontent.com/OpenPecha-Data/P000002/${C_OP_P2}/P000002.opf/index.yml|data/raw/openpecha/P000002_index.yml|OpenPecha-Data/P000002@${C_OP_P2:0:12}
https://raw.githubusercontent.com/OpenPecha-Data/P000002/${C_OP_P2}/P000002.opf/meta.yml|data/raw/openpecha/P000002_meta.yml|OpenPecha-Data/P000002@${C_OP_P2:0:12}
https://raw.githubusercontent.com/Esukhia/derge-kangyur/${C_KANGYUR}/README.md|data/raw/derge-kangyur/README.md|Esukhia/derge-kangyur@${C_KANGYUR:0:12}
https://raw.githubusercontent.com/Esukhia/derge-tengyur/${C_TENGYUR}/README.md|data/raw/derge-tengyur/README.md|Esukhia/derge-tengyur@${C_TENGYUR:0:12}
"

TREE_TARGETS="
data/raw/84000/data-tei-tree.txt
data/raw/derge-kangyur/text-tree.txt
data/raw/derge-tengyur/text-tree.txt
data/raw/84000/data-rdf.manifest.sha256
data/raw/mitra-mt-eval/mitra-parallel/bo2en.tsv
data/raw/mitra-mt-eval/mitra-parallel/README.md
"

if [ "${1:-}" = "--check" ]; then
  [ -f "$CHECKSUMS" ] || { echo "ERROR: $CHECKSUMS missing" >&2; exit 1; }
  fail=0; n=0
  check_rel() {
    local rel="$1" want
    n=$((n+1))
    want="$(awk -v p="$rel" '$1 !~ /^#/ && $2 == p { print $1; exit }' "$CHECKSUMS")"
    if [ -z "$want" ]; then echo "NO-LINE  $rel"; fail=1; return; fi
    if [ ! -f "$rel" ]; then echo "MISSING  $rel"; fail=1; return; fi
    if [ "$(sha256_of "$rel")" = "$want" ]; then echo "OK       $rel"; else echo "MISMATCH $rel"; fail=1; fi
  }
  while IFS='|' read -r url rel prov; do
    [ -z "$url" ] && continue
    check_rel "$rel"
  done <<< "$RAW_FILES"
  while IFS= read -r rel; do
    [ -z "$rel" ] && continue
    check_rel "$rel"
  done <<< "$TREE_TARGETS"
  echo "checked $n catalog entries; $( [ $fail -eq 0 ] && echo ALL OK || echo FAILURES )"
  exit $fail
fi

TODAY="$(date +%F)"

# 1. Direct raw files
while IFS='|' read -r url rel prov; do
  [ -z "$url" ] && continue
  mkdir -p "$(dirname "$rel")"
  if [ ! -f "$rel" ]; then
    echo "fetch $rel"
    curl -fsSL --retry 3 --retry-delay 2 -A "$UA" "$url" -o "$rel"
    sleep 0.3
  else
    echo "keep  $rel"
  fi
  record_checksum "$rel" "$prov, fetched $TODAY"
done <<< "$RAW_FILES"

# 2. Local verified copy (or remote fetch) of MITRA-parallel bo2en.tsv + README.md
MITRA_DIR="data/raw/mitra-mt-eval/mitra-parallel"
mkdir -p "$MITRA_DIR"
LOCAL_CW="../chinese-workflow/data/raw/mitra-mt-eval/mitra-parallel"
for fn in bo2en.tsv README.md; do
  dest="$MITRA_DIR/$fn"
  if [ ! -f "$dest" ]; then
    if [ -f "$LOCAL_CW/$fn" ]; then
      cp "$LOCAL_CW/$fn" "$dest"
      echo "copy  $dest (from chinese-workflow)"
    else
      curl -fsSL --retry 3 -A "$UA" "https://raw.githubusercontent.com/dharmamitra/mitra-parallel/${C_MITRA}/v2/evaluation/$( [ "$fn" = "bo2en.tsv" ] && echo "bo-en/$fn" || echo "$fn" )" -o "$dest"
      echo "fetch $dest"
    fi
  else
    echo "keep  $dest"
  fi
  record_checksum "$dest" "dharmamitra/mitra-parallel@${C_MITRA:0:12}, fetched $TODAY"
done
if [ "$(sha256_of "$MITRA_DIR/bo2en.tsv")" != "$MITRA_BO_SHA" ]; then
  echo "ERROR: bo2en.tsv sha256 mismatch!" >&2; exit 1
fi

# 3. Blobless git tree dumps (zero GitHub API calls, deterministic commit pin)
dump_tree() {
  local repo="$1" commit="$2" subdir="$3" out="$4"
  if [ -f "$out" ]; then
    echo "keep  $out"
    record_checksum "$out" "${repo}@${commit:0:12} tree:${subdir}, fetched $TODAY"
    return
  fi
  mkdir -p "$(dirname "$out")"
  local tmpdir
  tmpdir="$(mktemp -d)"
  echo "tree  $repo@${commit:0:12} ($subdir) -> $out"
  git clone -q --filter=blob:none --no-checkout "https://github.com/${repo}.git" "$tmpdir"
  git -C "$tmpdir" -c core.quotepath=false ls-tree -r --name-only "$commit" "$subdir" | LC_ALL=C sort > "$out"
  rm -rf "$tmpdir"
  record_checksum "$out" "${repo}@${commit:0:12} tree:${subdir}, fetched $TODAY"
}

dump_tree "84000/data-tei" "$C_84000_TEI" "translations" "data/raw/84000/data-tei-tree.txt"
dump_tree "Esukhia/derge-kangyur" "$C_KANGYUR" "text" "data/raw/derge-kangyur/text-tree.txt"
dump_tree "Esukhia/derge-tengyur" "$C_TENGYUR" "text" "data/raw/derge-tengyur/text-tree.txt"

# 4. Shallow clone of 84000/data-rdf (3.4 MB — full Toh metadata!)
RDF_DIR="data/raw/84000/data-rdf"
if [ ! -d "$RDF_DIR/.git" ]; then
  echo "clone 84000/data-rdf@${C_84000_RDF:0:12} -> $RDF_DIR"
  git clone -q --depth 1 https://github.com/84000/data-rdf.git "$RDF_DIR"
  git -C "$RDF_DIR" fetch -q --depth 1 origin "$C_84000_RDF" 2>/dev/null || true
  git -C "$RDF_DIR" checkout -q "$C_84000_RDF"
else
  echo "keep  $RDF_DIR"
fi
( cd "$RDF_DIR" && find . -maxdepth 1 -name 'toh*.rdf' -print | LC_ALL=C sort | while IFS= read -r f; do
    shasum -a 256 "$f"
  done ) > data/raw/84000/data-rdf.manifest.sha256
record_checksum "data/raw/84000/data-rdf.manifest.sha256" "84000/data-rdf@${C_84000_RDF:0:12}, fetched $TODAY"

echo "catalog fetch complete."
