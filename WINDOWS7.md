# ErsatzTV Legacy on Windows 7

This fork builds ErsatzTV Legacy for Windows 7 SP1 x64. ErsatzTV does not support Windows 7 itself; this build is unofficial.

Download the newest `ErsatzTV-Legacy-*-win7-x64.7z` from [Releases](../../releases) and follow `README-Windows7.txt` inside it.

## What the Windows 7 build changes

The code of ErsatzTV is unchanged. .NET 10, the runtime ErsatzTV is built on, still loads on Windows 7 SP1: none of its native files (`coreclr.dll`, `hostfxr.dll`, `clrjit.dll`, ...) import a function newer than Windows 7, and the managed code looks up the newer functions it can use (such as `GetSystemTimePreciseAsFileTime`) at run time and falls back when they are missing. The pieces that do not load on Windows 7 are bundled native programs and libraries:

| File | Windows 8+ functions it imports |
| --- | --- |
| `ffmpeg.exe`, `ffprobe.exe` | `WaitOnAddress`, `WakeByAddressSingle/All`, `GetSystemTimePreciseAsFileTime`, `ProcessPrng`, `SetThreadDescription` (Windows 10), `GetHostNameW` (ws2_32) |
| `ersatztv-channel.exe` | the same |
| `ErsatzTV-Windows.exe` (tray launcher) | `WaitOnAddress`, `WakeByAddressSingle/All` |
| `libSkiaSharp.dll` | `WaitOnAddress`, `WakeByAddressSingle` |
| `msquic.dll` (HTTP/3) | `InterlockedPushListSListEx`, `BCryptKeyDerivation`: removed |
| `Microsoft.DiaSymReader.Native.amd64.dll` (stack trace line numbers) | `GetSystemTimePreciseAsFileTime`: removed |

The build redirects those imports to `w7shim.dll` ([source](scripts/win7/shim/w7shim.c)): in each affected file the name of the imported DLL (`KERNEL32.dll`, `api-ms-win-core-synch-l1-2-0.dll`, `bcryptprimitives.dll`, `WS2_32.dll`) is overwritten with `w7shim.dll`. The shim implements the missing functions, calling the real ones where Windows has them and using Windows 7 replacements otherwise (SRW lock + condition variable buckets for `WaitOnAddress`, `GetSystemTimeAsFileTime`, `RtlGenRandom`, `gethostname`, and no-op thread names). Every other function those files import from the renamed DLLs is a forwarder back to Windows. The app is also published as a folder instead of single-file executables, and the Visual C++ runtime DLLs are included.

## How it is built and checked

[`.github/workflows/win7.yml`](.github/workflows/win7.yml) runs on every push to `main` and on `win7-v*` tags:

1. Publishes `ErsatzTV` and `ErsatzTV.Scanner` self-contained for `win-x64` (on Linux, like the upstream build).
2. Downloads the same pinned ffmpeg, `ersatztv-channel` and tray launcher builds the upstream Windows package uses.
3. [`assemble.sh`](scripts/win7/assemble.sh) puts the package together, then
   - [`check-imports.py`](scripts/win7/check-imports.py) lists every function each `.exe`/`.dll` imports and asks the Windows SDK headers, compiled with `_WIN32_WINNT=0x0601`, which of them do not exist on Windows 7;
   - [`patch-imports.py`](scripts/win7/patch-imports.py) redirects those imports and builds `w7shim.dll` with zig (clang + lld; MSVC's linker rejects some of its forwarders);
   - the check runs again and fails the build if any load-time import still needs Windows 8 or later.
4. Smoke-tests the package on the Windows Server runner twice, the second time with `W7SHIM_FORCE_FALLBACK=1`, which makes the shim use its Windows 7 code: ffmpeg encodes a test clip with 8 threads, ffprobe reads it back, `ersatztv-channel.exe` and the launcher start, and ErsatzTV starts and answers `/api/version`.
5. Packs the folder as a `.7z` and uploads it to the release `win7-v<ErsatzTV version>` (for example `win7-v26.15.0`), creating it if needed. After a new upstream version is synced into `main`, its release appears by itself; another push with the same version rebuilds that release in place.

Build logs are pushed to the `win7-ci-logs` branch.

## Limits

GitHub has no Windows 7 runners, so the build is checked by import scanning and by running the Windows 7 code paths on Windows Server, not on Windows 7 itself. Hardware transcoding depends on Windows 7 GPU drivers.
