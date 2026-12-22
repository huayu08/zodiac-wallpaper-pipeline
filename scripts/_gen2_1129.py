# -*- coding: utf-8 -*-
"""逐星座单图（2026-11-29 修正版）：复用已确认画风的会话，自己定位「可见 composer」发送。
用法：python _gen2_1129.py <会话key> <起始序号> <结束序号>
"""
import sys, os, time, base64
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import auto_gen as A
from playwright.sync_api import sync_playwright

BATCH = r"F:\WorkBuddyAssets\12星座壁纸\2026-11-29_幽蓝夜裔"
POOL = os.path.join(BATCH, "_pool3")
os.makedirs(POOL, exist_ok=True)
KEY = sys.argv[1]
START = int(sys.argv[2]); END = int(sys.argv[3])

STYLE = ("沿用本图画的画风：深蓝近黑的暗调背景、银白发少女、冷调层次光、绸缎与薄纱质感、"
         "半身特写构图、极简东方幻想气质，背景纯净。")

JS_IDS = r"""
() => { const s = new Set();
  document.querySelectorAll('img').forEach(im => {
    const m = (im.currentSrc||im.src||'').match(/blob:https:\/\/chatgpt\.com\/([a-z0-9\-]+)/i);
    if (m) s.add(m[1]); });
  return Array.from(s); }"""

JS_STATE = r"""
() => {
  const out = {comp: null, btn: null, btnLabel: ''};
  for (const n of document.querySelectorAll('div.ProseMirror[contenteditable="true"]')) {
    const r = n.getBoundingClientRect();
    if (r.width > 100 && r.height > 10) { out.comp = [Math.round(r.x+r.width/2), Math.round(r.y+r.height/2)]; break; }
  }
  const bs = [...document.querySelectorAll('button')].filter(n => {
    const r = n.getBoundingClientRect(); return r.width > 10 && r.x > 0; });
  for (const n of bs) { const l = (n.getAttribute('aria-label')||'');
    if (/发送|停止|开始语音/.test(l)) { const r = n.getBoundingClientRect();
      out.btn = [Math.round(r.x+r.width/2), Math.round(r.y+r.height/2)]; out.btnLabel = l; } }
  return out;
}"""

def send(pg, text, label=""):
    import pyperclip
    for attempt in range(1, 4):
        st = pg.evaluate(JS_STATE)
        if not st["comp"]:
            A.log("  无可见 composer，等待…"); pg.wait_for_timeout(3000); continue
        pg.mouse.click(st["comp"][0], st["comp"][1])
        pg.wait_for_timeout(400)
        pyperclip.copy(text)
        pg.keyboard.press("Control+V")
        pg.wait_for_timeout(1200)
        st2 = pg.evaluate(JS_STATE)
        if st2["btnLabel"] in ("发送", "停止"):
            pg.mouse.click(st2["btn"][0], st2["btn"][1])
            A.log("已发送：%s（按钮=%s）" % (label, st2["btnLabel"]))
            return True
        A.log("  按钮仍为 %s（第%d次），重试" % (st2["btnLabel"], attempt))
        pg.wait_for_timeout(2000)
    raise RuntimeError("发送失败：" + label)

with sync_playwright() as pw:
    b = pw.chromium.connect_over_cdp("http://127.0.0.1:9222")
    pg = None
    for ctx in b.contexts:
        for p in ctx.pages:
            if KEY in p.url:
                pg = p; break
        if pg: break
    if pg is None:
        A.log("NOT FOUND " + KEY); sys.exit(1)
    pg.bring_to_front(); pg.set_default_timeout(20000)
    A.log("会话 %s" % pg.url)

    for gi in range(START, END + 1):
        sign = A.SIGNS[gi - 1]
        out = os.path.join(POOL, "ps_%02d_%s.png" % (gi, sign))
        if os.path.exists(out):
            A.log("[%02d] %s 已存在，跳过" % (gi, sign)); continue
        msg = ("生成【%s】主题手机壁纸 1 张。" % sign + STYLE +
               "竖版 9:20，1440×3200，一位银白发成年少女半身特写，画面融入该星座代表元素作为身份标识。"
               "只输出 1 张单图，不要拼图、不要多宫格、不要一次出多张；无文字、无 Logo、无水印。直接执行。")
        ok = False
        for attempt in (1, 2):
            try:
                pg.mouse.wheel(0, 3000); pg.wait_for_timeout(800)
                before = set(pg.evaluate(JS_IDS))
                t0 = time.time()
                send(pg, msg, "[%02d] %s 第%d次" % (gi, sign, attempt))
                got = None
                while time.time() - t0 < 260:
                    pg.wait_for_timeout(6000)
                    pg.mouse.wheel(0, 3000)
                    ids = pg.evaluate(JS_IDS)
                    if [i for i in ids if i not in before]:
                        good = [x for x in pg.evaluate(A.JS_AFTER_LAST_USER)["all"]
                                if (not x["inUser"]) and 0.30 <= x["r"] <= 0.65]
                        if good:
                            got = good[-1]; break
                if got:
                    res = pg.evaluate(A.JS_EXPORT_BY_ID, got["id"])
                    if "err" in res:
                        A.log("导出失败 %s" % res["err"])
                    else:
                        open(out, "wb").write(base64.b64decode(res["data"].split(",", 1)[1]))
                        from PIL import Image
                        im = Image.open(out)
                        A.log("[%02d] %s OK %dx%d r=%.2f" % (gi, sign, im.size[0], im.size[1],
                                                              im.size[0] / im.size[1]))
                        ok = True; break
                A.log("[%02d] %s 260s 无合格图" % (gi, sign))
            except Exception as e:
                A.log("[%02d] %s 异常 %s" % (gi, sign, str(e)[:160]))
                pg.wait_for_timeout(3000)
        if not ok:
            A.log("[%02d] %s FAILED" % (gi, sign))
    A.log("DONE")
