# -*- coding: utf-8 -*-
"""2026-09-28 霓虹粉紫镜光 · 逐星座串行生成（ChatGPT 当前每轮只出 1 张时的兜底）。

锁定会话 KEY（默认 6aba2692）。断点续跑：已存在的 zodiac_NN_<星座>.png 直接跳过。
每轮：发「只生成 1 张 XX 座」→ 等会话合格竖图 +1 → 立刻导出为 zodiac_NN_<星座>.png。

用法： python _loop_0928.py [起始序号]
"""
import glob
import os
import sys
import time

sys.path.insert(0, r"C:\Users\Administrator\.workbuddy\skills\zodiac-wallpaper-pipeline\scripts")
import _gen_0928 as g                                  # noqa: E402

SIGNS = [
    (1, "白羊座"), (2, "金牛座"), (3, "双子座"), (4, "巨蟹座"),
    (5, "狮子座"), (6, "处女座"), (7, "天秤座"), (8, "天蝎座"),
    (9, "射手座"), (10, "摩羯座"), (11, "水瓶座"), (12, "双鱼座"),
]


def log(*a):
    print("[%s]" % time.strftime("%H:%M:%S"), *a, flush=True)


def new_after(tab, before_ids, timeout=210):
    """滚到底快速轮询，返回第一个「不在 before_ids 里」的合格竖图（新图必在最底部）。"""
    deadline = time.time() + timeout
    while time.time() < deadline:
        for x in g.collect(tab, rounds=1, gap=2000):
            if x["id"] not in before_ids:
                return x
        tab.page.wait_for_timeout(1500)
    return None


def main():
    start = int(sys.argv[1]) if len(sys.argv) > 1 else 1
    p, tab = g.get_tab()
    log("会话锁定 %s，起始序号 %d" % (g.KEY, start))
    for idx, sign in SIGNS:
        if idx < start:
            continue
        out = os.path.join(g.WALL_DIR, "zodiac_%02d_%s.png" % (idx, sign))
        if os.path.exists(out) and os.path.getsize(out) > 50000:
            log("跳过 %02d %s（已存在）" % (idx, sign))
            continue
        msg = ("严格沿用上面完全一致的统一画风、人物设定、配色与光影，只生成 1 张 **%s** 的"
               "独立竖版手机壁纸：竖版 9:20，画面铺满无黑边，只出现一位成年角色，"
               "并清晰呈现该星座的象征物与性格气质；不出现任何文字、时间、电量、Logo、水印。"
               "严禁拼图、多宫格、一次输出多张 —— 只输出这 1 张单图。" % sign)
        got = None
        for attempt in (1, 2):
            before_ids = {x["id"] for x in g.scanall(tab, steps=10, wait=700)}
            log("→ 请求 %02d %s（第 %d 次，DOM 已知 %d 张）" % (idx, sign, attempt, len(before_ids)))
            try:
                tab.send_text(msg, "单张 %s" % sign)
            except Exception as e:
                log("  发送失败：%s" % str(e).splitlines()[0][:120])
                continue
            got = new_after(tab, before_ids, timeout=210)
            if got:
                break
            log("  ! %s 本轮无新图，重试" % sign)
        if not got:
            log("  ✗ %s 两次均失败，跳过（最后统一补）" % sign)
            continue
        tab.export_by_id(got["id"], out)
        log("  ✓ %s %4dx%-5d r=%.2f → %s" % (sign, got["w"], got["h"], got["r"], os.path.basename(out)))
    log("循环结束")
    p.stop()


if __name__ == "__main__":
    main()
