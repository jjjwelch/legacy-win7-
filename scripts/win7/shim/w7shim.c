/*
 * w7shim.dll - Windows 8+ functions for Windows 7, for binaries that import them.
 *
 * patch-imports.py renames a binary's import of kernel32.dll,
 * api-ms-win-core-synch-l1-2-0.dll or bcryptprimitives.dll to w7shim.dll when the
 * binary needs a function Windows 7 lacks. Every other function of those DLLs
 * is a forwarder in the generated w7shim.def, so it still comes from Windows.
 *
 * Each function below uses the real Windows function when it exists (Windows 8
 * and later) and a Windows 7 implementation otherwise.
 */
#define WIN32_LEAN_AND_MEAN
#define _WIN32_WINNT 0x0601
#include <windows.h>
#include <string.h>

typedef BOOL(WINAPI *PFN_WaitOnAddress)(volatile VOID *, PVOID, SIZE_T, DWORD);
typedef VOID(WINAPI *PFN_WakeByAddress)(PVOID);
typedef VOID(WINAPI *PFN_GetSystemTimePrecise)(LPFILETIME);
typedef BOOL(WINAPI *PFN_ProcessPrng)(PBYTE, SIZE_T);
typedef BOOLEAN(WINAPI *PFN_RtlGenRandom)(PVOID, ULONG);

static PFN_WaitOnAddress real_WaitOnAddress;
static PFN_WakeByAddress real_WakeByAddressSingle;
static PFN_WakeByAddress real_WakeByAddressAll;
static PFN_GetSystemTimePrecise real_GetSystemTimePreciseAsFileTime;
static PFN_ProcessPrng real_ProcessPrng;
static PFN_RtlGenRandom fallback_RtlGenRandom;

static INIT_ONCE g_init = INIT_ONCE_STATIC_INIT;

/* Windows 7 WaitOnAddress: a fixed table of buckets, each an SRW lock and a
 * condition variable. A waiter compares the value under the bucket lock and
 * sleeps on the condition variable, which releases the lock atomically; a waker
 * takes the same lock, so it cannot slip in between. Wakes are broadcasts, which
 * WaitOnAddress allows (callers must re-check the value after every return). */
#define BUCKETS 256
typedef struct {
    SRWLOCK lock;
    CONDITION_VARIABLE cv;
    char pad[64 - 2 * sizeof(void *)];
} bucket_t;
static bucket_t g_buckets[BUCKETS];

static bucket_t *bucket_for(volatile void *address)
{
    ULONG_PTR a = (ULONG_PTR)address;
    a ^= a >> 17;
    a *= (ULONG_PTR)0x9E3779B97F4A7C15ull;
    return &g_buckets[(a >> 24) % BUCKETS];
}

static BOOL CALLBACK init_once(PINIT_ONCE once, PVOID param, PVOID *ctx)
{
    HMODULE kernelbase = GetModuleHandleW(L"kernelbase.dll");
    HMODULE kernel32 = GetModuleHandleW(L"kernel32.dll");
    HMODULE prims;
    int i;
    (void)once; (void)param; (void)ctx;

    for (i = 0; i < BUCKETS; i++) {
        InitializeSRWLock(&g_buckets[i].lock);
        InitializeConditionVariable(&g_buckets[i].cv);
    }

    /* lets CI exercise the Windows 7 code paths on a newer Windows */
    if (GetEnvironmentVariableW(L"W7SHIM_FORCE_FALLBACK", NULL, 0) > 0) {
        HMODULE advapi = LoadLibraryExW(L"advapi32.dll", NULL, 0);
        if (advapi)
            fallback_RtlGenRandom = (PFN_RtlGenRandom)GetProcAddress(advapi, "SystemFunction036");
        return TRUE;
    }

    if (kernelbase) {
        real_WaitOnAddress = (PFN_WaitOnAddress)GetProcAddress(kernelbase, "WaitOnAddress");
        real_WakeByAddressSingle = (PFN_WakeByAddress)GetProcAddress(kernelbase, "WakeByAddressSingle");
        real_WakeByAddressAll = (PFN_WakeByAddress)GetProcAddress(kernelbase, "WakeByAddressAll");
    }
    if (!real_WaitOnAddress || !real_WakeByAddressSingle || !real_WakeByAddressAll) {
        real_WaitOnAddress = NULL;
        real_WakeByAddressSingle = NULL;
        real_WakeByAddressAll = NULL;
    }
    if (kernel32)
        real_GetSystemTimePreciseAsFileTime =
            (PFN_GetSystemTimePrecise)GetProcAddress(kernel32, "GetSystemTimePreciseAsFileTime");

    prims = LoadLibraryExW(L"bcryptprimitives.dll", NULL, 0);
    if (prims)
        real_ProcessPrng = (PFN_ProcessPrng)GetProcAddress(prims, "ProcessPrng");
    if (!real_ProcessPrng) {
        HMODULE advapi = LoadLibraryExW(L"advapi32.dll", NULL, 0);
        if (advapi)
            fallback_RtlGenRandom = (PFN_RtlGenRandom)GetProcAddress(advapi, "SystemFunction036");
    }
    return TRUE;
}

static void init(void)
{
    InitOnceExecuteOnce(&g_init, init_once, NULL, NULL);
}

static BOOL values_equal(volatile VOID *address, PVOID compare, SIZE_T size)
{
    switch (size) {
    case 1: return *(volatile BYTE *)address == *(BYTE *)compare;
    case 2: return *(volatile WORD *)address == *(WORD *)compare;
    case 4: return *(volatile DWORD *)address == *(DWORD *)compare;
    case 8: return *(volatile DWORD64 *)address == *(DWORD64 *)compare;
    default: return FALSE;
    }
}

BOOL WINAPI shim_WaitOnAddress(volatile VOID *address, PVOID compare, SIZE_T size, DWORD ms)
{
    bucket_t *b;
    BOOL ok = TRUE;
    init();
    if (real_WaitOnAddress)
        return real_WaitOnAddress(address, compare, size, ms);
    if (size != 1 && size != 2 && size != 4 && size != 8) {
        SetLastError(ERROR_INVALID_PARAMETER);
        return FALSE;
    }
    b = bucket_for(address);
    AcquireSRWLockExclusive(&b->lock);
    if (values_equal(address, compare, size)) {
        if (!SleepConditionVariableSRW(&b->cv, &b->lock, ms, 0)) {
            ok = FALSE; /* GetLastError() is ERROR_TIMEOUT, as WaitOnAddress reports */
        }
    }
    ReleaseSRWLockExclusive(&b->lock);
    return ok;
}

VOID WINAPI shim_WakeByAddressSingle(PVOID address)
{
    bucket_t *b;
    init();
    if (real_WakeByAddressSingle) {
        real_WakeByAddressSingle(address);
        return;
    }
    b = bucket_for(address);
    AcquireSRWLockExclusive(&b->lock);
    ReleaseSRWLockExclusive(&b->lock);
    WakeAllConditionVariable(&b->cv);
}

VOID WINAPI shim_WakeByAddressAll(PVOID address)
{
    bucket_t *b;
    init();
    if (real_WakeByAddressAll) {
        real_WakeByAddressAll(address);
        return;
    }
    b = bucket_for(address);
    AcquireSRWLockExclusive(&b->lock);
    ReleaseSRWLockExclusive(&b->lock);
    WakeAllConditionVariable(&b->cv);
}

VOID WINAPI shim_GetSystemTimePreciseAsFileTime(LPFILETIME ft)
{
    init();
    if (real_GetSystemTimePreciseAsFileTime)
        real_GetSystemTimePreciseAsFileTime(ft);
    else
        GetSystemTimeAsFileTime(ft);
}

BOOL WINAPI shim_ProcessPrng(PBYTE data, SIZE_T size)
{
    init();
    if (real_ProcessPrng)
        return real_ProcessPrng(data, size);
    if (!fallback_RtlGenRandom)
        return FALSE;
    while (size > 0) {
        ULONG chunk = size > 0x10000000 ? 0x10000000 : (ULONG)size;
        if (!fallback_RtlGenRandom(data, chunk))
            return FALSE; /* ProcessPrng never fails; callers treat FALSE as fatal */
        data += chunk;
        size -= chunk;
    }
    return TRUE;
}

BOOL WINAPI DllMain(HINSTANCE instance, DWORD reason, LPVOID reserved)
{
    (void)reserved;
    if (reason == DLL_PROCESS_ATTACH)
        DisableThreadLibraryCalls(instance);
    return TRUE;
}
