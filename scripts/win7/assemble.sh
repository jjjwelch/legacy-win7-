#!/usr/bin/env bash
# Assembles the Windows 7 package folder <dir> from out/ (run on a windows runner, Git Bash):
# app + ffmpeg + launcher + next, app-local VC/UCRT runtimes, Windows 8+ imports redirected to w7shim.dll
set -euo pipefail

dir="${1:?usage: assemble.sh <dir> <logs>}"
logs="${2:?usage: assemble.sh <dir> <logs>}"
here="$(cd "$(dirname "$0")" && pwd)"

mkdir -p "$dir"
cp -a out/app/. "$dir/"
cp out/ffmpeg/bin/ffmpeg.exe out/ffmpeg/bin/ffprobe.exe "$dir/"
cp out/launcher/ErsatzTV-Windows.exe "$dir/"
cp out/next/ersatztv-channel.exe out/next/libvpl.dll out/next/libvpl-LICENSE.txt "$dir/"
cp "$here/README-Windows7.txt" "$here/enable-tls12.reg" "$dir/"
unix2dos -q "$dir/README-Windows7.txt" 2>/dev/null || sed -i "s/\r*$/\r/" "$dir/README-Windows7.txt"

# not usable on Windows 7, and optional everywhere:
# HTTP/3 (msquic needs Windows 10) and source line numbers in stack traces
rm -f "$dir/msquic.dll" "$dir/Microsoft.DiaSymReader.Native.amd64.dll"

# app-local VC++ runtime (ersatztv-channel.exe needs it). The UCRT is not shipped app-local:
# the Windows SDK's current redistributable no longer targets Windows 7, so KB2999226 is required.
vs="$("/c/Program Files (x86)/Microsoft Visual Studio/Installer/vswhere.exe" -latest -products '*' -property installationPath)"
vs="$(cygpath -u "$vs")"
crt="$(ls -d "$vs"/VC/Redist/MSVC/*/x64/Microsoft.VC*.CRT | sort -V | tail -n 1)"
cp "$crt/vcruntime140.dll" "$crt/vcruntime140_1.dll" "$dir/"
echo "VC runtime from $crt" | tee "$logs/runtimes.log"

python "$here/check-imports.py" "$logs/win7-imports-before.md" --json "$logs/win7-analysis.json" "$dir" \
  > "$logs/check-imports-before.log" 2>&1
python "$here/patch-imports.py" "$logs/win7-analysis.json" "$dir" 2>&1 | tee "$logs/patch-imports.log"
python "$here/diag/build.py" "$dir" 2>&1 | tee "$logs/w7diag-build.log"
WIN7_STRICT=1 python "$here/check-imports.py" "$logs/win7-imports.md" "$dir" > "$logs/check-imports.log" 2>&1 ||
  { tail -n 80 "$logs/win7-imports.md"; echo "Windows 7 import check failed" >&2; exit 1; }
echo "Windows 7 import check passed"
