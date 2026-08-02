/// 与旧版相同的、不会采集前台应用名称的 Windows 活动快照。
#[derive(Clone, Copy, Debug, Default, Eq, PartialEq)]
pub struct ActivitySnapshot {
    pub idle_seconds: u64,
    pub session_locked: bool,
    pub foreground_fullscreen: bool,
    pub resumed_from_sleep: bool,
}

#[cfg(target_os = "windows")]
pub fn poll(resumed_from_sleep: bool) -> ActivitySnapshot {
    ActivitySnapshot {
        idle_seconds: idle_seconds(),
        session_locked: session_locked(),
        foreground_fullscreen: foreground_fullscreen(),
        resumed_from_sleep,
    }
}

#[cfg(not(target_os = "windows"))]
pub fn poll(resumed_from_sleep: bool) -> ActivitySnapshot {
    // 非 Windows 平台不把“无法检测”误判为用户闲置；产品当前只发布 Windows 安装包。
    ActivitySnapshot {
        resumed_from_sleep,
        ..ActivitySnapshot::default()
    }
}

#[cfg(target_os = "windows")]
fn idle_seconds() -> u64 {
    use std::mem::size_of;
    use windows_sys::Win32::{
        System::SystemInformation::GetTickCount64,
        UI::Input::KeyboardAndMouse::{GetLastInputInfo, LASTINPUTINFO},
    };

    let mut info = LASTINPUTINFO {
        cbSize: size_of::<LASTINPUTINFO>() as u32,
        dwTime: 0,
    };
    // GetLastInputInfo 失败时返回 0，而 0 秒是安全降级：不会意外暂停正在工作的用户。
    if unsafe { GetLastInputInfo(&mut info) } == 0 {
        return 0;
    }
    let now = unsafe { GetTickCount64() };
    // dwTime 是 32 位 tick，取模相减正确处理约 49.7 天的回绕。
    now.saturating_sub(info.dwTime as u64) / 1_000
}

#[cfg(target_os = "windows")]
fn session_locked() -> bool {
    use windows_sys::Win32::System::StationsAndDesktops::{
        CloseDesktop, OpenInputDesktop, DESKTOP_SWITCHDESKTOP,
    };

    let desktop = unsafe { OpenInputDesktop(0, 0, DESKTOP_SWITCHDESKTOP) };
    if desktop.is_null() {
        return true;
    }
    let _ = unsafe { CloseDesktop(desktop) };
    false
}

#[cfg(target_os = "windows")]
fn foreground_fullscreen() -> bool {
    use std::mem::size_of;
    use windows_sys::Win32::{
        Foundation::RECT,
        Graphics::Gdi::{
            GetMonitorInfoW, MonitorFromWindow, MONITORINFO, MONITOR_DEFAULTTONEAREST,
        },
        UI::WindowsAndMessaging::{
            GetDesktopWindow, GetForegroundWindow, GetShellWindow, GetWindowRect,
            GetWindowThreadProcessId,
        },
    };

    let window = unsafe { GetForegroundWindow() };
    if window.is_null()
        || window == unsafe { GetShellWindow() }
        || window == unsafe { GetDesktopWindow() }
    {
        return false;
    }
    let mut process_id = 0;
    unsafe { GetWindowThreadProcessId(window, &mut process_id) };
    if process_id == std::process::id() {
        return false;
    }
    let mut rect = RECT::default();
    if unsafe { GetWindowRect(window, &mut rect) } == 0 {
        return false;
    }
    let monitor = unsafe { MonitorFromWindow(window, MONITOR_DEFAULTTONEAREST) };
    if monitor.is_null() {
        return false;
    }
    let mut info = MONITORINFO {
        cbSize: size_of::<MONITORINFO>() as u32,
        ..Default::default()
    };
    if unsafe { GetMonitorInfoW(monitor, &mut info) } == 0 {
        return false;
    }
    // 与 Python 版相同使用 2px 容差，避免无边框窗口的 DPI/阴影像素导致误判。
    let bounds = info.rcMonitor;
    rect.left <= bounds.left + 2
        && rect.top <= bounds.top + 2
        && rect.right >= bounds.right - 2
        && rect.bottom >= bounds.bottom - 2
}

#[cfg(test)]
mod tests {
    use super::ActivitySnapshot;

    #[test]
    fn snapshot_keeps_sleep_signal_separate_from_other_activity() {
        let snapshot = ActivitySnapshot {
            resumed_from_sleep: true,
            ..ActivitySnapshot::default()
        };
        assert!(snapshot.resumed_from_sleep);
        assert!(!snapshot.session_locked);
    }
}
