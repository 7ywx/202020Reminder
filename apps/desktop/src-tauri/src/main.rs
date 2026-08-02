// Prevents additional console window on Windows in release, DO NOT REMOVE!!
#![cfg_attr(not(debug_assertions), windows_subsystem = "windows")]

fn main() {
    // 库名由 Cargo.toml 的 [lib].name 显式固定；保留独立二进制入口可让 Tauri 打包器
    // 正确找到应用运行函数，不能沿用模板项目的旧 crate 名。
    twenty_twenty_twenty_reminder_lib::run()
}
