# -*- coding: utf-8 -*-
"""2026-09-28 霓虹粉紫镜光批次 · 会话接管工具（坑52/53 的人工接管路径）。

会话锁定 KEY=6aba234e（坑㊽：不按"图最多"挑页）；批次路径写死（坑⑲ / 61c）。
发消息一律走 auto_gen.Tab.send_text（真实聚焦 + Ctrl+V + 真实发送按钮，规则 #7）。

用法：
  python _gen_0928.py send <msg.txt>      # 在原会话发一条消息（文本从文件读，规避中文 argv）
  python _gen_0928.py wait <N>            # 等整个会话"非附件合格竖图" >= N（最多 900s）
  python _gen_0928.py export <prefix>     # 按 DOM 顺序导出会话全部合格竖图 → 壁纸/<prefix>_NN.png
  python _gen_0928.py state               # 只读状态：轮次数 / 各图尺寸比例
"""
import os
import sys
import time

import builtins

_stdout_print = builtins.print


def print(*a, **k):                     # noqa: A001  日志一律实时落盘，避免块缓冲看不到进度
    k.setdefault("flush", True)
    _stdout_print(*a, **k)

sys.path.insert(0, r"C:\Users\Administrator\.workbuddy\skills\zodiac-wallpaper-pipeline\scripts")
import auto_gen as ag                                  # noqa: E402
from playwright.sync_api import sync_playwright        # noqa: E402

KEY = os.environ.get("GEN_KEY", "6aba234e")
BATCH = r"F:\WorkBuddyAssets\12星座壁纸\2026-09-28_霓虹粉紫镜光"
WALL_DIR = os.path.join(BATCH, "壁纸")
REF = os.path.join(BATCH, "reference_image.jpg")

# 整个会话（不限"最后一条 user"）的全部图，按 DOM 顺序，带附件标记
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
              nTurn: document.querySelectorAll('[data-turn-key]').length,
              r: im.naturalWidth / im.naturalHeight});
  });
  return {all: all, nTurn: document.querySelectorAll('[data-turn-key]').length};
}"""


def get_tab():
    p = sync_playwright().start()
    b = p.chromium.connect_over_cdp(ag.CDP)
    for ctx in b.contexts:
        for x in ctx.pages:
            if KEY in (x.url or ""):
                x.bring_to_front()
                return p, ag.Tab(x)
    raise SystemExit("NO_PAGE_FOR_KEY=%s" % KEY)


def scanall(tab, steps=16, wait=900):
    """从头滚到尾累积收集「非附件合格竖图」，规避虚拟滚动导致的计数抖动（坑㊹）。"""
    try:
        tab.page.mouse.wheel(0, -80000)
    except Exception:
        pass
    tab.page.wait_for_timeout(1800)
    seen = set()
    out = []
    for _ in range(steps):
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
            out.append(x)
        try:
            tab.page.mouse.wheel(0, 1500)
        except Exception:
            pass
        tab.page.wait_for_timeout(wait)
    return out


def collect(tab, rounds=6, gap=2500):
    """滚动 + 轮询，返回最新一次「非附件 + 比例 0.30~0.65」的合格竖图列表。"""
    imgs = []
    for _ in range(rounds):
        tab.scroll_bottom()
        tab.page.wait_for_timeout(gap)
        r = tab.page.evaluate(JS_ALL_IMGS)
        imgs = [x for x in r["all"] if (not x["inUser"]) and 0.30 <= x["r"] <= 0.65]
    return imgs


def wait_idle(tab, timeout=300):
    """等 ChatGPT 不在生成中（发送按钮 aria-label 不再是「停止」）。"""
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
    """从页面底部向上滚动，**就地**导出所有「非附件合格竖图」到 _pool/<内容MD5>.png。

    为什么就地导出：长会话虚拟滚动会把图卸载，`scanall` 先记 id 再回头导出会大面积
    `not-found`（2026-09-28 实测：摩羯座那轮 9 张全部导出失败）。改为「看到即导出」。
    """
    import hashlib
    pool = os.path.join(BATCH, "_pool")
    os.makedirs(pool, exist_ok=True)
    seen = set()
    fresh = 0
    tried = 0
    try:
        tab.page.mouse.wheel(0, 999999)          # 先到底：新图在底部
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
            tmp = os.path.join(pool, "_tmp_dl.png")
            try:
                tab.export_by_id(x["id"], tmp)
            except Exception:
                continue                          # 图已卸载，等它重新进入视口再试
            with open(tmp, "rb") as f:
                h = hashlib.md5(f.read()).hexdigest()[:10]
            dst = os.path.join(pool, "%s.png" % h)
            if os.path.exists(dst):
                os.remove(tmp)
            else:
                os.replace(tmp, dst)
                fresh += 1
                print("  + %s %4dx%-5d" % (h, x["w"], x["h"]))
        try:
            tab.page.mouse.wheel(0, -1200)        # 逐步向上滚
        except Exception:
            pass
        tab.page.wait_for_timeout(700)
    n = len([f for f in os.listdir(pool) if f.endswith(".png")])
    print("POOL=%d 新增=%d 尝试=%d" % (n, fresh, tried))
    return fresh


def main():
    cmd = sys.argv[1]
    if cmd == "cover":
        # 在原生成会话请求 1922×818 封面（坑㊼：原会话才风格统一）
        with open(sys.argv[2], encoding="utf-8") as f:
            text = f.read().strip()
        out = os.path.join(BATCH, "封面", "wechat_cover.png")
        os.makedirs(os.path.dirname(out), exist_ok=True)
        p, tab = get_tab()
        wait_idle(tab, timeout=240)
        clear_composer(tab)
        before = {x["id"] for x in scanall(tab, steps=8, wait=600)}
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
        return
    if cmd == "clear":
        p, tab = get_tab()
        try:
            tab.page.locator(ag.COMPOSER_SEL).first.click(timeout=15000)
            tab.page.wait_for_timeout(300)
            tab.page.keyboard.press("Control+A")
            tab.page.keyboard.press("Delete")
            tab.page.wait_for_timeout(400)
        except Exception as e:
            print("clear fail: %s" % str(e).splitlines()[0][:100])
        print("COMPOSER_LEN=%d" % len(tab._composer_text() or ""))
        p.stop()
        return
    if cmd == "sync":
        p, tab = get_tab()
        sync_pool(tab)
        p.stop()
        return
    if cmd == "scanall":
        p, tab = get_tab()
        imgs = scanall(tab)
        print("SCAN_TOTAL=%d" % len(imgs))
        for i, x in enumerate(imgs, 1):
            print("  %02d %4dx%-5d r=%.2f id=%s" % (i, x["w"], x["h"], x["r"], x["id"][:46]))
        p.stop()
        return
    if cmd == "newchat":
        # 新开干净会话 + 挂参考图 + 发「主Prompt+第1批触发」（坑㉝ 用户兜底技巧）
        p, tab = ag.open_session_with_ref(REF, "新会话")
        text = ag.PLAN_PREFIX + ag.MAIN_PROMPT + "\n\n" + ag.BATCH1_MSG
        tab.send_text(text, "主Prompt+第1批触发")
        print("NEW_URL=%s" % tab.page.url)
        print("NEW_KEY=%s" % tab.page.url.rstrip("/").split("/")[-1][:8])
        p.stop()
        return
    if cmd == "one":
        # 逐星座单张（末位兜底）：发一条只请求 1 张 XX 座的消息，等到新图出现即返回
        sign = sys.argv[2]
        p, tab = get_tab()
        before = len(collect(tab, rounds=2, gap=2000))
        msg = ("严格沿用上面完全一致的统一画风、人物设定、配色与光影，只生成 1 张 **%s** 的"
               "独立竖版手机壁纸：竖版 9:20，画面铺满无黑边，只出现一位成年角色且带该星座的"
               "象征物与性格气质，不出现任何文字、时间、电量、Logo、水印。"
               "严禁拼图、多宫格、一次输出多张 —— 只输出这 1 张单图。" % sign)
        tab.send_text(msg, "单张 %s" % sign)
        deadline = time.time() + 420
        while time.time() < deadline:
            imgs = collect(tab, rounds=1, gap=2500)
            if len(imgs) > before:
                x = imgs[-1]
                print("NEW %4dx%-5d r=%.2f id=%s" % (x["w"], x["h"], x["r"], x["id"][:24]))
                break
            tab.page.wait_for_timeout(4000)
        else:
            print("TIMEOUT_NO_NEW")
            p.stop()
            raise SystemExit(6)
        p.stop()
        return
    if cmd == "send":
        with open(sys.argv[2], encoding="utf-8") as f:
            text = f.read().strip()
        if not text:
            raise SystemExit("EMPTY_MSG")
        p, tab = get_tab()
        tab.send_text(text, "补图/第2批")
        print("SENT len=%d" % len(text))
        p.stop()
        return
    if cmd == "wait":
        want = int(sys.argv[2])
        p, tab = get_tab()
        deadline = time.time() + 900
        last = -1
        while time.time() < deadline:
            imgs = collect(tab, rounds=2, gap=2500)
            if len(imgs) != last:
                print("[%s] 合格竖图 %d/%d" % (time.strftime("%H:%M:%S"), len(imgs), want))
                last = len(imgs)
            if len(imgs) >= want:
                print("OK 达标 %d 张" % len(imgs))
                break
            tab.page.wait_for_timeout(5000)
        else:
            print("TIMEOUT 只有 %d 张" % last)
            p.stop()
            raise SystemExit(4)
        p.stop()
        return
    if cmd == "export":
        prefix = sys.argv[2]
        os.makedirs(WALL_DIR, exist_ok=True)
        p, tab = get_tab()
        imgs = collect(tab, rounds=8, gap=2500)
        if not imgs:
            print("NO_WALLPAPER")
            p.stop()
            raise SystemExit(5)
        for i, x in enumerate(imgs, 1):
            out = os.path.join(WALL_DIR, "%s_%02d.png" % (prefix, i))
            tab.export_by_id(x["id"], out)
            print("  %02d %4dx%-5d r=%.2f -> %s" % (i, x["w"], x["h"], x["r"], os.path.basename(out)))
        print("EXPORTED %d -> %s" % (len(imgs), WALL_DIR))
        p.stop()
        return
    if cmd == "state":
        p, tab = get_tab()
        r = tab.page.evaluate(JS_ALL_IMGS)
        print("nTurn=%d totalImgs=%d" % (r["nTurn"], len(r["all"])))
        for x in r["all"]:
            print("   %-46s %4dx%-5d r=%.2f inUser=%s %s"
                  % (x["id"][:44], x["w"], x["h"], x["r"], x["inUser"],
                     "✅壁纸" if (not x["inUser"] and 0.30 <= x["r"] <= 0.65) else "（非壁纸）"))
        p.stop()
        return
    raise SystemExit("unknown cmd: %s" % cmd)


if __name__ == "__main__":
    main()
