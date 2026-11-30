#!/usr/bin/env python3
"""ProxMenux 简体中文自愈脚本。

在 ProxMenux 升级后重新注入中文。由 install.py 复制到
/root/.local/share/proxmenux-zh/restore.py 并由 cron 每 15 分钟调用。
幂等：只在中文注册缺失时改动文件。
"""
import argparse
import json
import pathlib
import subprocess
import time

BASE = pathlib.Path("/usr/local/share/proxmenux")
STORE = pathlib.Path("/root/.local/share/proxmenux-zh")
CHUNKS = BASE / "monitor-app/web/_next/static/chunks"
WEB = BASE / "monitor-app/web"
NM = BASE / "monitor-app/usr/bin/notification_manager.py"
CFG = BASE / "config.json"
MENU = BASE / "scripts/menus/config_menu.sh"

SNIPPET = (
    '<script>try{var k="proxmenux-ui-language",v=localStorage.getItem(k);'
    'if((!v||v==="en")&&!localStorage.getItem("__pm_zh_migrated")){'
    'localStorage.setItem(k,"zh");localStorage.setItem("__pm_zh_migrated","1")}}catch(e){}</script>'
)
LOG = []


def log(msg):
    LOG.append(time.strftime("%Y-%m-%d %H:%M:%S") + " " + msg)


def write_if_changed(path, text):
    old = path.read_text(encoding="utf-8") if path.exists() else None
    if old == text:
        return False
    path.write_text(text, encoding="utf-8")
    log("patched " + str(path))
    return True


def js_string(obj):
    raw = json.dumps(obj, ensure_ascii=True, separators=(",", ":"), sort_keys=False)
    return raw.replace("\\", "\\\\").replace("'", "\\'")


def patch_cli():
    changed = False
    src, dst = STORE / "lang_zh.json", BASE / "lang/zh.json"
    if src.exists():
        dst.parent.mkdir(parents=True, exist_ok=True)
        if not dst.exists() or dst.read_bytes() != src.read_bytes():
            dst.write_bytes(src.read_bytes())
            log("restored " + str(dst))
            changed = True
    if CFG.exists():
        cfg = json.loads(CFG.read_text(encoding="utf-8"))
        if cfg.get("language") in (None, "", "en"):
            cfg["language"] = "zh"
            write_if_changed(CFG, json.dumps(cfg, ensure_ascii=False, indent=2) + "\n")
    if MENU.exists():
        lines = MENU.read_text(encoding="utf-8").splitlines(keepends=True)
        if not any('"zh" "中文（简体）"' in line for line in lines):
            for i, line in enumerate(lines):
                if '"sv" "Svenska"' not in line or "3>&1 1>&2 2>&3)" not in line:
                    continue
                indent = line[:len(line) - len(line.lstrip())]
                prefix = line.rstrip("\n").split("3>&1 1>&2 2>&3)")[0]
                suffix = "\n" if line.endswith("\n") else ""
                lines[i] = prefix + "\\\n" + indent + '"zh" "中文（简体）" 3>&1 1>&2 2>&3)' + suffix
                write_if_changed(MENU, "".join(lines))
                changed = True
                break
    return changed


def patch_chunk(text, zh_catalog):
    changed = False
    old_lang = '{code:"sv",englishName:"Swedish",nativeName:"Svenska",status:"complete"}]'
    if 'code:"zh"' not in text and old_lang in text:
        text = text.replace(old_lang,
                            old_lang[:-1] + ',{code:"zh",englishName:"Chinese",nativeName:"中文（简体）",status:"complete"}]', 1)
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
            text = text[:j + 2] + ",zh:JSON.parse('" + js_string(zh_catalog) + "')" + text[j + 2:]
            changed = True
    old_ui = '{value:"sv",label:"Svenska"}];function lb'
    if 'value:"zh",label:"中文（简体）"' not in text and old_ui in text:
        text = text.replace(old_ui,
                            '{value:"sv",label:"Svenska"},{value:"zh",label:"中文（简体）"}];function lb', 1)
        changed = True
    return text, changed


def patch_monitor():
    changed = False
    cat = STORE / "messages_zh_common.json"
    if not cat.exists():
        log("ERROR: missing source catalog " + str(cat))
        return False
    zh_catalog = json.loads(cat.read_text(encoding="utf-8"))

    if CHUNKS.exists():
        for p in sorted(CHUNKS.glob("*.js")):
            try:
                t = p.read_text(encoding="utf-8")
            except Exception:
                continue
            if 'nativeName:"Svenska"' not in t and '{value:"sv",label:"Svenska"}' not in t:
                continue
            new, did = patch_chunk(t, zh_catalog)
            if did:
                write_if_changed(p, new)
                changed = True

    if NM.exists():
        t = NM.read_text(encoding="utf-8")
        old = "RUNTIME_NOTIFICATION_LANGUAGES = ('en', 'de', 'es', 'fr', 'it', 'pt', 'sk', 'sv')"
        if old in t and "'zh'" not in t:
            write_if_changed(NM, t.replace(old, old[:-1] + ", 'zh')", 1))
            changed = True

    for rel in ("index.html", "dashboard/index.html", "hardware/index.html", "404.html"):
        p = WEB / rel
        if p.exists():
            t = p.read_text(encoding="utf-8")
            if "__pm_zh_migrated" not in t and "</head>" in t:
                write_if_changed(p, t.replace("</head>", SNIPPET + "</head>", 1))
                changed = True
    return changed


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--force", action="store_true", help="强制重写语言包（即使已存在）")
    args = ap.parse_args()
    try:
        cli_changed = patch_cli()
        monitor_changed = patch_monitor()
        if monitor_changed:
            subprocess.run(["systemctl", "restart", "proxmenux-monitor"],
                           check=False, timeout=60)
            log("restarted proxmenux-monitor")
        log("cli_changed=%s monitor_changed=%s" % (cli_changed, monitor_changed))
    except Exception as exc:
        log("ERROR: %s: %s" % (type(exc).__name__, exc))
    print("\n".join(LOG))


if __name__ == "__main__":
    main()
