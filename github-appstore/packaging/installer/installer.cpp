// GitHub App Store 自研安装器（Win32 + GDI+，自绘分层窗口）
#ifndef _WIN32_WINNT
#define _WIN32_WINNT 0x0600
#endif
#define UNICODE
#define _UNICODE
#define WIN32_LEAN_AND_MEAN
#include <winsock2.h>
#include <windows.h>
#include <winuser.h>
#include <windowsx.h>
#include <shellapi.h>
#include <shlobj.h>
#include <shlwapi.h>
#include <objbase.h>
#include <gdiplus.h>

#ifndef USE_GDI_TEXT
#define USE_GDI_TEXT 1          // 1=直接用系统 GDI 画字（不依赖任何字体族对象，最稳）
#endif
#include <stdio.h>
#include <stdarg.h>
#include <stdlib.h>
#include <string>
#include <vector>

extern "C" {
#include "LzmaDec.h"
}
using namespace Gdiplus;

// ---------------------------------------------------------------- 尺寸 / 布局
static const int CARD_W = 640;
static const int CARD_H = 400;
static const int PAD    = 26;            // 阴影外扩
static const int WW     = CARD_W + PAD * 2;
static const int WH     = CARD_H + PAD * 2;

static int  g_scale100 = 100;            // DPI 缩放
static inline int S(int v) { return MulDiv(v, g_scale100, 100); }
static inline REAL SF(REAL v) { return v * g_scale100 / 100.0f; }

#ifndef APP_VERSION_W
#define APP_VERSION_W L"1.3.2"
#endif

#define WM_APP_PROGRESS (WM_APP + 1)
#define WM_APP_DONE     (WM_APP + 2)
#define WM_APP_FAIL     (WM_APP + 3)

enum { PAGE_WELCOME = 0, PAGE_INSTALLING, PAGE_DONE, PAGE_FAIL };
enum { HIT_NONE = 0, HIT_CLOSE, HIT_MIN, HIT_LANG, HIT_LANG0, HIT_LANG1,
       HIT_INSTALL, HIT_CHECK, HIT_RUN, HIT_QUIT, HIT_CARD };

struct Str {
    const wchar_t* setup;
    const wchar_t* name;
    const wchar_t* tagline;
    const wchar_t* install;
    const wchar_t* custom;
    const wchar_t* installing;
    const wchar_t* based;
    const wchar_t* done;
    const wchar_t* run;
    const wchar_t* close;
    const wchar_t* failed;
    const wchar_t* browse;
    const wchar_t* defaultHint;
};

static const Str STR[2] = {
    { L"GitHub App Store Setup", L"GitHub App Store", L"把 GitHub 变成应用商店",
      L"安装", L"自定义路径", L"正在安装", L"本程序基于 Python",
      L"安装完成，可以直接用了", L"打开 GitHub App Store", L"关闭",
      L"安装没成功", L"换个文件夹", L"默认装到当前用户目录，不需要管理员权限" },
    { L"GitHub App Store Setup", L"GitHub App Store", L"Turn GitHub into an app store",
      L"Install", L"Custom folder", L"Installing", L"Built on Python",
      L"Installed. Ready to use.", L"Open GitHub App Store", L"Close",
      L"Install failed", L"Choose folder", L"Installs per-user, no admin needed" }
};

struct App {
    int page = PAGE_WELCOME;
    int lang = 0;
    bool customPath = false;
    std::wstring dest;
    std::wstring appDefault;
    int percent = 0;
    int filesDone = 0;
    int filesTotal = 0;
    std::wstring err;
    int hover = HIT_NONE;
    bool langOpen = false;
    bool mouseDown = false;
    bool installStarted = false;
} gapp;

static void DBG(const wchar_t* fmt, ...) {
    wchar_t buf[1024];
    va_list ap; va_start(ap, fmt);
    _vsnwprintf(buf, 1000, fmt, ap);
    va_end(ap);
    char u8[4096];
    int n = WideCharToMultiByte(CP_UTF8, 0, buf, -1, u8, sizeof(u8), NULL, NULL);
    wchar_t path[MAX_PATH]; GetTempPathW(MAX_PATH, path);
    wcscat(path, L"ghas_installer.log");
    FILE* f = _wfopen(path, L"a");
    if (f) { if (n > 1) fwrite(u8, 1, n - 1, f); fputc('\n', f); fclose(f); }
}

static HWND g_hwnd = NULL;
static HDC  g_screenDC = NULL;

// ---------------------------------------------------------------- 小工具
static std::wstring Join(const std::wstring& a, const wchar_t* b) {
    std::wstring r = a;
    if (!r.empty() && r.back() != L'\\' && r.back() != L'/') r += L'\\';
    r += b;
    return r;
}

static bool DirExists(const std::wstring& p) {
    DWORD a = GetFileAttributesW(p.c_str());
    return a != INVALID_FILE_ATTRIBUTES && (a & FILE_ATTRIBUTE_DIRECTORY);
}

static bool FileExistsW(const std::wstring& p) {
    DWORD a = GetFileAttributesW(p.c_str());
    return a != INVALID_FILE_ATTRIBUTES && !(a & FILE_ATTRIBUTE_DIRECTORY);
}

static void EnsureDir(const std::wstring& path) {
    std::wstring cur;
    for (size_t i = 0; i < path.size(); ++i) {
        cur += path[i];
        if (path[i] == L'\\' || i + 1 == path.size()) {
            if (cur.size() > 3) CreateDirectoryW(cur.c_str(), NULL);
        }
    }
}

static void RemoveTree(const std::wstring& path) {
    if (path.empty()) return;
    std::wstring dbl = path + L'\0';           // SHFileOperation 需要双结束符
    SHFILEOPSTRUCTW op = {0};
    op.wFunc = FO_DELETE;
    op.pFrom = dbl.c_str();
    op.fFlags = FOF_NO_UI | FOF_NOCONFIRMATION | FOF_SILENT;
    SHFileOperationW(&op);
}

static std::wstring KnownFolder(int csidl) {
    wchar_t buf[MAX_PATH] = {0};
    if (SUCCEEDED(SHGetFolderPathW(NULL, csidl | CSIDL_FLAG_CREATE, NULL, 0, buf)))
        return buf;
    return L"";
}

static std::wstring KnownFolderId(REFKNOWNFOLDERID id) {
    PWSTR p = NULL;
    std::wstring r;
    if (SUCCEEDED(SHGetKnownFolderPath(id, 0, NULL, &p)) && p) {
        r = p;
        CoTaskMemFree(p);
    }
    return r;
}

static void TrimTrailingSlash(std::wstring& s) {
    while (s.size() > 3 && (s.back() == L'\\' || s.back() == L'/')) s.pop_back();
}

// ---------------------------------------------------------------- 资源
static const BYTE* g_pk = NULL;
static DWORD g_pkSize = 0;

static bool LoadPayload() {
    HRSRC r = FindResourceW(NULL, L"PAYLOAD", RT_RCDATA);
    if (!r) return false;
    HGLOBAL h = LoadResource(NULL, r);
    if (!h) return false;
    g_pk = (const BYTE*)LockResource(h);
    g_pkSize = SizeofResource(NULL, r);
    return g_pk && g_pkSize > 16;
}

static const void* ResData(const wchar_t* name, const wchar_t* type, DWORD* size) {
    HRSRC r = FindResourceW(NULL, name, type);
    if (!r) return NULL;
    HGLOBAL h = LoadResource(NULL, r);
    if (!h) return NULL;
    if (size) *size = SizeofResource(NULL, r);
    return LockResource(h);
}

// ---------------------------------------------------------------- pk 解包
struct PkEntry {
    std::wstring path;
    unsigned long long raw, comp;
    const BYTE* props;
    const BYTE* data;
};

static void* SzAlloc(ISzAllocPtr, size_t size) { return malloc(size); }
static void SzFree(ISzAllocPtr, void* addr) { free(addr); }
static const ISzAlloc g_alloc = { SzAlloc, SzFree };

static unsigned ReadU16(const BYTE* p) { return p[0] | (p[1] << 8); }
static unsigned long long ReadU64(const BYTE* p) {
    unsigned long long v = 0;
    for (int i = 7; i >= 0; --i) v = (v << 8) | p[i];
    return v;
}

static bool Utf8ToWide(const char* s, int len, std::wstring& out) {
    int n = MultiByteToWideChar(CP_UTF8, 0, s, len, NULL, 0);
    if (n <= 0) return false;
    out.assign(n, 0);
    MultiByteToWideChar(CP_UTF8, 0, s, len, &out[0], n);
    return true;
}

static std::vector<PkEntry> g_entries;

static bool ParsePayload() {
    if (g_pkSize < 13 || memcmp(g_pk, "GHASPK1\0", 8) != 0) return false;
    g_entries.clear();
    const BYTE* p = g_pk + 8;
    const BYTE* end = g_pk + g_pkSize;
    unsigned count = ReadU16(p); p += 4;   // u32 里低 16 位够用（<65535），另两位补读
    count = g_pk[8] | (g_pk[9] << 8) | (g_pk[10] << 16) | (g_pk[11] << 24);
    p = g_pk + 12;
    for (unsigned i = 0; i < count; ++i) {
        if (p + 2 > end) return false;
        unsigned plen = ReadU16(p); p += 2;
        if (p + plen + 18 > end) return false;
        std::string rel((const char*)p, plen); p += plen;
        PkEntry e;
        e.raw = ReadU64(p); p += 8;
        e.comp = ReadU64(p); p += 8;
        if (p + 5 > end) return false;
        e.props = p; p += 5;
        if (p + e.comp > end) return false;
        e.data = p; p += e.comp;
        std::wstring wrel;
        if (!Utf8ToWide(rel.c_str(), plen, wrel)) return false;
        for (auto& c : wrel) if (c == L'/') c = L'\\';
        if (wrel.find(L"..") != std::wstring::npos) return false;   // 防御
        e.path = wrel;
        g_entries.push_back(e);
    }
    return !g_entries.empty();
}

// ---------------------------------------------------------------- 安装动作
static bool WriteFromPayload(HWND hwnd, const std::wstring& dest, std::wstring& err) {
    gapp.filesTotal = (int)g_entries.size();
    int lastPct = -1;
    for (size_t i = 0; i < g_entries.size(); ++i) {
        const PkEntry& e = g_entries[i];
        std::wstring full = dest + L"\\" + e.path;
        size_t slash = full.find_last_of(L'\\');
        if (slash != std::wstring::npos && slash > dest.size())
            EnsureDir(full.substr(0, slash));

        std::vector<BYTE> out((size_t)e.raw + 16);
        SizeT dstLen = (SizeT)e.raw, srcLen = (SizeT)e.comp;
        if (e.raw > 0) {
            CLzmaDec dec;
            LzmaDec_Construct(&dec);
            if (LzmaDec_Allocate(&dec, e.props, 5, &g_alloc) != SZ_OK) {
                err = L"内存不足";
                return false;
            }
            LzmaDec_Init(&dec);
            ELzmaStatus st = LZMA_STATUS_NOT_FINISHED;
            SRes r = LzmaDec_DecodeToBuf(&dec, out.data(), &dstLen, e.data, &srcLen,
                                         LZMA_FINISH_END, &st);
            LzmaDec_Free(&dec, &g_alloc);
            if (r != SZ_OK || dstLen != (SizeT)e.raw) {
                err = L"解包失败：" + e.path;
                return false;
            }
        }
        HANDLE h = CreateFileW(full.c_str(), GENERIC_WRITE, 0, NULL, CREATE_ALWAYS,
                               FILE_ATTRIBUTE_NORMAL, NULL);
        if (h == INVALID_HANDLE_VALUE) {
            err = L"写文件失败：" + e.path;
            return false;
        }
        DWORD written = 0;
        if (e.raw > 0) WriteFile(h, out.data(), (DWORD)e.raw, &written, NULL);
        CloseHandle(h);
        gapp.filesDone = (int)i + 1;
        int pct = (int)((i + 1) * 100 / g_entries.size());
        if (pct != lastPct) {
            lastPct = pct;
            PostMessageW(hwnd, WM_APP_PROGRESS, (WPARAM)pct, (LPARAM)gapp.filesDone);
        }
    }
    return true;
}

static bool MakeShortcut(const std::wstring& lnk, const std::wstring& target,
                         const std::wstring& workdir, const wchar_t* desc) {
    IShellLinkW* sl = NULL;
    if (FAILED(CoCreateInstance(CLSID_ShellLink, NULL, CLSCTX_INPROC_SERVER,
                                IID_IShellLinkW, (void**)&sl)))
        return false;
    DBG(L"lnk: create ok");
    sl->SetPath(target.c_str());
    sl->SetWorkingDirectory(workdir.c_str());
    sl->SetIconLocation(target.c_str(), 0);
    if (desc) sl->SetDescription(desc);
    IPersistFile* pf = NULL;
    bool ok = false;
    if (SUCCEEDED(sl->QueryInterface(IID_IPersistFile, (void**)&pf))) {
        HRESULT hr = pf->Save(lnk.c_str(), TRUE);
        ok = SUCCEEDED(hr);
        DBG(L"lnk: save %s hr=%08lx path=%s", lnk.c_str(), (unsigned long)hr, lnk.c_str());
        pf->Release();
    }
    sl->Release();
    if (!ok) DBG(L"lnk: failed %s", lnk.c_str());
    return ok;
}

static void WriteUninstallEntry(const std::wstring& dest) {
    HKEY k = NULL;
    if (RegCreateKeyExW(HKEY_CURRENT_USER,
            L"Software\\Microsoft\\Windows\\CurrentVersion\\Uninstall\\GitHubAppStore",
            0, NULL, 0, KEY_WRITE, NULL, &k, NULL) != ERROR_SUCCESS)
        return;
    auto setSz = [&](const wchar_t* name, const std::wstring& v) {
        RegSetValueExW(k, name, 0, REG_SZ, (const BYTE*)v.c_str(),
                       (DWORD)((v.size() + 1) * sizeof(wchar_t)));
    };
    auto setDw = [&](const wchar_t* name, DWORD v) {
        RegSetValueExW(k, name, 0, REG_DWORD, (const BYTE*)&v, sizeof(v));
    };
    std::wstring uninst = Join(dest, L"uninstall.exe");
    setSz(L"DisplayName", L"GitHub App Store");
    setSz(L"DisplayVersion", APP_VERSION_W);
    setSz(L"Publisher", L"GitHub App Store");
    setSz(L"DisplayIcon", Join(dest, L"GitHubAppStore.exe"));
    setSz(L"InstallLocation", dest);
    setSz(L"UninstallString", L"\"" + uninst + L"\"");
    setDw(L"NoModify", 1);
    setDw(L"NoRepair", 1);
    RegCloseKey(k);
}

static DWORD WINAPI InstallThread(LPVOID param) {
    HWND hwnd = (HWND)param;
    std::wstring err;
    std::wstring dest = gapp.dest;
    DBG(L"dest=%s", dest.c_str());

    EnsureDir(dest);
    if (!DirExists(dest)) {
        err = L"建不了目标文件夹，换个路径试试。";
        PostMessageW(hwnd, WM_APP_FAIL, 0, (LPARAM)new std::wstring(err));
        return 0;
    }
    // 老版本残留（含 1.3.0 那个把文件铺在根目录的坑）先清掉
    RemoveTree(Join(dest, L"app"));
    RemoveTree(Join(dest, L"runtime"));
    RemoveTree(Join(dest, L"updater"));
    {
        WIN32_FIND_DATAW fd;
        HANDLE fh = FindFirstFileW(Join(dest, L"*").c_str(), &fd);
        if (fh != INVALID_HANDLE_VALUE) {
            do {
                if (fd.dwFileAttributes & FILE_ATTRIBUTE_DIRECTORY) continue;
                DeleteFileW(Join(dest, fd.cFileName).c_str());
            } while (FindNextFileW(fh, &fd));
            FindClose(fh);
        }
    }

    DBG(L"unpack start");
    if (!WriteFromPayload(hwnd, dest, err)) {
        PostMessageW(hwnd, WM_APP_FAIL, 0, (LPARAM)new std::wstring(err));
        return 0;
    }

    std::wstring exe = Join(dest, L"GitHubAppStore.exe");
    std::wstring desk = KnownFolderId(FOLDERID_Desktop);
    if (desk.empty()) desk = KnownFolder(CSIDL_DESKTOPDIRECTORY);
    DBG(L"desktop=%s", desk.c_str());
    if (!desk.empty())
        MakeShortcut(Join(desk, L"GitHub App Store.lnk"), exe, dest, L"GitHub App Store");
    std::wstring menu = KnownFolderId(FOLDERID_Programs);
    if (menu.empty()) menu = KnownFolder(CSIDL_PROGRAMS);
    DBG(L"programs=%s", menu.c_str());
    if (!menu.empty())
        MakeShortcut(Join(menu, L"GitHub App Store.lnk"), exe, dest, L"GitHub App Store");
    DBG(L"lnk done");
    WriteUninstallEntry(dest);
    DBG(L"registry done");

    PostMessageW(hwnd, WM_APP_DONE, 0, 0);
    return 0;
}

// ---------------------------------------------------------------- 绘制
#ifdef SAVE_PNG
static int ShotClsid(CLSID* c) {
    UINT num = 0, size = 0;
    Gdiplus::GetImageEncodersSize(&num, &size);
    if (!size) return -1;
    std::vector<BYTE> buf(size);
    ImageCodecInfo* info = (ImageCodecInfo*)buf.data();
    Gdiplus::GetImageEncoders(num, size, info);
    for (UINT i = 0; i < num; ++i)
        if (!wcscmp(info[i].MimeType, L"image/png")) { *c = info[i].Clsid; return i; }
    return -1;
}
static void SaveShot(Bitmap& bmp, const wchar_t* name) {
    CLSID c; if (ShotClsid(&c) < 0) return;
    wchar_t path[MAX_PATH]; GetTempPathW(MAX_PATH, path);
    wcscat(path, name);
    bmp.Save(path, &c, NULL);
    DBG(L"shot %s", name);
}
#endif

static void RRect(Graphics& g, RectF r, REAL rad, Brush* b) {
    GraphicsPath p;
    REAL d = rad * 2;
    p.AddArc(r.X, r.Y, d, d, 180, 90);
    p.AddArc(r.X + r.Width - d, r.Y, d, d, 270, 90);
    p.AddArc(r.X + r.Width - d, r.Y + r.Height - d, d, d, 0, 90);
    p.AddArc(r.X, r.Y + r.Height - d, d, d, 90, 90);
    p.CloseFigure();
    g.FillPath(b, &p);
}

static void StrokeRRect(Graphics& g, RectF r, REAL rad, Pen* pen) {
    GraphicsPath p;
    REAL d = rad * 2;
    p.AddArc(r.X, r.Y, d, d, 180, 90);
    p.AddArc(r.X + r.Width - d, r.Y, d, d, 270, 90);
    p.AddArc(r.X + r.Width - d, r.Y + r.Height - d, d, d, 0, 90);
    p.AddArc(r.X, r.Y + r.Height - d, d, d, 90, 90);
    p.CloseFigure();
    g.DrawPath(pen, &p);
}

static FontFamily* g_famBody = NULL;
static FontFamily* g_famBold = NULL;
static Image* g_logo = NULL;

static int CALLBACK FontEnumCB(const LOGFONTW*, const TEXTMETRICW*, DWORD, LPARAM p) {
    *(bool*)p = true;
    return 0;
}

static bool FontInstalled(const wchar_t* name) {
    DBG(L"fi> %s", name);
    HDC dc = GetDC(NULL);
    DBG(L"fi dc=%p", (void*)dc);
    LOGFONTW lf = {0};
    lf.lfCharSet = DEFAULT_CHARSET;
    wcsncpy(lf.lfFaceName, name, 31);
    bool found = false;
    EnumFontFamiliesExW(dc, &lf, FontEnumCB, (LPARAM)&found, 0);
    ReleaseDC(NULL, dc);
    DBG(L"fi< %s = %d", name, (int)found);
    return found;
}

static FontFamily* TryFamily(const wchar_t* name) {
    FontFamily* f = new FontFamily(name);
    if (f->GetLastStatus() != Ok) {
        DBG(L"font: %s bad status %d", name, (int)f->GetLastStatus());
        delete f;
        return NULL;
    }
    Font probe(f, 20, FontStyleRegular, UnitPixel);
    if (probe.GetLastStatus() != Ok) {
        DBG(L"font: %s probe failed %d", name, (int)probe.GetLastStatus());
        delete f;
        return NULL;
    }
    DBG(L"font: use %s", name);
    return f;
}

static FontFamily* PickFamily() {
    static const wchar_t* kNames[] = { L"Microsoft YaHei UI", L"Microsoft YaHei",
                                       L"Segoe UI", L"Tahoma", L"Arial" };
    for (int i = 0; i < 5; ++i) {
        if (!FontInstalled(kNames[i])) continue;
        FontFamily* f = TryFamily(kNames[i]);
        if (f) return f;
    }
    FontFamily* wqy = TryFamily(L"WenQuanYi Micro Hei");      // wine / 精简系统兜底
    if (wqy) return wqy;
    DBG(L"font: fallback generic");
    return (FontFamily*)FontFamily::GenericSansSerif();
}

static const FontFamily* FAM() {
    return g_famBody ? g_famBody : FontFamily::GenericSansSerif();
}

static void LoadVisuals() {
    DBG(L"vis enter");
#if USE_GDI_TEXT
    g_famBody = NULL;                 // 文字走 GDI，不需要字体族（也避开族对象无效的坑）
    g_famBold = NULL;
    DBG(L"vis: gdi text mode");
#else
#ifdef FORCE_GENERIC
    g_famBody = (FontFamily*)FontFamily::GenericSansSerif();
    DBG(L"font: forced generic");
#elif defined(FORCE_FONT_NAME)
    g_famBody = TryFamily(FORCE_FONT_NAME);
    DBG(L"font: forced %s", FORCE_FONT_NAME);
#else
    g_famBody = PickFamily();
#endif
    g_famBold = g_famBody;
#endif
    if (g_famBody) DBG(L"vis: fam=%p status=%d", (void*)g_famBody, (int)g_famBody->GetLastStatus());
    DBG(L"vis: before logo");
    DWORD sz = 0;
    const void* d = ResData(L"LOGO", L"PNG", &sz);
    DBG(L"vis: logo res=%p size=%lu", d, (unsigned long)sz);
    if (d && sz) {
        HGLOBAL h = GlobalAlloc(GMEM_MOVEABLE, sz);
        if (h) {
            void* p = GlobalLock(h);
            memcpy(p, d, sz);
            GlobalUnlock(h);
            IStream* st = NULL;
            if (SUCCEEDED(CreateStreamOnHGlobal(h, TRUE, &st))) {
                g_logo = Image::FromStream(st);
                DBG(L"vis: stream logo=%p", (void*)g_logo);
                st->Release();
            }
        }
    }
}

// 先量尺寸再画：量不出尺寸说明这个 Font 实际不可用（GDI+ 会返回 Ok 但不落像素）
static bool TextOk(Graphics& g, const wchar_t* s, Font& f, RectF box,
                   StringFormat& fmt, SolidBrush& b) {
    if (f.GetLastStatus() != Ok) return false;
    RectF m;
    if (g.MeasureString(s, -1, &f, PointF(0, 0), &fmt, &m) != Ok) return false;
    if (m.Width < 0.5f || m.Height < 0.5f) return false;
    return g.DrawString(s, -1, &f, box, &fmt, &b) == Ok;
}

static void Text(Graphics& g, const wchar_t* s, Font& f, RectF box, Color c,
                 StringAlignment h = StringAlignmentCenter,
                 StringAlignment v = StringAlignmentCenter) {
    SolidBrush b(c);
    StringFormat fmt;
    fmt.SetAlignment(h);
    fmt.SetLineAlignment(v);
    fmt.SetFormatFlags(StringFormatFlagsNoWrap);
    if (USE_GDI_TEXT == 0 && TextOk(g, s, f, box, fmt, b)) return;
    if (USE_GDI_TEXT == 0) {
        Font alt(FontFamily::GenericSansSerif(), f.GetSize(), f.GetStyle(), UnitPixel);
        if (TextOk(g, s, alt, box, fmt, b)) return;
    }
    // 最后一道：直接用 GDI 画，字体名交给系统去替换，保证字一定能出来
    HDC dc = g.GetHDC();
    if (!dc) return;
    int px = (int)(f.GetSize() + 0.5f);
    if (px < 8) px = 8;
    HFONT hf = CreateFontW(-px, 0, 0, 0, (f.GetStyle() & FontStyleBold) ? FW_BOLD : FW_NORMAL,
                           0, 0, 0, DEFAULT_CHARSET, OUT_TT_PRECIS, CLIP_DEFAULT_PRECIS,
                           CLEARTYPE_QUALITY, DEFAULT_PITCH, L"Microsoft YaHei");
    HGDIOBJ oldF = SelectObject(dc, hf);
    SetBkMode(dc, TRANSPARENT);
    SetTextColor(dc, RGB(c.GetR(), c.GetG(), c.GetB()));
    RECT rc = { (LONG)box.X, (LONG)box.Y, (LONG)(box.X + box.Width), (LONG)(box.Y + box.Height) };
    UINT flags = DT_SINGLELINE | DT_VCENTER | DT_NOPREFIX;
    flags |= (h == StringAlignmentNear) ? DT_LEFT : (h == StringAlignmentFar ? DT_RIGHT : DT_CENTER);
    DrawTextW(dc, s, -1, &rc, flags);
    SelectObject(dc, oldF);
    DeleteObject(hf);
    g.ReleaseHDC(dc);
}

static RectF CardRect(double x, double y, double w, double h) { return RectF((REAL)x, (REAL)y, (REAL)w, (REAL)h); }

// 命中矩形（客户区坐标，含 PAD 偏移）
static RectF RClose()  { return CardRect(PAD + CARD_W - 44, PAD + 12, 30, 28); }
static RectF RMin()    { return CardRect(PAD + CARD_W - 78, PAD + 12, 30, 28); }
static RectF RLang()   { return CardRect(PAD + CARD_W - 200, PAD + 10, 114, 30); }
static RectF RInstall(){ return CardRect(PAD + CARD_W / 2 - 70, PAD + 236, 140, 44); }
static RectF RCheck()  { return CardRect(PAD + 28, PAD + CARD_H - 56, 190, 26); }
static RectF RRun()    { return CardRect(PAD + CARD_W / 2 - 108, PAD + 214, 216, 46); }
static RectF RQuit()   { return CardRect(PAD + CARD_W / 2 - 60, PAD + 282, 120, 34); }
static RectF RLangItem(int i) { return CardRect(PAD + CARD_W - 200, PAD + 44 + i * 32, 114, 32); }

static int HitTest(POINT pt) {
    auto in = [&](const RectF& r) {
        return pt.x >= r.X && pt.x <= r.X + r.Width && pt.y >= r.Y && pt.y <= r.Y + r.Height;
    };
    if (gapp.langOpen) {
        for (int i = 0; i < 2; ++i) if (in(RLangItem(i))) return HIT_LANG0 + i;
    }
    if (in(RClose())) return HIT_CLOSE;
    if (gapp.page != PAGE_INSTALLING && in(RMin())) return HIT_MIN;
    if (in(RLang())) return HIT_LANG;
    if (gapp.page == PAGE_WELCOME) {
        if (in(RInstall())) return HIT_INSTALL;
        if (in(RCheck())) return HIT_CHECK;
    }
    if (gapp.page == PAGE_DONE) {
        if (in(RRun())) return HIT_RUN;
        if (in(RQuit())) return HIT_QUIT;
    }
    if (pt.x > PAD && pt.x < PAD + CARD_W && pt.y > PAD && pt.y < PAD + CARD_H) return HIT_CARD;
    return HIT_NONE;
}

static void DrawClose(Graphics& g, RectF r, bool hot) {
    SolidBrush bg(hot ? Color(255, 0xF0, 0xF1, 0xF3) : Color(0, 0, 0, 0));
    RRect(g, r, 7, &bg);
    Pen pen(Color(255, 0x8B, 0x94, 0x9E), (REAL)S(1.4));
    REAL cx = r.X + r.Width / 2, cy = r.Y + r.Height / 2, k = 5;
    g.DrawLine(&pen, cx - k, cy - k, cx + k, cy + k);
    g.DrawLine(&pen, cx + k, cy - k, cx - k, cy + k);
}

static void DrawMin(Graphics& g, RectF r, bool hot) {
    SolidBrush bg(hot ? Color(255, 0xF0, 0xF1, 0xF3) : Color(0, 0, 0, 0));
    RRect(g, r, 7, &bg);
    Pen pen(Color(255, 0x8B, 0x94, 0x9E), (REAL)S(1.4));
    REAL cx = r.X + r.Width / 2, cy = r.Y + r.Height / 2, k = 5;
    g.DrawLine(&pen, cx - k, cy, cx + k, cy);
}

static void DrawLang(Graphics& g) {
    RectF r = RLang();
    SolidBrush bg(gapp.hover == HIT_LANG || gapp.langOpen ? Color(255, 0xF6, 0xF8, 0xFA)
                                                   : Color(255, 0xFF, 0xFF, 0xFF));
    RRect(g, r, 8, &bg);
    Pen pen(Color(255, 0xD8, 0xDE, 0xE4), (REAL)S(1));
    StrokeRRect(g, r, 8, &pen);
    Font f(FAM(), (REAL)S(12), FontStyleRegular, UnitPixel);
    Text(g, gapp.lang == 0 ? L"中文（简体）" : L"English", f,
         RectF(r.X + 10, r.Y, r.Width - 40, r.Height), Color(255, 0x24, 0x29, 0x2F),
         StringAlignmentNear);
    Pen a(Color(255, 0x57, 0x60, 0x6A), (REAL)S(1.4));
    REAL cx = r.X + r.Width - 17, cy = r.Y + r.Height / 2;
    g.DrawLine(&a, cx - 4, cy - 2, cx, cy + 2);
    g.DrawLine(&a, cx, cy + 2, cx + 4, cy - 2);
    if (gapp.langOpen) {
        RectF panel(RLang().X, RLang().Y + RLang().Height + 4, RLang().Width, 66);
        SolidBrush pb(Color(255, 0xFF, 0xFF, 0xFF));
        RRect(g, panel, 8, &pb);
        Pen bpen(Color(255, 0xD8, 0xDE, 0xE4), (REAL)S(1));
        StrokeRRect(g, panel, 8, &bpen);
        Font fi(FAM(), (REAL)S(12), FontStyleRegular, UnitPixel);
        for (int i = 0; i < 2; ++i) {
            RectF it = RLangItem(i);
            if (gapp.hover == HIT_LANG0 + i) {
                SolidBrush hb(Color(255, 0xF2, 0xF5, 0xF8));
                RRect(g, RectF(it.X + 3, it.Y + 2, it.Width - 6, it.Height - 4), 6, &hb);
            }
            Text(g, i == 0 ? L"中文（简体）" : L"English", fi,
                 RectF(it.X + 12, it.Y, it.Width - 24, it.Height),
                 i == gapp.lang ? Color(255, 0x1A, 0x7F, 0x37) : Color(255, 0x24, 0x29, 0x2F),
                 StringAlignmentNear);
        }
    }
}

static void DrawLogo(Graphics& g, REAL cx, REAL cy, REAL size) {
    if (g_logo) {
        g.SetInterpolationMode(InterpolationModeHighQualityBicubic);
        g.DrawImage(g_logo, RectF(cx - size / 2, cy - size / 2, size, size));
    } else {
        SolidBrush b(Color(255, 0x2D, 0xA4, 0x4E));
        RRect(g, RectF(cx - size / 2, cy - size / 2, size, size), size * 0.22f, &b);
    }
}

static void DrawWelcome(Graphics& g) {
    DrawLogo(g, PAD + CARD_W / 2.0f, PAD + 116, S(84));
    Font fName(g_famBold, (REAL)S(28), FontStyleBold, UnitPixel);
    Text(g, STR[gapp.lang].name, fName, CardRect(PAD, PAD + 168, CARD_W, 40), Color(255, 0x1B, 0x1F, 0x23));
    Font fSub(FAM(), SF(14.5f), FontStyleRegular, UnitPixel);
    Text(g, STR[gapp.lang].tagline, fSub, CardRect(PAD, PAD + 206, CARD_W, 26), Color(255, 0x57, 0x60, 0x6A));

    RectF rb = RInstall();
    bool hot = (gapp.hover == HIT_INSTALL);
    // 渐变按钮
    SolidBrush fill(Color(255, 0x2D, 0xA4, 0x4E));
    if (hot) fill.SetColor(Color(255, 0x2C, 0x97, 0x47));
    GraphicsPath p;
    REAL d = 20;
    p.AddArc(rb.X, rb.Y, d, d, 180, 90);
    p.AddArc(rb.X + rb.Width - d, rb.Y, d, d, 270, 90);
    p.AddArc(rb.X + rb.Width - d, rb.Y + rb.Height - d, d, d, 0, 90);
    p.AddArc(rb.X, rb.Y + rb.Height - d, d, d, 90, 90);
    p.CloseFigure();
    g.FillPath(&fill, &p);
    Font fb(g_famBold, (REAL)S(15), FontStyleBold, UnitPixel);
    Text(g, STR[gapp.lang].install, fb, rb, Color(255, 255, 255, 255));

    // 自定义路径
    RectF rc = RCheck();
    bool ck = gapp.customPath;
    RectF box(rc.X, rc.Y + 3, 17, 17);
    SolidBrush bgb(ck ? Color(255, 0x2D, 0xA4, 0x4E) : Color(255, 0xFF, 0xFF, 0xFF));
    RRect(g, box, 4.5f, &bgb);
    if (!ck) {
        Pen bp(Color(255, 0xC7, 0xCE, 0xD6), (REAL)S(1.2));
        StrokeRRect(g, box, 4.5f, &bp);
    } else {
        Pen wp(Color(255, 255, 255, 255), (REAL)S(1.6));
        wp.SetStartCap(LineCapRound);
        wp.SetEndCap(LineCapRound);
        g.DrawLine(&wp, box.X + 4, box.Y + 9, box.X + 7.5f, box.Y + 12.5f);
        g.DrawLine(&wp, box.X + 7.5f, box.Y + 12.5f, box.X + 13, box.Y + 5);
    }
    Font fc(FAM(), SF(13.5f), FontStyleRegular, UnitPixel);
    Text(g, STR[gapp.lang].custom, fc, RectF(rc.X + 26, rc.Y, 160, rc.Height),
         Color(255, 0x3A, 0x40, 0x46), StringAlignmentNear);

    // 路径提示
    std::wstring shown = gapp.customPath ? gapp.dest : gapp.appDefault;
    if (!shown.empty()) {
        Font fp(FAM(), SF(12.0f), FontStyleRegular, UnitPixel);
        Text(g, shown.c_str(), fp, CardRect(PAD + 24, PAD + CARD_H - 30, CARD_W - 48, 20),
             Color(255, 0x8B, 0x94, 0x9E), StringAlignmentNear);
    }
}

static void DrawInstalling(Graphics& g) {
    DrawLogo(g, PAD + CARD_W / 2.0f, PAD + 96, S(62));
    RectF bar(PAD + 56, PAD + 186, CARD_W - 112, 10);
    SolidBrush bg(Color(255, 0xEC, 0xEF, 0xF2));
    RRect(g, bar, 5, &bg);
    int pct = gapp.percent < 0 ? 0 : (gapp.percent > 100 ? 100 : gapp.percent);
    if (pct > 0) {
        RectF fillR(bar.X, bar.Y, bar.Width * pct / 100.0f, bar.Height);
        if (fillR.Width < 10) fillR.Width = 10;
        SolidBrush fb(Color(255, 0x2D, 0xA4, 0x4E));
        RRect(g, fillR, 5, &fb);
    }
    Font fp(g_famBold, (REAL)S(12), FontStyleBold, UnitPixel);
    wchar_t buf[32];
    swprintf(buf, 32, L"%d%%", pct);
    Text(g, buf, fp, CardRect(PAD + CARD_W - 96, PAD + 202, 44, 22),
         Color(255, 0x2D, 0xA4, 0x4E), StringAlignmentFar);

    Font fs(FAM(), (REAL)S(13), FontStyleRegular, UnitPixel);
    Text(g, STR[gapp.lang].installing, fs, CardRect(PAD, PAD + 224, CARD_W, 26),
         Color(255, 0x3A, 0x40, 0x46));
    Font fd(FAM(), (REAL)S(11), FontStyleRegular, UnitPixel);
    Text(g, STR[gapp.lang].based, fd, CardRect(PAD, PAD + 306, CARD_W, 22),
         Color(255, 0x9A, 0xA2, 0xAC));
}

static void DrawDone(Graphics& g) {
    DrawLogo(g, PAD + CARD_W / 2.0f, PAD + 96, S(62));
    Font ft(g_famBold, (REAL)S(18), FontStyleBold, UnitPixel);
    Text(g, STR[gapp.lang].done, ft, CardRect(PAD, PAD + 136, CARD_W, 30), Color(255, 0x1B, 0x1F, 0x23));
    Font fd(FAM(), (REAL)S(11), FontStyleRegular, UnitPixel);
    Text(g, gapp.dest.c_str(), fd, CardRect(PAD + 24, PAD + 166, CARD_W - 48, 20),
         Color(255, 0x8B, 0x94, 0x9E));

    RectF rb = RRun();
    SolidBrush fill(Color(255, gapp.hover == HIT_RUN ? 0x2C : 0x2D, gapp.hover == HIT_RUN ? 0x97 : 0xA4, gapp.hover == HIT_RUN ? 0x47 : 0x4E));
    GraphicsPath p;
    REAL d = 20;
    p.AddArc(rb.X, rb.Y, d, d, 180, 90);
    p.AddArc(rb.X + rb.Width - d, rb.Y, d, d, 270, 90);
    p.AddArc(rb.X + rb.Width - d, rb.Y + rb.Height - d, d, d, 0, 90);
    p.AddArc(rb.X, rb.Y + rb.Height - d, d, d, 90, 90);
    p.CloseFigure();
    g.FillPath(&fill, &p);
    Font fb(g_famBold, SF(14.5f), FontStyleBold, UnitPixel);
    Text(g, STR[gapp.lang].run, fb, rb, Color(255, 255, 255, 255));

    Font fq(FAM(), SF(13.5f), FontStyleRegular, UnitPixel);
    Text(g, STR[gapp.lang].close, fq, RQuit(), Color(255, 0x57, 0x60, 0x6A));
}

static void DrawFail(Graphics& g) {
    DrawLogo(g, PAD + CARD_W / 2.0f, PAD + 96, S(62));
    Font ft(g_famBold, (REAL)S(17), FontStyleBold, UnitPixel);
    Text(g, STR[gapp.lang].failed, ft, CardRect(PAD, PAD + 136, CARD_W, 30), Color(255, 0xB3, 0x23, 0x18));
    Font fd(FAM(), SF(12.0f), FontStyleRegular, UnitPixel);
    Text(g, gapp.err.c_str(), fd, CardRect(PAD + 40, PAD + 168, CARD_W - 80, 44),
         Color(255, 0x57, 0x60, 0x6A));
    RectF rb = RRun();
    SolidBrush fill(Color(255, 0x2D, 0xA4, 0x4E));
    RRect(g, rb, 10, &fill);
    Font fb(g_famBold, (REAL)S(14), FontStyleBold, UnitPixel);
    Text(g, gapp.lang == 0 ? L"重新安装" : L"Try again", fb, rb, Color(255, 255, 255, 255));
}

static void Render() {
    DBG(L"render>");
    Bitmap bmp(WW, WH, PixelFormat32bppPARGB);
    Graphics g(&bmp);
    g.SetSmoothingMode(SmoothingModeAntiAlias);
    g.SetTextRenderingHint(TextRenderingHintAntiAliasGridFit);
    g.SetPixelOffsetMode(PixelOffsetModeHalf);
    g.Clear(Color(0, 0, 0, 0));

    // 阴影
    for (int i = 0; i < 12; ++i) {
        REAL grow = (REAL)(12 - i);
        int a = 6 + (12 - (int)grow) * 2;
        SolidBrush sb(Color(a, 0x10, 0x14, 0x1A));
        RectF r(PAD - grow, PAD - grow + 7, CARD_W + grow * 2, CARD_H + grow * 2);
        RRect(g, r, 18 + grow, &sb);
    }
    // 卡片
    SolidBrush card(Color(255, 0xFF, 0xFF, 0xFF));
    RRect(g, CardRect(PAD, PAD, CARD_W, CARD_H), 18, &card);

    // 顶栏
    Font ft(FAM(), SF(12.0f), FontStyleRegular, UnitPixel);

    Text(g, STR[gapp.lang].setup, ft, CardRect(PAD + 22, PAD + 14, 300, 24),
         Color(255, 0x6A, 0x73, 0x7D), StringAlignmentNear);

    DrawLang(g);
    DrawClose(g, RClose(), gapp.hover == HIT_CLOSE);
    if (gapp.page != PAGE_INSTALLING) DrawMin(g, RMin(), gapp.hover == HIT_MIN);

    switch (gapp.page) {
        case PAGE_WELCOME: DrawWelcome(g); break;
        case PAGE_INSTALLING: DrawInstalling(g); break;
        case PAGE_DONE: DrawDone(g); break;
        default: DrawFail(g); break;
    }

    DBG(L"draw ok");
#ifdef SAVE_PNG
    SaveShot(bmp, L"ghas_render.png");
    DBG(L"shot ok");
#endif
    // 提交到分层窗口
    HDC memDC = CreateCompatibleDC(g_screenDC);
    HBITMAP hbmp = NULL;
    bmp.GetHBITMAP(Color(0, 0, 0, 0), &hbmp);
    HGDIOBJ old = SelectObject(memDC, hbmp);
    POINT src = {0, 0}, pos = {0, 0}, dst = {0, 0};
    SIZE size = {WW, WH};
    BLENDFUNCTION bf = {AC_SRC_OVER, 0, 255, AC_SRC_ALPHA};
    RECT wr;
    GetWindowRect(g_hwnd, &wr);
    pos.x = wr.left; pos.y = wr.top;
    UpdateLayeredWindow(g_hwnd, g_screenDC, &pos, &size, memDC, &src, 0, &bf, ULW_ALPHA);
    SelectObject(memDC, old);
    DeleteObject(hbmp);
    DeleteDC(memDC);
}

// ---------------------------------------------------------------- 交互
static void StartInstall() {
    if (gapp.installStarted) return;
    gapp.installStarted = true;
    gapp.page = PAGE_INSTALLING;
    gapp.percent = 0;
    Render();
    CreateThread(NULL, 0, InstallThread, g_hwnd, 0, NULL);
}

static void BrowseFolder() {
    BROWSEINFOW bi = {0};
    bi.hwndOwner = g_hwnd;
    bi.lpszTitle = STR[gapp.lang].browse;
    bi.ulFlags = BIF_RETURNONLYFSDIRS | BIF_NEWDIALOGSTYLE;
    LPITEMIDLIST pidl = SHBrowseForFolderW(&bi);
    if (!pidl) return;
    wchar_t path[MAX_PATH] = {0};
    if (SHGetPathFromIDListW(pidl, path)) {
        std::wstring p = path;
        TrimTrailingSlash(p);
        gapp.dest = p;
        gapp.customPath = true;
    }
    CoTaskMemFree(pidl);
    Render();
}

static void OpenInstalled() {
    std::wstring exe = Join(gapp.dest, L"GitHubAppStore.exe");
    if (FileExistsW(exe)) ShellExecuteW(NULL, L"open", exe.c_str(), NULL, gapp.dest.c_str(), SW_SHOWNORMAL);
}

static LRESULT CALLBACK WndProc(HWND hwnd, UINT msg, WPARAM wp, LPARAM lp) {
    switch (msg) {
    case WM_CREATE:
        g_hwnd = hwnd;
        return 0;
    case WM_ERASEBKGND:
        return 1;
    case WM_PAINT: {
        PAINTSTRUCT ps;
        HDC dc = BeginPaint(hwnd, &ps);
        EndPaint(hwnd, &ps);
        Render();
        return 0;
    }
    case WM_MOUSEMOVE: {
        POINT pt = { GET_X_LPARAM(lp), GET_Y_LPARAM(lp) };
        int hit = HitTest(pt);
        if (hit != gapp.hover) {
            gapp.hover = hit;
            Render();
        }
        return 0;
    }
    case WM_SETCURSOR: {
        if (LOWORD(lp) == HTCLIENT) { SetCursor(LoadCursor(NULL, IDC_ARROW)); return TRUE; }
        break;
    }
    case WM_LBUTTONDOWN: {
        POINT pt = { GET_X_LPARAM(lp), GET_Y_LPARAM(lp) };
        int hit = HitTest(pt);
        gapp.mouseDown = true;
        if (hit == HIT_NONE) {
            // 空白处 = 拖动窗口
            ReleaseCapture();
            SendMessageW(hwnd, WM_NCLBUTTONDOWN, HTCAPTION, 0);
        } else if (hit == HIT_CARD) {
            ReleaseCapture();
            SendMessageW(hwnd, WM_NCLBUTTONDOWN, HTCAPTION, 0);
        } else if (hit == HIT_CLOSE) {
            if (gapp.page == PAGE_INSTALLING) {
                if (MessageBoxW(hwnd, gapp.lang == 0 ? L"安装还没完成，确定要退出吗？"
                                                : L"Installation isn't finished. Quit?",
                                L"GitHub App Store", MB_YESNO | MB_ICONQUESTION) != IDYES)
                    return 0;
            }
            PostMessageW(hwnd, WM_CLOSE, 0, 0);
        } else if (hit == HIT_MIN) {
            ShowWindow(hwnd, SW_MINIMIZE);
        } else if (hit == HIT_LANG) {
            gapp.langOpen = !gapp.langOpen;
            Render();
        } else if (hit == HIT_LANG0 || hit == HIT_LANG1) {
            gapp.lang = hit - HIT_LANG0;
            gapp.langOpen = false;
            Render();
        } else if (hit == HIT_INSTALL) {
            StartInstall();
        } else if (hit == HIT_CHECK) {
            if (gapp.customPath) {
                gapp.customPath = false;
                gapp.dest = gapp.appDefault;
                Render();
            } else {
                BrowseFolder();
            }
        } else if (hit == HIT_RUN) {
            if (gapp.page == PAGE_DONE) OpenInstalled();
            else {                       // 失败页的「重新安装」
                gapp.page = PAGE_INSTALLING;
                gapp.installStarted = false;
                gapp.percent = 0;
                Render();
                gapp.installStarted = true;
                CreateThread(NULL, 0, InstallThread, hwnd, 0, NULL);
            }
        } else if (hit == HIT_QUIT) {
            PostMessageW(hwnd, WM_CLOSE, 0, 0);
        }
        return 0;
    }
    case WM_LBUTTONUP:
        gapp.mouseDown = false;
        return 0;
    case WM_KEYDOWN:
        if (wp == VK_ESCAPE) {
            if (gapp.langOpen) { gapp.langOpen = false; Render(); }
        }
        return 0;
    case WM_APP_PROGRESS:
        gapp.percent = (int)wp;
        gapp.filesDone = (int)lp;
        Render();
        return 0;
    case WM_APP_DONE:
        DBG(L"install done");
        gapp.percent = 100;
        gapp.page = PAGE_DONE;
        Render();
        return 0;
    case WM_APP_FAIL: {
        DBG(L"install fail");
        std::wstring* e = (std::wstring*)lp;
        if (e) { gapp.err = *e; delete e; }
        gapp.page = PAGE_FAIL;
        Render();
        return 0;
    }
    case WM_CLOSE:
        if (gapp.page == PAGE_INSTALLING) {
            if (MessageBoxW(hwnd, gapp.lang == 0 ? L"安装还在进行，确定退出？" : L"Still installing. Quit?",
                            L"GitHub App Store", MB_YESNO | MB_ICONQUESTION) != IDYES)
                return 0;
        }
        DestroyWindow(hwnd);
        return 0;
    case WM_DESTROY:
        PostQuitMessage(0);
        return 0;
    }
    return DefWindowProcW(hwnd, msg, wp, lp);
}

int WINAPI wWinMain(HINSTANCE hInst, HINSTANCE, LPWSTR, int) {
    SetProcessDPIAware();
    {
        HDC dc = GetDC(NULL);
        g_scale100 = GetDeviceCaps(dc, LOGPIXELSX) * 100 / 96;
        if (g_scale100 < 100) g_scale100 = 100;
        if (g_scale100 > 200) g_scale100 = 200;
        ReleaseDC(NULL, dc);
    }
    CoInitializeEx(NULL, COINIT_APARTMENTTHREADED);
    GdiplusStartupInput gsi;
    ULONG_PTR token = 0;
    GdiplusStartup(&token, &gsi, NULL);

    gapp.appDefault = KnownFolderId(FOLDERID_LocalAppData);
    DBG(L"localappdata=%s", gapp.appDefault.c_str());
    if (gapp.appDefault.empty()) gapp.appDefault = KnownFolder(CSIDL_LOCAL_APPDATA);
    gapp.appDefault = Join(gapp.appDefault, L"Programs\\GitHub App Store");
    gapp.dest = gapp.appDefault;

    DBG(L"start");
    if (!LoadPayload() || !ParsePayload()) {
        DBG(L"payload fail");
        MessageBoxW(NULL, L"安装包数据损坏，请重新下载。", L"GitHub App Store Setup", MB_ICONERROR);
        return 1;
    }
    DBG(L"payload ok %d files", (int)g_entries.size());
    LoadVisuals();
    DBG(L"visuals ok logo=%p fam=%p", (void*)g_logo, (void*)g_famBody);
    if (wcsstr(GetCommandLineW(), L"--silent")) {   // 无界面静默安装（自动化/自检用）
        DBG(L"silent begin dest=%s", gapp.dest.c_str());
        InstallThread(NULL);
        DBG(L"silent end");
        return 0;
    }
    g_screenDC = GetDC(NULL);

    WNDCLASSEXW wc = {0};
    wc.cbSize = sizeof(wc);
    wc.lpfnWndProc = WndProc;
    wc.hInstance = hInst;
    wc.hCursor = LoadCursor(NULL, IDC_ARROW);
    wc.lpszClassName = L"GHASInstaller";
    wc.hIcon = LoadIconW(hInst, MAKEINTRESOURCEW(1));
    wc.hIconSm = wc.hIcon;
    RegisterClassExW(&wc);

    int sw = GetSystemMetrics(SM_CXSCREEN), sh = GetSystemMetrics(SM_CYSCREEN);
    HWND hwnd = CreateWindowExW(WS_EX_LAYERED | WS_EX_APPWINDOW, L"GHASInstaller",
                                L"GitHub App Store Setup", WS_POPUP,
                                (sw - WW) / 2, (sh - WH) / 2, WW, WH,
                                NULL, NULL, hInst, NULL);
    DBG(L"hwnd=%p", (void*)hwnd);
    if (!hwnd) return 1;
    DBG(L"hwnd %p", hwnd);
    ShowWindow(hwnd, SW_SHOW);
    Render();
    DBG(L"rendered");
    if (wcsstr(GetCommandLineW(), L"--auto")) {
        DBG(L"auto install");
        StartInstall();
    }

    MSG msg;
    while (GetMessageW(&msg, NULL, 0, 0) > 0) {
        TranslateMessage(&msg);
        DispatchMessageW(&msg);
    }
    GdiplusShutdown(token);
    CoUninitialize();
    return 0;
}
