#!/usr/bin/env python3
"""Point Windows 8+ imports of native binaries at w7shim.dll.

For every .exe/.dll under <folder> that imports a function Windows 7 lacks, the
name of the imported DLL (kernel32.dll, api-ms-win-core-synch-l1-2-0.dll,
bcryptprimitives.dll or ws2_32.dll) is overwritten in place with "w7shim.dll". The script then
writes w7shim.def, which exports the shim's own implementations of those
functions and forwards every other name those binaries import from the renamed
DLLs back to Windows, and builds w7shim.dll into <folder> with zig (pip install ziglang).

usage: patch-imports.py <analysis.json from check-imports.py> <folder>
"""
import json
import os
import subprocess
import sys

import pefile

SHIM = "w7shim.dll"
IMPLEMENTED = {"WaitOnAddress", "WakeByAddressSingle", "WakeByAddressAll",
               "GetSystemTimePreciseAsFileTime", "ProcessPrng",
               "SetThreadDescription", "GetThreadDescription", "GetHostNameW"}
# where a forwarded name really lives on Windows 7 (and later)
FORWARD_TO = {"kernel32.dll": "kernel32", "api-ms-win-core-synch-l1-2-0.dll": "kernel32",
              "bcryptprimitives.dll": "bcryptprimitives", "ws2_32.dll": "ws2_32"}
HERE = os.path.dirname(os.path.abspath(__file__))


def main():
    analysis, folder = sys.argv[1], sys.argv[2]
    win8plus = set(json.load(open(analysis))["win8plus"]) | IMPLEMENTED
    exports = {}  # name -> forward target or None for implemented
    unfixable = []
    patched = []

    for root, _, files in os.walk(folder):
        for fn in files:
            if not fn.lower().endswith((".exe", ".dll")) or fn.lower() == SHIM:
                continue
            path = os.path.join(root, fn)
            try:
                pe = pefile.PE(path, fast_load=True)
            except pefile.PEFormatError:
                continue
            if pe.FILE_HEADER.Machine != 0x8664:
                continue
            pe.parse_data_directories(directories=[pefile.DIRECTORY_ENTRY["IMAGE_DIRECTORY_ENTRY_IMPORT"]])
            edits = []
            for entry in getattr(pe, "DIRECTORY_ENTRY_IMPORT", []):
                dll = entry.dll.decode(errors="replace").lower()
                names = [i.name.decode() for i in entry.imports if i.name]
                by_ordinal = [i.ordinal for i in entry.imports if not i.name]
                needed = [n for n in names if n in win8plus]
                if dll in FORWARD_TO and (needed or dll == "api-ms-win-core-synch-l1-2-0.dll"):
                    for n in names:
                        target = None if n in IMPLEMENTED else f"{FORWARD_TO[dll]}.{n}"
                        if n in win8plus and n not in IMPLEMENTED:
                            unfixable.append(f"{fn}: {dll}!{n}")
                        if exports.get(n, target) != target:
                            unfixable.append(f"{fn}: {n} is forwarded to two DLLs")
                        exports[n] = target
                    if by_ordinal:
                        unfixable.append(f"{fn}: imports {dll} by ordinal {by_ordinal}; can't forward those")
                    edits.append((entry.struct.Name, len(entry.dll)))
                elif needed:
                    unfixable.extend(f"{fn}: {dll}!{n}" for n in needed)
            if not edits:
                pe.close()
                continue
            data = bytearray(pe.__data__)
            for rva, old_len in edits:
                if len(SHIM) > old_len:
                    unfixable.append(f"{fn}: no room to rename import at {rva:#x}")
                    continue
                off = pe.get_offset_from_rva(rva)
                data[off:off + old_len] = SHIM.encode().ljust(old_len, b"\0")
            # bound imports name the old DLLs; drop them so the loader binds normally
            bound = pe.OPTIONAL_HEADER.DATA_DIRECTORY[11]
            if bound.VirtualAddress:
                dd = bound.get_file_offset()
                data[dd:dd + 8] = b"\0" * 8
            pe.close()
            with open(path, "wb") as f:
                f.write(data)
            patched.append(fn)

    if unfixable:
        print("cannot fix for Windows 7:\n  " + "\n  ".join(sorted(set(unfixable))))
        sys.exit(1)
    if not patched:
        print("nothing to patch")
        return

    work = os.path.abspath(os.path.join(folder, "..", "w7shim-build"))
    os.makedirs(work, exist_ok=True)
    with open(os.path.join(work, "w7shim.def"), "w") as f:
        f.write("LIBRARY w7shim\nEXPORTS\n")
        for name in sorted(exports):
            target = exports[name]
            f.write(f"    {name}=shim_{name}\n" if target is None else f"    {name}={target}\n")
    if os.environ.get("W7SHIM_NO_BUILD"):
        print(f"patched {len(patched)}: {', '.join(sorted(patched))}; def in {work}")
        return
    # forwarders must name functions Windows 7 has; the loader crashes on a missing one
    bad = sorted(n for n, t in exports.items() if t is not None and n in win8plus)
    if bad:
        print("would forward to functions Windows 7 lacks: " + ", ".join(bad))
        sys.exit(1)
    # built with zig's clang + lld (pip package ziglang): MSVC's linker rejects some forwarders
    # in the .def (WSASocketW=ws2_32.WSASocketW -> LNK2001), lld writes them all
    src = os.path.join(HERE, "shim", "w7shim.c")
    out = os.path.abspath(os.path.join(folder, SHIM))
    zig = [sys.executable, "-m", "ziglang", "cc", "-target", "x86_64-windows-gnu"]
    obj = os.path.join(work, "w7shim.o")
    for cmd in (zig + ["-O2", "-Wall", "-Wno-macro-redefined", "-c", "-o", obj, src],
                zig + ["-shared", "-nostdlib", "-o", out, obj, os.path.join(work, "w7shim.def"),
                       "-lkernel32", "-Wl,--entry=DllMain"]):
        r = subprocess.run(cmd, cwd=work, capture_output=True, text=True)
        print(r.stdout + r.stderr, end="")
        if r.returncode != 0:
            sys.exit(r.returncode)
    for leftover in ("w7shim.lib", "w7shim.pdb"):
        if os.path.exists(os.path.join(folder, leftover)):
            os.remove(os.path.join(folder, leftover))
    print(f"patched {len(patched)} binaries to use {SHIM}: {', '.join(sorted(patched))}")
    print(f"{SHIM} exports {len(exports)} names, implements "
          f"{', '.join(sorted(n for n, t in exports.items() if t is None))}")


if __name__ == "__main__":
    main()
