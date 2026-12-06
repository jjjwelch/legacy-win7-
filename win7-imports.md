# Windows 7 import scan

Scanned 29 modules; 0 load-time problems.

## ErsatzTV-Legacy-v26.15.0-win7-x64\ErsatzTV-Windows.exe
- review (not in SDK headers): load: `ntdll.dll`!NtCreateNamedPipeFile, load: `ntdll.dll`!NtWriteFile

## ErsatzTV-Legacy-v26.15.0-win7-x64\coreclr.dll
- review (not in SDK headers): load: `ADVAPI32.dll`!EventRegister, load: `ADVAPI32.dll`!EventWrite, load: `ADVAPI32.dll`!EventWriteTransfer, load: `KERNEL32.dll`!WerRegisterRuntimeExceptionModule

## ErsatzTV-Legacy-v26.15.0-win7-x64\ersatztv-channel.exe
- review (not in SDK headers): load: `kernel32.dll`!CreateToolhelp32Snapshot, load: `kernel32.dll`!Process32FirstW, load: `kernel32.dll`!Process32NextW, load: `ntdll.dll`!NtCancelIoFileEx, load: `ntdll.dll`!NtCreateNamedPipeFile, load: `ntdll.dll`!NtReadFile, load: `ntdll.dll`!NtWriteFile

## ErsatzTV-Legacy-v26.15.0-win7-x64\ffmpeg.exe
- review (not in SDK headers): load: `ADVAPI32.dll`!ConvertSidToStringSidW, load: `DWrite.dll`!DWriteCreateFactory, load: `OLEAUT32.dll`!OleCreatePropertyFrame, load: `USP10.dll`!ScriptFreeCache, load: `USP10.dll`!ScriptItemize, load: `USP10.dll`!ScriptPlace, load: `USP10.dll`!ScriptShape, load: `WINMM.dll`!waveInAddBuffer, load: `WINMM.dll`!waveInClose, load: `WINMM.dll`!waveInGetDevCapsW, load: `WINMM.dll`!waveInGetNumDevs, load: `WINMM.dll`!waveInOpen, load: `WINMM.dll`!waveInPrepareHeader, load: `WINMM.dll`!waveInReset, load: `WINMM.dll`!waveInStart, load: `WINMM.dll`!waveInStop, load: `WINMM.dll`!waveInUnprepareHeader, load: `WINMM.dll`!waveOutClose, load: `WINMM.dll`!waveOutGetDevCapsW, load: `WINMM.dll`!waveOutGetNumDevs, load: `WINMM.dll`!waveOutOpen, load: `WINMM.dll`!waveOutPrepareHeader, load: `WINMM.dll`!waveOutUnprepareHeader, load: `WINMM.dll`!waveOutWrite, load: `d2d1.dll`!D2D1CreateFactory, load: `ntdll.dll`!NtCreateNamedPipeFile, load: `ntdll.dll`!NtReadFile, load: `ntdll.dll`!NtSetInformationFile, load: `ntdll.dll`!NtWriteFile

## ErsatzTV-Legacy-v26.15.0-win7-x64\ffprobe.exe
- review (not in SDK headers): load: `ADVAPI32.dll`!ConvertSidToStringSidW, load: `DWrite.dll`!DWriteCreateFactory, load: `OLEAUT32.dll`!OleCreatePropertyFrame, load: `USP10.dll`!ScriptFreeCache, load: `USP10.dll`!ScriptItemize, load: `USP10.dll`!ScriptPlace, load: `USP10.dll`!ScriptShape, load: `WINMM.dll`!waveInAddBuffer, load: `WINMM.dll`!waveInClose, load: `WINMM.dll`!waveInGetDevCapsW, load: `WINMM.dll`!waveInGetNumDevs, load: `WINMM.dll`!waveInOpen, load: `WINMM.dll`!waveInPrepareHeader, load: `WINMM.dll`!waveInReset, load: `WINMM.dll`!waveInStart, load: `WINMM.dll`!waveInStop, load: `WINMM.dll`!waveInUnprepareHeader, load: `WINMM.dll`!waveOutClose, load: `WINMM.dll`!waveOutGetDevCapsW, load: `WINMM.dll`!waveOutGetNumDevs, load: `WINMM.dll`!waveOutOpen, load: `WINMM.dll`!waveOutPrepareHeader, load: `WINMM.dll`!waveOutUnprepareHeader, load: `WINMM.dll`!waveOutWrite, load: `d2d1.dll`!D2D1CreateFactory, load: `ntdll.dll`!NtCreateNamedPipeFile, load: `ntdll.dll`!NtReadFile, load: `ntdll.dll`!NtSetInformationFile, load: `ntdll.dll`!NtWriteFile

## ErsatzTV-Legacy-v26.15.0-win7-x64\libSkiaSharp.dll
- delay: missing DLL on Win7? `d3d12.dll`!D3D12SerializeRootSignature
