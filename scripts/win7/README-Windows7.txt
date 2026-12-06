ErsatzTV Legacy for Windows 7 (64-bit)
======================================

This is an unofficial build of ErsatzTV Legacy that has been adjusted to run on
Windows 7 SP1 x64. The ErsatzTV project does not support Windows 7; please don't
report problems with this build to them.

What is different from the normal Windows build
-----------------------------------------------
* The app is published as a folder of files instead of single-file executables.
* ffmpeg.exe, ffprobe.exe, ErsatzTV-Windows.exe, ersatztv-channel.exe and
  libSkiaSharp.dll use a few functions that only exist in Windows 8 and later
  (WaitOnAddress, WakeByAddressSingle/All, GetSystemTimePreciseAsFileTime,
  ProcessPrng, SetThreadDescription, GetHostNameW). Their imports were pointed at w7shim.dll, a small DLL that calls
  the real Windows function when it exists and a Windows 7 replacement when it
  does not. Keep w7shim.dll next to the other files.
* The Visual C++ runtime (vcruntime140.dll, vcruntime140_1.dll) is included in
  the folder.
* msquic.dll (HTTP/3) and Microsoft.DiaSymReader.Native.amd64.dll (line numbers
  in error stack traces) were removed; neither works on Windows 7 and the app
  does not need them.

Requirements
------------
1. Windows 7 with Service Pack 1, 64-bit.
2. Update KB2533623 (or KB3063858, which replaces it). Without it the app stops
   at startup with an error about hostfxr.dll. A fully updated Windows 7 already
   has it. Check with:   wmic qfe | findstr "2533623 3063858"
3. Update KB2999226, the Universal C Runtime ("Update for Universal C Runtime
   in Windows"). Windows Update installs it; installing the Visual C++
   2015-2019 redistributable (x64) also brings it. Without it Windows reports
   that api-ms-win-crt-runtime-l1-1-0.dll is missing.
   Check with:   wmic qfe | findstr "2999226"
4. Optional, for HTTPS connections (Plex/Jellyfin/Emby over https, artwork
   downloads): enable TLS 1.2 by double-clicking enable-tls12.reg in this
   folder and restarting Windows. Plain http:// connections on your own network
   don't need it.

Running it
----------
1. Extract the whole folder somewhere you can write to (for example
   C:\ErsatzTV). Do not run it from inside the .7z.
2. Start ErsatzTV-Windows.exe (puts an ErsatzTV icon in the system tray and
   starts the server), or run ErsatzTV.exe directly to see the console log.
3. Open http://localhost:8409 in a browser. The web UI needs a modern browser:
   on Windows 7 use Firefox ESR 115 or Supermium, or open the UI from another
   device on your network (http://<this PC's IP>:8409).

Settings, the database and logs are in %LOCALAPPDATA%\ersatztv, the same place
the normal Windows build uses.

Limits
------
* Hardware transcoding depends on your GPU's Windows 7 driver; NVIDIA, Intel
  and AMD stopped shipping Windows 7 drivers some time ago, so new hardware
  encoders may not be available. Software transcoding (libx264/libx265) works.
* This build was checked automatically: every .exe and .dll was scanned for
  functions Windows 7 lacks, and the package was started and tested on Windows
  Server with w7shim.dll forced to use its Windows 7 code. It has not been run on
  a real Windows 7 machine by its builder; if something fails, the console
  output of ErsatzTV.exe and the logs folder show where.
* If a program in this folder won't start ("unable to start correctly"),
  w7diag.exe shows why. In Command Prompt, in this folder, run for example
      w7diag.exe ffprobe.exe -version > w7diag.txt
  and look at (or send) w7diag.txt: it lists the DLLs the program loaded,
  Windows' loader messages, and where a crash happened.
