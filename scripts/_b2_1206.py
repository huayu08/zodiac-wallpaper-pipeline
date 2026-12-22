# -*- coding: utf-8 -*-
"""2026-12-06 粉绿霓虹甜酷 —— 第2批补出（新开干净会话 + 挂参考图 + 合成一条发 6 张）。
用法: python _b2_1206.py
只连一次 CDP，避免 auto_gen 里嵌套 connect_over_cdp 的 30s 超时（坑 52 变体）。
"""
import sys, os, time, base64, json
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import auto_gen as A
from playwright.sync_api import sync_playwright

BATCH = r"F:\WorkBuddyAssets\12星座壁纸\2026-12-06_粉绿霓虹甜酷"
REF = os.path.join(BATCH, "reference_image.jpg")
OUT = os.path.join(BATCH, "fetched_raw")

STYLE = ("画风严格沿用参考图：高饱和粉色与薄荷绿撞色背景、Y2K 千禧甜酷风格、"
         "胶片感厚涂日系插画、柔和逆光与彩色投影、格纹与金属链条、厚底靴、"
         "占满画面的时尚构图，人物为成年少女。")

MSG = ("根据我上传的参考图，提炼色彩、光影、材质、人物和构图语言，重新设计一套原创十二星座手机壁纸。"
       + STYLE +
       "每个星座结合其性格、代表色、象征物、专属动作和独立场景，同时保持整套画风统一。"
       "竖版9:20，最终统一输出1440×3200；顶部预留锁屏时间空间；画面铺满且无黑边；"
       "不得出现文字、时间、电量、播放器、Logo、水印和截图界面；"
       "每张只出现一位成年角色，保证五官、手指与四肢正常。"
       "现在只生成这一批 6 张，生成独立的分开的6张图片、顺序为："
       "## **天秤座、天蝎座、射手座、摩羯座、水瓶座、双鱼座**#"
       "只输出这 6 张单图，不要拼图、不要六宫格合集、不要一次出多张合集。直接执行，不重复确认。"
       + A.SAFETY_CLAUSE)


def new_tab(ctx):
    """新建标签页并 goto 首页（避开 _spa_new_clean_tab 依赖的已失效 testid）。"""
    pg = None
    try:
        pg = ctx.new_page()
    except Exception as e:
        A.log("new_page 被拒：%s" % str(e)[:80])
    if pg is None:
        raise RuntimeError("无法新建标签页")
    pg.set_viewport_size({"width": 1440, "height": 960})
    for i in range(3):
        try:
            pg.goto("https://chatgpt.com/", wait_until="domcontentloaded", timeout=45000)
            break
        except Exception as e:
            A.log("goto 第%d次失败 %s" % (i + 1, str(e)[:90]))
            pg.wait_for_timeout(3000)
    pg.bring_to_front()
    pg.set_default_timeout(20000)
    return pg


with sync_playwright() as pw:
    b = pw.chromium.connect_over_cdp(A.CDP)
    ctx = b.contexts[0]
    pg = new_tab(ctx)
    tab = A.Tab(pg)
    # 等 composer 真正就绪（坑 63：冷启动/hydrate 未完成会挂图失败）
    for i in range(20):
        try:
            tab._composer_ready(timeout_s=10)
            break
        except Exception:
            A.log("composer 未就绪（%d/20），等 3s" % (i + 1))
            pg.wait_for_timeout(3000)
    h = pg.evaluate(A.JS_HEALTH)
    A.log("会话就绪 url=%s 消息数=%s" % (pg.url, h["nMsg"]))
    if h["nMsg"] > 0:
        raise RuntimeError("不是干净会话，中止")

    tab.attach_photo(REF)
    A.log("参考图已挂上")

    tab.send_text(MSG, "第2批(6张)")
    A.log("已发送，等待出图…")
    n, _ = tab.wait_n_wallpapers(6, timeout=420, label="第2批")
    A.log("达标张数=%s" % n)

    tab.export_wallpapers_after_last(OUT, "b2", expect=min(n, 6))
    A.log("导出完成")
    # 记下会话 key，便于后续补图
    try:
        open(os.path.join(BATCH, "_session_key.txt"), "w").write(pg.url)
    except Exception:
        pass
    A.log("SESSION " + pg.url)
