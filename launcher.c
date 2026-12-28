#include <windows.h>
#include <wchar.h>

int WINAPI wWinMain(HINSTANCE instance,HINSTANCE prev,PWSTR args,int show){
    wchar_t dir[32768],cmd[32768];
    DWORD n=GetModuleFileNameW(NULL,dir,32768);
    if(!n || n>=32000) return 2;
    *wcsrchr(dir,L'\\')=0;
    BOOL test=wcscmp(args,L"--self-test")==0;
    swprintf(cmd,32768,L"\"%ls\\runtime\\pythonw.exe\" -I -S -B -c \"import sys;sys.path.insert(0,'.');import %ls;%ls\"",
             dir,test?L"smoke":L"dashboard",test?L"smoke.check()":L"dashboard.gui()");
    STARTUPINFOW si={0};
    si.cb=sizeof(si);
    PROCESS_INFORMATION pi={0};
    if(!CreateProcessW(NULL,cmd,NULL,NULL,FALSE,0,NULL,dir,&si,&pi)){
        MessageBoxW(NULL,L"Extract the entire ZIP, including the runtime folder.",L"FileGuard",MB_ICONERROR);
        return 1;
    }
    WaitForSingleObject(pi.hProcess,INFINITE);
    DWORD code=1;
    GetExitCodeProcess(pi.hProcess,&code);
    CloseHandle(pi.hThread);
    CloseHandle(pi.hProcess);
    if(code && !test) MessageBoxW(NULL,L"Startup failed. Check the runtime folder and extract the release again.",L"FileGuard",MB_ICONERROR);
    return code;
}
