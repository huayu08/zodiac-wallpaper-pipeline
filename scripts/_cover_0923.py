# -*- coding: utf-8 -*-
"""在**原生成会话**里补出封面（与 12 张壁纸风格一致）。

为什么不在新会话：新会话只挂参考图，GPT 出的封面偏亮粉蝶翼，与本批黑底红玫哥特风不一致（跑偏版已备份）。
路径写死（坑⑲）。
"""
import os
import base64
import time
import shutil
from playwright.sync_api import sync_playwright
import pyperclip

CDP = "http://127.0.0.1:9222"
CHAT = "6ab34cd1"          # 本批原生成会话
BATCH = r"F:\WorkBuddyAssets\12星座壁纸\2026-09-23_暗夜红玫银棘"
COVER = os.path.join(BATCH, "封面", "wechat_cover.png")
BAK = os.path.join(BATCH, "封面", "wechat_cover_v1_蝶翼群像_1922x818.png")

MSG = ("依据上面本批十二星座壁纸的统一画风与主题，设计一张爆款微信公众号封面图。"
       "尺寸比例：1922 × 818（2.35:1 横版）。要求：①画面与本批 12 张壁纸保持完全一致的统一画风"
       "（纯黑背景、猩红玫瑰、白色水晶荆棘、银链、哥特梦幻、暗夜微光，不要亮粉、不要大面积浅色）；"
       "②内容可以是多位本命少女的梦幻群像组合或代表性核心意象，视觉冲击力强、一眼能吸引点击；"
       "③色调沿用本批主色（黑 + 猩红 + 银白）；④无文字、无Logo、无水印；⑤独立单张输出。")

JS_FIND = r"""() => {
  const us = [...document.querySelectorAll('[data-message-author-role="user"]')];
  const last = us.length ? us[us.length - 1] : null;
  const seen = new Set(); const out = [];
  [...document.querySelectorAll('img')].forEach(im => {
    const s = im.currentSrc || im.src || '';
    if (!s.includes('/backend-api/estuary/content')) return;
    if (last && !(last.compareDocumentPosition(im) & Node.DOCUMENT_POSITION_FOLLOWING)) return;
    if (!(im.complete && im.naturalWidth)) return;
    const m = s.match(/[?&]id=([A-Za-z0-9_]+)/);
    const k = m ? m[1] : s;
    if (seen.has(k)) return;
    seen.add(k);
    out.push({id: k, w: im.naturalWidth, h: im.naturalHeight, r: im.naturalWidth / im.naturalHeight});
  });
  return out;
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
pg = None
for ctx in b.contexts:
    for x in ctx.pages:
        if CHAT in x.url:
            pg = x
            break
    if pg:
        break
if not pg:
    print("NO_PAGE：找不到原会话 %s" % CHAT)
    raise SystemExit(1)
pg.bring_to_front()
pg.wait_for_timeout(1000)
print("会话：%s" % pg.url)

# 备份旧封面
if os.path.exists(COVER) and not os.path.exists(BAK):
    shutil.copy2(COVER, BAK)
    print("旧封面已备份 → %s" % os.path.basename(BAK))

# 发消息（真人：聚焦 + Ctrl+V + 真实发送按钮）
pg.locator('div#prompt-textarea.ProseMirror').first.click(timeout=15000)
pg.wait_for_timeout(400)
pyperclip.copy(MSG)
pg.keyboard.press("Control+V")
pg.wait_for_timeout(1200)
n = pg.evaluate("() => ((document.querySelector('div#prompt-textarea.ProseMirror')||{}).innerText||'').length")
print("composer 长度 %d" % n)
if n < 20:
    print("PASTE_FAILED")
    raise SystemExit(2)
btn = None
for sel in ('button.composer-submit-button-color[aria-label*="发送"]',
            'button.composer-submit-button-color[aria-label*="Send"]',
            'button.composer-submit-button-color:not([data-testid="stop-button"])'):
    try:
        cand = pg.locator(sel).first
        cand.wait_for(state="visible", timeout=8000)
        if cand.get_attribute("data-testid") != "stop-button":
            btn = cand
            break
    except Exception:
        continue
if btn is None:
    print("NO_SEND_BUTTON")
    raise SystemExit(3)
btn.click(timeout=15000)
print("已发送封面请求，等待横图…")

start = time.time()
hit = None
while time.time() - start < 330:
    pg.wait_for_timeout(6000)
    try:
        pg.evaluate("() => { window.scrollTo(0, document.body.scrollHeight); }")
        imgs = pg.evaluate(JS_FIND)
    except Exception as e:
        print("  轮询异常", e)
        continue
    wide = [x for x in imgs if x["r"] > 1.5]
    print("  %ds 横图 %d 张（候选 %d）" % (int(time.time() - start), len(wide), len(imgs)))
    if wide:
        hit = wide[-1]
        break
if not hit:
    print("FAILED：330s 未出横版封面")
    raise SystemExit(4)
r = pg.evaluate(JS_EXPORT, hit["id"])
if "err" in r:
    print("导出失败 %s" % r["err"])
    raise SystemExit(5)
with open(COVER, "wb") as f:
    f.write(base64.b64decode(r["data"].split(",", 1)[1]))
print("新封面已存 %s (%dx%d ratio=%.2f)" % (COVER, r["w"], r["h"], r["w"] / r["h"]))
p.stop()
