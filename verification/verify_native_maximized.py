"""Launch only the test executable on an unshown Windows desktop; inspect state.

Never switches desktops, sends user input, or opens a window on the user's active
desktop. The process starts normally so maximization must come from the app.
"""
import ctypes as C
from ctypes import wintypes as W
import hashlib
import json
import os
from pathlib import Path
import subprocess
import time

ROOT = Path(os.environ.get("CHESS_TEST_APP_ROOT", Path(__file__).resolve().parents[1])).resolve()
REPORT_FOLDER = Path(__file__).resolve().parent
EXE = ROOT / "The Ascension Advanced Chess.exe"
user32 = C.WinDLL("user32",use_last_error=True)
kernel32 = C.WinDLL("kernel32",use_last_error=True)

class STARTUPINFO(C.Structure):
    _fields_=[("cb",W.DWORD),("lpReserved",W.LPWSTR),("lpDesktop",W.LPWSTR),("lpTitle",W.LPWSTR),
              ("dwX",W.DWORD),("dwY",W.DWORD),("dwXSize",W.DWORD),("dwYSize",W.DWORD),
              ("dwXCountChars",W.DWORD),("dwYCountChars",W.DWORD),("dwFillAttribute",W.DWORD),
              ("dwFlags",W.DWORD),("wShowWindow",W.WORD),("cbReserved2",W.WORD),
              ("lpReserved2",C.POINTER(C.c_ubyte)),("hStdInput",W.HANDLE),("hStdOutput",W.HANDLE),("hStdError",W.HANDLE)]
class PROCESSINFO(C.Structure):
    _fields_=[("hProcess",W.HANDLE),("hThread",W.HANDLE),("dwProcessId",W.DWORD),("dwThreadId",W.DWORD)]
class WINDOWPLACEMENT(C.Structure):
    _fields_=[("length",W.UINT),("flags",W.UINT),("showCmd",W.UINT),
              ("ptMinPosition",W.POINT),("ptMaxPosition",W.POINT),("rcNormalPosition",W.RECT)]
class PROCESSENTRY32(C.Structure):
    _fields_=[("dwSize",W.DWORD),("cntUsage",W.DWORD),("th32ProcessID",W.DWORD),
              ("th32DefaultHeapID",C.c_size_t),("th32ModuleID",W.DWORD),
              ("cntThreads",W.DWORD),("th32ParentProcessID",W.DWORD),
              ("pcPriClassBase",W.LONG),("dwFlags",W.DWORD),("szExeFile",W.WCHAR*260)]

user32.CreateDesktopW.argtypes=[W.LPCWSTR,W.LPCWSTR,C.c_void_p,W.DWORD,W.DWORD,C.c_void_p]
user32.CreateDesktopW.restype=W.HANDLE
user32.CloseDesktop.argtypes=[W.HANDLE]
ENUMPROC=C.WINFUNCTYPE(W.BOOL,W.HWND,W.LPARAM)
user32.EnumDesktopWindows.argtypes=[W.HANDLE,ENUMPROC,W.LPARAM]
user32.GetWindowTextW.argtypes=[W.HWND,W.LPWSTR,C.c_int]
user32.GetWindowThreadProcessId.argtypes=[W.HWND,C.POINTER(W.DWORD)]
user32.GetWindowPlacement.argtypes=[W.HWND,C.POINTER(WINDOWPLACEMENT)]
user32.GetWindowRect.argtypes=[W.HWND,C.POINTER(W.RECT)]
user32.IsZoomed.argtypes=[W.HWND]
user32.IsWindowVisible.argtypes=[W.HWND]
user32.PostMessageW.argtypes=[W.HWND,W.UINT,W.WPARAM,W.LPARAM]
kernel32.CreateProcessW.argtypes=[W.LPCWSTR,W.LPWSTR,C.c_void_p,C.c_void_p,W.BOOL,W.DWORD,C.c_void_p,W.LPCWSTR,C.POINTER(STARTUPINFO),C.POINTER(PROCESSINFO)]
kernel32.OpenProcess.argtypes=[W.DWORD,W.BOOL,W.DWORD];kernel32.OpenProcess.restype=W.HANDLE
kernel32.QueryFullProcessImageNameW.argtypes=[W.HANDLE,W.DWORD,W.LPWSTR,C.POINTER(W.DWORD)]
kernel32.CloseHandle.argtypes=[W.HANDLE]
kernel32.WaitForSingleObject.argtypes=[W.HANDLE,W.DWORD]
kernel32.TerminateProcess.argtypes=[W.HANDLE,W.UINT]
kernel32.CreateToolhelp32Snapshot.argtypes=[W.DWORD,W.DWORD]
kernel32.CreateToolhelp32Snapshot.restype=W.HANDLE
kernel32.Process32FirstW.argtypes=[W.HANDLE,C.POINTER(PROCESSENTRY32)]
kernel32.Process32NextW.argtypes=[W.HANDLE,C.POINTER(PROCESSENTRY32)]

def engine_descendant(root_pid, expected):
    """Inspect only descendants of this verifier's owned launch."""
    snapshot=kernel32.CreateToolhelp32Snapshot(2,0)
    if snapshot==C.c_void_p(-1).value:raise C.WinError(C.get_last_error())
    rows=[]
    try:
        entry=PROCESSENTRY32();entry.dwSize=C.sizeof(entry)
        available=kernel32.Process32FirstW(snapshot,C.byref(entry))
        while available:
            rows.append((entry.th32ProcessID,entry.th32ParentProcessID))
            available=kernel32.Process32NextW(snapshot,C.byref(entry))
    finally:kernel32.CloseHandle(snapshot)
    descendants={root_pid}
    for _ in range(len(rows)):
        added={pid for pid,parent in rows if parent in descendants}
        if added.issubset(descendants):break
        descendants.update(added)
    for pid in descendants-{root_pid}:
        process=kernel32.OpenProcess(0x1000,False,pid)
        if not process:continue
        try:
            path=C.create_unicode_buffer(32768);length=W.DWORD(len(path))
            if kernel32.QueryFullProcessImageNameW(process,0,path,C.byref(length)) and Path(path.value).resolve()==expected:
                return pid
        finally:kernel32.CloseHandle(process)
    return None

name="AdvancedChessVerify-"+str(os.getpid())
desktop=user32.CreateDesktopW(name,None,None,0,0x00C3,None)
if not desktop:
    raise C.WinError(C.get_last_error())
pi=PROCESSINFO();started=False;owned=[]
try:
    env=dict(os.environ)
    env["SDL_VIDEODRIVER"]="windows"
    env["SDL_AUDIODRIVER"]="dummy"
    env["PYGAME_HIDE_SUPPORT_PROMPT"]="1"
    block=C.create_unicode_buffer("\0".join(k+"="+v for k,v in sorted(env.items(),key=lambda item:item[0].upper()))+"\0\0")
    si=STARTUPINFO();si.cb=C.sizeof(si);si.lpDesktop="WinSta0\\"+name
    si.dwFlags=1;si.wShowWindow=1  # Start normal; app must maximize itself.
    command=C.create_unicode_buffer(subprocess.list2cmdline([str(EXE)]))
    if not kernel32.CreateProcessW(str(EXE),command,None,None,False,0x400,block,str(ROOT),C.byref(si),C.byref(pi)):
        raise C.WinError(C.get_last_error())
    started=True

    @ENUMPROC
    def collect(hwnd,_):
        title=C.create_unicode_buffer(256);user32.GetWindowTextW(hwnd,title,256)
        if title.value!="The Ascension Advanced Chess v1.1.2":return True
        pid=W.DWORD();user32.GetWindowThreadProcessId(hwnd,C.byref(pid))
        process=kernel32.OpenProcess(0x1000,False,pid.value)
        if not process:return True
        try:
            path=C.create_unicode_buffer(32768);length=W.DWORD(len(path))
            if not kernel32.QueryFullProcessImageNameW(process,0,path,C.byref(length)):return True
            if Path(path.value).resolve()!=EXE.resolve():return True
        finally:kernel32.CloseHandle(process)
        if hwnd not in owned:owned.append(hwnd)
        return True

    until=time.monotonic()+20
    confirmed=None
    while time.monotonic()<until:
        user32.EnumDesktopWindows(desktop,collect,0)
        for hwnd in owned:
            placement=WINDOWPLACEMENT();placement.length=C.sizeof(placement)
            user32.GetWindowPlacement(hwnd,C.byref(placement))
            if user32.IsZoomed(hwnd) and placement.showCmd==3:
                rect=W.RECT();user32.GetWindowRect(hwnd,C.byref(rect))
                confirmed={"show_command":placement.showCmd,"is_zoomed":True,
                           "rectangle":[rect.left,rect.top,rect.right,rect.bottom]}
                break
        if confirmed:break
        time.sleep(.1)
    assert confirmed,"Application did not maximize its own window on the isolated desktop"
    settings_path=ROOT/"settings.json"
    settings=json.loads(settings_path.read_text(encoding="utf-8-sig")) if settings_path.exists() else {}
    engine_path=settings.get("engine_path")
    engine_pid=None
    if engine_path:
        deadline=time.monotonic()+20
        while time.monotonic()<deadline:
            selected_engine=Path(engine_path)
            if not selected_engine.is_absolute():
                selected_engine=ROOT/selected_engine
            engine_pid=engine_descendant(pi.dwProcessId,selected_engine.resolve())
            if engine_pid:break
            time.sleep(.1)
        assert engine_pid,"Normal application startup did not launch the saved engine"
    report={"application":"The Ascension Advanced Chess v1.1.2","status":"passed",**confirmed,
            "exe_sha256":hashlib.sha256(EXE.read_bytes()).hexdigest().upper(),
            "test_desktop":name,"desktop_switched":False,"user_desktop_window_created":False,
            "desktop_input":False,"initial_show_command":1,
            "saved_elo":settings.get("elo"),"engine_path":engine_path,
            "saved_engine_launched":bool(engine_pid) if engine_path else None}
    (REPORT_FOLDER/"native-maximized.json").write_text(json.dumps(report,indent=2),encoding="utf-8")
    print(json.dumps(report,indent=2),flush=True)
finally:
    for hwnd in owned:user32.PostMessageW(hwnd,0x10,0,0)  # Close only owned test windows.
    if started:
        if kernel32.WaitForSingleObject(pi.hProcess,8000)==258:
            kernel32.TerminateProcess(pi.hProcess,1)
            kernel32.WaitForSingleObject(pi.hProcess,3000)
        kernel32.CloseHandle(pi.hThread);kernel32.CloseHandle(pi.hProcess)
    user32.CloseDesktop(desktop)
