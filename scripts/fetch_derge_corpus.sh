#!/usr/bin/env bash
# scripts/fetch_derge_corpus.sh — Selective, reproducible, commit-pinned fetcher for:
#   1. 26 stratified Esukhia Derge Kangyur volumes (Esukhia/derge-kangyur@a582cf471b7c)
#   2. 38 stratified Esukhia Derge Tengyur volumes (Esukhia/derge-tengyur@174653137d62)
#   3. 6 Pedurma Tengyur volumes + Durchen apparatus layers (OpenPecha-Data/P000791@49837dafc9a4)
#
# Records SHA-256 of every file in scripts/CHECKSUMS.
# Usage:
#   bash scripts/fetch_derge_corpus.sh
#   bash scripts/fetch_derge_corpus.sh --check
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$REPO_ROOT"

C_KANGYUR="a582cf471b7c85a101035071078032f106a8e536"
C_TENGYUR="174653137d62af481f53c6ae3dc842bf8629323e"
C_PEDURMA="49837dafc9a42875c42af0fc661d2bf996ed9cc6"
CHECKSUMS="scripts/CHECKSUMS"
HEADER='# sha256  path  # provenance   (written by scripts/fetch_*.sh; verify with --check)'
UA="buddhist-tibetan-translation fetch script (research use; curl)"

K_VOLS="001 002 003 004 014 026 029 034 039 040 045 048 051 055 060 061 062 065 066 068 070 072 074 076 077 080 084 088 092 097 100 101"
T_VOLS="001 002 010 025 040 055 068 072 078 080 086 092 096 099 102 105 108 111 113 117 120 123 124 126 130 132 134 136 137 138 139 140 141 142 143 144 145 146 147 148 149 150 155 162 166 167 168 173 174 180 186"
P_VOLS="v001 v057 v060 v065 v074 v080"

PY="${PYTHON:-pipeline/.venv/bin/python}"
[ -x "$PY" ] || PY="python3"

# Build deterministic manifest of (url, local_rel, prov) using the checked-in text-tree.txt files
MANIFEST="$($PY - <<PY
from pathlib import Path
from urllib.parse import quote

k_tree = [l.strip() for l in Path("data/raw/derge-kangyur/text-tree.txt").read_text(encoding="utf-8").splitlines() if l.strip()]
t_tree = [l.strip() for l in Path("data/raw/derge-tengyur/text-tree.txt").read_text(encoding="utf-8").splitlines() if l.strip()]
k_want = set("${K_VOLS}".split())
t_want = set("${T_VOLS}".split())
p_want = "${P_VOLS}".split()

for line in k_tree:
    bn = line.split("/")[-1]
    if bn[:3] in k_want:
        url = f"https://raw.githubusercontent.com/Esukhia/derge-kangyur/${C_KANGYUR}/" + quote(line)
        print(f"{url}|data/raw/derge-kangyur/{line}|Esukhia/derge-kangyur@${C_KANGYUR:0:12}")

for line in t_tree:
    bn = line.split("/")[-1]
    if bn[:3] in t_want:
        url = f"https://raw.githubusercontent.com/Esukhia/derge-tengyur/${C_TENGYUR}/" + quote(line)
        print(f"{url}|data/raw/derge-tengyur/{line}|Esukhia/derge-tengyur@${C_TENGYUR:0:12}")

for v in p_want:
    u_base = f"https://raw.githubusercontent.com/OpenPecha-Data/P000791/${C_PEDURMA}/P000791.opf/base/{v}.txt"
    u_dur = f"https://raw.githubusercontent.com/OpenPecha-Data/P000791/${C_PEDURMA}/P000791.opf/layers/{v}/Durchen.yml"
    print(f"{u_base}|data/raw/pedurma-tengyur/base/{v}.txt|OpenPecha-Data/P000791@${C_PEDURMA:0:12}")
    print(f"{u_dur}|data/raw/pedurma-tengyur/layers/{v}/Durchen.yml|OpenPecha-Data/P000791@${C_PEDURMA:0:12}")
PY
)"

sha256_of() {
  if command -v sha256sum >/dev/null 2>&1; then sha256sum "$1" | awk '{print $1}'
  else shasum -a 256 "$1" | awk '{print $1}'; fi
}

if [ "${1:-}" = "--check" ]; then
  [ -f "$CHECKSUMS" ] || { echo "ERROR: $CHECKSUMS missing" >&2; exit 1; }
  fail=0; n=0
  while IFS='|' read -r url rel prov; do
    [ -z "$url" ] && continue
    n=$((n+1))
    want="$(awk -v p="$rel" '$1 !~ /^#/ && $2 == p { print $1; exit }' "$CHECKSUMS")"
    if [ -z "$want" ]; then echo "NO-LINE  $rel"; fail=1; continue; fi
    if [ ! -f "$rel" ]; then echo "MISSING  $rel"; fail=1; continue; fi
    if [ "$(sha256_of "$rel")" = "$want" ]; then :; else echo "MISMATCH $rel"; fail=1; fi
  done <<< "$MANIFEST"
  echo "checked $n derge+pedurma corpus entries; $( [ $fail -eq 0 ] && echo ALL OK || echo FAILURES )"
  exit $fail
fi

# Reuse local Tengyur vol 120 if already present in chinese-workflow
LOCAL_V120="../chinese-workflow/data/raw/tibetan/esukhia-derge-tengyur/text/120_མདོ་སྡེ།_དི.txt"
DEST_V120="data/raw/derge-tengyur/text/120_མདོ་སྡེ།_དི.txt"
if [ -f "$LOCAL_V120" ] && [ ! -f "$DEST_V120" ]; then
  mkdir -p "$(dirname "$DEST_V120")"
  cp "$LOCAL_V120" "$DEST_V120"
  echo "copy  $DEST_V120 (from chinese-workflow)"
fi

# Polite 4-worker parallel download for missing files
$PY - <<PY
import concurrent.futures, os, pathlib, sys, time, urllib.request

manifest = [line.split("|") for line in """${MANIFEST}""".strip().splitlines() if line.strip()]
UA = "${UA}"

def fetch_one(item):
    url, rel, prov = item
    p = pathlib.Path(rel)
    if p.exists() and p.stat().st_size > 0:
        return ("keep", rel, p.stat().st_size)
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(p.suffix + ".part")
    for attempt in range(3):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA})
            with urllib.request.urlopen(req, timeout=45) as r:
                data = r.read()
            tmp.write_bytes(data)
            tmp.replace(p)
            return ("fetch", rel, len(data))
        except Exception as e:
            if attempt == 2:
                raise RuntimeError(f"Failed {rel} <- {url}: {e}") from e
            time.sleep(1.5 * (attempt + 1))

fetched = kept = total_bytes = 0
with concurrent.futures.ThreadPoolExecutor(max_workers=4) as ex:
    for status, rel, sz in ex.map(fetch_one, manifest):
        total_bytes += sz
        if status == "fetch":
            fetched += 1
        else:
            kept += 1
        if (fetched + kept) % 15 == 0 or (fetched + kept) == len(manifest):
            print(f"progress: {fetched + kept}/{len(manifest)} (fetched={fetched}, kept={kept}, {total_bytes/1048576:.1f} MB)", flush=True)
PY

# Update scripts/CHECKSUMS atomically for all entries in MANIFEST
TODAY="$(date +%F)"
$PY - <<PY
import hashlib, pathlib

checksums_path = pathlib.Path("${CHECKSUMS}")
header = "${HEADER}"
manifest = [line.split("|") for line in """${MANIFEST}""".strip().splitlines() if line.strip()]
owned = {rel for _, rel, _ in manifest}

existing = []
if checksums_path.exists():
    for line in checksums_path.read_text(encoding="utf-8").splitlines():
        if not line.strip() or line.startswith("#"):
            continue
        parts = line.split()
        if len(parts) >= 2 and parts[1] in owned:
            continue
        existing.append(line)

new_lines = []
for _, rel, prov in manifest:
    p = pathlib.Path(rel)
    data = p.read_bytes()
    sha = hashlib.sha256(data).hexdigest()
    new_lines.append(f"{sha}  {rel}  # {prov}, fetched ${TODAY}, {len(data)} bytes")

out = [header] + existing + new_lines
checksums_path.write_text("\n".join(out) + "\n", encoding="utf-8")
print(f"wrote {checksums_path} ({len(new_lines)} derge+pedurma entries; {len(existing)+len(new_lines)} total)")
PY
