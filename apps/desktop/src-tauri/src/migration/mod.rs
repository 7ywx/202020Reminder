use std::{fs, path::Path};

use serde::{Deserialize, Serialize};

use crate::{
    error::AppError,
    storage::{atomic_write, legacy_app_data_dir, load_settings, save_settings},
};

#[derive(Debug, Deserialize, Serialize)]
struct MigrationMarker {
    version: u32,
}

/// 迁移只复制并校验旧数据。成功标记落盘前绝不删除 Python 版文件。
pub fn migrate_legacy_data(new_data_dir: &Path) -> Result<(), AppError> {
    if let Some(legacy_dir) = legacy_app_data_dir() {
        migrate_from(&legacy_dir, new_data_dir)?;
    }
    Ok(())
}

/// 可测试的一次性迁移实现。调用方负责传入旧目录，因此测试不会触碰真实用户数据。
pub fn migrate_from(legacy_dir: &Path, new_data_dir: &Path) -> Result<(), AppError> {
    let marker = new_data_dir.join("migration.json");
    if marker.exists() {
        return Ok(());
    }
    fs::create_dir_all(new_data_dir)?;
    let old_settings = legacy_dir.join("settings.json");
    if old_settings.exists() {
        let settings = load_settings(&old_settings)?;
        save_settings(&new_data_dir.join("settings.json"), &settings)?;
    }
    // 统计历史已有 schema 版本；迁移时必须先确认它是 JSON 对象，才能原样复制，避免把坏文件
    // 标为“已迁移”而让用户失去可恢复路径。新统计仓储会在读成功后独立处理 schema 升级。
    let old_stats = legacy_dir.join("stats.json");
    let new_stats = new_data_dir.join("stats.json");
    if old_stats.exists() && !new_stats.exists() {
        let bytes = fs::read(&old_stats)?;
        let value: serde_json::Value = serde_json::from_slice(&bytes)
            .map_err(|error| AppError::Storage(format!("旧统计文件无法解析：{error}")))?;
        if !value.is_object() {
            return Err(AppError::Storage("旧统计文件不是 JSON 对象。".into()));
        }
        atomic_write(&new_stats, &bytes)?;
    }
    let bytes = serde_json::to_vec_pretty(&MigrationMarker { version: 1 })
        .map_err(|error| AppError::Storage(error.to_string()))?;
    atomic_write(&marker, &bytes)
}

#[cfg(test)]
mod tests {
    use std::fs;

    use super::{migrate_from, MigrationMarker};

    #[test]
    fn marker_is_versioned_for_future_upgrades() {
        assert_eq!(MigrationMarker { version: 1 }.version, 1);
    }

    #[test]
    fn migration_copies_valid_legacy_data_without_removing_the_source() {
        let root = tempfile::tempdir().unwrap();
        let legacy = root.path().join("legacy");
        let target = root.path().join("target");
        fs::create_dir_all(&legacy).unwrap();
        // 使用 Python 版真实的 snake_case 文件验证迁移，而不是通过新端保存一个 camelCase
        // 样本；否则测试会遗漏本次实际导致启动失败的格式兼容问题。
        fs::write(
            legacy.join("settings.json"),
            r#"{
  "config_version": 4,
  "work_minutes": 20,
  "break_seconds": 20,
  "distance_text": "20英尺/约6米以外",
  "enable_sound": true,
  "enable_notifications": true,
  "enable_popup": true,
  "enable_fullscreen": false,
  "always_on_top": true,
  "start_paused": true,
  "start_on_boot": false,
  "snooze_minutes": 1,
  "auto_pause_idle": true,
  "idle_minutes": 5,
  "auto_resume_idle": true,
  "defer_in_fullscreen": true,
  "theme": "system",
  "language": "zh_CN"
}"#,
        )
        .unwrap();
        fs::write(
            legacy.join("stats.json"),
            r#"{"schema_version":2,"days":{}}"#,
        )
        .unwrap();

        migrate_from(&legacy, &target).unwrap();

        assert!(legacy.join("settings.json").exists());
        assert!(legacy.join("stats.json").exists());
        assert!(target.join("migration.json").exists());
        // 原子写入统一追加一个换行，字节序列可以不同；迁移兼容性要求是 JSON 内容未改变，
        // 并且旧文件仍可恢复，而不是保留格式化末尾字节。
        let migrated: serde_json::Value =
            serde_json::from_slice(&fs::read(target.join("stats.json")).unwrap()).unwrap();
        let original: serde_json::Value =
            serde_json::from_slice(&fs::read(legacy.join("stats.json")).unwrap()).unwrap();
        assert_eq!(migrated, original);
    }
}
