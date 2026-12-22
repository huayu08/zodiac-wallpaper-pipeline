# -*- coding: utf-8 -*-
"""2026-09-25 猩红圣殿圣女：Step 2 稳健版。

关掉全部 chatgpt 页 → 新开干净会话 → 挂**改名副本**参考图（规避「重复文件」弹层）
→ 处理重复弹层 → 等上传真正完成（无 cursor-wait + estuary>=1）→ 发主 Prompt。

用法：python _s2_0925.py
"""
import os
import sys
import pyperclip
from playwright.sync_api import sync_playwright

CDP = "http://127.0.0.1:9222"
BATCH = r"F:\WorkBuddyAssets\12星座壁纸\2026-09-25_猩红圣殿圣女"
REF = os.path.join(BATCH, "_upload_tmp", "ref_upload_0925.jpg")
MAIN_TXT = r"C:\Users\Administrator\AppData\Local\Temp\zodiac_main.txt"

JS = r"""() => {
  const sb=[...document.querySelectorAll('button')].filter(b=>
      String(b.className||'').includes('composer-submit-button-color'))[0];
  const t=document.body.innerText;
  const tiles=[...document.querySelectorAll('form img, #thread-bottom img')].filter(im=>
      !/\/images\/ecosystem\//.test(im.currentSrc||im.src||''));
  let wTile=0;
  tiles.forEach(im => { if (im.closest('.cursor-wait') || im.classList.contains('cursor-wait')) wTile++; });
  const estuary=[...new Set([...document.querySelectorAll('img')]
      .map(i=>i.currentSrc||i.src).filter(s=>s&&s.includes('estuary')))].length;
  const comp=document.querySelector('div#prompt-textarea.ProseMirror');
  return {al: sb?(sb.getAttribute('aria-label')||''):'NO_BTN',
          tiles: tiles.length, wTile: wTile, estuary: estuary,
          waiting: t.includes('等待文件上传') || /Uploading|正在上传/.test(t),
          dupDialog: t.includes('你已上传过此文件'),
          compLen: comp ? (comp.innerText||'').length : -1};
}"""


def close_dup_dialog(page):
    """真实点击重复文件弹层的「确定」。"""
    for _ in range(5):
        st = page.evaluate(JS)
        if not st["dupDialog"]:
            return True
        done = False
        for sel in ('div[role="dialog"] button:has-text("确定")',
                    'div[role="dialog"] button:has-text("OK")',
                    'button:has-text("确定")'):
            try:
                loc = page.locator(sel)
                for i in range(loc.count()):
                    el = loc.nth(i)
                    if el.is_visible():
                        el.click(timeout=5000)
                        print("  已关闭重复弹层")
                        page.wait_for_timeout(800)
                        done = True
                        break
            except Exception as e:
                print("  dialog click fail:", e)
            if done:
                break
        if not done:
            return False
    return not page.evaluate(JS)["dupDialog"]


def main():
    with open(MAIN_TXT, encoding="utf-8") as f:
        main_prompt = f.read().strip()

    p = sync_playwright().start()
    b = p.chromium.connect_over_cdp(CDP)

    ctx = b.contexts[0]
    closed = 0
    for c in b.contexts:
        for pg in list(c.pages):
            u = pg.url.lower()
            if "chatgpt.com" in u or u.startswith("chrome-error://"):
                try:
                    pg.close()
                    closed += 1
                except Exception as e:
                    print("CLOSE_FAIL", e)
    print("CLOSED =", closed)

    # 新开标签页 → 首页（坑㉜）
    page = None
    for attempt in range(3):
        try:
            page = ctx.new_page()
            page.set_default_timeout(20000)
            page.goto("https://chatgpt.com/", wait_until="domcontentloaded", timeout=90000)
            break
        except Exception as e:
            print("goto 失败（第 %d 次）：%s" % (attempt + 1, e))
            try:
                page.close()
            except Exception:
                pass
            page = None
    if page is None:
        print("❌ 无法打开 chatgpt 首页")
        return 1
    page.bring_to_front()
    page.wait_for_timeout(4000)
    print("NEW_SESSION_URL =", page.url)

    # 等 composer 就绪（坑㊸）
    for _ in range(40):
        st = page.evaluate(JS)
        if st["compLen"] >= 0 and st["al"] != "NO_BTN":
            break
        page.wait_for_timeout(1000)
    page.wait_for_timeout(1500)
    print("composer 就绪")

    # 投递参考图（若已出现 tile/estuary 绝不重投；只有双双为 0 才重投，最多 3 次）
    delivered = False
    for attempt in range(1, 4):
        st0 = page.evaluate(JS)
        if st0["tiles"] > 0 or st0["estuary"] > 0:
            print("已有附件，跳过投递")
            delivered = True
            break
        page.locator("input#upload-photos").first.set_input_files(REF)
        print("已投递参考图（第 %d 次）" % attempt)
        page.wait_for_timeout(6000)
        st = page.evaluate(JS)
        if st["dupDialog"]:
            print("  出现重复弹层 → 关闭并视为已投递")
            close_dup_dialog(page)
            delivered = True
            break
        if st["tiles"] > 0 or st["estuary"] > 0 or st["waiting"]:
            delivered = True
            break
        print("  6s 内无任何附件迹象 → 判未投递，重投")
    if not delivered:
        print("❌ 参考图未投递", page.evaluate(JS))
        return 3

    # 等上传完成：estuary>=1 且 tiles>0 且 无 cursor-wait
    st = None
    for i in range(150):
        st = page.evaluate(JS)
        if st["estuary"] >= 1 and st["tiles"] > 0 and st["wTile"] == 0 and not st["waiting"]:
            print("✅ 挂图完成：estuary=%d tiles=%d" % (st["estuary"], st["tiles"]))
            break
        if st["dupDialog"]:
            close_dup_dialog(page)
        if i % 15 == 14:
            print("  ...等上传 %ds %s" % (i + 1, st))
        page.wait_for_timeout(1000)
    else:
        print("⚠ 上传 150s 未确认完成 →", st)
        if not (st["tiles"] > 0 or st["estuary"] > 0):
            print("❌ 无附件，abort")
            return 3

    # 发主 Prompt：真实粘贴 + 真实点击
    ce = page.locator("div#prompt-textarea.ProseMirror").first
    ce.click()
    page.wait_for_timeout(300)
    page.keyboard.press("Control+A")
    page.wait_for_timeout(150)
    page.keyboard.press("Delete")
    page.wait_for_timeout(400)
    pyperclip.copy(main_prompt)
    page.keyboard.press("Control+V")
    page.wait_for_timeout(1200)
    n = page.evaluate("() => ((document.querySelector('div#prompt-textarea.ProseMirror')||{}).innerText||'').length")
    print("COMPOSER_LEN =", n)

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
    page.wait_for_timeout(3000)
    after = page.evaluate(JS)
    sent = after["compLen"] < 10
    print("SENT =", sent, "| compLen 发送后 =", after["compLen"], "| url =", page.url)
    if not sent:
        print("⚠ 消息仍滞留在 composer（可能仍在等文件上传）")
        return 6
    p.stop()
    return 0


if __name__ == "__main__":
    sys.exit(main())
