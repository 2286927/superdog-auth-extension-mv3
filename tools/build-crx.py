#!/usr/bin/env python3
"""把 extension/ 打包成可分发的 CRX3 安装包。

为什么需要这个脚本
------------------
扩展 ID 由签名公钥决定（ID = sha256(公钥 DER)[:16]，十六进制映射到 a-p）。

* 「解压加载版」在 manifest 里保留原厂公钥（key 字段），因此 ID 仍是
  pkoaafcbkhngggbdlpjojgadneppiajj，本地消息宿主白名单不用改。
* 「CRX 安装包」必须由我们自己的私钥签名（拿不到原厂私钥），所以 ID 会变成
  另一个固定值。要让 CRX 能真正连上宿主，必须把这个新 ID 追加进
  dogauthentication-win.json 的 allowed_origins —— 用 tools/setup-native-host.ps1
  一条命令完成（写 HKCU，不需要管理员）。

打包为什么交给浏览器
--------------------
CRX3 的签名输入是 Chromium 内部约定（"CRX3 SignedData\\0" + 长度 + SignedData），
自己拼容易出错。直接调用浏览器自带的打包器最稳：

    msedge.exe --pack-extension=<目录> --pack-extension-key=<pem>

注意：打包器只接受**它自己生成**的 .pem，用 openssl 生成的密钥会被判为
"Invalid key file"。所以第一次构建时不传 --pack-extension-key，让浏览器生成
密钥，再把生成的 .pem 存到仓库外长期复用（ID 才能保持稳定）。

用法
----
    python tools/build-crx.py                      # 自动找浏览器，输出到 dist/
    python tools/build-crx.py --key D:\\keys\\signing.pem
    python tools/build-crx.py --browser "D:\\Program Files\\...\\msedge.exe"
    python tools/build-crx.py --gen-key            # 没有密钥时先让浏览器生成一把

仅依赖标准库。
"""

import argparse
import base64
import hashlib
import io
import json
import os
import shutil
import struct
import subprocess
import sys
import tempfile
import time
import zipfile
from datetime import datetime

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEFAULT_SRC = os.path.join(REPO_ROOT, "extension")
DEFAULT_OUT = os.path.join(REPO_ROOT, "dist")
DEFAULT_KEY = os.path.join(os.path.dirname(REPO_ROOT), "keys", "superdog-mv3-signing.pem")
CRX_NAME = "SuperDogAuth-mv3.crx"
ZIP_NAME = "SuperDogAuth-mv3-unpacked.zip"

BROWSER_CANDIDATES = [
    r"D:\Program Files\Microsoft Edge\App\msedge.exe",
    r"D:\Program Files\Microsoft Edge\Application\msedge.exe",
    r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
    r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
    r"C:\Program Files\Google\Chrome\Application\chrome.exe",
    r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
    "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
    "/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge",
    "/usr/bin/google-chrome",
    "/usr/bin/chromium",
    "/usr/bin/chromium-browser",
]

CRX_MAGIC = b"Cr24"


# --------------------------------------------------------------------------
# ASN.1 / 密钥
# --------------------------------------------------------------------------
def _der_len(n):
    if n < 0x80:
        return bytes([n])
    body = n.to_bytes((n.bit_length() + 7) // 8, "big")
    return bytes([0x80 | len(body)]) + body


def _der_tlv(tag, payload):
    return bytes([tag]) + _der_len(len(payload)) + payload


def _der_read(buf, i):
    """读一个 TLV，返回 (tag, value, next_index)。"""
    tag = buf[i]
    i += 1
    first = buf[i]
    i += 1
    if first < 0x80:
        ln = first
    else:
        nbytes = first & 0x7F
        ln = int.from_bytes(buf[i:i + nbytes], "big")
        i += nbytes
    return tag, buf[i:i + ln], i + ln


def _pem_to_der(path):
    raw = open(path, "rb").read().decode("ascii", "ignore")
    lines = [ln.strip() for ln in raw.splitlines() if ln.strip() and not ln.startswith("-----")]
    return base64.b64decode("".join(lines))


def rsa_public_spki_from_pem(path):
    """从 PKCS#1 / PKCS#8 私钥 PEM 推出公钥的 SPKI DER。"""
    der = _pem_to_der(path)
    tag, seq, _ = _der_read(der, 0)
    if tag != 0x30:
        raise ValueError("私钥不是 DER SEQUENCE")

    # PKCS#8: SEQUENCE { version, AlgorithmIdentifier, OCTET STRING(PKCS#1) }
    tag, first, idx = _der_read(seq, 0)
    if tag == 0x02:  # INTEGER version
        tag2, second, idx2 = _der_read(seq, idx)
        if tag2 == 0x30:  # AlgorithmIdentifier -> PKCS#8
            tag3, octet, _ = _der_read(seq, idx2)
            if tag3 != 0x04:
                raise ValueError("PKCS#8 结构异常")
            return _spki_from_pkcs1(octet)
        # PKCS#1: SEQUENCE { version, n, e, ... }
        return _spki_from_pkcs1(seq)
    raise ValueError("无法识别的私钥结构")


def _spki_from_pkcs1(pkcs1):
    tag, seq, _ = _der_read(pkcs1, 0)
    if tag != 0x30:
        raise ValueError("PKCS#1 结构异常")
    _, _version, i = _der_read(seq, 0)
    _, n, i = _der_read(seq, i)
    _, e, i = _der_read(seq, i)

    rsa_pub = _der_tlv(0x30, _der_tlv(0x02, n) + _der_tlv(0x02, e))
    alg_id = _der_tlv(0x30, _der_tlv(0x06, bytes.fromhex("2a864886f70d010101")) + _der_tlv(0x05, b""))
    bitstring = _der_tlv(0x03, b"\x00" + rsa_pub)
    return _der_tlv(0x30, alg_id + bitstring)


def extension_id_from_pubkey(spki_der):
    digest = hashlib.sha256(spki_der).digest()[:16]
    return "".join(chr(ord("a") + int(c, 16)) for c in digest.hex())


# --------------------------------------------------------------------------
# CRX3 解析（只用于自校验）
# --------------------------------------------------------------------------
def _varint(buf, i):
    result = 0
    shift = 0
    while True:
        b = buf[i]
        i += 1
        result |= (b & 0x7F) << shift
        shift += 7
        if not b & 0x80:
            return result, i


def _pb_fields(buf):
    i = 0
    out = []
    while i < len(buf):
        key, i = _varint(buf, i)
        fn, wt = key >> 3, key & 7
        if wt == 2:
            ln, i = _varint(buf, i)
            val = buf[i:i + ln]
            i += ln
        elif wt == 0:
            val, i = _varint(buf, i)
        else:
            raise ValueError("不支持的 wire type %d" % wt)
        out.append((fn, val))
    return out


def parse_crx3(path):
    data = open(path, "rb").read()
    if data[:4] != CRX_MAGIC:
        raise ValueError("不是 CRX 文件")
    version = struct.unpack("<I", data[4:8])[0]
    if version != 3:
        raise ValueError("不是 CRX3（version=%d）" % version)
    header_len = struct.unpack("<I", data[8:12])[0]
    header = data[12:12 + header_len]
    payload = data[12 + header_len:]
    if payload[:4] != b"PK\x03\x04":
        raise ValueError("CRX 负载不是 zip")

    top = _pb_fields(header)
    proofs = [v for f, v in top if f == 2]
    if not proofs:
        raise ValueError("CRX3 头里没有 sha256_with_rsa 签名块")
    proof = _pb_fields(proofs[0])
    pubkey = [v for f, v in proof if f == 1][0]
    signature = [v for f, v in proof if f == 2][0]
    return {
        "version": version,
        "pubkey": pubkey,
        "signature": signature,
        "payload": payload,
        "sha256": hashlib.sha256(data).hexdigest(),
        "size": len(data),
    }


# --------------------------------------------------------------------------
# 打包
# --------------------------------------------------------------------------
def find_browser(explicit=None):
    if explicit:
        if not os.path.isfile(explicit):
            raise SystemExit("指定的浏览器不存在：%s" % explicit)
        return explicit
    env = os.environ.get("CHROME_BIN") or os.environ.get("BROWSER")
    if env and os.path.isfile(env):
        return env
    for cand in BROWSER_CANDIDATES:
        if os.path.isfile(cand):
            return cand
    raise SystemExit(
        "找不到 Chrome / Edge。请用 --browser 指定可执行文件路径，"
        "或设置环境变量 CHROME_BIN。"
    )


def run_packer(browser, src_dir, key=None):
    cmd = [browser, "--pack-extension=%s" % src_dir]
    if key:
        cmd.append("--pack-extension-key=%s" % key)
    subprocess.run(cmd, check=False)
    crx = src_dir + ".crx"
    pem = src_dir + ".pem"
    # 打包器在浏览器进程里异步落盘，命令返回时文件可能还没写完
    for _ in range(60):
        if os.path.isfile(crx) and os.path.getsize(crx) > 0:
            break
        time.sleep(0.5)
    if not os.path.isfile(crx):
        raise SystemExit(
            "打包器没有产出 %s。\n"
            "常见原因：密钥不是该浏览器生成的（Invalid key file），"
            "或扩展目录不合法。" % crx
        )
    return crx, (pem if os.path.isfile(pem) else None)


def build(src, out_dir, key, browser):
    os.makedirs(out_dir, exist_ok=True)

    spki = rsa_public_spki_from_pem(key)
    key_b64 = base64.b64encode(spki).decode()
    ext_id = extension_id_from_pubkey(spki)

    tmp = tempfile.mkdtemp(prefix="superdog-crx-")
    build_dir = os.path.join(tmp, "src")
    os.makedirs(build_dir)
    for name in sorted(os.listdir(src)):
        if name.startswith("."):
            continue
        shutil.copy(os.path.join(src, name), os.path.join(build_dir, name))

    manifest_path = os.path.join(build_dir, "manifest.json")
    manifest = json.load(open(manifest_path, encoding="utf-8"))
    manifest["key"] = key_b64
    with open(manifest_path, "w", encoding="utf-8", newline="\n") as fh:
        json.dump(manifest, fh, ensure_ascii=False, indent=2)
        fh.write("\n")

    crx_tmp, _ = run_packer(browser, build_dir, key)
    info = parse_crx3(crx_tmp)

    # ---- 自校验 ----
    problems = []
    if info["pubkey"] != spki:
        problems.append("CRX 头里的公钥与签名密钥不一致（ID 会与预期不符）")
    packed = zipfile.ZipFile(io.BytesIO(info["payload"]))
    names = packed.namelist()
    for must in ("manifest.json", "background.js", "content.js"):
        if must not in names:
            problems.append("CRX 内缺少 %s" % must)
    packed_manifest = json.loads(packed.read("manifest.json"))
    if packed_manifest.get("key") != key_b64:
        problems.append("CRX 内 manifest 的 key 与签名公钥不一致（浏览器会拒绝安装）")
    if problems:
        raise SystemExit("自校验失败：\n  - " + "\n  - ".join(problems))

    crx_out = os.path.join(out_dir, CRX_NAME)
    shutil.copy(crx_tmp, crx_out)

    # 解压加载版（保留原厂 key -> 原 ID），方便不想装 CRX 的人
    zip_out = os.path.join(out_dir, ZIP_NAME)
    with zipfile.ZipFile(zip_out, "w", zipfile.ZIP_DEFLATED) as zf:
        for name in sorted(os.listdir(src)):
            if name.startswith("."):
                continue
            zf.write(os.path.join(src, name), name)

    orig_manifest = json.load(open(os.path.join(src, "manifest.json"), encoding="utf-8"))
    orig_id = None
    if orig_manifest.get("key"):
        orig_id = extension_id_from_pubkey(base64.b64decode(orig_manifest["key"]))

    lines = [
        "SuperDog Authentication Extension —— 构建信息",
        "构建时间：%s" % datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "打包器：%s" % browser,
        "",
        "[CRX 安装包] %s" % CRX_NAME,
        "  扩展 ID：%s" % ext_id,
        "  大小：%d 字节" % info["size"],
        "  SHA256：%s" % info["sha256"],
        "  注意：ID 由本项目签名密钥决定，与原厂不同，必须追加进宿主白名单：",
        "        powershell -ExecutionPolicy Bypass -File tools\\setup-native-host.ps1 -ExtensionId %s" % ext_id,
        "",
        "[解压加载版] %s" % ZIP_NAME,
        "  扩展 ID：%s" % (orig_id or "（manifest 无 key，按路径派生）"),
        "  用法：解压后「加载解压缩的扩展」，ID 与原厂一致，无需改白名单",
        "",
        "[签名密钥]",
        "  私钥路径：%s" % key,
        "  公钥指纹(SHA256)：%s" % hashlib.sha256(spki).hexdigest(),
        "  私钥不入库、不外传；丢失后重新构建会得到新的扩展 ID。",
    ]
    info_path = os.path.join(out_dir, "BUILD-INFO.txt")
    with open(info_path, "w", encoding="utf-8", newline="\n") as fh:
        fh.write("\n".join(lines) + "\n")

    shutil.rmtree(tmp, ignore_errors=True)
    return crx_out, zip_out, info_path, ext_id, info["sha256"]


def gen_key(browser, key_path):
    os.makedirs(os.path.dirname(key_path), exist_ok=True)
    tmp = tempfile.mkdtemp(prefix="superdog-key-")
    src = os.path.join(tmp, "src")
    os.makedirs(src)
    with open(os.path.join(src, "manifest.json"), "w", encoding="utf-8") as fh:
        json.dump({"manifest_version": 3, "name": "keygen", "version": "1.0"}, fh)
    _, pem = run_packer(browser, src, None)
    if not pem:
        raise SystemExit("浏览器没有生成 .pem")
    shutil.copy(pem, key_path)
    shutil.rmtree(tmp, ignore_errors=True)
    spki = rsa_public_spki_from_pem(key_path)
    print("已生成签名密钥：%s" % key_path)
    print("对应扩展 ID：%s" % extension_id_from_pubkey(spki))


def main():
    ap = argparse.ArgumentParser(description="构建 SuperDog MV3 扩展的 CRX3 安装包")
    ap.add_argument("--src", default=DEFAULT_SRC, help="扩展目录（默认 extension/）")
    ap.add_argument("--out", default=DEFAULT_OUT, help="输出目录（默认 dist/）")
    ap.add_argument("--key", default=DEFAULT_KEY, help="签名私钥 .pem（必须由浏览器打包器生成）")
    ap.add_argument("--browser", default=None, help="Chrome/Edge 可执行文件路径")
    ap.add_argument("--gen-key", action="store_true", help="让浏览器生成一把新的签名密钥后退出")
    args = ap.parse_args()

    browser = find_browser(args.browser)

    if args.gen_key:
        gen_key(browser, args.key)
        return

    if not os.path.isfile(args.key):
        raise SystemExit(
            "找不到签名密钥：%s\n先运行：python tools/build-crx.py --gen-key" % args.key
        )

    crx, zipp, info_path, ext_id, sha = build(args.src, args.out, args.key, browser)
    print("CRX      : %s" % crx)
    print("解压包   : %s" % zipp)
    print("构建信息 : %s" % info_path)
    print("扩展 ID  : %s" % ext_id)
    print("SHA256   : %s" % sha)
    print()
    print("安装 CRX 后必须把该 ID 加进本地消息宿主白名单：")
    print("  powershell -ExecutionPolicy Bypass -File tools\\setup-native-host.ps1 -ExtensionId %s" % ext_id)


if __name__ == "__main__":
    main()
