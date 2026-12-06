/*
 * w7diag.exe - shows why a program crashes while Windows loads it.
 *
 *   w7diag.exe ffprobe.exe -version > w7diag.txt
 *
 * Runs the program under a minimal debugger with the Windows loader's own trace
 * ("loader snaps") turned on, and prints every DLL it loads, the last loader
 * messages, and for a crash: the exception, the module and offset it happened
 * in, the registers and the module+offset of return addresses on the stack.
 */
#define WIN32_LEAN_AND_MEAN
#define _WIN32_WINNT 0x0601
#include <windows.h>
#include <stdio.h>
#include <string.h>
#include <wchar.h>

typedef struct {
    ULONG_PTR base;
    DWORD size;
    wchar_t name[MAX_PATH];
} module_t;

static module_t g_mods[1024];
static int g_nmods;
static HANDLE g_process;

typedef struct {
    DWORD id;
    HANDLE handle;
} thread_t;
static thread_t g_threads[512];
static int g_nthreads;

#define RING 300
static char g_ring[RING][256];
static int g_ring_next, g_ring_count;

static void ring_add(const char *s)
{
    size_t n = strlen(s);
    while (n && (s[n - 1] == '\n' || s[n - 1] == '\r'))
        n--;
    if (n >= sizeof g_ring[0])
        n = sizeof g_ring[0] - 1;
    memcpy(g_ring[g_ring_next], s, n);
    g_ring[g_ring_next][n] = 0;
    g_ring_next = (g_ring_next + 1) % RING;
    if (g_ring_count < RING)
        g_ring_count++;
}

static void ring_print(void)
{
    int i, start = (g_ring_next - g_ring_count + RING) % RING;
    printf("\n--- last %d loader/debug messages ---\n", g_ring_count);
    for (i = 0; i < g_ring_count; i++)
        printf("%s\n", g_ring[(start + i) % RING]);
}

static const wchar_t *short_name(const wchar_t *path)
{
    const wchar_t *s = wcsrchr(path, L'\\');
    return s ? s + 1 : path;
}

static DWORD image_size(ULONG_PTR base)
{
    IMAGE_DOS_HEADER dos;
    IMAGE_NT_HEADERS64 nt;
    SIZE_T got;
    if (!ReadProcessMemory(g_process, (LPCVOID)base, &dos, sizeof dos, &got) || dos.e_magic != IMAGE_DOS_SIGNATURE)
        return 0;
    if (!ReadProcessMemory(g_process, (LPCVOID)(base + dos.e_lfanew), &nt, sizeof nt, &got))
        return 0;
    return nt.OptionalHeader.SizeOfImage;
}

static void add_module(HANDLE file, ULONG_PTR base)
{
    module_t *m;
    if (g_nmods >= (int)(sizeof g_mods / sizeof g_mods[0]))
        return;
    m = &g_mods[g_nmods++];
    m->base = base;
    m->size = image_size(base);
    m->name[0] = 0;
    if (file) {
        DWORD n = GetFinalPathNameByHandleW(file, m->name, MAX_PATH, 0);
        if (n == 0 || n >= MAX_PATH)
            wcscpy(m->name, L"?");
        CloseHandle(file);
    }
    printf("load   %016llx %8lx %ls\n", (unsigned long long)base, m->size, m->name);
}

static const module_t *find_module(ULONG_PTR addr)
{
    int i;
    for (i = 0; i < g_nmods; i++)
        if (addr >= g_mods[i].base && addr < g_mods[i].base + g_mods[i].size)
            return &g_mods[i];
    return NULL;
}

static void print_addr(const char *label, ULONG_PTR addr)
{
    const module_t *m = find_module(addr);
    if (m)
        printf("%s %016llx = %ls+0x%llx\n", label, (unsigned long long)addr, short_name(m->name),
               (unsigned long long)(addr - m->base));
    else
        printf("%s %016llx (not in a loaded module)\n", label, (unsigned long long)addr);
}

static HANDLE thread_handle(DWORD id)
{
    int i;
    for (i = 0; i < g_nthreads; i++)
        if (g_threads[i].id == id)
            return g_threads[i].handle;
    return NULL;
}

static void add_thread(DWORD id, HANDLE h)
{
    if (g_nthreads < (int)(sizeof g_threads / sizeof g_threads[0])) {
        g_threads[g_nthreads].id = id;
        g_threads[g_nthreads].handle = h;
        g_nthreads++;
    }
}

static void dump_crash(DWORD tid, const EXCEPTION_RECORD *er)
{
    HANDLE th = thread_handle(tid);
    CONTEXT ctx;
    ULONG_PTR stack[256];
    SIZE_T got = 0;
    BYTE code[16];
    int i, shown = 0;

    printf("\n=== crash: exception 0x%08lx in thread %lu ===\n", er->ExceptionCode, tid);
    print_addr("at    ", (ULONG_PTR)er->ExceptionAddress);
    if (er->ExceptionCode == EXCEPTION_ACCESS_VIOLATION && er->NumberParameters >= 2)
        printf("%s address %016llx\n",
               er->ExceptionInformation[0] == 0 ? "reading" : er->ExceptionInformation[0] == 1 ? "writing" : "executing",
               (unsigned long long)er->ExceptionInformation[1]);
    if (ReadProcessMemory(g_process, er->ExceptionAddress, code, sizeof code, &got)) {
        printf("code bytes:");
        for (i = 0; i < (int)got; i++)
            printf(" %02x", code[i]);
        printf("\n");
    }
    if (!th)
        return;
    memset(&ctx, 0, sizeof ctx);
    ctx.ContextFlags = CONTEXT_FULL;
    if (!GetThreadContext(th, &ctx))
        return;
    printf("rax=%016llx rbx=%016llx rcx=%016llx rdx=%016llx\n", ctx.Rax, ctx.Rbx, ctx.Rcx, ctx.Rdx);
    printf("rsi=%016llx rdi=%016llx rbp=%016llx rsp=%016llx\n", ctx.Rsi, ctx.Rdi, ctx.Rbp, ctx.Rsp);
    printf("r8 =%016llx r9 =%016llx r10=%016llx r11=%016llx\n", ctx.R8, ctx.R9, ctx.R10, ctx.R11);
    printf("r12=%016llx r13=%016llx r14=%016llx r15=%016llx\n", ctx.R12, ctx.R13, ctx.R14, ctx.R15);
    print_addr("rip   ", ctx.Rip);
    printf("possible return addresses on the stack:\n");
    if (ReadProcessMemory(g_process, (LPCVOID)ctx.Rsp, stack, sizeof stack, &got)) {
        for (i = 0; i < (int)(got / sizeof stack[0]) && shown < 40; i++) {
            if (find_module(stack[i])) {
                char label[32];
                sprintf(label, "  [rsp+%03x]", i * 8);
                print_addr(label, stack[i]);
                shown++;
            }
        }
    }
}

/* turn on loader snaps (FLG_SHOW_LDR_SNAPS) in the child's PEB before its loader runs */
static void enable_loader_snaps(HANDLE process)
{
    typedef LONG(NTAPI * PFN_NtQIP)(HANDLE, int, PVOID, ULONG, PULONG);
    struct { PVOID r1; PVOID peb; ULONG_PTR r2[4]; } pbi;
    PFN_NtQIP qip = (PFN_NtQIP)GetProcAddress(GetModuleHandleW(L"ntdll.dll"), "NtQueryInformationProcess");
    DWORD flags;
    SIZE_T got;
    if (!qip || qip(process, 0, &pbi, sizeof pbi, NULL) != 0)
        return;
    if (ReadProcessMemory(process, (BYTE *)pbi.peb + 0xBC, &flags, sizeof flags, &got)) {
        flags |= 0x2;
        if (WriteProcessMemory(process, (BYTE *)pbi.peb + 0xBC, &flags, sizeof flags, &got))
            printf("loader snaps enabled\n");
    }
}

int wmain(int argc, wchar_t **argv)
{
    STARTUPINFOW si;
    PROCESS_INFORMATION pi;
    wchar_t cmd[8192];
    DEBUG_EVENT ev;
    int i, done = 0, crashed = 0;
    DWORD exit_code = 0;

    if (argc < 2) {
        fwprintf(stderr, L"usage: w7diag.exe <program.exe> [arguments] > w7diag.txt\n");
        return 2;
    }
    cmd[0] = 0;
    for (i = 1; i < argc; i++) {
        if (i > 1)
            wcscat(cmd, L" ");
        wcscat(cmd, L"\"");
        wcsncat(cmd, argv[i], 8000 - wcslen(cmd));
        wcscat(cmd, L"\"");
    }
    {
        OSVERSIONINFOW v;
        memset(&v, 0, sizeof v);
        v.dwOSVersionInfoSize = sizeof v;
#pragma warning(suppress : 4996)
        GetVersionExW(&v);
        printf("w7diag on Windows %lu.%lu build %lu %ls\ncommand: %ls\n", v.dwMajorVersion, v.dwMinorVersion,
               v.dwBuildNumber, v.szCSDVersion, cmd);
    }

    memset(&si, 0, sizeof si);
    si.cb = sizeof si;
    if (!CreateProcessW(NULL, cmd, NULL, NULL, FALSE, DEBUG_ONLY_THIS_PROCESS, NULL, NULL, &si, &pi)) {
        printf("CreateProcess failed: error %lu\n", GetLastError());
        return 1;
    }
    g_process = pi.hProcess;

    while (!done && WaitForDebugEvent(&ev, 60000)) {
        DWORD status = DBG_CONTINUE;
        switch (ev.dwDebugEventCode) {
        case CREATE_PROCESS_DEBUG_EVENT:
            enable_loader_snaps(ev.u.CreateProcessInfo.hProcess);
            add_thread(ev.dwThreadId, ev.u.CreateProcessInfo.hThread);
            add_module(ev.u.CreateProcessInfo.hFile, (ULONG_PTR)ev.u.CreateProcessInfo.lpBaseOfImage);
            break;
        case CREATE_THREAD_DEBUG_EVENT:
            add_thread(ev.dwThreadId, ev.u.CreateThread.hThread);
            break;
        case LOAD_DLL_DEBUG_EVENT:
            add_module(ev.u.LoadDll.hFile, (ULONG_PTR)ev.u.LoadDll.lpBaseOfDll);
            break;
        case OUTPUT_DEBUG_STRING_EVENT: {
            char buf[512];
            SIZE_T got = 0;
            WORD len = ev.u.DebugString.nDebugStringLength;
            if (len > sizeof buf / 2 - 1)
                len = sizeof buf / 2 - 1;
            if (ev.u.DebugString.fUnicode) {
                wchar_t wbuf[256];
                ReadProcessMemory(g_process, ev.u.DebugString.lpDebugStringData, wbuf, len * 2, &got);
                wbuf[got / 2 < 255 ? got / 2 : 255] = 0;
                WideCharToMultiByte(CP_UTF8, 0, wbuf, -1, buf, sizeof buf, NULL, NULL);
            } else {
                ReadProcessMemory(g_process, ev.u.DebugString.lpDebugStringData, buf, len, &got);
                buf[got] = 0;
            }
            ring_add(buf);
            break;
        }
        case EXCEPTION_DEBUG_EVENT: {
            const EXCEPTION_RECORD *er = &ev.u.Exception.ExceptionRecord;
            if (er->ExceptionCode == EXCEPTION_BREAKPOINT || er->ExceptionCode == 0x4000001F /* wow64 bp */) {
                status = DBG_CONTINUE;
            } else if (ev.u.Exception.dwFirstChance) {
                char line[160];
                sprintf(line, "first-chance exception 0x%08lx at %p", er->ExceptionCode, er->ExceptionAddress);
                ring_add(line);
                if (er->ExceptionCode == EXCEPTION_ACCESS_VIOLATION && !crashed) {
                    /* the loader may swallow it; record the first one in full */
                    dump_crash(ev.dwThreadId, er);
                    crashed = 1;
                }
                status = DBG_EXCEPTION_NOT_HANDLED;
            } else {
                printf("\n(second chance - not handled by the program)\n");
                dump_crash(ev.dwThreadId, er);
                crashed = 1;
                status = DBG_EXCEPTION_NOT_HANDLED;
            }
            break;
        }
        case EXIT_PROCESS_DEBUG_EVENT:
            exit_code = ev.u.ExitProcess.dwExitCode;
            done = 1;
            break;
        default:
            break;
        }
        ContinueDebugEvent(ev.dwProcessId, ev.dwThreadId, status);
    }
    if (!done) {
        printf("\nprogram still running after 60 s without debug events; stopping it\n");
        TerminateProcess(pi.hProcess, 1);
    }
    ring_print();
    printf("\nexit code %ld (0x%08lx)\n", (long)exit_code, exit_code);
    return crashed ? 1 : 0;
}
