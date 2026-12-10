# NOTICE —— 来源、权利与免责

## 1. 上游作品

本仓库的代码源自一个随商业软件分发的浏览器扩展安装包：

| 项 | 内容 |
|----|------|
| 扩展名称 | `SuperDog Authentication Extension` |
| 版本 | 1.0（原始 `manifest.json`） |
| 分发形态 | CRX2 安装包（`DogAuthExtension.crx`，2016 年构建） |
| 关联组件 | `doghost.exe`、`npDogAuth.dll`、`SuperDogAuth.ocx` 等，随 **Gemalto Dog / SuperDog Auth** 客户端安装 |
| 权利人 | 原始权利人为深思数盾（Virbox）／Gemalto 及其关联公司 |
| 上游许可 | **未见任何开源许可声明**。该扩展以专有软件形式随商业系统分发 |

**本项目作者与上述权利人无任何隶属、授权或背书关系。**

## 2. 本仓库做了什么

原扩展使用 Manifest V2 与 CRX2 打包，Chromium 内核自 2025 年起已停止支持，导致依赖它的存量业务系统无法在新版浏览器上使用。本仓库对其做了**为恢复互操作性的最小必要修改**：

- 清单从 V2 迁移到 V3（后台页 → Service Worker）；
- 修正 MV3 下长连接的生命周期处理；
- 补回内容脚本的注入时机；
- 保留原始公钥（`key` 字段）以维持扩展 ID 不变——因为本地消息宿主用 ID 白名单做访问控制，ID 一变即无法通讯。

未修改、未反编译、未绕过任何加密狗自身的授权校验逻辑。扩展仍然只是把页面请求原样转发给原厂 `doghost.exe`，是否放行由原厂客户端与硬件狗决定。

## 3. 权利归属与主张范围

- 上游代码、名称、商标、图标及原厂二进制：权利归原始权利人，本项目**不主张任何权利**。
- 本项目自行编写或重写的部分（MV3 适配实现、工具脚本、文档）：采用 MIT，见 [LICENSE](LICENSE)。
- 本仓库**不再分发**任何原厂二进制（`doghost.exe`、驱动、`.crx`）以及原厂图标美术资源。

### MIT 许可覆盖的具体范围

`LICENSE` 只覆盖本仓库中由本项目作者编写或重写的部分，包括但不限于：

- `extension/manifest.json` 中的 Manifest V3 迁移改动与 `key` 字段
- `extension/background.js`、`extension/content.js` 的 MV3 适配实现
- `tools/` 下的脚本（`extract-crx.py`、`make-icon.py`、`build-crx.py`、`setup-native-host.ps1`）
- 全部文档（`README.md`、`INSTALL.md`、`NOTICE.md`、`CHANGELOG.md`）

上游原始扩展（SuperDog / SuperDog Authentication Extension）的著作权归其原始权利人所有，本项目不对其主张任何权利。

## 4. 权利通知与下架

若您是上述作品的权利人，认为本仓库侵犯了您的权益，请通过 GitHub Issue 或仓库主页所列联系方式告知，说明具体内容与权利依据。本项目将在核实后**及时删除相关内容或整体下架仓库**，无需先行法律程序。

## 5. 免责

- 本软件按现状提供，不附带任何明示或默示担保。
- 加密狗认证可能涉及合同签署、备案登记等具有法律效力的业务。使用前请自行在目标环境中完成充分验证，并保留回退方案。
- 因使用本软件导致的任何直接或间接损失，作者不承担责任。
- 请在符合当地法律法规及您与软件供应商协议的前提下使用。
