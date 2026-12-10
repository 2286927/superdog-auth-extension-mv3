# SuperDog 加密狗认证扩展 —— Manifest V3 兼容修复

把老版 **CRX2 / Manifest V2** 的 SuperDog（深思数盾 / Virbox）加密狗浏览器扩展，移植为 **Manifest V3**，使其能继续在 **Edge 139+ / Chrome 139+** 上加载运行。

面向的场景：一批政务 / 房地产 / 招投标老系统依赖这个扩展通过 `nativeMessaging` 与本机加密狗通讯。2025 年起 Chromium 内核停用 MV2、拒收 CRX2，原厂安装包直接装不上了。本仓库提供一份最小改动的兼容移植，并附带可分发的 **CRX3 安装包**。

> 非官方项目。与原厂（Gemalto / 深思数盾）无任何关联，未获其授权或背书。

---

## 一、先选安装方式

两种方式都能用，区别只在**扩展 ID** 和**要不要动宿主白名单**。

| | 方式 A：解压加载 | 方式 B：CRX 安装包 |
|---|---|---|
| 扩展 ID | `pkoaafcbkhngggbdlpjojgadneppiajj`（原厂） | `gpphblgihbnjabamolmhkogfioamjepe`（本项目签名密钥） |
| 宿主白名单 | **不用改** | **必须追加一条**（脚本一键，写 HKCU，不需要管理员） |
| 安装动作 | 开发者模式 → 加载解压缩的扩展 → 选 `extension/` | 开发者模式 → 把 `.crx` 拖进扩展管理页 |
| 分发形态 | 一个目录 / zip | 单个文件 |
| 适合谁 | 自己机器上用、想保持原厂 ID | 发给别人装、想要一个安装包 |

安装包下载：仓库右侧 **Releases** → `SuperDogAuth-mv3.crx`（方式 B）、`SuperDogAuth-mv3-unpacked.zip`（方式 A）。

详细步骤与排错见 [INSTALL.md](INSTALL.md)。

### 为什么 CRX 保不住原厂 ID

扩展 ID 由**签名公钥**决定：`ID = sha256(公钥 DER)[:16]`，十六进制再映射到 `a`–`p`。

* 方式 A 能保住原 ID，是因为把原厂公钥写进了 `manifest.json` 的 `key` 字段。
* 方式 B 的 `.crx` 必须由**私钥签名**，而原厂私钥我们拿不到；用我们自己的密钥重签，ID 必然变成另一个值。
* ID 一变，本地消息宿主 `dogauthentication-win.json` 的 `allowed_origins` 白名单就不认了，会报
  `Access to the specified native messaging host is forbidden.`

所以方式 B 多一步：把新 ID 追加进白名单。`tools/setup-native-host.ps1` 会在当前用户目录生成一份补好白名单的宿主清单副本并写 HKCU 注册表，**不改原厂文件、不需要管理员权限**，原厂 ID 全部保留。

---

## 二、为什么原扩展装不上

把 `.crx` 拖进浏览器时报 `CRX_HEADER_INVALID`，只是第一层。实际有两道门都过不了：

| 层级 | 问题 | 判断依据 |
|------|------|----------|
| 1 | 文件是 **CRX2** 格式，Chromium 只接受 CRX3 | 文件头 `Cr24` 后版本号 `02000000`（CRX3 为 `03000000`） |
| 2 | 扩展是 **Manifest V2**，已被停用 | `"manifest_version": 2` + `background.scripts` 持久后台页 |

所以只重打包成 CRX3 没有用，会继续被"清单版本过旧"拦下。必须改造成 MV3。

---

## 三、目录

```
extension/                 扩展本体（方式 A 就加载这个目录）
  manifest.json            MV3 清单，key 字段保留原厂公钥
  background.js            Service Worker，负责与本地宿主通讯
  content.js               页面桥接脚本
  icon-128.png             本项目自绘图标
tools/
  extract-crx.py           解析 CRX2/CRX3，导出原始文件并验算扩展 ID
  make-icon.py             生成自绘 128px 图标（纯 Python，无依赖）
  build-crx.py             构建 CRX3 安装包并自校验
  setup-native-host.ps1    把 CRX 版 ID 追加进宿主白名单（HKCU，免管理员）
dist/                      本地构建产物（.gitignore，不入库）
INSTALL.md                 详细安装与排错
NOTICE.md                  来源、权利与免责声明
CHANGELOG.md               版本记录
```

---

## 四、改了什么

| 文件 | 改动 |
|------|------|
| `extension/manifest.json` | `manifest_version` 2 → 3；`background.scripts` → `background.service_worker`；删除 `update_url`；新增 `host_permissions`；**新增 `key` 字段以保持扩展 ID** |
| `extension/background.js` | 重写为 Service Worker 语义：宿主连接按需建立、断开自动重连、`postMessage` 加异常兜底 |
| `extension/content.js` | 注入时机 `document_idle` → `document_start`；端口失效时重连重发一次；`event.data` 加空值判断 |

协议层（`SNTL_FROM_PAGE` / `SNTL_FROM_HOST` 消息格式、`dogport` 端口名、`dogauthentication` 宿主名）**完全未改动**，因此与原厂 `doghost.exe` 保持兼容。

---

## 五、自己构建 CRX

```bash
# 第一次：让浏览器生成签名密钥（密钥必须由浏览器打包器生成，openssl 生成的会被判 Invalid key file）
python tools/build-crx.py --gen-key

# 构建 + 自校验，产物在 dist/
python tools/build-crx.py
```

`build-crx.py` 做的事：复制 `extension/` → 把签名公钥写进临时 manifest 的 `key` → 调用浏览器自带打包器
（`--pack-extension` / `--pack-extension-key`）→ 解析产出的 CRX3 头验算扩展 ID、核对 manifest key 与 zip 内容 → 输出 `dist/SuperDogAuth-mv3.crx`、`dist/SuperDogAuth-mv3-unpacked.zip`、`dist/BUILD-INFO.txt`。

**签名私钥不入库、不外传**（默认放在仓库同级的 `keys/`）。私钥丢了重新构建会得到新的扩展 ID，届时白名单要跟着换。

---

## 六、本仓库不包含什么

| 不包含 | 原因 |
|--------|------|
| `doghost.exe` 及驱动 | 原厂专有二进制，需从其官方安装包装 |
| 原厂 128px 图标 | 原厂美术资源，不再分发。仓库内 `extension/icon-128.png` 是本项目自绘的替代图标 |
| 原始 `.crx` | 同上。用 `tools/extract-crx.py` 可从你自己的安装包里解出对照 |
| 签名私钥 | 私钥泄露等于别人能冒充这个扩展 ID |

---

## 七、验证记录

* Edge `139.0.3405.119`（Windows，Chromium 内核）以临时用户配置加载解压目录，通过 DevTools 协议确认
  `service_worker | chrome-extension://pkoaafcbkhngggbdlpjojgadneppiajj/background.js`
  —— MV3 清单被接受、Service Worker 正常注册、扩展 ID 与原版一致。
* CRX3 安装包由 Edge 自带打包器产出，构建脚本二次校验：CRX3 头公钥 = 签名公钥、扩展 ID = `gpphblgihbnjabamolmhkogfioamjepe`、包内 manifest 的 `key` 与签名公钥一致、zip 内文件齐全。

---

## 八、许可

本仓库**我们改写的部分**（MV3 移植代码、工具脚本、文档）采用 [MIT](LICENSE)。
上游扩展本身为第三方专有软件，本项目不对其主张任何权利，详见 [NOTICE.md](NOTICE.md)。

按现状提供，不附带任何担保。用于承载合同、备案等正式业务的系统前，请自行完成充分验证。
