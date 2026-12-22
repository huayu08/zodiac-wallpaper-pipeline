# -*- coding: utf-8 -*-
"""2026-09-29 银白极光水晶 · 会话接管工具（坑52/53/65 人工接管路径）。

批次路径写死（坑⑲ / 61c）。会话 key 优先读环境变量 GEN_KEY，否则读批次目录下
`_session_key.txt`（`start` 命令自动写入）。
发消息一律走 auto_gen.Tab.send_text（真实聚焦 + Ctrl+V + 真实发送按钮，规则 #7）。

用法：
  python _gen_0929.py start           # 新开干净会话 + 挂参考图 + 发「主Prompt+第1批触发」
  python _gen_0929.py probe           # 只读：轮次数 + 全部图尺寸比例
  python _gen_0929.py sync            # 就地导出全部合格竖图到 _pool（内容 MD5 去重）
  python _gen_0929.py loop <起始序号>  # 逐星座串行单张（坑65 兜底主路径）
  python _gen_0929.py cover <msg.txt> # 在原会话请求 1922×818 封面
  python _gen_0929.py send <msg.txt>  # 发一条消息
"""
import os
import sys
import time
import builtins

_stdout_print = builtins.print


def print(*a, **k):                     # noqa: A001
    k.setdefault("flush", True)
    _stdout_print(*a, **k)


sys.path.insert(0, r"C:\Users\Administrator\.workbuddy\skills\zodiac-wallpaper-pipeline\scripts")
import auto_gen as ag                                  # noqa: E402
from playwright.sync_api import sync_playwright        # noqa: E402

BATCH = r"F:\WorkBuddyAssets\12星座壁纸\2026-09-29_银白极光水晶"
WALL_DIR = os.path.join(BATCH, "壁纸")
POOL = os.path.join(BATCH, "_pool")
REF = os.path.join(BATCH, "reference_image.png")
KEYFILE = os.path.join(BATCH, "_session_key.txt")

if os.environ.get("GEN_KEY"):
    KEY = os.environ["GEN_KEY"]
elif os.path.exists(KEYFILE):
    with open(KEYFILE, encoding="utf-8") as f:
        KEY = f.read().strip()
else:
    KEY = ""

SIGNS = [
    (1, "白羊座"), (2, "金牛座"), (3, "双子座"), (4, "巨蟹座"),
    (5, "狮子座"), (6, "处女座"), (7, "天秤座"), (8, "天蝎座"),
    (9, "射手座"), (10, "摩羯座"), (11, "水瓶座"), (12, "双鱼座"),
]

JS_ALL_IMGS = r"""() => {""" + ag.JS_IMG_HELPERS + r"""
  const seen = new Set(); const all = [];
  [...document.querySelectorAll('img')].forEach(im => {
    if (!isImg(im)) return;
    if (!(im.complete && im.naturalWidth)) return;
    const k = keyOf(im);
    if (seen.has(k)) return;
    seen.add(k);
    all.push({id: k, w: im.naturalWidth, h: im.naturalHeight,
              inUser: isAttachment(im),
              r: im.naturalWidth / im.naturalHeight});
  });
  return {all: all, nTurn: document.querySelectorAll('[data-turn-key]').length};
}"""


def get_tab():
    if not KEY:
        raise SystemExit("NO_KEY（先跑 start，或设 GEN_KEY）")
    p = sync_playwright().start()
    b = p.chromium.connect_over_cdp(ag.CDP)
    for ctx in b.contexts:
        for x in ctx.pages:
            if KEY in (x.url or ""):
                x.bring_to_front()
                return p, ag.Tab(x)
    raise SystemExit("NO_PAGE_FOR_KEY=%s" % KEY)


def wait_idle(tab, timeout=300):
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            labels = tab.page.evaluate(
                "() => [...document.querySelectorAll('form button')]"
                ".map(b => (b.getAttribute('aria-label') || ''))")
        except Exception:
            labels = []
        if not any("停止" in x for x in labels):
            return True
        tab.page.wait_for_timeout(3000)
    return False


def clear_composer(tab):
    try:
        tab.page.locator(ag.COMPOSER_SEL).first.click(timeout=10000)
        tab.page.wait_for_timeout(250)
        tab.page.keyboard.press("Control+A")
        tab.page.keyboard.press("Delete")
        tab.page.wait_for_timeout(300)
    except Exception:
        pass


def sync_pool(tab):
    """从页面底部向上滚动，**就地**导出所有「非附件合格竖图」到 _pool/<内容MD5>.png（坑65a）。"""
    import hashlib
    os.makedirs(POOL, exist_ok=True)
    seen = set()
    fresh = 0
    tried = 0
    try:
        tab.page.mouse.wheel(0, 999999)
    except Exception:
        pass
    tab.page.wait_for_timeout(2500)
    for _ in range(26):
        try:
            r = tab.page.evaluate(JS_ALL_IMGS)
        except Exception:
            r = {"all": []}
        for x in r["all"]:
            if x["inUser"] or not (0.30 <= x["r"] <= 0.65):
                continue
            if x["id"] in seen:
                continue
            seen.add(x["id"])
            tried += 1
            tmp = os.path.join(POOL, "_tmp_dl.png")
            try:
                tab.export_by_id(x["id"], tmp)
            except Exception:
                continue
            with open(tmp, "rb") as f:
                h = hashlib.md5(f.read()).hexdigest()[:10]
            dst = os.path.join(POOL, "%s.png" % h)
            if os.path.exists(dst):
                os.remove(tmp)
            else:
                os.replace(tmp, dst)
                fresh += 1
                print("  + %s %4dx%-5d" % (h, x["w"], x["h"]))
        try:
            tab.page.mouse.wheel(0, -1200)
        except Exception:
            pass
        tab.page.wait_for_timeout(700)
    n = len([f for f in os.listdir(POOL) if f.endswith(".png")])
    print("POOL=%d 新增=%d 尝试=%d" % (n, fresh, tried))
    return fresh


def export_ordered(tab):
    """按 DOM 顺序导出全部「非附件合格竖图」→ 壁纸/tmp_NN.png。

    就地导出（看到即导出）：先滚到顶，再逐步向下滚，每步对本视口新出现的合格图立即导出，
    规避长会话虚拟滚动卸载导致的 not-found（坑65a）。
    """
    os.makedirs(WALL_DIR, exist_ok=True)
    seen = set()
    n = 0
    try:
        tab.page.mouse.wheel(0, -999999)
    except Exception:
        pass
    tab.page.wait_for_timeout(2500)
    for _ in range(40):
        try:
            r = tab.page.evaluate(JS_ALL_IMGS)
        except Exception:
            r = {"all": []}
        for x in r["all"]:
            if x["inUser"] or not (0.30 <= x["r"] <= 0.65):
                continue
            if x["id"] in seen:
                continue
            seen.add(x["id"])
            n += 1
            out = os.path.join(WALL_DIR, "tmp_%02d.png" % n)
            try:
                tab.export_by_id(x["id"], out)
                print("  %02d %4dx%-5d r=%.2f -> %s" % (n, x["w"], x["h"], x["r"], os.path.basename(out)))
            except Exception as e:
                print("  %02d 导出失败 %s" % (n, str(e).splitlines()[0][:80]))
                n -= 1
                seen.discard(x["id"])
        try:
            tab.page.mouse.wheel(0, 1400)
        except Exception:
            pass
        tab.page.wait_for_timeout(600)
    print("ORDERED_EXPORT=%d" % n)
    return n


def cmd_export():
    p, tab = get_tab()
    if os.environ.get("GEN_KEY") or True:
        pass
    export_ordered(tab)
    p.stop()


def cmd_start():
    p, tab = ag.open_session_with_ref(REF, "本批新会话")
    url = tab.page.url or ""
    with open(KEYFILE, "w", encoding="utf-8") as f:
        f.write(url.rstrip("/").split("/")[-1])
    print("URL=%s" % url)
    print("KEY=%s" % open(KEYFILE, encoding="utf-8").read().strip())
    text = ag.PLAN_PREFIX + ag.MAIN_PROMPT + "\n\n" + ag.BATCH1_MSG
    tab.send_text(text, "主Prompt+第1批触发")
    print("SENT_COMBINED")
    p.stop()


def cmd_probe():
    p, tab = get_tab()
    r = tab.page.evaluate(JS_ALL_IMGS)
    print("KEY=%s nTurn=%d totalImgs=%d" % (KEY, r["nTurn"], len(r["all"])))
    n = 0
    for x in r["all"]:
        ok = (not x["inUser"]) and 0.30 <= x["r"] <= 0.65
        if ok:
            n += 1
        print("   %-44s %4dx%-5d r=%.2f inUser=%s %s"
              % (x["id"][:42], x["w"], x["h"], x["r"], x["inUser"],
                 "WALLPAPER" if ok else ("ATTACH" if x["inUser"] else "other")))
    print("WALLPAPER_COUNT=%d" % n)
    try:
        labels = tab.page.evaluate(
            "() => [...document.querySelectorAll('form button')]"
            ".map(b => (b.getAttribute('aria-label') || ''))")
        print("BTN_LABELS=%s" % [x for x in labels if x])
    except Exception:
        pass
    p.stop()


def cmd_loop():
    start = int(sys.argv[2]) if len(sys.argv) > 2 else 1
    p, tab = get_tab()
    print("会话锁定 %s，从序号 %d 开始" % (KEY, start))
    for idx, sign in SIGNS:
        if idx < start:
            continue
        msg = ("严格沿用上面完全一致的统一画风、人物设定、配色与光影，只生成 1 张 **%s** 的"
               "独立竖版手机壁纸：竖版 9:20，画面铺满无黑边，只出现一位成年角色，"
               "并清晰呈现该星座的象征物与性格气质；不出现任何文字、时间、电量、Logo、水印。"
               "严禁拼图、多宫格、一次输出多张 —— 只输出这 1 张单图。" % sign)
        wait_idle(tab, timeout=300)
        clear_composer(tab)
        print("[%s] → 请求 %02d %s" % (time.strftime("%H:%M:%S"), idx, sign))
        try:
            tab.send_text(msg, "单张 %s" % sign)
        except Exception as e:
            print("  发送失败：%s" % str(e).splitlines()[0][:120])
            wait_idle(tab, timeout=180)
            continue
        time.sleep(90)
        wait_idle(tab, timeout=300)
        print("  捞池…")
        sync_pool(tab)
    print("循环结束")
    p.stop()


def cmd_cover():
    with open(sys.argv[2], encoding="utf-8") as f:
        text = f.read().strip()
    out = os.path.join(BATCH, "封面", "wechat_cover.png")
    os.makedirs(os.path.dirname(out), exist_ok=True)
    p, tab = get_tab()
    wait_idle(tab, timeout=300)
    clear_composer(tab)
    before = set()
    try:
        r = tab.page.evaluate(JS_ALL_IMGS)
        before = {x["id"] for x in r["all"]}
    except Exception:
        pass
    tab.send_text(text, "封面")
    got = None
    deadline = time.time() + 600
    while time.time() < deadline:
        try:
            tab.page.mouse.wheel(0, 999999)
        except Exception:
            pass
        tab.page.wait_for_timeout(2500)
        r = tab.page.evaluate(JS_ALL_IMGS)
        wide = [x for x in r["all"]
                if (not x["inUser"]) and x["r"] > 1.5 and x["id"] not in before]
        if wide:
            got = wide[-1]
            break
        tab.page.wait_for_timeout(4000)
    if not got:
        print("COVER_TIMEOUT")
        p.stop()
        raise SystemExit(7)
    tab.export_by_id(got["id"], out)
    print("COVER %dx%d r=%.2f -> %s" % (got["w"], got["h"], got["r"], out))
    p.stop()


def main():
    cmd = sys.argv[1]
    if cmd == "start":
        return cmd_start()
    if cmd == "probe":
        return cmd_probe()
    if cmd == "export":
        return cmd_export()
    if cmd == "sync":
        p, tab = get_tab()
        sync_pool(tab)
        p.stop()
        return
    if cmd == "loop":
        return cmd_loop()
    if cmd == "cover":
        return cmd_cover()
    if cmd == "send":
        with open(sys.argv[2], encoding="utf-8") as f:
            text = f.read().strip()
        p, tab = get_tab()
        tab.send_text(text, "补图")
        print("SENT len=%d" % len(text))
        p.stop()
        return
    raise SystemExit("unknown cmd: %s" % cmd)


if __name__ == "__main__":
    main()
