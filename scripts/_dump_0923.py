# -*- coding: utf-8 -*-
"""本批（2026-09-23_暗夜红玫银棘）捞图 + 拼图，供肉眼核对真实星座（Step 5b）。

为什么需要它：本次第 1/2 批产出 18 张竖图（超过 12），必须全部导出后肉眼判定，
不能信 GPT 的顺序（坑⑯/㊴②）。路径写死（坑⑲，不经 argv）。
输出：<批次>/_diag/NN_blk{K}_{id}.png + <批次>/_diag/contact_sheet.png
"""
import os
import base64
from playwright.sync_api import sync_playwright
from PIL import Image, ImageDraw

CDP = "http://127.0.0.1:9222"
BATCH = r"F:\WorkBuddyAssets\12星座壁纸\2026-09-23_暗夜红玫银棘"
OUT = os.path.join(BATCH, "_diag")
WANT = "6ab34cd1"          # 🔴 只认本批会话（浏览器里还开着上一批会话，图更多，会串批）
os.makedirs(OUT, exist_ok=True)

JS_LIST = r"""() => {
  /* 按 DOM 顺序列出全部已加载 estuary 图，并标注它落在「第几条 user 消息之后」的区块里 */
  const us = [...document.querySelectorAll('[data-message-author-role="user"]')];
  const seen = new Set(); const all = [];
  [...document.querySelectorAll('img')].forEach(im => {
    const s = im.currentSrc || im.src || '';
    if (!s.includes('/backend-api/estuary/content')) return;
    if (!(im.complete && im.naturalWidth)) return;
    const m = s.match(/[?&]id=([A-Za-z0-9_]+)/);
    const k = m ? m[1] : s;
    if (seen.has(k)) return;
    seen.add(k);
    let blk = -1;                       // 落在最后一条 user 消息之前的图 = -1
    us.forEach((u, i) => {
      if (u.compareDocumentPosition(im) & Node.DOCUMENT_POSITION_FOLLOWING) blk = i;
    });
    all.push({id: k, w: im.naturalWidth, h: im.naturalHeight, blk: blk,
              inUser: us.some(u => u.contains(im))});
  });
  return {all: all, nUser: us.length};
}"""

JS_EXPORT = r"""async (targetId) => {
  const cands = [...document.querySelectorAll('img')].filter(i =>
    ((i.currentSrc || i.src || '').includes(targetId)));
  for (const img of cands) {
    img.scrollIntoView({block: 'center'});
    for (let k = 0; k < 24 && !(img.complete && img.naturalWidth); k++) {
      await new Promise(r => setTimeout(r, 500));
    }
    if (img.complete && img.naturalWidth) {
      const c = document.createElement('canvas');
      c.width = img.naturalWidth; c.height = img.naturalHeight;
      c.getContext('2d').drawImage(img, 0, 0);
      return {data: c.toDataURL('image/png'), w: c.width, h: c.height};
    }
  }
  return {err: 'not-loaded'};
}"""

p = sync_playwright().start()
b = p.chromium.connect_over_cdp(CDP)
best, best_n = None, -1
for ctx in b.contexts:
    for pg in ctx.pages:
        if "chatgpt.com" not in pg.url.lower():
            continue
        if WANT and WANT not in pg.url:
            continue
        try:
            n = len(pg.evaluate(JS_LIST)["all"])
        except Exception:
            n = -1
        if n > best_n:
            best, best_n = pg, n
if not best:
    print("NO_PAGE：找不到含 %s 的会话标签页" % WANT)
    raise SystemExit(1)
print("用标签页 %s（%d 张图）" % (best.url, best_n))
best.bring_to_front()
best.wait_for_timeout(800)
st = best.evaluate(JS_LIST)
print("user 消息数 = %d" % st["nUser"])
blk_cnt = {}
for x in st["all"]:
    blk_cnt[x["blk"]] = blk_cnt.get(x["blk"], 0) + 1
print("按区块统计（blk=-1 表示在主Prompt 之前 / blk=K 表示在第 K 条 user 消息之后）：%s"
      % ", ".join("blk%s=%d" % (k, v) for k, v in sorted(blk_cnt.items())))

rows = []
for i, x in enumerate(st["all"], 1):
    r = best.evaluate(JS_EXPORT, x["id"])
    if "err" in r:
        print("  [%02d] %s FAIL %s" % (i, x["id"][-8:], r["err"]))
        continue
    ratio = r["w"] / r["h"]
    kind = "竖" if 0.30 <= ratio <= 0.65 else ("横" if ratio > 1.5 else "其")
    name = "%02d_blk%d_%s_%dx%d_%s.png" % (i, x["blk"], x["id"][-8:], r["w"], r["h"], kind)
    with open(os.path.join(OUT, name), "wb") as f:
        f.write(base64.b64decode(r["data"].split(",", 1)[1]))
    rows.append((i, x["blk"], x["id"][-8:], r["w"], r["h"], ratio, kind, name))
    print("  [%02d] blk=%d id=%s %dx%d ratio=%.2f %s" % (i, x["blk"], x["id"][-8:], r["w"], r["h"], ratio, kind))
p.stop()

# ---- contact sheet（一次性肉眼看全部）----
wall = [r for r in rows if r[6] == "竖"]
if wall:
    cols, tw = 6, 220
    th = int(tw / 0.45)
    rn = (len(wall) + cols - 1) // cols
    sheet = Image.new("RGB", (cols * tw, rn * (th + 26)), (18, 18, 18))
    dr = ImageDraw.Draw(sheet)
    for idx, r in enumerate(wall):
        im = Image.open(os.path.join(OUT, r[7])).convert("RGB")
        im = im.resize((tw, th))
        cx, cy = (idx % cols) * tw, (idx // cols) * (th + 26)
        sheet.paste(im, (cx, cy + 26))
        dr.text((cx + 6, cy + 6), "#%02d blk%d %s" % (r[0], r[1], r[2][:4]), fill=(255, 220, 120))
    sp = os.path.join(OUT, "contact_sheet.png")
    sheet.save(sp)
    print("拼图 → %s（%d 张竖图，%d 列 %d 行）" % (sp, len(wall), cols, rn))
