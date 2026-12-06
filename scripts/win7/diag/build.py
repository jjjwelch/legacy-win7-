#!/usr/bin/env python3
"""Build w7diag.exe into <folder> with MSVC (static CRT, Windows 7 subsystem version)."""
import os
import subprocess
import sys

here = os.path.dirname(os.path.abspath(__file__))
out = os.path.abspath(os.path.join(sys.argv[1], "w7diag.exe"))
vswhere = os.path.expandvars(r"%ProgramFiles(x86)%\Microsoft Visual Studio\Installer\vswhere.exe")
vs = subprocess.check_output([vswhere, "-latest", "-products", "*", "-property", "installationPath"], text=True).strip()
vcvars = os.path.join(vs, r"VC\Auxiliary\Build\vcvars64.bat")
work = os.path.join(os.environ.get("RUNNER_TEMP", here), "w7diag-build")
os.makedirs(work, exist_ok=True)
r = subprocess.run(f'call "{vcvars}" >nul && cl /nologo /O2 /MT /W3 "{os.path.join(here, "w7diag.c")}" '
                   f'/link /SUBSYSTEM:CONSOLE,6.01 /OUT:"{out}"', shell=True, cwd=work, capture_output=True, text=True)
print(r.stdout + r.stderr)
sys.exit(r.returncode)
