#!/usr/bin/env python3
"""Scan every .exe/.dll under the given folders for imports Windows 7 SP1 lacks.

Run on a Windows machine with Visual Studio Build Tools (GitHub's windows runners
have them). For each function imported from a system DLL, the script asks the
Windows SDK headers whether that function is declared when _WIN32_WINNT is
Windows 7 (0x0601). A function that is declared for Windows 10 but not for
Windows 7 was added in Windows 8 or later, so the module will fail on Windows 7:
at load time for a normal import, or when first called for a delay-load import.

Functions the headers do not declare at all (mostly ntdll internals) are listed
separately for review. DLL names that do not exist on Windows 7 (newer API sets)
are reported too.

usage: check-imports.py <report.md> [--json <analysis.json>] <folder> [<folder> ...]
exit code: 0 always; read the report. Set WIN7_STRICT=1 to exit 1 on load-time problems.
"""
import os
import re
import subprocess
import sys
import tempfile

import pefile

# DLLs shipped with Windows 7 SP1 (plus KB2533623/KB2999226) that we check by header.
SYSTEM_DLLS = {
    "kernel32.dll", "advapi32.dll", "user32.dll", "gdi32.dll", "ws2_32.dll", "bcrypt.dll",
    "ncrypt.dll", "crypt32.dll", "secur32.dll", "sspicli.dll", "ole32.dll", "oleaut32.dll",
    "shell32.dll", "shlwapi.dll", "iphlpapi.dll", "version.dll", "winhttp.dll", "dbghelp.dll",
    "psapi.dll", "userenv.dll", "mswsock.dll", "comdlg32.dll", "comctl32.dll", "winmm.dll",
    "d3d9.dll", "d3d11.dll", "dxgi.dll", "dwrite.dll", "d2d1.dll", "mf.dll", "mfplat.dll",
    "mfreadwrite.dll", "evr.dll", "avrt.dll", "netapi32.dll", "wtsapi32.dll", "setupapi.dll",
    "cfgmgr32.dll", "imm32.dll", "usp10.dll", "rpcrt4.dll", "wininet.dll", "dnsapi.dll",
    "powrprof.dll", "pdh.dll", "wintrust.dll", "msvcrt.dll", "ntdll.dll", "opengl32.dll",
    "dwmapi.dll", "uxtheme.dll", "msimg32.dll", "normaliz.dll", "fltlib.dll", "winspool.drv",
    "oleacc.dll", "propsys.dll", "ksuser.dll", "dsound.dll", "dinput8.dll", "xinput1_3.dll",
    "mpr.dll", "credui.dll", "dhcpcsvc.dll", "nsi.dll", "wldap32.dll", "authz.dll", "hid.dll",
}
# DLLs that exist on Windows 7 but are not header-checked here.
OTHER_WIN7_DLLS = {
    "msvcp_win.dll", "dbgeng.dll", "msi.dll", "wsock32.dll", "api-ms-win-core-winrt-l1-1-0.dll",
    "avicap32.dll", "fontsub.dll", "mscoree.dll", "msvfw32.dll", "d3dcompiler_47.dll",
}
# missing on every Windows unless the user installs it; the module is optional (NVIDIA CUDA)
OPTIONAL_DLLS = {"cudart64_12.dll", "nvcuda.dll"}
# Windows 7 SP1 API sets (l1-1-0 only) and the UCRT forwarders KB2999226 adds.
WIN7_APISET = re.compile(r"^api-ms-win-(crt-[a-z]+-l1-1-0|core-[a-z0-9-]+-l1-1-0|security-base-l1-1-0|"
                         r"security-lsalookup-l1-1-0|security-sddl-l1-1-0|service-[a-z-]+-l1-1-0)\.dll$")
# Functions added by updates the README makes a prerequisite (KB2533623).
# Windows 8+ functions the SDK headers don't guard (or don't declare)
# Windows 8+ functions the SDK headers don't guard by _WIN32_WINNT (or don't declare).
# Keep adding to this list: a missing forwarder target crashes the Windows 7 loader.
KNOWN_WIN8PLUS = {
    # synchapi / time / random
    "ProcessPrng", "WaitOnAddress", "WakeByAddressSingle", "WakeByAddressAll",
    "GetSystemTimePreciseAsFileTime", "QueryInterruptTime", "QueryInterruptTimePrecise",
    "QueryUnbiasedInterruptTimePrecise", "InitializeSynchronizationBarrier",
    "EnterSynchronizationBarrier", "DeleteSynchronizationBarrier",
    # threads / processes / memory
    "SetThreadDescription", "GetThreadDescription", "GetCurrentThreadStackLimits",
    "SetProcessMitigationPolicy", "GetProcessMitigationPolicy", "PrefetchVirtualMemory",
    "DiscardVirtualMemory", "OfferVirtualMemory", "ReclaimVirtualMemory", "VirtualAlloc2",
    "VirtualAlloc2FromApp", "MapViewOfFile3", "MapViewOfFileNuma2", "SetThreadInformation",
    "GetThreadInformation", "SetProcessInformation", "GetProcessInformation",
    "IsWow64Process2", "GetMachineTypeAttributes", "SetThreadSelectedCpuSets",
    "GetSystemCpuSetInformation", "GetProcessDefaultCpuSets", "SetProcessDefaultCpuSets",
    "GetThreadSelectedCpuSets", "CompareObjectHandles",
    # files / paths
    "CreateFile2", "CopyFile2", "GetOverlappedResultEx", "CreateFileMappingFromApp",
    "MapViewOfFileFromApp", "GetTempPath2W", "GetTempPath2A", "GetFirmwareType",
    "PathCchCombine", "PathCchCombineEx", "PathCchAppend", "PathCchCanonicalizeEx",
    "PathCchRemoveFileSpec", "PathAllocCombine", "PathAllocCanonicalize",
    # packages / WinRT
    "GetCurrentPackageId", "GetCurrentPackageFullName", "GetCurrentPackageFamilyName",
    "GetPackageFamilyName", "RoInitialize", "RoUninitialize", "RoGetActivationFactory",
    "WindowsCreateString", "WindowsDeleteString", "WindowsGetStringRawBuffer",
    # winsock / networking
    "GetHostNameW", "GetAddrInfoExCancel", "GetAddrInfoExOverlappedResult",
    # user32 / dpi
    "SetProcessDpiAwarenessContext", "SetThreadDpiAwarenessContext", "GetDpiForWindow",
    "GetDpiForSystem", "GetSystemMetricsForDpi", "AdjustWindowRectExForDpi",
    "EnableNonClientDpiScaling", "GetDpiForMonitor", "SetProcessDpiAwareness",
}
KB_FUNCTIONS = {"AddDllDirectory", "RemoveDllDirectory", "SetDefaultDllDirectories"}

HEADERS = """
#define WIN32_LEAN_AND_MEAN
#define SECURITY_WIN32
#include <winsock2.h>
#include <ws2tcpip.h>
#include <mswsock.h>
#include <windows.h>
#include <winternl.h>
#include <bcrypt.h>
#include <ncrypt.h>
#include <wincrypt.h>
#include <iphlpapi.h>
#include <shlobj.h>
#include <shlwapi.h>
#include <shellapi.h>
#include <dbghelp.h>
#include <winhttp.h>
#include <psapi.h>
#include <userenv.h>
#include <security.h>
#include <sspi.h>
#include <objbase.h>
#include <oleauto.h>
#include <avrt.h>
#include <powrprof.h>
#include <softpub.h>
#include <wintrust.h>
#include <setupapi.h>
#include <cfgmgr32.h>
#include <dwmapi.h>
#include <uxtheme.h>
#include <d3d11.h>
#include <dxgi.h>
#include <mfapi.h>
#include <mfidl.h>
#include <mfreadwrite.h>
#include <wtsapi32.h>
#include <windns.h>
#include <processthreadsapi.h>
#include <synchapi.h>
#include <timezoneapi.h>
#include <realtimeapiset.h>
#include <memoryapi.h>
#include <sysinfoapi.h>
#include <fileapi.h>
#include <libloaderapi.h>
#include <winioctl.h>
#include <hidsdi.h>
"""


def find_vcvars():
    vswhere = os.path.expandvars(r"%ProgramFiles(x86)%\Microsoft Visual Studio\Installer\vswhere.exe")
    path = subprocess.check_output([vswhere, "-latest", "-products", "*", "-requires",
                                    "Microsoft.VisualStudio.Component.VC.Tools.x86.x64",
                                    "-property", "installationPath"], text=True).strip()
    return os.path.join(path, r"VC\Auxiliary\Build\vcvars64.bat")


def declared(functions, winnt, vcvars, workdir):
    """Return the subset of functions the SDK declares for the given _WIN32_WINNT."""
    remaining = sorted(functions)
    while True:
        pre = os.path.join(workdir, f"pre_{winnt}.h")
        with open(pre, "w") as f:
            f.write(f"#define _WIN32_WINNT {winnt}\n#define WINVER {winnt}\n")
            if winnt == "0x0601":
                f.write("#define NTDDI_VERSION 0x06010000\n")
            f.write(HEADERS)
        src = os.path.join(workdir, f"probe_{winnt}.c")
        first = 3  # line of the first probe
        with open(src, "w") as f:
            f.write(f'#include "pre_{winnt}.h"\nvoid probe(void) {{\n')
            for fn in remaining:
                f.write(f"(void)&{fn};\n")
            f.write("}\n")
        r = subprocess.run(f'call "{vcvars}" >nul && cl /nologo /c /W0 /errorReport:none "{src}" /Fo"{src}.obj"',
                           shell=True, capture_output=True, text=True, cwd=workdir)
        bad = set()
        for line in (r.stdout + r.stderr).splitlines():
            if "C1003" in line:
                continue
            m = re.search(r"probe_[^(]*\((\d+)\)\s*:\s*(fatal )?error", line)
            if m:
                idx = int(m.group(1)) - first
                if 0 <= idx < len(remaining):
                    bad.add(idx)
                else:
                    raise RuntimeError("probe compile failed:\n" + r.stdout + r.stderr)
        if not bad:
            if r.returncode != 0 and remaining:
                raise RuntimeError("probe compile failed:\n" + r.stdout + r.stderr)
            return set(remaining)
        remaining = [fn for i, fn in enumerate(remaining) if i not in bad]


def imports_of(path):
    pe = pefile.PE(path, fast_load=True)
    pe.parse_data_directories(directories=[
        pefile.DIRECTORY_ENTRY["IMAGE_DIRECTORY_ENTRY_IMPORT"],
        pefile.DIRECTORY_ENTRY["IMAGE_DIRECTORY_ENTRY_DELAY_IMPORT"]])
    out = []
    clr = pe.OPTIONAL_HEADER.DATA_DIRECTORY[14].VirtualAddress != 0
    for kind, attr in (("load", "DIRECTORY_ENTRY_IMPORT"), ("delay", "DIRECTORY_ENTRY_DELAY_IMPORT")):
        for entry in getattr(pe, attr, []):
            dll = entry.dll.decode(errors="replace")
            for imp in entry.imports:
                name = imp.name.decode(errors="replace") if imp.name else f"#{imp.ordinal}"
                out.append((kind, dll, name))
    subsystem = (pe.OPTIONAL_HEADER.MajorSubsystemVersion, pe.OPTIONAL_HEADER.MinorSubsystemVersion)
    if clr and all(dll.lower() == "mscoree.dll" for _, dll, _ in out):
        return None
    return out, subsystem


def forwarders_of(path):
    pe = pefile.PE(path, fast_load=True)
    pe.parse_data_directories(directories=[pefile.DIRECTORY_ENTRY["IMAGE_DIRECTORY_ENTRY_EXPORT"]])
    exp = getattr(pe, "DIRECTORY_ENTRY_EXPORT", None)
    if not exp:
        return []
    return [s.forwarder.decode() for s in exp.symbols if s.forwarder]


def main():
    args = sys.argv[1:]
    report_path = args.pop(0)
    json_path = None
    if args and args[0] == "--json":
        args.pop(0)
        json_path = args.pop(0)
    folders = args
    modules = {}
    for folder in folders:
        for root, _, files in os.walk(folder):
            for fn in files:
                if fn.lower().endswith((".exe", ".dll")):
                    p = os.path.join(root, fn)
                    try:
                        info = imports_of(p)
                    except pefile.PEFormatError:
                        continue
                    if info:  # None for managed-only assemblies
                        modules[p] = info
    local = {os.path.basename(p).lower() for p in modules}

    funcs = {name for imps, _ in modules.values() for _, dll, name in imps
             if dll.lower() in SYSTEM_DLLS and not name.startswith("#")}
    vcvars = find_vcvars()
    with tempfile.TemporaryDirectory() as wd:
        new = declared(funcs, "0x0A00", vcvars, wd)
        old = declared(new, "0x0601", vcvars, wd)
    win8plus = ((new - old) - KB_FUNCTIONS) | (KNOWN_WIN8PLUS & funcs)
    unknown = funcs - new

    lines = ["# Windows 7 import scan", ""]
    load_problems = 0
    for path in sorted(modules):
        imps, subsystem = modules[path]
        problems, review = [], []
        for kind, dll, name in imps:
            d = dll.lower()
            if d in local or d in OPTIONAL_DLLS:
                continue
            if d == "bcryptprimitives.dll" and name == "ProcessPrng":
                problems.append(f"{kind}: Win8+ `{dll}`!{name}")
                continue
            if d not in SYSTEM_DLLS and d not in OTHER_WIN7_DLLS and not WIN7_APISET.match(d):
                problems.append(f"{kind}: missing DLL on Win7? `{dll}`!{name}")
            elif name in win8plus:
                problems.append(f"{kind}: Win8+ `{dll}`!{name}")
            elif name in unknown and d != "msvcrt.dll":
                review.append(f"{kind}: `{dll}`!{name}")
        for fwd in forwarders_of(path):
            target_dll, _, target = fwd.partition(".")
            if target in win8plus or target in KNOWN_WIN8PLUS:
                problems.append(f"load: forwards to Win8+ {fwd}")
        if subsystem > (6, 1):
            problems.append(f"load: PE subsystem version {subsystem[0]}.{subsystem[1]} (> 6.1)")
        if problems or review:
            rel = os.path.relpath(path)
            lines.append(f"## {rel}")
            # de-duplicate DLL-level messages
            for p in sorted(set(problems)):
                lines.append(f"- {p}")
                if p.startswith("load"):
                    load_problems += 1
            if review:
                lines.append(f"- review (not in SDK headers): " + ", ".join(sorted(set(review))))
            lines.append("")
    lines.insert(2, f"Scanned {len(modules)} modules; {load_problems} load-time problems.\n")
    if json_path:
        import json
        with open(json_path, "w") as f:
            json.dump({"win8plus": sorted(win8plus), "unknown": sorted(unknown)}, f, indent=1)
    with open(report_path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines))
    print("\n".join(lines))
    if os.environ.get("WIN7_STRICT") == "1" and load_problems:
        sys.exit(1)


if __name__ == "__main__":
    main()
