#include <windows.h>
#include <shellapi.h>
#include <filesystem>
#include <string>

namespace {
namespace fs = std::filesystem;
constexpr auto runtimePage = L"https://dotnet.microsoft.com/en-us/download/dotnet/10.0";

bool hasFramework(const fs::path& root, const wchar_t* framework, const wchar_t* assembly) {
    std::error_code error;
    for (fs::directory_iterator item(root / L"shared" / framework, error), end;
         !error && item != end; item.increment(error)) {
        const auto version = item->path().filename().wstring();
        if (version.compare(0, 5, L"10.0.") == 0 && version.size() > 5
            && version.find_first_not_of(L"0123456789", 5) == std::wstring::npos
            && fs::is_regular_file(item->path() / assembly, error)) return true;
        error.clear();
    }
    return false;
}

bool hasDesktopRuntime() {
    wchar_t path[MAX_PATH]{};
    DWORD size = sizeof(path);
    auto key = L"SOFTWARE\\dotnet\\Setup\\InstalledVersions\\x64";
    if (RegGetValueW(HKEY_LOCAL_MACHINE, key, L"InstallLocation", RRF_RT_REG_SZ,
                     nullptr, path, &size) != ERROR_SUCCESS) {
        const auto length = GetEnvironmentVariableW(L"ProgramFiles", path, MAX_PATH);
        if (!length || length >= MAX_PATH) return false;
        return hasFramework(fs::path(path) / L"dotnet", L"Microsoft.WindowsDesktop.App", L"PresentationFramework.dll")
            && hasFramework(fs::path(path) / L"dotnet", L"Microsoft.NETCore.App", L"System.Runtime.dll");
    }
    return hasFramework(path, L"Microsoft.WindowsDesktop.App", L"PresentationFramework.dll")
        && hasFramework(path, L"Microsoft.NETCore.App", L"System.Runtime.dll");
}

struct TemporaryPayload {
    wchar_t path[MAX_PATH]{};
    ~TemporaryPayload() { if (path[0]) DeleteFileW(path); }
};

DWORD launchPayload(HINSTANCE instance, bool selfTest) {
    const auto resource = FindResourceW(instance, MAKEINTRESOURCEW(101), RT_RCDATA);
    if (!resource) return 1;
    const auto size = SizeofResource(instance, resource);
    const auto bytes = LockResource(LoadResource(instance, resource));
    if (!bytes || !size) return 1;

    wchar_t directory[MAX_PATH];
    const auto length = GetTempPathW(MAX_PATH, directory);
    TemporaryPayload payload;
    if (!length || length >= MAX_PATH || !GetTempFileNameW(directory, L"mwd", 0, payload.path)) return 1;
    const auto file = CreateFileW(payload.path, GENERIC_WRITE, 0, nullptr, TRUNCATE_EXISTING,
                                  FILE_ATTRIBUTE_NORMAL | FILE_FLAG_OPEN_REPARSE_POINT, nullptr);
    if (file == INVALID_HANDLE_VALUE) return 1;
    DWORD written = 0;
    const auto output = WriteFile(file, bytes, size, &written, nullptr);
    CloseHandle(file);
    if (!output || written != size) return 1;

    auto command = L"\"" + std::wstring(payload.path) + (selfTest ? L"\" --self-test" : L"\" --install");
    STARTUPINFOW startup{};
    startup.cb = sizeof(startup);
    PROCESS_INFORMATION process{};
    if (!CreateProcessW(payload.path, command.data(), nullptr, nullptr, FALSE, 0,
                        nullptr, nullptr, &startup, &process)) return 1;
    CloseHandle(process.hThread);
    WaitForSingleObject(process.hProcess, INFINITE);
    DWORD result = 1;
    GetExitCodeProcess(process.hProcess, &result);
    CloseHandle(process.hProcess);
    return result;
}
}

int WINAPI wWinMain(HINSTANCE instance, HINSTANCE, PWSTR arguments, int) {
    const bool selfTest = std::wstring(arguments) == L"--self-test";
    try {
        if (!hasDesktopRuntime()) {
            if (selfTest) return 2;
            const auto open = reinterpret_cast<INT_PTR>(
                ShellExecuteW(nullptr, L"open", runtimePage, nullptr, nullptr, SW_SHOWNORMAL)) > 32;
            MessageBoxW(nullptr, open
                ? L"Install the .NET 10 Desktop Runtime for Windows x64 from the Microsoft page that opened, then run this installer again."
                : L"Install the .NET 10 Desktop Runtime for Windows x64 from https://dotnet.microsoft.com/en-us/download/dotnet/10.0, then run this installer again.",
                L"Media Wall Display setup", MB_OK | MB_ICONINFORMATION);
            return 2;
        }
        const auto result = launchPayload(instance, selfTest);
        if (!result || selfTest) return static_cast<int>(result);
    } catch (const std::exception&) {
        if (selfTest) return 1;
    }
    MessageBoxW(nullptr, L"Media Wall Display setup could not start.", L"Media Wall Display setup", MB_OK | MB_ICONERROR);
    return 1;
}
