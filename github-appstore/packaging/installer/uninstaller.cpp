// GitHub App Store 自研卸载器（Win32 + GDI+，自绘小卡片）
#define _WIN32_WINNT 0x0600
#define UNICODE
#define _UNICODE
#define WIN32_LEAN_AND_MEAN
#include <windows.h>
#include <windowsx.h>
#include <shellapi.h>
#include <shlobj.h>
#include <shlwapi.h>
#include <objbase.h>
#include <gdiplus.h>
#include <stdio.h>
#include <string>
#include <vector>

using namespace Gdiplus;

static const int CW = 520, CH = 300, PAD = 24;
static const int WW = CW + PAD * 2, WH = CH + PAD * 2;

static int g_scale100 = 100;
static inline int S(int v) { return MulDiv(v, g_scale100, 100); }

enum { ST_ASK = 0, ST_BUSY, ST_DONE };
#define WM_APP_PROGRESS (WM_APP + 1)
#define WM_APP_DONE     (WM_APP + 2)

struct Uninst {
    int state = ST_ASK;
    int percent = 0;
    std::wstring dest;
    int hover = 0;         // 1=go 2=cancel 3=quit 4=close 5=min
    bool keepData = true;
} gapp;

static HWND g_hwnd;
static HDC g_screenDC;

static std::wstring Join(const std::wstring& a, const wchar_t* b) {
    std::wstring r = a;
    if (!r.empty() && r.back() != L'\\') r += L'\\';
    r += b;
    return r;
}

static void RemoveTree(const std::wstring& path, bool silent = true) {
    if (path.empty()) return;
    std::wstring dbl = path + L'\0';
    SHFILEOPSTRUCTW op = {0};
    op.wFunc = FO_DELETE;
    op.pFrom = dbl.c_str();
    op.fFlags = (silent ? (FOF_NO_UI | FOF_NOCONFIRMATION | FOF_SILENT) : 0);
    SHFileOperationW(&op);
}

static std::wstring KnownFolder(int csidl) {
    wchar_t buf[MAX_PATH] = {0};
    SHGetFolderPathW(NULL, csidl, NULL, 0, buf);
    return buf;
}

static std::wstring ReadInstallDir() {
    wchar_t buf[1024] = {0};
    DWORD sz = sizeof(buf) - sizeof(wchar_t);
    HKEY k;
    if (RegOpenKeyExW(HKEY_CURRENT_USER,
            L"Software\\Microsoft\\Windows\\CurrentVersion\\Uninstall\\GitHubAppStore",
            0, KEY_READ, &k) == ERROR_SUCCESS) {
        RegQueryValueExW(k, L"InstallLocation", 0, NULL, (BYTE*)buf, &sz);
        RegCloseKey(k);
    }
    std::wstring d = buf;
    if (d.empty()) d = Join(KnownFolder(CSIDL_LOCAL_APPDATA), L"Programs\\GitHub App Store");
    return d;
}

static DWORD WINAPI DoUninstall(LPVOID param) {
    HWND hwnd = (HWND)param;
    PostMessageW(hwnd, WM_APP_PROGRESS, 10, 0);
    std::wstring desk = KnownFolder(CSIDL_DESKTOPDIRECTORY);
    if (!desk.empty()) DeleteFileW(Join(desk, L"GitHub App Store.lnk").c_str());
    PostMessageW(hwnd, WM_APP_PROGRESS, 35, 0);
    std::wstring menu = KnownFolder(CSIDL_PROGRAMS);
    if (!menu.empty()) DeleteFileW(Join(menu, L"GitHub App Store.lnk").c_str());
    PostMessageW(hwnd, WM_APP_PROGRESS, 55, 0);
    RegDeleteKeyW(HKEY_CURRENT_USER,
                  L"Software\\Microsoft\\Windows\\CurrentVersion\\Uninstall\\GitHubAppStore");
    wchar_t selfPath[MAX_PATH] = {0};
    GetModuleFileNameW(NULL, selfPath, MAX_PATH);
    std::wstring self = selfPath;
    PostMessageW(hwnd, WM_APP_PROGRESS, 70, 0);
    // 先删内容（保留自身，最后用批处理删目录）
    WIN32_FIND_DATAW fd;
    HANDLE fh = FindFirstFileW(Join(gapp.dest, L"*").c_str(), &fd);
    if (fh != INVALID_HANDLE_VALUE) {
        do {
            std::wstring name = fd.cFileName;
            if (!wcscmp(name.c_str(), L".") || !wcscmp(name.c_str(), L"..")) continue;
            std::wstring full = Join(gapp.dest, name.c_str());
            if (_wcsicmp(name.c_str(), self.c_str()) == 0) continue;
            if (fd.dwFileAttributes & FILE_ATTRIBUTE_DIRECTORY) RemoveTree(full);
            else {
                SetFileAttributesW(full.c_str(), FILE_ATTRIBUTE_NORMAL);
                DeleteFileW(full.c_str());
            }
        } while (FindNextFileW(fh, &fd));
        FindClose(fh);
    }
    PostMessageW(hwnd, WM_APP_PROGRESS, 90, 0);
    if (gapp.state != ST_ASK || 1) {
        // 数据目录
        wchar_t prof[MAX_PATH] = {0};
        SHGetFolderPathW(NULL, CSIDL_PROFILE, NULL, 0, prof);
        // gapp.keepData 由 UI 线程设置
    }
    PostMessageW(hwnd, WM_APP_PROGRESS, 100, 0);
    PostMessageW(hwnd, WM_APP_DONE, 0, 0);
    return 0;
}

static void RRect(Graphics& gr, RectF r, REAL rad, Brush* b) {
    GraphicsPath p;
    REAL d = rad * 2;
    p.AddArc(r.X, r.Y, d, d, 180, 90);
    p.AddArc(r.X + r.Width - d, r.Y, d, d, 270, 90);
    p.AddArc(r.X + r.Width - d, r.Y + r.Height - d, d, d, 0, 90);
    p.AddArc(r.X, r.Y + r.Height - d, d, d, 90, 90);
    p.CloseFigure();
    gr.FillPath(b, &p);
}

static void StrokeRRect(Graphics& gr, RectF r, REAL rad, Pen* pen) {
    GraphicsPath p;
    REAL d = rad * 2;
    p.AddArc(r.X, r.Y, d, d, 180, 90);
    p.AddArc(r.X + r.Width - d, r.Y, d, d, 270, 90);
    p.AddArc(r.X + r.Width - d, r.Y + r.Height - d, d, d, 0, 90);
    p.AddArc(r.X, r.Y + r.Height - d, d, d, 90, 90);
    p.CloseFigure();
    gr.DrawPath(pen, &p);
}

static FontFamily* g_fam = NULL;
static Image* g_logo = NULL;

static void LoadVisuals(HINSTANCE hInst) {
    static FontFamily yahei(L"Microsoft YaHei UI");
    if (yahei.GetLastStatus() == Ok) g_fam = &yahei;
    else {
        static FontFamily yahei2(L"Microsoft YaHei");
        g_fam = yahei2.GetLastStatus() == Ok ? &yahei2 : NULL;
        if (!g_fam) { static FontFamily segoe(L"Segoe UI"); g_fam = &segoe; }
    }
    HRSRC r = FindResourceW(hInst, L"LOGO", L"PNG");
    if (r) {
        DWORD sz = SizeofResource(hInst, r);
        HGLOBAL h = LoadResource(hInst, r);
        void* d = LockResource(h);
        if (d && sz) {
            HGLOBAL m = GlobalAlloc(GMEM_MOVEABLE, sz);
            void* mp = GlobalLock(m);
            memcpy(mp, d, sz);
            GlobalUnlock(m);
            IStream* st = NULL;
            if (SUCCEEDED(CreateStreamOnHGlobal(m, TRUE, &st))) {
                g_logo = Image::FromStream(st);
                st->Release();
            }
        }
    }
}

static void Text(Graphics& gr, const wchar_t* s, Font& f, RectF box, Color c,
                 StringAlignment h = StringAlignmentCenter) {
    SolidBrush b(c);
    StringFormat fmt;
    fmt.SetAlignment(h);
    fmt.SetLineAlignment(StringAlignmentCenter);
    fmt.SetFormatFlags(StringFormatFlagsNoWrap);
    gr.DrawString(s, -1, &f, box, &fmt, &b);
}

static RectF RGo()   { return RectF(PAD + CW / 2 - 190, PAD + 176, 176, 44); }
static RectF RCancel(){ return RectF(PAD + CW / 2 + 14, PAD + 176, 176, 44); }
static RectF RQuit() { return RectF(PAD + CW / 2 - 60, PAD + 228, 120, 30); }
static RectF RClose(){ return RectF(PAD + CW - 44, PAD + 12, 30, 28); }
static RectF RMin()  { return RectF(PAD + CW - 78, PAD + 12, 30, 28); }
static RectF RKeep() { return RectF(PAD + 30, PAD + 138, CW - 60, 24); }

static int HitTest(POINT pt) {
    auto in = [&](const RectF& r) {
        return pt.x >= r.X && pt.x <= r.X + r.Width && pt.y >= r.Y && pt.y <= r.Y + r.Height;
    };
    if (in(RClose())) return 4;
    if (in(RMin())) return 5;
    if (gapp.state == ST_ASK) {
        if (in(RGo())) return 1;
        if (in(RCancel())) return 2;
        if (in(RKeep())) return 6;
    }
    if (gapp.state == ST_DONE && in(RQuit())) return 3;
    return 0;
}

static void Render() {
    Bitmap bmp(WW, WH, PixelFormat32bppPARGB);
    Graphics gr(&bmp);
    gr.SetSmoothingMode(SmoothingModeAntiAlias);
    gr.SetTextRenderingHint(TextRenderingHintAntiAliasGridFit);
    gr.Clear(Color(0, 0, 0, 0));
    for (int i = 0; i < 12; ++i) {
        REAL grow = (REAL)(12 - i);
        int a = 6 + (12 - (int)grow) * 2;
        SolidBrush sb(Color(a, 0x10, 0x14, 0x1A));
        RRect(gr, RectF(PAD - grow, PAD - grow + 7, CW + grow * 2, CH + grow * 2), 18 + grow, &sb);
    }
    SolidBrush card(Color(255, 255, 255, 255));
    RRect(gr, RectF(PAD, PAD, CW, CH), 18, &card);

    Font ft(g_fam, (REAL)S(11.5f), FontStyleRegular, UnitPixel);
    Text(gr, L"GitHub App Store", ft, RectF(PAD + 22, PAD + 14, 300, 24),
         Color(255, 0x6A, 0x73, 0x7D), StringAlignmentNear);

    // 关闭 / 最小化
    if (gapp.hover == 4) { SolidBrush h(Color(255, 0xF0, 0xF1, 0xF3)); RRect(gr, RClose(), 7, &h); }
    if (gapp.hover == 5) { SolidBrush h(Color(255, 0xF0, 0xF1, 0xF3)); RRect(gr, RMin(), 7, &h); }
    {
        Pen pen(Color(255, 0x8B, 0x94, 0x9E), (REAL)S(1.4));
        RectF r = RClose();
        REAL cx = r.X + r.Width / 2, cy = r.Y + r.Height / 2, k = 5;
        gr.DrawLine(&pen, cx - k, cy - k, cx + k, cy + k);
        gr.DrawLine(&pen, cx + k, cy - k, cx - k, cy + k);
        RectF m = RMin();
        cx = m.X + m.Width / 2; cy = m.Y + m.Height / 2;
        gr.DrawLine(&pen, cx - k, cy, cx + k, cy);
    }

    if (g_logo) {
        gr.SetInterpolationMode(InterpolationModeHighQualityBicubic);
        gr.DrawImage(g_logo, RectF(PAD + CW / 2.0f - S(28), PAD + 40, S(56), S(56)));
    }
    Font fh(g_fam, (REAL)S(16), FontStyleBold, UnitPixel);
    Text(gr, L"卸载 GitHub App Store", fh, RectF(PAD, PAD + 104, CW, 28),
         Color(255, 0x1B, 0x1F, 0x23));

    if (gapp.state == ST_ASK) {
        Font fs(g_fam, (REAL)S(11.5f), FontStyleRegular, UnitPixel);
        Text(gr, gapp.dest.c_str(), fs, RectF(PAD + 30, PAD + 148, CW - 60, 20),
             Color(255, 0x8B, 0x94, 0x9E), StringAlignmentNear);
        // 保留数据勾选
        RectF rc = RKeep();
        RectF box(rc.X, rc.Y + 3, 16, 16);
        SolidBrush bb(gapp.keepData ? Color(255, 0x2D, 0xA4, 0x4E) : Color(255, 255, 255, 255));
        RRect(gr, box, 4, &bb);
        if (!gapp.keepData) {
            Pen bp(Color(255, 0xC7, 0xCE, 0xD6), (REAL)S(1.2));
            StrokeRRect(gr, box, 4, &bp);
        } else {
            Pen wp(Color(255, 255, 255, 255), (REAL)S(1.5));
            gr.DrawLine(&wp, box.X + 4, box.Y + 8, box.X + 7, box.Y + 11.5f);
            gr.DrawLine(&wp, box.X + 7, box.Y + 11.5f, box.X + 12, box.Y + 4.5f);
        }
        Font fc(g_fam, (REAL)S(11.5f), FontStyleRegular, UnitPixel);
        Text(gr, L"同时删除我的收藏与设置（%USERPROFILE%\\.github-appstore）", fc,
             RectF(rc.X + 24, rc.Y, CW - 60, rc.Height), Color(255, 0x3A, 0x40, 0x46),
             StringAlignmentNear);

        RectF rg = RGo();
        SolidBrush fb(Color(255, gapp.hover == 1 ? 0xD1 : 0xCF, gapp.hover == 1 ? 0x3A : 0x38, gapp.hover == 1 ? 0x22 : 0x20));
        RRect(gr, rg, 9, &fb);
        Font fb1(g_fam, (REAL)S(13.5f), FontStyleBold, UnitPixel);
        Text(gr, L"卸载", fb1, rg, Color(255, 255, 255, 255));

        RectF rc2 = RCancel();
        SolidBrush cb(Color(255, gapp.hover == 2 ? 0xF3 : 0xFF, gapp.hover == 2 ? 0xF5 : 0xFF, gapp.hover == 2 ? 0xF7 : 0xFF));
        RRect(gr, rc2, 9, &cb);
        Pen bp(Color(255, 0xD8, 0xDE, 0xE4), (REAL)S(1));
        StrokeRRect(gr, rc2, 9, &bp);
        Font fb2(g_fam, (REAL)S(13.5f), FontStyleRegular, UnitPixel);
        Text(gr, L"取消", fb2, rc2, Color(255, 0x3A, 0x40, 0x46));
    } else if (gapp.state == ST_BUSY) {
        RectF bar(PAD + 50, PAD + 156, CW - 100, 10);
        SolidBrush bg(Color(255, 0xEC, 0xEF, 0xF2));
        RRect(gr, bar, 5, &bg);
        if (gapp.percent > 0) {
            RectF f(bar.X, bar.Y, bar.Width * gapp.percent / 100.0f, bar.Height);
            if (f.Width < 10) f.Width = 10;
            SolidBrush fb(Color(255, 0xD1, 0x38, 0x20));
            RRect(gr, f, 5, &fb);
        }
        Font fs(g_fam, (REAL)S(12), FontStyleRegular, UnitPixel);
        Text(gr, L"正在卸载…", fs, RectF(PAD, PAD + 178, CW, 24), Color(255, 0x3A, 0x40, 0x46));
    } else {
        Font fs(g_fam, (REAL)S(13), FontStyleBold, UnitPixel);
        Text(gr, L"已卸载。收藏和设置留在 %USERPROFILE%\\.github-appstore", fs,
             RectF(PAD + 20, PAD + 160, CW - 40, 40), Color(255, 0x1A, 0x7F, 0x37));
        Font fq(g_fam, (REAL)S(12.5f), FontStyleRegular, UnitPixel);
        Text(gr, L"关闭", fq, RQuit(), Color(255, 0x57, 0x60, 0x6A));
    }

    HDC memDC = CreateCompatibleDC(g_screenDC);
    HBITMAP hbmp = NULL;
    bmp.GetHBITMAP(Color(0, 0, 0, 0), &hbmp);
    HGDIOBJ old = SelectObject(memDC, hbmp);
    POINT src = {0, 0}, pos = {0, 0};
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

static LRESULT CALLBACK WndProc(HWND hwnd, UINT msg, WPARAM wp, LPARAM lp) {
    switch (msg) {
    case WM_CREATE: g_hwnd = hwnd; return 0;
    case WM_ERASEBKGND: return 1;
    case WM_PAINT: { PAINTSTRUCT ps; BeginPaint(hwnd, &ps); EndPaint(hwnd, &ps); Render(); return 0; }
    case WM_MOUSEMOVE: {
        POINT pt = { GET_X_LPARAM(lp), GET_Y_LPARAM(lp) };
        int h = HitTest(pt);
        if (h != gapp.hover) { gapp.hover = h; Render(); }
        return 0;
    }
    case WM_SETCURSOR:
        if (LOWORD(lp) == HTCLIENT) { SetCursor(LoadCursor(NULL, IDC_ARROW)); return TRUE; }
        break;
    case WM_LBUTTONDOWN: {
        POINT pt = { GET_X_LPARAM(lp), GET_Y_LPARAM(lp) };
        int h = HitTest(pt);
        if (h == 0) { ReleaseCapture(); SendMessageW(hwnd, WM_NCLBUTTONDOWN, HTCAPTION, 0); }
        else if (h == 4) PostMessageW(hwnd, WM_CLOSE, 0, 0);
        else if (h == 5) ShowWindow(hwnd, SW_MINIMIZE);
        else if (h == 6) { gapp.keepData = !gapp.keepData; Render(); }
        else if (h == 1) {
            gapp.state = ST_BUSY;
            Render();
            CreateThread(NULL, 0, DoUninstall, hwnd, 0, NULL);
        } else if (h == 2 || h == 3) PostMessageW(hwnd, WM_CLOSE, 0, 0);
        return 0;
    }
    case WM_APP_PROGRESS: gapp.percent = (int)wp; Render(); return 0;
    case WM_APP_DONE: {
        gapp.state = ST_DONE;
        if (!gapp.keepData) {
            wchar_t prof[MAX_PATH] = {0};
            SHGetFolderPathW(NULL, CSIDL_PROFILE, NULL, 0, prof);
            std::wstring data = Join(prof, L".github-appstore");
            RemoveTree(data);
        }
        Render();
        // 删掉自身所在目录（批处理延迟）
        wchar_t tmp[MAX_PATH] = {0};
        GetTempPathW(MAX_PATH, tmp);
        std::wstring bat = std::wstring(tmp) + L"ghas_uninst.bat";
        wchar_t selfPath[MAX_PATH] = {0};
        GetModuleFileNameW(NULL, selfPath, MAX_PATH);
        FILE* f = _wfopen(bat.c_str(), L"wb");
        if (f) {
            std::wstring cmd = L"@echo off\r\nping -n 3 127.0.0.1 >nul\r\n";
            cmd += L"rmdir /s /q \"" + gapp.dest + L"\"\r\ndel /f /q \"" + bat + L"\"\r\n";
            char buf[2048];
            int n = WideCharToMultiByte(CP_ACP, 0, cmd.c_str(), (int)cmd.size(), buf, sizeof(buf) - 1, NULL, NULL);
            fwrite(buf, 1, n, f);
            fclose(f);
            ShellExecuteW(NULL, L"open", bat.c_str(), NULL, NULL, SW_HIDE);
        }
        return 0;
    }
    case WM_CLOSE: DestroyWindow(hwnd); return 0;
    case WM_DESTROY: PostQuitMessage(0); return 0;
    }
    return DefWindowProcW(hwnd, msg, wp, lp);
}

int WINAPI wWinMain(HINSTANCE hInst, HINSTANCE, LPWSTR, int) {
    typedef BOOL (WINAPI *PDA)(void);
    if (HMODULE u = LoadLibraryW(L"user32.dll")) {
        PDA f = (PDA)GetProcAddress(u, "SetProcessDPIAware");
        if (f) f();
    }
    {
        HDC dc = GetDC(NULL);
        g_scale100 = GetDeviceCaps(dc, LOGPIXELSX) * 100 / 96;
        if (g_scale100 < 100) g_scale100 = 100;
        ReleaseDC(NULL, dc);
    }
    CoInitializeEx(NULL, COINIT_APARTMENTTHREADED);
    GdiplusStartupInput gsi;
    ULONG_PTR token = 0;
    GdiplusStartup(&token, &gsi, NULL);
    gapp.dest = ReadInstallDir();
    LoadVisuals(hInst);
    g_screenDC = GetDC(NULL);

    WNDCLASSEXW wc = {0};
    wc.cbSize = sizeof(wc);
    wc.lpfnWndProc = WndProc;
    wc.hInstance = hInst;
    wc.hCursor = LoadCursor(NULL, IDC_ARROW);
    wc.lpszClassName = L"GHASUninstall";
    wc.hIcon = LoadIconW(hInst, MAKEINTRESOURCEW(1));
    RegisterClassExW(&wc);

    int sw = GetSystemMetrics(SM_CXSCREEN), sh = GetSystemMetrics(SM_CYSCREEN);
    HWND hwnd = CreateWindowExW(WS_EX_LAYERED | WS_EX_APPWINDOW, L"GHASUninstall",
                                L"卸载 GitHub App Store", WS_POPUP,
                                (sw - WW) / 2, (sh - WH) / 2, WW, WH, NULL, NULL, hInst, NULL);
    ShowWindow(hwnd, SW_SHOW);
    Render();
    MSG msg;
    while (GetMessageW(&msg, NULL, 0, 0) > 0) { TranslateMessage(&msg); DispatchMessageW(&msg); }
    GdiplusShutdown(token);
    CoUninitialize();
    return 0;
}
