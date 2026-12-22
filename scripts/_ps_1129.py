# -*- coding: utf-8 -*-
"""逐星座单图 driver（2026-11-29 专用）：复用 auto_gen.Tab，串行发「只生成 1 张 XX 座」并导出。
用法：python _ps_1129.py <会话key> <起始星座序号，1-12> [结束序号]
导出到批次 _pool/ps_<序号>_<星座>.png
"""
import sys, os, base64, hashlib, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import auto_gen as A
from playwright.sync_api import sync_playwright

BATCH = r"F:\WorkBuddyAssets\12星座壁纸\2026-11-29_幽蓝夜裔"
POOL = os.path.join(BATCH, "_pool")
os.makedirs(POOL, exist_ok=True)
KEY = sys.argv[1]
START = int(sys.argv[2]) if len(sys.argv) > 2 else 7
END = int(sys.argv[3]) if len(sys.argv) > 3 else 12

JS_IDS = r"""
() => {
  const s = new Set();
  document.querySelectorAll('img').forEach(im => {
    const m = (im.currentSrc || im.src || '').match(/blob:https:\/\/chatgpt\.com\/([a-z0-9\-]+)/i);
    if (m) s.add(m[1]);
  });
  return Array.from(s);
}
"""

with sync_playwright() as pw:
    b = pw.chromium.connect_over_cdp("http://127.0.0.1:9222")
    pg = None
    for ctx in b.contexts:
        for p in ctx.pages:
            if KEY in p.url:
                pg = p
                break
    if pg is None:
        print("NOT FOUND", KEY); sys.exit(1)
    pg.bring_to_front()
    tab = A.Tab(pg)
    A.log("会话就绪 %s" % pg.url)

    for gi in range(START, END + 1):
        sign = A.SIGNS[gi - 1]
        out = os.path.join(POOL, "ps_%02d_%s.png" % (gi, sign))
        if os.path.exists(out):
            A.log("[%02d] %s 已存在，跳过" % (gi, sign)); continue
        ok = False
        for attempt in (1, 2):
            try:
                tab.wait_idle(timeout=240)
                before = set(tab.page.evaluate(JS_IDS))
                A.log("[%02d] %s 发送（第 %d 次），已有 blob %d 个" % (gi, sign, attempt, len(before)))
                tab.send_text(A.per_sign_msg(sign, strict=(attempt == 2)),
                              "[%02d] %s" % (gi, sign))
                t0 = time.time()
                got = None
                while time.time() - t0 < 240:
                    tab.page.wait_for_timeout(6000)
                    tab.scroll_bottom()
                    ids = tab.page.evaluate(JS_IDS)
                    new = [i for i in ids if i not in before]
                    if new:
                        cand = tab.page.evaluate(A.JS_AFTER_LAST_USER)["all"]
                        good = [x for x in cand if (not x["inUser"]) and 0.30 <= x["r"] <= 0.65]
                        if good:
                            got = good[-1]
                            break
                if got:
                    tab.export_by_id(got["id"], out)
                    from PIL import Image
                    im = Image.open(out)
                    A.log("[%02d] %s 导出 %dx%d r=%.2f → %s"
                          % (gi, sign, im.size[0], im.size[1], im.size[0] / im.size[1], os.path.basename(out)))
                    ok = True
                    break
                A.log("[%02d] %s 240s 未出合格图" % (gi, sign))
            except Exception as e:
                A.log("[%02d] %s 异常：%s" % (gi, sign, e))
                tab.kill_dup_modal()
                time.sleep(2)
        if not ok:
            A.log("[%02d] %s 失败，跳过" % (gi, sign))
    A.log("DONE")
