#!/usr/bin/env python3
"""ProxMenux 简体中文一键安装器 (ProxMenux Simplified Chinese Installer).

Usage:
    sudo python3 install.py            # 安装/更新中文（幂等）
    sudo python3 install.py --status   # 查看当前中文状态
    sudo python3 install.py --uninstall# 卸载中文，恢复原版
    sudo python3 install.py --no-cron  # 安装但不注册自愈 cron

支持 ProxMenux 原生安装布局（/usr/local/share/proxmenux）与 beta 安装。
所有被改文件在改动前备份为 .bak-zh-<timestamp>；升级后可用 restore.py 自愈。
"""
import argparse
import json
import pathlib
import shutil
import subprocess
import sys
import time

HERE = pathlib.Path(__file__).resolve().parent
LANG_SRC = HERE / "lang" / "zh.json"
MSG_SRC = HERE / "messages" / "zh" / "common.json"

BASE = pathlib.Path("/usr/local/share/proxmenux")
STORE = pathlib.Path("/root/.local/share/proxmenux-zh")
CRON_LINE = "*/15 * * * * /usr/bin/python3 /root/.local/share/proxmenux-zh/restore.py >> /var/log/proxmenux-zh-restore.log 2>&1"
SNIPPET = (
    '<script>try{var k="proxmenux-ui-language",v=localStorage.getItem(k);'
    'if((!v||v==="en")&&!localStorage.getItem("__pm_zh_migrated")){'
    'localStorage.setItem(k,"zh");localStorage.setItem("__pm_zh_migrated","1")}}catch(e){}</script>'
)

LOG = []
STAMP = time.strftime("%Y%m%d-%H%M%S")


def log(msg):
    LOG.append(msg)
    print(msg, flush=True)


def backup(path):
    bak = path.with_name(path.name + ".bak-zh-" + STAMP)
    if not bak.exists():
        shutil.copy2(path, bak)
        log("  备份: " + str(bak))
    return bak


def write_if_changed(path, data: bytes):
    if path.exists() and path.read_bytes() == data:
        return False
    if path.exists():
        backup(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    log("  写入: " + str(path))
    return True


def write_text_if_changed(path, text):
    return write_if_changed(path, text.encode("utf-8"))


def js_string(obj):
    raw = json.dumps(obj, ensure_ascii=True, separators=(",", ":"), sort_keys=False)
    return raw.replace("\\", "\\\\").replace("'", "\\'")


def detect_base():
    """探测 ProxMenux 安装根目录。"""
    candidates = [BASE, pathlib.Path("/usr/local/share/proxmenux-beta"),
                  pathlib.Path("/opt/proxmenux")]
    for c in candidates:
        if (c / "config.json").exists():
            return c
    # 兜底：找含 lang/ 与 monitor-app/ 的目录
    for root in (pathlib.Path("/usr/local/share"), pathlib.Path("/opt")):
        if not root.exists():
            continue
        for d in root.iterdir():
            if d.is_dir() and "proxmenux" in d.name.lower() and (d / "lang").exists():
                return d
    return None


def find_chunks(base):
    chunk_dir = base / "monitor-app/web/_next/static/chunks"
    if not chunk_dir.exists():
        return []
    hits = []
    for p in sorted(chunk_dir.glob("*.js")):
        try:
            t = p.read_text(encoding="utf-8")
        except Exception:
            continue
        # 语言注册 chunk (含 sv 语言条目 + sv catalog)
        if 'nativeName:"Svenska"' in t and "sv:JSON.parse('" in t:
            hits.append(("catalog", p))
        # 语言下拉 chunk
        elif '{value:"sv",label:"Svenska"}' in t and "function lb" in t:
            hits.append(("dropdown", p))
    return hits


def patch_chunk_catalog(text, zh_catalog):
    changed = False
    old_lang = '{code:"sv",englishName:"Swedish",nativeName:"Svenska",status:"complete"}]'
    if 'code:"zh"' not in text and old_lang in text:
        text = text.replace(
            old_lang,
            old_lang[:-1] + ',{code:"zh",englishName:"Chinese",nativeName:"中文（简体）",status:"complete"}]',
            1)
        changed = True

    marker = "sv:JSON.parse('"
    if "zh:JSON.parse('" not in text and marker in text:
        i = text.index(marker) + len(marker)
        j = i
        while j < len(text):
            if text[j] == "\\":
                j += 2
                continue
            if text[j] == "'":
                break
            j += 1
        if j < len(text) and text[j + 1] == ")" and text[j + 2:j + 4] == "}}":
            at = j + 2
            text = text[:at] + ",zh:JSON.parse('" + js_string(zh_catalog) + "')" + text[at:]
            changed = True
    return text, changed


def patch_chunk_dropdown(text):
    old_ui = '{value:"sv",label:"Svenska"}];function lb'
    if 'value:"zh",label:"中文（简体）"' in text and old_ui not in text:
        return text, False  # 已打补丁但结构已变，幂等
    if old_ui in text:
        return text.replace(old_ui,
                            '{value:"sv",label:"Svenska"},{value:"zh",label:"中文（简体）"}];function lb', 1), True
    return text, False


def patch_monitor(base):
    changed = False
    zh_catalog = json.loads(MSG_SRC.read_text(encoding="utf-8"))

    for kind, p in find_chunks(base):
        text = p.read_text(encoding="utf-8")
        if kind == "catalog":
            new, did = patch_chunk_catalog(text, zh_catalog)
        else:
            new, did = patch_chunk_dropdown(text)
        if did:
            write_text_if_changed(p, new)
            changed = True

    nm = base / "monitor-app/usr/bin/notification_manager.py"
    if nm.exists():
        t = nm.read_text(encoding="utf-8")
        old = "RUNTIME_NOTIFICATION_LANGUAGES = ('en', 'de', 'es', 'fr', 'it', 'pt', 'sk', 'sv')"
        if old in t and "'zh'" not in t:
            write_text_if_changed(nm, t.replace(old, old[:-1] + ", 'zh')", 1))
            changed = True

    web = base / "monitor-app/web"
    for rel in ("index.html", "dashboard/index.html", "hardware/index.html", "404.html"):
        p = web / rel
        if p.exists():
            t = p.read_text(encoding="utf-8")
            if "__pm_zh_migrated" not in t and "</head>" in t:
                write_text_if_changed(p, t.replace("</head>", SNIPPET + "</head>", 1))
                changed = True
    return changed


def patch_cli(base):
    changed = False
    if LANG_SRC.exists():
        dst = base / "lang/zh.json"
        if write_if_changed(dst, LANG_SRC.read_bytes()):
            changed = True

    cfg = base / "config.json"
    if cfg.exists():
        d = json.loads(cfg.read_text(encoding="utf-8"))
        if d.get("language") in (None, "", "en"):
            d["language"] = "zh"
            write_text_if_changed(cfg, json.dumps(d, ensure_ascii=False, indent=2) + "\n")
            changed = True

    # 语言菜单：config_menu.sh + 两个安装脚本
    for rel in ("scripts/menus/config_menu.sh", "install_proxmenux.sh", "install_proxmenux_beta.sh"):
        p = base / rel
        if not p.exists():
            continue
        t = p.read_text(encoding="utf-8")
        if '"zh" "中文（简体）"' in t:
            continue
        lines = t.splitlines(keepends=True)
        for i, line in enumerate(lines):
            if '"sv" "Svenska"' not in line or "3>&1 1>&2 2>&3)" not in line:
                continue
            indent = line[:len(line) - len(line.lstrip())]
            body = line.rstrip("\n")
            prefix = body.split("3>&1 1>&2 2>&3)")[0]
            suffix = "\n" if line.endswith("\n") else ""
            lines[i] = prefix + "\\\n" + indent + '"zh" "中文（简体）" 3>&1 1>&2 2>&3)' + suffix
            write_text_if_changed(p, "".join(lines))
            log("  语言菜单已加入中文: " + rel)
            changed = True
            break
    return changed


def install_cron():
    try:
        out = subprocess.run(["crontab", "-l"], capture_output=True, text=True, timeout=20).stdout
    except Exception:
        log("  ⚠ 无法读取 crontab，跳过自愈注册")
        return
    if "proxmenux-zh/restore.py" in out:
        log("  自愈 cron 已存在")
        return
    lines = [l for l in out.splitlines() if l.strip()]
    lines.append(CRON_LINE)
    subprocess.run(["crontab", "-"], input="\n".join(lines) + "\n", text=True, timeout=20)
    log("  已注册自愈 cron (每 15 分钟)")


def install(no_cron=False, skip_service=False):
    base = detect_base()
    if not base:
        log("✗ 未找到 ProxMenux 安装目录，请先安装 ProxMenux")
        return 1
    if not LANG_SRC.exists() or not MSG_SRC.exists():
        log("✗ 语言包缺失: " + str(LANG_SRC) + " / " + str(MSG_SRC))
        return 1
    log("检测到安装目录: " + str(base))

    # 自愈源（升级不会删除）
    STORE.mkdir(parents=True, exist_ok=True)
    shutil.copy2(LANG_SRC, STORE / "lang_zh.json")
    shutil.copy2(MSG_SRC, STORE / "messages_zh_common.json")
    restore_py = HERE / "src" / "restore.py"
    if restore_py.exists():
        shutil.copy2(restore_py, STORE / "restore.py")
        (STORE / "restore.py").chmod(0o755)
    log("自愈源已就绪: " + str(STORE))

    cli_changed = patch_cli(base)
    mon_changed = patch_monitor(base)
    log("CLI 变更=%s  Monitor 变更=%s" % (cli_changed, mon_changed))

    if not no_cron:
        install_cron()

    if mon_changed and not skip_service:
        subprocess.run(["systemctl", "restart", "proxmenux-monitor"], check=False, timeout=60)
        log("已重启 proxmenux-monitor")
    log("✓ 安装完成。请刷新浏览器 (Ctrl+F5) 查看中文界面。")
    return 0


def status():
    base = detect_base()
    if not base:
        log("✗ 未找到 ProxMenux 安装目录")
        return 1
    log("安装目录: " + str(base))
    cfg = base / "config.json"
    lang = json.loads(cfg.read_text(encoding="utf-8")).get("language") if cfg.exists() else None
    log("CLI 语言设置: " + str(lang))
    zh_json = base / "lang/zh.json"
    log("CLI 语言包: " + ("存在" if zh_json.exists() else "缺失"))
    menu = base / "scripts/menus/config_menu.sh"
    log("CLI 语言菜单中文选项: " + ("是" if menu.exists() and '"zh" "中文（简体）"' in menu.read_text(encoding="utf-8") else "否"))
    chunks = find_chunks(base)
    log("Monitor chunk 数: %d %s" % (len(chunks), [p.name for _, p in chunks]))
    for _, p in chunks:
        t = p.read_text(encoding="utf-8")
        log("  %s: catalog=%s dropdown=%s" % (
            p.name, "zh:JSON.parse('" in t, 'value:"zh",label:"中文（简体）"' in t))
    try:
        out = subprocess.run(["crontab", "-l"], capture_output=True, text=True, timeout=20).stdout
        log("自愈 cron: " + ("已注册" if "proxmenux-zh/restore.py" in out else "未注册"))
    except Exception:
        log("自愈 cron: 无法读取")
    r = subprocess.run(["systemctl", "is-active", "proxmenux-monitor"], capture_output=True, text=True)
    log("Monitor 服务: " + r.stdout.strip())
    return 0


def uninstall():
    base = detect_base()
    if not base:
        log("✗ 未找到 ProxMenux 安装目录")
        return 1
    log("卸载中文，恢复原版...")
    # 1. 删除 zh 语言包
    for p in (base / "lang/zh.json",):
        if p.exists():
            p.unlink()
            log("  删除 " + str(p))
    # 2. config 语言改回 en
    cfg = base / "config.json"
    if cfg.exists():
        d = json.loads(cfg.read_text(encoding="utf-8"))
        if d.get("language") == "zh":
            d["language"] = "en"
            write_text_if_changed(cfg, json.dumps(d, ensure_ascii=False, indent=2) + "\n")
            log("  CLI 语言恢复为 en")
    # 3. 从菜单移除中文选项
    for rel in ("scripts/menus/config_menu.sh", "install_proxmenux.sh", "install_proxmenux_beta.sh"):
        p = base / rel
        if not p.exists():
            continue
        lines = p.read_text(encoding="utf-8").splitlines(keepends=True)
        out = []
        skip = False
        for line in lines:
            if '"zh" "中文（简体）"' in line:
                continue
            if skip:
                skip = False
                continue
            out.append(line)
        write_text_if_changed(p, "".join(out))
    # 4. 恢复 chunk 备份
    for kind, p in find_chunks(base):
        # 找最近的本工具备份
        baks = sorted(p.parent.glob(p.name + ".bak-zh-*"))
        if baks:
            shutil.copy2(baks[-1], p)
            log("  恢复备份 " + baks[-1].name)
    # 5. 恢复通知白名单
    nm = base / "monitor-app/usr/bin/notification_manager.py"
    if nm.exists():
        t = nm.read_text(encoding="utf-8")
        t = t.replace(", 'zh')", ")")
        write_text_if_changed(nm, t)
    # 6. 移除 HTML 迁移脚本
    web = base / "monitor-app/web"
    for rel in ("index.html", "dashboard/index.html", "hardware/index.html", "404.html"):
        p = web / rel
        if p.exists():
            t = p.read_text(encoding="utf-8")
            if SNIPPET in t:
                write_text_if_changed(p, t.replace(SNIPPET, "", 1))
    # 7. 移除 cron
    try:
        out = subprocess.run(["crontab", "-l"], capture_output=True, text=True, timeout=20).stdout
        lines = [l for l in out.splitlines() if "proxmenux-zh/restore.py" not in l]
        subprocess.run(["crontab", "-"], input="\n".join(lines) + "\n", text=True, timeout=20)
        log("  自愈 cron 已移除")
    except Exception:
        pass
    # 8. 清理自愈源
    if STORE.exists():
        shutil.rmtree(STORE)
        log("  自愈源已清理: " + str(STORE))
    subprocess.run(["systemctl", "restart", "proxmenux-monitor"], check=False, timeout=60)
    log("✓ 卸载完成。请刷新浏览器查看英文界面。")
    return 0


def main():
    ap = argparse.ArgumentParser(description="ProxMenux 简体中文一键安装器")
    ap.add_argument("--status", action="store_true", help="查看状态")
    ap.add_argument("--uninstall", action="store_true", help="卸载中文")
    ap.add_argument("--no-cron", action="store_true", help="不注册自愈 cron")
    ap.add_argument("--skip-service", action="store_true", help="不重启 Monitor 服务")
    args = ap.parse_args()

    if os.geteuid() != 0:
        print("请以 root 运行 (sudo python3 install.py)")
        return 1

    if args.status:
        return status()
    if args.uninstall:
        return uninstall()
    return install(no_cron=args.no_cron, skip_service=args.skip_service)


if __name__ == "__main__":
    import os
    sys.exit(main())
