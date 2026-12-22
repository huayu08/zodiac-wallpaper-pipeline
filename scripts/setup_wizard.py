# -*- coding: utf-8 -*-
"""首次使用引导向导：逐项问清「交付什么 / 存哪 / 怎么生图 / 发到哪 / 什么主题」，
每项当场验证，最后写出 config/profile.json。之后所有脚本都读这份配置。

用法：
  python setup_wizard.py            # 交互式引导（推荐第一次用这个）
  python setup_wizard.py --yes      # 全部采用默认值（无人值守 / 快速体验）
  python setup_wizard.py --check    # 只做环境自检，不写配置
  python setup_wizard.py --force    # 覆盖已有 config/profile.json
  python setup_wizard.py --show     # 查看当前生效配置

交互中直接回车 = 用方括号里的默认值。
"""
import os
import sys
import json
import socket
import argparse
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import wp_config

SKILL_DIR = wp_config.SKILL_DIR
CONF_DIR = os.path.join(SKILL_DIR, "config")
CONF_PATH = os.path.join(CONF_DIR, "profile.json")
THEMES_DIR = os.path.join(SKILL_DIR, "references", "themes")

# 预置交付方案（可按需加新 preset）
PRESETS = {
    "1": {
        "key": "zodiac_wallpaper",
        "label": "12 星座壁纸 9:20 1440×3200（本仓库默认 / 已校准）",
        "deliverable": {
            "kind": "wallpaper", "count": 12, "width": 1440, "height": 3200,
            "items": list(wp_config.ZODIAC_ITEMS), "file_prefix": "zodiac",
        },
        "assets_subdir": "12星座壁纸",
    },
    "2": {
        "key": "calendar_9x16",
        "label": "12 个月日历壁纸 9:16 1080×1920（需自行适配宫格/文案）",
        "deliverable": {
            "kind": "calendar", "count": 12, "width": 1080, "height": 1920,
            "items": ["一月", "二月", "三月", "四月", "五月", "六月",
                      "七月", "八月", "九月", "十月", "十一月", "十二月"],
            "file_prefix": "calendar",
        },
        "assets_subdir": "日历壁纸",
    },
}
def _input(prompt, default=""):
    try:
        v = input(prompt).strip()
    except EOFError:
        v = ""
    return v or default


def _pick(prompt, default):
    v = _input(prompt, str(default)).strip()
    return v if v else str(default)


def probe_cdp(url, timeout=1.5):
    """返回 /json/version 的 dict（浏览器在线），否则 None。"""
    try:
        with urllib.request.urlopen(url.rstrip("/") + "/json/version", timeout=timeout) as r:
            return json.loads(r.read().decode("utf-8", "ignore"))
    except Exception:
        return None


def cdp_pages(url, timeout=1.5):
    try:
        with urllib.request.urlopen(url.rstrip("/") + "/json/list", timeout=timeout) as r:
            return [t.get("url", "") for t in json.loads(r.read().decode("utf-8", "ignore"))
                    if t.get("type") == "page"]
    except Exception:
        return []


def check_writable(path):
    try:
        os.makedirs(path, exist_ok=True)
        p = os.path.join(path, "._write_test_%d" % os.getpid())
        with open(p, "w", encoding="utf-8") as f:
            f.write("ok")
        os.remove(p)
        return True, ""
    except Exception as e:
        return False, str(e)


def default_root(subdir):
    home = os.path.expanduser("~")
    pictures = os.path.join(home, "Pictures")
    base = os.path.join(pictures if os.path.isdir(pictures) else home, "WallpaperAssets")
    return os.path.join(base, subdir)


def list_themes():
    if not os.path.isdir(THEMES_DIR):
        return []
    return sorted(f for f in os.listdir(THEMES_DIR) if f.endswith(".md"))


def env_report():
    """环境自检打印（--check / 向导开头都用它）。"""
    lines = []
    lines.append("Python: %s" % sys.version.split()[0])
    try:
        import PIL
        lines.append("Pillow: OK (%s)" % getattr(PIL, "__version__", "?"))
    except Exception:
        lines.append("Pillow: 缺失 → pip install pillow")
    try:
        import numpy  # noqa: F401
        lines.append("numpy: OK")
    except Exception:
        lines.append("numpy: 缺失 → pip install numpy")
    try:
        import playwright  # noqa: F401
        lines.append("playwright: OK")
    except Exception:
        lines.append("playwright: 缺失（只有 ChatGPT 自动生图路径需要）→ pip install playwright && playwright install chromium")
    prof = wp_config.load_profile()
    url = wp_config.cdp_url(prof)
    ver = probe_cdp(url)
    if ver:
        lines.append("浏览器 CDP %s: 在线（%s）" % (url, ver.get("Browser", "?")))
        pages = cdp_pages(url)
        lines.append("  - 已打开页面数：%d；含公众号后台：%s；含 chatgpt：%s" % (
            len(pages),
            any("mp.weixin.qq.com" in u for u in pages),
            any("chatgpt.com" in u for u in pages)))
    else:
        lines.append("浏览器 CDP %s: 未连上（ChatGPT 自动路径需要：先 python ensure_browser.py）" % url)
    p = wp_config.profile_path()
    lines.append("配置文件：%s（%s）" % (p, "存在" if os.path.isfile(p) else "不存在，将使用内置默认"))
    return "\n".join(lines)


def ask_yes_no(prompt, default=True):
    d = "Y/n" if default else "y/N"
    v = _input(prompt + " [%s] " % d, "").strip().lower()
    if not v:
        return default
    return v in ("y", "yes", "是", "1", "true")


def run_interactive():
    print("=" * 58)
    print("  壁纸工作流 · 首次使用引导（直接回车 = 用默认值）")
    print("=" * 58)
    print("\n[环境自检]")
    print(env_report())
    print()

    # ---- 1. 交付物 ----
    print("【1/5】交付什么？")
    for k, v in PRESETS.items():
        print("  [%s] %s" % (k, v["label"]))
    print("  [3] 自定义（张数 / 尺寸 / 条目名）")
    pick = _pick("  选择 [1]: ", "1")
    if pick in PRESETS:
        preset = PRESETS[pick]
        deliverable = dict(preset["deliverable"])
        subdir = preset["assets_subdir"]
        preset_key = preset["key"]
    else:
        preset_key = "custom"
        n = int(_pick("  张数 [12]: ", "12"))
        w = int(_pick("  单张宽度 px [1440]: ", "1440"))
        h = int(_pick("  单张高度 px [3200]: ", "3200"))
        items_raw = _input("  条目名（逗号分隔，例如 一月,二月,...）[留空=序号1..N]: ", "")
        items = [x.strip() for x in items_raw.replace("，", ",").split(",") if x.strip()]
        if not items:
            items = ["%02d" % i for i in range(1, n + 1)]
        deliverable = {"kind": "wallpaper", "count": len(items), "width": w, "height": h,
                       "items": items, "file_prefix": "item"}
        subdir = "壁纸产物"
        print("  已设定：%d 张 × %dx%d，条目：%s" % (len(items), w, h, "、".join(items)))

    # ---- 2. 保存目录 ----
    print("\n【2/5】产物（批次文件夹 / 参考图 / 壁纸 / 封面）存到哪个根目录？")
    default_root_path = default_root(subdir)
    root = _input("  路径 [%s]: " % default_root_path, default_root_path)
    ok, err = check_writable(root)
    if not ok:
        print("  ❌ 目录不可写：%s" % err)
        root = _input("  换个路径（否则用默认）[%s]: " % default_root_path, default_root_path)
        ok2, err2 = check_writable(root)
        if not ok2:
            print("  ❌ 仍然不可写：%s —— 配置仍会写入，但跑之前请先修好目录权限" % err2)
    else:
        print("  ✅ 可写")

    # ---- 3. 生图方式 ----
    print("\n【3/5】图从哪来？（生图方式）")
    print("  [1] ChatGPT 网页版自动生图（CDP 连你已登录的浏览器；本仓库原生支持）")
    print("  [2] 手动导入（你在任何工具里出图——豆包/即梦/Midjourney 等——把图放进 壁纸/ 后再校验存档）")
    prov = _pick("  选择 [1]: ", "1")
    if prov == "2":
        provider_id = "manual"
        print("  → 手动导入模式：生图步骤由你在外部完成，之后用 manual_ingest.py 走质检/命名/对照表。")
    else:
        provider_id = "chatgpt_web"
        print("  → 检测 CDP 9222 ……")
        ver = probe_cdp("http://127.0.0.1:9222")
        if ver:
            print("  ✅ 浏览器在线（%s）" % ver.get("Browser", "?"))
            pages = cdp_pages("http://127.0.0.1:9222")
            if any("chatgpt.com" in u for u in pages):
                print("  ✅ 已看到 chatgpt.com 标签页")
            else:
                print("  ⚠️ 没看到 chatgpt.com 标签页：跑之前先在浏览器里打开 chatgpt.com 并登录")
        else:
            print("  ⚠️ CDP 9222 连不上：先运行  python ensure_browser.py  并按提示登录 ChatGPT；")
            print("     如果卡住，也可以改用 [2] 手动导入。")

    # ---- 4. 发布渠道 ----
    print("\n【4/5】成品发到哪里？（发布渠道）")
    print("  [1] 微信公众号草稿（公众号后台需先登录；自动走排版→校验→存稿）")
    print("  [2] 仅导出到本地（不碰公众号）")
    pub = _pick("  选择 [1]: ", "1")
    publisher_id = "wechat_mp" if pub != "2" else "export_only"
    if publisher_id == "wechat_mp":
        pages = cdp_pages("http://127.0.0.1:9222")
        if any("mp.weixin.qq.com" in u for u in pages):
            print("  ✅ 看到公众号后台标签页")
        else:
            print("  ⚠️ 浏览器里没看到 mp.weixin.qq.com 标签页：跑存稿前请先登录公众号后台")

    # ---- 5. 主题提示词 ----
    print("\n【5/5】主题提示词（画风 + 每张画什么）")
    themes = list_themes()
    print("  [0] 内置默认（12 星座通用版，无额外主题）")
    for i, t in enumerate(themes, 1):
        print("  [%d] references/themes/%s" % (i, t))
    print("  [c] 自定义文件路径")
    t = _pick("  选择 [0]: ", "0")
    theme_file = ""
    if t.isdigit() and 1 <= int(t) <= len(themes):
        theme_file = "references/themes/" + themes[int(t) - 1]
    elif t.lower() == "c":
        theme_file = _input("  主题文件路径（相对 skill 根目录或绝对路径）: ", "")
    if theme_file:
        print("  使用主题：%s" % theme_file)
    else:
        print("  使用内置默认主题")

    # ---- 写配置 ----
    prof = {
        "schema_version": 1,
        "preset": preset_key,
        "deliverable": deliverable,
        "storage": {"assets_root": root},
        "image_provider": {"id": provider_id, "cdp_url": "http://127.0.0.1:9222"},
        "publisher": {"id": publisher_id},
        "prompt": {"theme_file": theme_file},
    }
    os.makedirs(CONF_DIR, exist_ok=True)
    with open(CONF_PATH, "w", encoding="utf-8") as f:
        json.dump(prof, f, ensure_ascii=False, indent=2)
    print("\n✅ 配置已写入：%s" % CONF_PATH)
    print_next_steps(prof)
    return 0


def write_default():
    d = {
        "schema_version": 1,
        "preset": "zodiac_wallpaper",
        "deliverable": dict(PRESETS["1"]["deliverable"]),
        "storage": {"assets_root": default_root(PRESETS["1"]["assets_subdir"])},
        "image_provider": {"id": "chatgpt_web", "cdp_url": "http://127.0.0.1:9222"},
        "publisher": {"id": "wechat_mp"},
        "prompt": {"theme_file": ""},
    }
    os.makedirs(CONF_DIR, exist_ok=True)
    with open(CONF_PATH, "w", encoding="utf-8") as f:
        json.dump(d, f, ensure_ascii=False, indent=2)
    print("已按默认值写入：%s" % CONF_PATH)
    print_next_steps(d)


def print_next_steps(prof):
    root = (prof.get("storage") or {}).get("assets_root")
    prov = (prof.get("image_provider") or {}).get("id")
    print("\n下一步：")
    print("  1) 把参考图放到批次目录：%s\\<日期>_<风格>\\reference_image.jpg" % root)
    print("     （同时建好 壁纸\\ 与 封面\\ 两个空子目录）")
    if prov == "chatgpt_web":
        print("  2) cd scripts && python auto_gen.py        # 一条龙：生图→校验→排版→存稿")
        print("     挂了就再跑一次（自动断点续跑）；细看步骤读 SKILL.md 的 Step 0~8")
    else:
        print("  2) 自己用任意工具出图，把成图放进 <批次目录>\\壁纸\\（按条目顺序命名或排序）")
        print("  3) cd scripts && python manual_ingest.py   # 质检→改名→写命名对照表")
        print("     之后若要发公众号，按 SKILL.md 的 Step 5~7 走")
    print("  随时查看生效配置：python wp_config.py")


def main():
    ap = argparse.ArgumentParser(description="壁纸工作流 · 首次使用引导")
    ap.add_argument("--yes", action="store_true", help="全部采用默认值，不交互")
    ap.add_argument("--check", action="store_true", help="只做环境自检，不写配置")
    ap.add_argument("--show", action="store_true", help="显示当前生效配置")
    ap.add_argument("--force", action="store_true", help="覆盖已有配置")
    args = ap.parse_args()

    if args.show:
        os.system('"%s" "%s"' % (sys.executable, os.path.join(os.path.dirname(os.path.abspath(__file__)), "wp_config.py")))
        return 0
    if args.check:
        print(env_report())
        return 0
    if os.path.isfile(CONF_PATH) and not args.force and not args.yes:
        print("检测到已存在配置：%s" % CONF_PATH)
        if not ask_yes_no("要重新引导并覆盖它吗？", default=False):
            print("保留原配置。查看：python setup_wizard.py --show")
            return 0
    if args.yes:
        write_default()
        return 0
    return run_interactive()


if __name__ == "__main__":
    sys.exit(main())
