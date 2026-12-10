# 更新记录

## v1.2 — 2026-12-10

**目录重构**

- 扩展本体移入 `extension/`（`manifest.json` / `background.js` / `content.js` / `icon-128.png`）
- 工具脚本移入 `tools/`（`extract-crx.py` / `make-icon.py`）
- 清单版本号 `1.1` → `1.2`
- 原来"仓库根目录即扩展本体"的用法改为加载 `extension/` 目录

**新增 CRX3 安装包**

- `tools/build-crx.py`：调用浏览器自带打包器生成 CRX3，并自校验（CRX3 头公钥、扩展 ID、包内 manifest key、zip 内容）
- `tools/setup-native-host.ps1`：把 CRX 版扩展 ID 追加进本地消息宿主白名单，写 HKCU，不需要管理员，不改原厂文件
- CRX 版扩展 ID：`gpphblgihbnjabamolmhkogfioamjepe`（由本项目签名密钥派生）
- 解压加载版扩展 ID 仍为原厂 `pkoaafcbkhngggbdlpjojgadneppiajj`

**文档**

- README 重写：先给两种安装方式的对比，再讲原理
- INSTALL 重写：方式 A / 方式 B 分开写，补 CRX 白名单步骤与排错项

## v1.1 — 2026-11-02

- Manifest V2 → Manifest V3 移植完成
- `manifest.json` 增加 `key` 字段，保持原厂扩展 ID
- `background.js` 改写为 Service Worker 语义
- `content.js` 注入时机改为 `document_start`，端口失效自动重连
- 在 Edge 139.0.3405.119 上验证 Service Worker 注册成功、扩展 ID 与原版一致
