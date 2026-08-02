/// 旧版使用 Windows 默认提示音而不是携带音频资源。沿用该选择可避免安装包额外增大，且会遵循
/// 用户在系统声音设置中的静音策略；失败时静默忽略，提示音绝不能影响状态转换或通知投递。
pub fn play_if_enabled(enabled: bool) {
    if !enabled {
        return;
    }

    #[cfg(target_os = "windows")]
    unsafe {
        // `MessageBeep` 由系统异步处理，适合调度线程调用；不等待播放完成，以免计时推进被阻塞。
        let _ = windows_sys::Win32::System::Diagnostics::Debug::MessageBeep(
            windows_sys::Win32::UI::WindowsAndMessaging::MB_ICONASTERISK,
        );
    }
}
