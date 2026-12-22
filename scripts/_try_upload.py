# -*- coding: utf-8 -*-
"""手动挂参考图并观察 40s（排障用）。路径写死，规避中文 argv（坑⑲）。"""
import time
from playwright.sync_api import sync_playwright

CDP = "http://127.0.0.1:9222"
REF = r"F:\WorkBuddyAssets\12星座壁纸\2026-09-23_暗夜红玫银棘\reference_image.jpg"

JS = r"""() => {
  const sb=[...document.querySelectorAll('button')].filter(b=>
      String(b.className||'').includes('composer-submit-button-color'))[0];
  const al = sb ? (sb.getAttribute('aria-label')||'') : 'NO_BTN';
  const t = document.body.innerText;
  const tiles=[...document.querySelectorAll('form img, #thread-bottom img')].filter(im=>
      !/\/images\/ecosystem\//.test(im.currentSrc||im.src||''));
  let wTile=0;
  tiles.forEach(im => { if (im.closest('.cursor-wait') || im.classList.contains('cursor-wait')) wTile++; });
  const estuary=[...new Set([...document.querySelectorAll('img')]
      .map(i=>i.currentSrc||i.src).filter(s=>s&&s.includes('estuary')))].length;
  const inp = document.querySelector('input#upload-photos');
  return {al: al, tiles: tiles.length, wTile: wTile, estuary: estuary,
          waiting: t.includes('等待文件上传') || /Uploading|正在上传/.test(t),
          hasInput: !!inp, files: inp && inp.files ? inp.files.length : -1};
}"""

p = sync_playwright().start()
b = p.chromium.connect_over_cdp(CDP)
pg = None
for ctx in b.contexts:
    for x in ctx.pages:
        if x.url.lower().rstrip("/").endswith("chatgpt.com"):
            pg = x
            break
    if pg:
        break
if not pg:
    print("NO_PAGE")
    raise SystemExit(1)
pg.bring_to_front()
pg.wait_for_timeout(500)
print("BEFORE:", pg.evaluate(JS))
inp = pg.locator("input#upload-photos").first
inp.set_input_files(REF)
print("set_input_files 已投递")
for i in range(20):
    pg.wait_for_timeout(2000)
    try:
        st = pg.evaluate(JS)
    except Exception as e:
        print("  轮询异常", e)
        continue
    print("  %2ds %s" % (i * 2, st))
    if st["estuary"] >= 1 and st["tiles"] > 0:
        print("OK: 挂图成功")
        break
p.stop()
