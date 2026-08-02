use std::{
    fs,
    io::Write,
    path::{Path, PathBuf},
};

use serde::{Deserialize, Serialize};
#[cfg(target_os = "windows")]
use std::os::windows::ffi::OsStrExt;
#[cfg(target_os = "windows")]
use windows_sys::Win32::Storage::FileSystem::{
    MoveFileExW, MOVEFILE_REPLACE_EXISTING, MOVEFILE_WRITE_THROUGH,
};

use crate::error::AppError;

pub const SETTINGS_VERSION: u32 = 4;

#[derive(Clone, Debug, Deserialize, Serialize)]
#[serde(rename_all = "camelCase")]
pub struct Settings {
    // Python 版已在用户目录中稳定使用 snake_case 多年。保留别名可让升级直接读取旧文件，
    // 同时序列化仍统一产出 camelCase，避免新旧客户端互相误判配置损坏。
    #[serde(alias = "config_version")]
    pub config_version: u32,
    #[serde(alias = "work_minutes")]
    pub work_minutes: i64,
    #[serde(alias = "break_seconds")]
    pub break_seconds: i64,
    #[serde(alias = "distance_text")]
    pub distance_text: String,
    #[serde(alias = "enable_sound")]
    pub enable_sound: bool,
    #[serde(alias = "enable_notifications")]
    pub enable_notifications: bool,
    #[serde(alias = "enable_popup")]
    pub enable_popup: bool,
    #[serde(alias = "enable_fullscreen")]
    pub enable_fullscreen: bool,
    #[serde(alias = "always_on_top")]
    pub always_on_top: bool,
    #[serde(alias = "start_paused")]
    pub start_paused: bool,
    #[serde(alias = "start_on_boot")]
    pub start_on_boot: bool,
    #[serde(alias = "snooze_minutes")]
    pub snooze_minutes: i64,
    #[serde(alias = "auto_pause_idle")]
    pub auto_pause_idle: bool,
    #[serde(alias = "idle_minutes")]
    pub idle_minutes: i64,
    #[serde(alias = "auto_resume_idle")]
    pub auto_resume_idle: bool,
    #[serde(alias = "defer_in_fullscreen")]
    pub defer_in_fullscreen: bool,
    pub theme: Theme,
    pub language: Language,
}

#[derive(Clone, Debug, Deserialize, Serialize)]
#[serde(rename_all = "camelCase")]
pub enum Theme {
    System,
    Light,
    Dark,
}

#[derive(Clone, Debug, Deserialize, Serialize)]
pub enum Language {
    #[serde(rename = "zh_CN")]
    ZhCn,
    #[serde(rename = "en")]
    En,
}

impl Default for Settings {
    fn default() -> Self {
        Self {
            config_version: SETTINGS_VERSION,
            work_minutes: 20,
            break_seconds: 20,
            distance_text: "20英尺/约6米以外".into(),
            enable_sound: true,
            enable_notifications: true,
            enable_popup: true,
            enable_fullscreen: false,
            always_on_top: true,
            start_paused: true,
            start_on_boot: false,
            snooze_minutes: 1,
            auto_pause_idle: true,
            idle_minutes: 5,
            auto_resume_idle: true,
            defer_in_fullscreen: true,
            theme: Theme::System,
            language: Language::ZhCn,
        }
    }
}

impl Settings {
    /// 与 Python Settings.from_dict 保持同一边界，防止迁移时悄悄改变产品默认规则。
    pub fn normalized(mut self) -> Self {
        self.config_version = SETTINGS_VERSION;
        self.work_minutes = self.work_minutes.clamp(1, 180);
        self.break_seconds = self.break_seconds.clamp(5, 600);
        self.snooze_minutes = self.snooze_minutes.clamp(1, 10);
        self.idle_minutes = self.idle_minutes.clamp(1, 60);
        self.distance_text = self.distance_text.trim().to_owned();
        if self.distance_text.is_empty() {
            self.distance_text = Self::default().distance_text;
        }
        // 三个可见提醒通道都关闭会造成用户无感知地错过提醒，必须和旧版一样回退到弹窗。
        if !self.enable_notifications && !self.enable_popup && !self.enable_fullscreen {
            self.enable_popup = true;
        }
        self
    }

    pub fn work_seconds(&self) -> i64 {
        self.work_minutes * 60
    }
}

pub fn load_settings(path: &Path) -> Result<Settings, AppError> {
    if !path.exists() {
        return Ok(Settings::default());
    }
    let content = fs::read_to_string(path)?;
    match serde_json::from_str::<Settings>(&content) {
        Ok(settings) => Ok(settings.normalized()),
        Err(error) => {
            backup_once(path, "invalid")?;
            Err(AppError::Storage(format!("设置文件无法解析：{error}")))
        }
    }
}

pub fn save_settings(path: &Path, settings: &Settings) -> Result<(), AppError> {
    let payload = serde_json::to_vec_pretty(&settings.clone().normalized())
        .map_err(|error| AppError::Storage(error.to_string()))?;
    atomic_write(path, &payload)
}

pub fn atomic_write(path: &Path, bytes: &[u8]) -> Result<(), AppError> {
    let parent = path
        .parent()
        .ok_or_else(|| AppError::Storage("存储路径没有父目录".into()))?;
    fs::create_dir_all(parent)?;
    let temporary = path.with_extension("json.tauri-tmp");
    {
        let mut file = fs::File::create(&temporary)?;
        file.write_all(bytes)?;
        file.write_all(b"\n")?;
        file.sync_all()?;
    }
    replace_file(&temporary, path)?;
    Ok(())
}

/// 用操作系统提供的替换语义提交已刷盘的临时文件。
///
/// 不能先删除原文件再改名：那会在两步之间留下数据丢失窗口。Windows 的
/// `MoveFileExW` 能在同一卷上替换目标文件，并要求系统尽快将目录项写入磁盘；
/// 非 Windows 构建仍使用标准库的原子重命名语义，保持未来跨平台的最小兼容面。
fn replace_file(temporary: &Path, path: &Path) -> Result<(), AppError> {
    #[cfg(target_os = "windows")]
    {
        let temporary_wide = wide_path(temporary);
        let path_wide = wide_path(path);
        // 临时文件和目标文件由 atomic_write 放在同一目录，跨卷移动不会发生；若 API
        // 失败则保留临时文件，便于排查而不会覆盖用户的原始设置。
        let result = unsafe {
            MoveFileExW(
                temporary_wide.as_ptr(),
                path_wide.as_ptr(),
                MOVEFILE_REPLACE_EXISTING | MOVEFILE_WRITE_THROUGH,
            )
        };
        if result == 0 {
            return Err(AppError::Storage(format!(
                "原子替换设置文件失败：{}",
                std::io::Error::last_os_error()
            )));
        }
        Ok(())
    }

    #[cfg(not(target_os = "windows"))]
    {
        fs::rename(temporary, path)?;
        Ok(())
    }
}

#[cfg(target_os = "windows")]
fn wide_path(path: &Path) -> Vec<u16> {
    path.as_os_str()
        .encode_wide()
        .chain(std::iter::once(0))
        .collect()
}

pub fn legacy_app_data_dir() -> Option<PathBuf> {
    std::env::var_os("APPDATA").map(|base| PathBuf::from(base).join("202020Reminder"))
}

fn backup_once(path: &Path, label: &str) -> Result<(), AppError> {
    let backup = path.with_extension(format!("json.{label}.bak"));
    if !backup.exists() {
        fs::copy(path, backup)?;
    }
    Ok(())
}

#[cfg(test)]
mod tests {
    use std::fs;

    use super::{load_settings, save_settings, Settings};

    #[test]
    fn serialization_normalizes_old_or_invalid_values() {
        let settings = Settings {
            work_minutes: 0,
            break_seconds: 9999,
            enable_notifications: false,
            enable_popup: false,
            enable_fullscreen: false,
            ..Settings::default()
        }
        .normalized();
        assert_eq!(settings.work_minutes, 1);
        assert_eq!(settings.break_seconds, 600);
        assert!(settings.enable_popup);
    }

    #[test]
    fn settings_round_trip_uses_readable_json() {
        let directory = tempfile::tempdir().unwrap();
        let file = directory.path().join("settings.json");
        save_settings(&file, &Settings::default()).unwrap();
        assert_eq!(load_settings(&file).unwrap().work_minutes, 20);
    }

    #[test]
    fn loads_python_snake_case_settings_without_creating_an_invalid_backup() {
        let directory = tempfile::tempdir().unwrap();
        let file = directory.path().join("settings.json");
        // 这份 JSON 保持 Python 版实际的字段命名。它是迁移入口的关键边界：若只能读取
        // camelCase，升级会把有效的旧设置误报为损坏，并中止整个 Tauri 应用启动。
        fs::write(
            &file,
            r#"{
  "config_version": 4,
  "work_minutes": 25,
  "break_seconds": 30,
  "distance_text": "6米以外",
  "enable_sound": true,
  "enable_notifications": true,
  "enable_popup": true,
  "enable_fullscreen": false,
  "always_on_top": true,
  "start_paused": false,
  "start_on_boot": false,
  "snooze_minutes": 2,
  "auto_pause_idle": true,
  "idle_minutes": 5,
  "auto_resume_idle": true,
  "defer_in_fullscreen": true,
  "theme": "system",
  "language": "zh_CN"
}"#,
        )
        .unwrap();

        let settings = load_settings(&file).unwrap();

        assert_eq!(settings.work_minutes, 25);
        assert_eq!(settings.break_seconds, 30);
        assert!(!file.with_extension("json.invalid.bak").exists());
    }

    #[test]
    fn saving_replaces_existing_file_without_losing_new_content() {
        let directory = tempfile::tempdir().unwrap();
        let file = directory.path().join("settings.json");
        save_settings(&file, &Settings::default()).unwrap();
        let settings = Settings {
            work_minutes: 45,
            ..Settings::default()
        };

        save_settings(&file, &settings).unwrap();

        assert_eq!(load_settings(&file).unwrap().work_minutes, 45);
    }
}
