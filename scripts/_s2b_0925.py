# -*- coding: utf-8 -*-
"""2026-09-25：关掉「你已上传过此文件」重复弹层（真实点击），清空 composer 残留，
然后发主 Prompt。参考图已在会话附件里，不再重复投递（守幂等红线）。

用法：python _s2b_0925.py
"""
import sys
import pyperclip
from playwright.sync_api import sync_playwright

CDP = "http://127.0.0.1:9222"
MAIN_TXT = r"C:\Users\Administrator\AppData\Local\Temp\zodiac_main.txt"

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
  const comp = document.querySelector('div#prompt-textarea.ProseMirror');
  return {al: al, tiles: tiles.length, wTile: wTile, estuary: estuary,
          dupDialog: t.includes('你已上传过此文件'),
          composerText: comp ? (comp.innerText||'') : 'NO_COMPOSER'};
}"""


def main():
    with open(MAIN_TXT, encoding="utf-8") as f:
        main_prompt = f.read().strip()

    p = sync_playwright().start()
    b = p.chromium.connect_over_cdp(CDP)
    page = None
    for ctx in b.contexts:
        for pg in ctx.pages:
            if "chatgpt.com" in pg.url.lower():
                page = pg
                break
        if page:
            break
    if page is None:
        print("NO_CHAT_PAGE")
        return 1
    page.set_default_timeout(20000)
    page.bring_to_front()
    page.wait_for_timeout(600)

    print("BEFORE:", page.evaluate(JS))

    # 1) 真实点击重复弹层的「确定」（ChatGPT 页，非公众号编辑器，无探索式点击风险）
    clicked = 0
    for _ in range(6):
        st = page.evaluate(JS)
        if not st["dupDialog"]:
            break
        ok = False
        for sel in ('div[role="dialog"] button:has-text("确定")',
                    'div[role="dialog"] button:has-text("OK")',
                    'button:has-text("确定")'):
            try:
                loc = page.locator(sel)
                n = loc.count()
                for i in range(n):
                    el = loc.nth(i)
                    if el.is_visible():
                        el.click(timeout=5000)
                        clicked += 1
                        ok = True
                        print("  已点确定（%s #%d）" % (sel, i))
                        page.wait_for_timeout(700)
                        break
            except Exception as e:
                print("  click fail", sel, e)
            if ok:
                break
        if not ok:
            print("  ⚠ 有弹层但点不到按钮")
            break
    print("CLICKED_OK =", clicked)
    page.wait_for_timeout(1500)
    after = page.evaluate(JS)
    print("AFTER_DIALOG:", after)

    if after["dupDialog"]:
        print("❌ 弹层仍在，abort")
        return 2

    # 2) 等上传真正完成（无 cursor-wait）
    for i in range(60):
        st = page.evaluate(JS)
        if st["estuary"] >= 1 and st["tiles"] > 0 and st["wTile"] == 0:
            print("附件就绪：estuary=%d tiles=%d" % (st["estuary"], st["tiles"]))
            break
        page.wait_for_timeout(1000)
    else:
        print("⚠ 附件未完全就绪，继续尝试发送：", st)

    # 3) 清空 composer 残留（真实 Ctrl+A + Delete）
    ce = page.locator("div#prompt-textarea.ProseMirror").first
    ce.click()
    page.wait_for_timeout(300)
    page.keyboard.press("Control+A")
    page.wait_for_timeout(200)
    page.keyboard.press("Delete")
    page.wait_for_timeout(500)
    left = page.evaluate("() => ((document.querySelector('div#prompt-textarea.ProseMirror')||{}).innerText||'').trim().length")
    print("清空后 composer 长度 =", left)

    # 4) 粘贴主 Prompt 并真实发送
    pyperclip.copy(main_prompt)
    page.keyboard.press("Control+V")
    page.wait_for_timeout(1200)
    n = page.evaluate("() => ((document.querySelector('div#prompt-textarea.ProseMirror')||{}).innerText||'').length")
    print("COMPOSER_LEN =", n)
    if n < 10:
        print("❌ 文本未进 composer")
        return 4

    btn = None
    for sel in ('button.composer-submit-button-color[aria-label*="发送"]',
                'button.composer-submit-button-color[aria-label*="Send"]',
                'button.composer-submit-button-color:not([data-testid="stop-button"])'):
        try:
            cand = page.locator(sel).first
            cand.wait_for(state="visible", timeout=8000)
            if cand.get_attribute("data-testid") != "stop-button":
                btn = cand
                break
        except Exception:
            continue
    if btn is None:
        print("❌ 找不到发送按钮")
        return 5
    btn.click(timeout=10000)
    page.wait_for_timeout(2500)
    print("SENT_MAIN_PROMPT")
    print("SESSION_URL =", page.url)
    p.stop()
    return 0


if __name__ == "__main__":
    sys.exit(main())
