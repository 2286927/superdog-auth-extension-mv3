# 安装与排错

面向 Edge / Chrome 139 及以上版本（Chromium 内核，已停用 Manifest V2）。

---

## 一、准备（两种方式都要做）

1. 先安装原厂客户端（提供 `doghost.exe` 本地消息宿主与加密狗驱动）。
   Windows 默认位置：

   ```
   C:\Program Files (x86)\Common Files\Gemalto Dog\SuperDog Auth\
   ├─ doghost.exe
   ├─ dogauthentication-win.json     ← 本地消息宿主清单
   └─ ...
   ```

2. 插好加密狗。

> 本仓库不含原厂二进制。没有原厂客户端，扩展装上也无法认证。

---

## 二、方式 A：解压加载（保留原厂扩展 ID）

1. 浏览器地址栏打开
   - Edge：`edge://extensions/`
   - Chrome：`chrome://extensions/`
2. 打开 **开发人员模式 / Developer mode**
3. 点 **加载解压缩的扩展 / Load unpacked**
4. 选 `extension/` 目录（含 `manifest.json` 的那一层；用 Releases 里的 zip 就先解压）
5. 确认列表中出现 `SuperDog Authentication Extension`

### 必须核对：扩展 ID

```
ID: pkoaafcbkhngggbdlpjojgadneppiajj
```

**必须与上面完全一致。** 如果不同，说明 `manifest.json` 的 `key` 字段被改过或文件被重新打包过——此时宿主会拒绝连接，扩展是死的。

自己验算：

```bash
python tools/extract-crx.py --id-only path/to/DogAuthExtension.crx
```

方式 A 不需要动宿主白名单，跳到第四节。

---

## 三、方式 B：安装 CRX 包（单文件，ID 为本项目签名密钥）

1. 从 **Releases** 下载 `SuperDogAuth-mv3.crx`
2. 打开扩展管理页并开启 **开发人员模式**
3. 把 `.crx` 文件拖进扩展管理页，确认安装
4. 核对扩展 ID：

```
ID: gpphblgihbnjabamolmhkogfioamjepe
```

5. **追加白名单**（必做，否则报 `Access to the specified native messaging host is forbidden.`）

```powershell
powershell -ExecutionPolicy Bypass -File tools\setup-native-host.ps1 -ExtensionId gpphblgihbnjabamolmhkogfioamjepe
```

脚本做的事：

- 读原厂 `dogauthentication-win.json`，把 `path` 解析成绝对路径（指向原厂 `doghost.exe`）；
- 在 `%LOCALAPPDATA%\SuperDogAuth\` 生成一份补好白名单的副本（原厂两个 ID 保留，追加新 ID）；
- 写 `HKCU\SOFTWARE\Microsoft\Edge\NativeMessagingHosts\dogauthentication`
  与 `HKCU\SOFTWARE\Google\Chrome\NativeMessagingHosts\dogauthentication`，让浏览器优先读这份副本。

**不改原厂文件，不需要管理员权限。**

撤销：

```powershell
powershell -ExecutionPolicy Bypass -File tools\setup-native-host.ps1 -Uninstall
```

> 浏览器读宿主清单时 HKCU 优先于 HKLM，所以补丁副本会覆盖原厂注册项；原厂 ID 仍在白名单里，原有安装不受影响。

---

## 四、Edge 需要额外一条注册表（Chrome 通常不用）

Chromium 系浏览器只从**自己的**注册表命名空间读取本地消息宿主。原厂安装程序一般只注册了 Chrome 的键，所以 Edge 里 `connectNative` 会报"未找到指定的本地消息宿主"。

> 用方式 B 且跑过 `setup-native-host.ps1` 的话，这一步已经自动做好了，跳过。

### 写入（当前用户，无需管理员）

```powershell
$path = "C:\Program Files (x86)\Common Files\Gemalto Dog\SuperDog Auth\dogauthentication-win.json"
New-Item -Path "HKCU:\SOFTWARE\Microsoft\Edge\NativeMessagingHosts\dogauthentication" -Force | Out-Null
Set-ItemProperty -Path "HKCU:\SOFTWARE\Microsoft\Edge\NativeMessagingHosts\dogauthentication" -Name "(default)" -Value $path
```

核对：

```powershell
(Get-ItemProperty "HKCU:\SOFTWARE\Microsoft\Edge\NativeMessagingHosts\dogauthentication").'(default)'
```

### 撤销

```powershell
Remove-Item "HKCU:\SOFTWARE\Microsoft\Edge\NativeMessagingHosts" -Recurse -Force
```

> 若原厂清单里的 `path` 写的是相对路径（如 `"path": "doghost.exe"`），Chromium 会相对清单文件所在目录解析，无需改。

---

## 五、验证是否真的通了

1. 打开目标业务系统页面（如网签 / 备案系统登录页，需插好加密狗）
2. 触发需要加密狗认证的操作
3. 正常表现：读到狗信息、完成认证

排查用：打开扩展管理页 → 该扩展的 **Service Worker / 检查视图**，看 Console 是否有：

| 报错 | 含义 | 处理 |
|------|------|------|
| `Specified native messaging host not found` | 浏览器找不到宿主注册项 | 做第四节的注册表；确认路径文件存在 |
| `Access to the specified native messaging host is forbidden.` | 扩展 ID 不在 `allowed_origins` 白名单 | 核对扩展 ID；方式 B 跑 `setup-native-host.ps1` |
| `Native host has exited` | `doghost.exe` 启动即退出 | 检查加密狗是否插好、驱动是否安装、是否被安全软件拦截 |
| 无任何报错但页面无响应 | 页面与扩展握手未发生 | 确认页面确实在 `http(s)://` 下（`file://` 与 `chrome://` 不注入内容脚本） |
| 安装时提示"此扩展程序未列在 Chrome 应用商店中" | 非商店来源 | 先打开开发人员模式再拖入；或用企业策略 `ExtensionInstallForcelist` 下发 |

---

## 六、常见疑问

**工具栏没有图标？**
正常。原扩展本就没有 `browser_action`，不在工具栏显示，只在扩展管理页有条目。功能由内容脚本自动挂载到所有网页。

**每次启动提示"请停用开发人员模式的扩展程序"？**
解压加载和非商店 CRX 都属于开发者模式，Edge 会在启动时提示，点关闭即可，不影响功能。若需彻底消除，可改用企业策略 `ExtensionInstallForcelist` 下发（需要能托管 update.xml 的内网地址）。

**Edge 大版本更新后扩展被停用？**
去 `edge://extensions/` 重新启用开关；若条目消失，重新安装一次。因为 ID 固定，宿主白名单无需重配。

**能不能做一个"ID 不变"的 CRX？**
不能。CRX 的 ID 由签名私钥决定，原厂私钥拿不到。方式 A 的 `key` 字段是唯一能保住原 ID 的办法；方式 B 换 ID，用白名单补丁补上。

**要不要把扩展目录挪走？**
方式 A 的 ID 由 `key` 字段决定，与路径无关，可以随意移动或复制到其他机器。但**不要删除或修改 `key` 字段**。

**重装系统 / 换机器后 CRX 还能用吗？**
能，CRX 的 ID 固定。但新机器上要重新跑一次 `setup-native-host.ps1`（白名单补丁是按用户写的）。

**CRX 是怎么构建的？**
`python tools/build-crx.py`，由浏览器自带打包器签名，脚本再解析 CRX3 头自校验。签名私钥不入库，丢了就得换新 ID。
