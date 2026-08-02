use serde::Serialize;

/// 命令边界统一返回的错误结构。这样前端能稳定地展示错误，而不需要解析 Rust 调试文本。
#[derive(Debug, Serialize, thiserror::Error)]
#[serde(rename_all = "camelCase")]
pub enum AppError {
    #[error("当前状态不允许执行此操作：{0}")]
    InvalidTransition(String),
    #[error("存储失败：{0}")]
    Storage(String),
    #[error("窗口操作失败：{0}")]
    Window(String),
}

impl From<std::io::Error> for AppError {
    fn from(value: std::io::Error) -> Self {
        Self::Storage(value.to_string())
    }
}
