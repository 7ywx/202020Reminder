import js from "@eslint/js";
import pluginVue from "eslint-plugin-vue";
import tseslint from "typescript-eslint";
import vueParser from "vue-eslint-parser";

export default tseslint.config(
  // Rust 会在 target、target-next 等构建目录生成 WebView 桥接脚本；它们不是前端源码，
  // 纳入 ESLint 会把工具生成的单行表达式误报为项目错误。用前缀规则覆盖隔离构建目录，
  // 避免质量门随本机打包缓存而波动，同时仍保留对真正 src-tauri 源码的检查。
  { ignores: ["dist", "node_modules", "src/vite-env.d.ts", "src-tauri/target*"] },
  js.configs.recommended,
  ...pluginVue.configs["flat/recommended"],
  ...tseslint.configs.recommended,
  {
    languageOptions: { globals: { document: "readonly", window: "readonly" } },
  },
  {
    files: ["**/*.vue"],
    languageOptions: {
      parser: vueParser,
      parserOptions: { parser: tseslint.parser, extraFileExtensions: [".vue"] },
    },
  },
  {
    rules: {
      // Vue 模板中的中文文案来自既有产品规则；不强制为每个组件声明多词名称。
      "vue/multi-word-component-names": "off",
      // 模板采用紧凑的桌面界面写法；这些纯格式偏好由统一格式化工具处理，不应掩盖真实静态错误。
      "vue/max-attributes-per-line": "off",
      "vue/singleline-html-element-content-newline": "off",
      "vue/multiline-html-element-content-newline": "off",
    },
  },
);
