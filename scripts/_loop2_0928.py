# -*- coding: utf-8 -*-
"""2026-09-28 霓虹粉紫镜光 · 逐星座稳定续跑（清空 composer → 等空闲 → 发送 → 等图 → 捞池）。

用法： python _loop2_0928.py <起始序号>
"""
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


def main():
    start = int(sys.argv[1]) if len(sys.argv) > 1 else 7
    p, tab = g.get_tab()
    log("会话锁定 %s，从序号 %d 开始" % (g.KEY, start))
    for idx, sign in SIGNS:
        if idx < start:
            continue
        msg = ("严格沿用上面完全一致的统一画风、人物设定、配色与光影，只生成 1 张 **%s** 的"
               "独立竖版手机壁纸：竖版 9:20，画面铺满无黑边，只出现一位成年角色，"
               "并清晰呈现该星座的象征物与性格气质；不出现任何文字、时间、电量、Logo、水印。"
               "严禁拼图、多宫格、一次输出多张 —— 只输出这 1 张单图。" % sign)
        g.wait_idle(tab, timeout=240)
        g.clear_composer(tab)
        log("→ 请求 %02d %s" % (idx, sign))
        try:
            tab.send_text(msg, "单张 %s" % sign)
        except Exception as e:
            log("  发送失败：%s" % str(e).splitlines()[0][:120])
            g.wait_idle(tab, timeout=180)
            continue
        time.sleep(95)
        g.wait_idle(tab, timeout=240)
        log("  捞池…")
        g.sync_pool(tab)
    log("循环结束")
    p.stop()


if __name__ == "__main__":
    main()
