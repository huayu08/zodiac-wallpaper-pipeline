# -*- coding: utf-8 -*-
"""浏览器标签页体检 + 去重整理。

默认只体检（dry-run），加 --apply 才真的关闭重复页。
保留规则：每种「页面类型」保留最早打开的 1 个（chatgpt / 公众号草稿箱 / 公众号首页 / 新标签页），
其余同类型重复页关闭。绝不关闭唯一页，绝不关闭非白名单域名的页面。
"""
import sys
import re
from playwright.sync_api import sync_playwright

CDP = "http://127.0.0.1:9222"
APPLY = "--apply" in sys.argv


def kind_of(url):
    u = url.lower()
    if "chatgpt.com" in u or "chat.openai.com" in u:
        return "chatgpt"
    if "mp.weixin.qq.com" in u and "appmsg_list" in u:
        return "mp_drafts"
    if "mp.weixin.qq.com" in u and "home/index" in u:
        return "mp_home"
    if "mp.weixin.qq.com" in u and "appmsg_edit" in u:
        return "mp_editor"
    if u.startswith("chrome://new-tab-page"):
        return "newtab"
    return None


p = sync_playwright().start()
b = p.chromium.connect_over_cdp(CDP)
ctx = b.contexts[0]

seen = {}
keep, drop = [], []
for pg in ctx.pages:
    u = pg.url
    k = kind_of(u)
    if k is None:
        keep.append((pg, u, "非白名单，保留"))
        continue
    if k in ("newtab",):
        keep.append((pg, u, "保留"))
        continue
    if k not in seen:
        seen[k] = True
        keep.append((pg, u, "保留(首个 %s)" % k))
    else:
        drop.append((pg, u, "重复 %s" % k))

print("=== 保留 %d ===" % len(keep))
for pg, u, why in keep:
    print("  %-70s %s" % (u[:70], why))
print("=== 关闭 %d ===" % len(drop))
for pg, u, why in drop:
    print("  %-70s %s" % (u[:70], why))

if APPLY:
    for pg, u, why in drop:
        try:
            pg.close()
        except Exception as e:
            print("  关闭失败 %s %s" % (u[:50], e))
    print("APPLIED")
else:
    print("DRY-RUN（加 --apply 才真的关闭）")
p.stop()
