# -*- coding: utf-8 -*-
"""用户配置统一入口（config/profile.json）。

所有核心脚本通过本模块读取「路径 / 尺寸 / 条目 / 浏览器端口」，
不想每次改代码的人只需要改 profile.json（或用 scripts/setup_wizard.py 生成）。

查找顺序（优先级从高到低）：
  1. 环境变量 WP_WALLPAPER_PROFILE 指定的 json 文件
  2. <skill根>/config/profile.json
  3. 内置默认值（= 12星座壁纸：1440×3200、12项、CDP 9222）

命令行自检：
  python wp_config.py            # 打印生效配置（含解析后的路径）
  python wp_config.py --json     # 机器可读
"""
import os
import sys
import copy
import json

SKILL_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

ZODIAC_ITEMS = ["白羊座", "金牛座", "双子座", "巨蟹座", "狮子座", "处女座",
                "天秤座", "天蝎座", "射手座", "摩羯座", "水瓶座", "双鱼座"]

DEFAULTS = {
    "schema_version": 1,
    "preset": "zodiac_wallpaper",
    "deliverable": {
        "kind": "wallpaper",
        "count": 12,
        "width": 1440,
        "height": 3200,
        "items": ZODIAC_ITEMS,
        "file_prefix": "zodiac",
    },
    "storage": {
        "assets_root": "",
    },
    "image_provider": {
        "id": "chatgpt_web",        # chatgpt_web | manual
        "cdp_url": "http://127.0.0.1:9222",
        "chrome_path": "",
        "profile_dir": "",
        "download_dir": "",
    },
    "publisher": {
        "id": "wechat_mp",          # wechat_mp | export_only
    },
    "prompt": {
        "theme_file": "",
    },
}


def _deep_merge(base, over):
    out = copy.deepcopy(base)
    for k, v in (over or {}).items():
        if isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k] = _deep_merge(out[k], v)
        else:
            out[k] = v
    return out


def profile_path():
    p = os.environ.get("WP_WALLPAPER_PROFILE", "").strip()
    return p if p else os.path.join(SKILL_DIR, "config", "profile.json")


def default_assets_root():
    """未配置时的默认产物根目录：用户主目录下的 Pictures/WallpaperAssets（跨平台、不绑定某台机器）。"""
    home = os.path.expanduser("~")
    pictures = os.path.join(home, "Pictures")
    base = pictures if os.path.isdir(pictures) else home
    return os.path.join(base, "WallpaperAssets", "zodiac_wallpaper")


def load_profile(path=None):
    """返回合并默认值后的配置 dict。"""
    prof = copy.deepcopy(DEFAULTS)
    p = path or profile_path()
    if os.path.isfile(p):
        try:
            with open(p, "r", encoding="utf-8") as f:
                prof = _deep_merge(prof, json.load(f))
        except Exception as e:
            raise SystemExit("[wp_config] 读取配置失败 %s: %s" % (p, e))
    return prof


def assets_root(prof=None):
    prof = prof or load_profile()
    v = ((prof.get("storage") or {}).get("assets_root") or "").strip()
    return v or default_assets_root()


def dims(prof=None):
    d = (prof or load_profile()).get("deliverable") or {}
    return int(d.get("width", 1440)), int(d.get("height", 3200))


def count(prof=None):
    return int(((prof or load_profile()).get("deliverable") or {}).get("count", 12))


def items(prof=None):
    d = (prof or load_profile()).get("deliverable") or {}
    v = d.get("items")
    return list(v) if v else list(ZODIAC_ITEMS)


def file_prefix(prof=None):
    return str(((prof or load_profile()).get("deliverable") or {}).get("file_prefix", "zodiac"))


def cdp_url(prof=None):
    return str(((prof or load_profile()).get("image_provider") or {}).get("cdp_url", "http://127.0.0.1:9222"))


def cdp_port(prof=None):
    u = cdp_url(prof).rstrip("/")
    try:
        return int(u.rsplit(":", 1)[-1])
    except Exception:
        return 9222


def provider_id(prof=None):
    return str(((prof or load_profile()).get("image_provider") or {}).get("id", "chatgpt_web"))


def publisher_id(prof=None):
    return str(((prof or load_profile()).get("publisher") or {}).get("id", "wechat_mp"))


def theme_file(prof=None):
    return str(((prof or load_profile()).get("prompt") or {}).get("theme_file", "") or "").strip()


if __name__ == "__main__":
    p = load_profile()
    resolved = {
        "profile_path": profile_path(),
        "profile_exists": os.path.isfile(profile_path()),
        "preset": p.get("preset"),
        "deliverable": p.get("deliverable"),
        "assets_root": assets_root(p),
        "image_provider": p.get("image_provider"),
        "publisher": p.get("publisher"),
        "theme_file": theme_file(p),
    }
    if "--json" in sys.argv:
        print(json.dumps(resolved, ensure_ascii=False, indent=2))
    else:
        print("配置文件：%s%s" % (profile_path(), "" if resolved["profile_exists"] else "（不存在，使用内置默认）"))
        print("预设：%s  %sx%s × %s 张" % (resolved["preset"], resolved["deliverable"]["width"],
                                         resolved["deliverable"]["height"], resolved["deliverable"]["count"]))
        print("产物根目录：%s" % resolved["assets_root"])
        print("条目：%s" % "、".join(resolved["deliverable"]["items"]))
        print("生图方式：%s  CDP：%s" % (p["image_provider"]["id"], p["image_provider"]["cdp_url"]))
        print("发布渠道：%s" % p["publisher"]["id"])
        print("主题提示词：%s" % (resolved["theme_file"] or "（内置默认）"))
