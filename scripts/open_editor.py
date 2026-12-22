# -*- coding: utf-8 -*-
"""开一个公众号「新建图文」编辑器页（Step 6 前必须先有它）。

要点（都是踩过的坑）：
  - token 会失效（坑㉛a）。判定：打开草稿箱卡片数=0 且页面出现登录图标 → 换 token。
    本机可用 token：新开公众号首页，看地址栏 `token=` 后面那串，或改这里 TOKEN。
  - 打开后给残留的系统通知弹层打 .stray-hide（只隐藏，不点击，避免误触发表，坑㉙）。
  - 不做任何探索式点击。

用法：
  python open_editor.py              # 用默认 token
  python open_editor.py <TOKEN>    # 指定 token
"""
import sys
from playwright.sync_api import sync_playwright

CDP = "http://127.0.0.1:9222"
TOKEN = sys.argv[1] if len(sys.argv) > 1 else "<TOKEN>"
URL = ("https://mp.weixin.qq.com/cgi-bin/appmsg?t=media/appmsg_edit_v2&action=edit"
       "&isNew=1&type=77&createType=0&token=%s&lang=zh_CN" % TOKEN)

STRAY = """() => {
  let n = 0;
  document.querySelectorAll('.weui-desktop-dialog__wrp, .weui-desktop-mask, .weui-desktop-dialog').forEach(el => {
    if (!el.classList.contains('stray-hide')) { el.classList.add('stray-hide'); n++; }
  });
  if (!document.getElementById('stray-hide-style')) {
    const s = document.createElement('style');
    s.id = 'stray-hide-style';
    s.textContent = '.stray-hide{display:none !important;pointer-events:none !important;}';
    document.head.appendChild(s);
  }
  return n;
}"""

p = sync_playwright().start()
b = p.chromium.connect_over_cdp(CDP, timeout=120000)
ctx = b.contexts[0]
pg = ctx.new_page()
pg.goto(URL, wait_until="domcontentloaded", timeout=45000)
pg.bring_to_front()
pg.wait_for_timeout(6000)
print("URL: %s" % pg.url)
print("STRAY_HIDDEN %d" % pg.evaluate(STRAY))
info = pg.evaluate("""() => {
  const pms = document.querySelectorAll('div.ProseMirror');
  const t = document.querySelector('#title');
  return {proseMirror: pms.length,
          titleVal: t ? t.value : null,
          loginWall: /请重新登录|登录/.test(document.body.innerText.slice(0, 300)),
          hasSave: !!Array.from(document.querySelectorAll('*')).find(e => (e.textContent||'').trim() === '保存为草稿')};
}""")
print("EDITOR %s" % info)
if info["proseMirror"] == 0 or not info["hasSave"]:
    print("⚠️ 编辑器未就绪：token 可能已失效，换一个 token 再试（坑㉛a）")
p.stop()   # 只断开 CDP，不关浏览器
