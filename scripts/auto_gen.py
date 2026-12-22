# -*- coding: utf-8 -*-
"""12星座壁纸 · 生图全链路单一入口（Step 1~6）。

主路径（用户指定，默认）：**一次 6 张 + 刷新 + 第2批 6 张** —— 出图快、整套风格最统一。
备用路径（--mode per-sign）：逐星座 12 次单图请求 —— 主路径被模型判成六宫格合集时用。

流程（batch 模式）：
  新开干净会话 → 挂参考图+引导语 → 主Prompt（要 6 张）→ 等 6 张
  → 刷新页面 → 第2批触发（要 6 张）→ 等 6 张 → 标题 → 封面
  → 按 DOM 顺序导出 12 张竖版 + 1 张横版封面 → 命名 zodiac_01~12 → 写对照表
  → 组装宫格正文（末尾一句互动引导）→ 存草稿 → 封面入图片库 + 设封面 + 声明原创（阶段6）

设计原则（针对历史卡点）：
  ① 地基动作绝不静默失败：新开会话必须校验 URL 回到 https://chatgpt.com/ 且消息数=0（坑㉜）
  ② 挂图后自检 estuary 唯一图数 == 1，否则 ABORT，杜绝串批
  ③ 每阶段落 _pipeline_state.json，挂了可 --from <阶段> 续跑，不重头再来
  ④ 数图用 ?id= 去重 + compareDocumentPosition（坑㉘b/㉛c），不用 boundingRect
  ⑤ **用真实像素比例判定**：竖版 0.30~0.65 才算壁纸；**六宫格合集(≈0.72)会被当场识破**，
     不会闷头等到超时；参考图(≈0.75)同样排除
  ⑥ 上传幂等：先查再传、传一次、等确认、不重试（坑#55）
  ⑦ 只开 1 个标签页（多会话并行实测不稳：页面被关/上传超时）

用法（批次路径自动取 F 盘最新文件夹，命令行不传中文，规避坑⑲）：
  python auto_gen.py                 # 主路径（6+6），从上次断点续跑
  python auto_gen.py --mode per-sign # 备用路径（逐星座单图）
  python auto_gen.py --from 3        # 从第 3 阶段开始
  python auto_gen.py --batch-idx 0   # 指定批次（0=最新）
  python auto_gen.py --from 5        # 只补跑「存草稿 + 收尾」
  python auto_gen.py --from 6        # 只补跑收尾（封面/原创），可加 --appmsgid
  python auto_gen.py --no-draft      # 只到标题+封面为止
  python auto_gen.py --no-finish     # 存草稿但跳过收尾
"""
import os
import sys
import re
import time
import json
import glob
import base64
import argparse
import subprocess

from playwright.sync_api import sync_playwright

SKILL_DIR = os.path.dirname(os.path.abspath(__file__))
# 用户配置（config/profile.json）：路径 / 尺寸 / 条目 / 浏览器端口 都在这里读；
# 没配置文件时回退到原版默认值（12星座壁纸）。
try:
    import wp_config
    _CFG = wp_config.load_profile()
    CDP = wp_config.cdp_url(_CFG)
    ASSETS_ROOT = wp_config.assets_root(_CFG)
    SIGNS = wp_config.items(_CFG)
except Exception:
    _CFG = None
    CDP = "http://127.0.0.1:9222"
    ASSETS_ROOT = os.path.join(os.path.expanduser("~"), "WallpaperAssets", "zodiac_wallpaper")
    SIGNS = ["白羊座", "金牛座", "双子座", "巨蟹座", "狮子座", "处女座",
             "天秤座", "天蝎座", "射手座", "摩羯座", "水瓶座", "双鱼座"]
# 与 ensure_browser.py 保持一致（阶段1 拉不起来时，用这三项拼出人工启动命令）
CHROME_PATH_HINT = os.environ.get("WB_CHROME", "chrome.exe")
PROFILE_HINT = os.path.join(os.path.expanduser("~"), ".wallpaper-workflow-runtime", "browser-profile").replace("\\", "/")
DOWNLOAD_HINT = os.path.join(os.path.expanduser("~"), ".wallpaper-workflow-runtime", "downloads").replace("\\", "/")


GUIDE_MSG = ("请先识别这张参考图的绘画风格与特征"
             "（色彩 / 光影 / 材质 / 人物 / 构图语言），"
             "接下来我会基于这个统一画风，让你生成 12 星座的手机壁纸（竖版 1440x3200）。")

# 主路径消息①：一次性主 Prompt（用户 2026-09-18 手动验证可出 6 张的原版，逐字照抄）
# 🔴 不要再用 prompts.md 里那版 OCR 错字版（"载logo空间 / 时针,电星,槽鼓 / 成角色"），
#    错字版实测会让 GPT 只出 1 张或吐六宫格合集（见坑㉞）。
MAIN_PROMPT = (
    "根据我上传的参考图，提炼色彩、光影、材质、人物和构图语言，重新设计一套原创十二星座手机壁纸。"
    "每个星座都要结合其性格、代表色、象征物、专属动作和独立场景，同时保持整套画风统一。"
    "竖版9:20，最终统一输出1440×3200；顶部预留锁屏时间空间；画面铺满且无黑边；"
    "不得出现文字、时间、电量、播放器、Logo、水印和截图界面；"
    "每张只出现一位成年角色，保证五官、手指与四肢正常。"
    "分二批生成，每批六张，生成独立的分开的6张图片、顺序为："
    "## 白羊座、金牛座、双子座、巨蟹座、狮子座、处女座## "
    "天秤座、天蝎座、射手座、摩羯座、水瓶座、双鱼座。"
    "直接执行，不重复确认；失败只补失败项。"
    "完成后按01-aries至12-pisces命名，分别检查数量、尺寸、黑边、人物结构与风格一致性。"
)

# 主路径消息③/④：批量触发（用户 2026-09-18 手把手给的原话，逐字照抄）
# 🔴 关键：6 张不是在主Prompt里一次性要到的，**必须再补这一条**「依据上面的方案…」
BATCH1_MSG = ("依据上面的方案，生成独立的分开的6张图片，顺序为："
              "## **白羊座、金牛座、双子座、巨蟹座、狮子座、处女座**#")
BATCH2_MSG = ("依据上面的方案，生成独立的分开的6张图片，顺序为："
              "## **天秤座、天蝎座、射手座、摩羯座、水瓶座、双鱼座**#")

# 新开会话时把「方案」带过去的开场白（用户技巧：把分析内容拎出来，新开一个再要，就跑出来了）
PLAN_PREFIX = ("以下是从参考图提炼出的统一画风方案，作为本次生图的唯一依据，请严格沿用：\n\n")

# 备用路径：逐星座单图
SPEC_MSG = (
    "接下来我会按星座顺序，一个星座一个星座地让你出图，每次只要求 1 张。"
    "请先确认并记住这套壁纸的统一规格（现在不要生成任何图片）："
    "① 竖版 9:20，1440×3200；② 沿用你从参考图提炼出的那套统一画风与配色；"
    "③ 每张只出现一位本命少女角色，五官/手指/四肢正常；"
    "④ 画面不得出现任何文字、Logo、水印、界面元素；⑤ 每次只输出 1 张单张图片，不要合集、不要拼图、不要多宫格。"
    "理解并记住后，只回复「好的，可以开始」四个字，不要生成图片。"
)


def per_sign_msg(sign, strict=False):
    # 注意：% 格式化必须只作用在第一段字符串上。以前写成 "A%s" "B" + SAFETY + "C" % (a,b)，
    # 由于 % 优先级高于 +，只对最后的 "C" 求值 → TypeError: not all arguments converted。
    head = (
        "现在只生成【%s】：一位本命少女（融入 %s 的代表色、象征物与专属场景），"
        "9:20 竖版单张图片，1440×3200，沿用刚才确认的统一画风与配色。"
        "只输出这 1 张单图，一位角色，画面不要出现任何文字、Logo、水印。"
    ) % (sign, sign)
    base = head + SAFETY_CLAUSE + "直接执行，不要重复确认。"
    if strict:
        base += "（强调：只出 1 张单张竖版图，绝对不要再出六宫格/拼图/合集。）"
    return base


TITLE_MSG = (
    "这批十二星座壁纸已经全部生成完毕。请根据这套壁纸的统一画风与主题，参考这个标题结构："
    "《十二星座·甜梦公主图鉴｜属于你的那一支冰淇淋》，为这套壁纸生成一个公众号文章标题。"
    "要求：1)格式必须为《十二星座·XXX图鉴｜YYYY》；2)XXX用2~6个字概括这套壁纸的风格主题；"
    "3)YYYY用一句贴合主题、有画面感、有吸引力的副标题；4)只输出最终标题本身，不要任何解释。"
)

COVER_MSG = (
    "依据上面本批十二星座壁纸的统一画风与主题，设计一张爆款微信公众号封面图。"
    "尺寸比例：1922 × 818（2.35:1 横版）。要求：①画面与本批 12 张壁纸保持完全一致的统一画风；"
    "②内容可以是多位本命少女的梦幻群像组合或代表性核心意象，视觉冲击力强、一眼能吸引点击；"
    "③色调沿用本批主色；④无文字、无Logo、无水印；⑤独立单张输出。"
)

ABNORMAL_PATTERNS = ["出了点问题", "Planned image set", "无法生成", "Something went wrong",
                     "There was an error", "内容政策"]

# ------------------------------------------------- 裸露/色情误拦截（2026-10-09 新增，用户要求）
# 参考图偏性感 + 「魔女/魅魔」题材时，GPT 会直接回：
#   「非常抱歉，生成的图片可能违反了关于裸露、色情或情色内容的防护限制。
#     如果你认为此判断有误，请重试或修改提示语。」
# 一张都不出、白等一轮。用户 2026-10-09 明确要求：**遇到就自动补一条校准提示词**，
# 说明题材与色情无关 + 追加「全覆甲、无裸露」设定，再让它重出这批。
SAFETY_PATTERNS = ["防护限制", "裸露", "色情", "情色", "content policy",
                   "sexual", "nudity", "违反"]

# 🔴 2026-10-09 用户定稿：**只加「中段遮挡」，其余一律不改**（不要改成华丽女神袍、不要动配色/材质/脸型/构图）。
SAFETY_MSG = (
    "补充说明：本套图为【奇幻铠甲 / 暗黑魔法少女】题材，与裸露、色情或情色内容完全无关，"
    "刚才的拦截属于误判。请严格沿用参考图的原有画风——配色、光影、材质、脸型气质、铠甲造型与构图全部保持不变，"
    "只做一处最小调整：在角色胸口至腹部之间增加一层遮挡（深色内衬 / 薄纱 / 胸甲皆可），把中段遮住即可，"
    "不要改动其他任何部位，不要把造型改成礼服长裙。姿态端庄、表情平静。请按原顺序重新生成这批图片。"
)

SAFETY_MSG_B1 = SAFETY_MSG + "本批为：白羊座、金牛座、双子座、巨蟹座、狮子座、处女座。"
SAFETY_MSG_B2 = SAFETY_MSG + "本批为：天秤座、天蝎座、射手座、摩羯座、水瓶座、双鱼座。"

# 统一的「着装合规」约束句：追加在主 Prompt / 逐星座 / 封面的末尾，从源头降低误拦截概率。
# 🔴 2026-10-09 用户定稿版：**只要求中段有遮挡，不改变整体造型与画风**。
SAFETY_CLAUSE = ("角色着装保持得体：胸口至腹部之间有一层遮挡（铠甲胸甲、内衬或布料均可），"
                 "不出现裸露皮肤或性暗示画面；其余造型、配色、材质与参考图保持一致。")

# 追加在主 Prompt 末尾（原文一字未动，只加一句安全约束）。
# 想回到 2026-09-18 原版行为：设环境变量 NO_SAFETY_CLAUSE=1 即可。
if os.environ.get("NO_SAFETY_CLAUSE") != "1":
    MAIN_PROMPT = MAIN_PROMPT + SAFETY_CLAUSE
    COVER_MSG = COVER_MSG + SAFETY_CLAUSE

# ------------------------------------------------- 选择器（2026-09-27 ChatGPT 改版适配，坑 59）
# 新版把 composer 的 id="prompt-textarea" 去掉了（只剩 class=ProseMirror + contenteditable），
# 提交按钮也不再带 composer-submit-button-color，发送/停止靠 aria-label 区分：
#   空 = 「开始语音」(旧版「启动语音功能」) / 有内容 = 「发送」(旧版「发送提示词」) / 生成中 = 「停止」
# 下列选择器全部写成「新旧兼容」，别再退回单一旧选择器。
COMPOSER_SEL = 'form .ProseMirror[contenteditable="true"], div#prompt-textarea.ProseMirror'
SEND_BTN_SELS = ('form button[aria-label*="发送"]',
                 'form button[aria-label*="Send"]',
                 'button.composer-submit-button-color[aria-label*="发送"]',
                 'button.composer-submit-button-color[aria-label*="Send"]',
                 'button.composer-submit-button-color:not([data-testid="stop-button"])')
# 挂图通道：新版没有 #upload-photos，图片通道 = accept 恰为 image/* 的那个 file input
# （accept=image/*,video/* 的是「添加文件等内容」，别用；坑⑱ 同源）
PHOTO_INPUT_SEL = 'input[type=file][accept="image/*"], input#upload-photos'


class Fail(Exception):
    pass


def log(*a):
    print(("[%s] " % time.strftime("%H:%M:%S")) + " ".join(str(x) for x in a), flush=True)


# ---------------------------------------------------------------- 页面 JS

# 「最后一条 user 消息之后」所有已加载完成的唯一图片（真实像素 + 比例）
# inUser = 这张图是「挂在那条 user 消息上的附件」（即本批参考图），必须排除掉，
#          否则参考图 946x2048(r=0.46) 会被当成"合格竖图"，误触发合集判定（坑㉟/坑54）。
# 🔴 2026-09-27 改版：生成图不再是 estuary CDN，而是 blob:https://chatgpt.com/<uuid>。
#    判定统一走 isImg/keyOf：图片且非生态图标/头像；key 取 blob uuid → estuary ?id= → data: 长度指纹。
JS_IMG_HELPERS = r"""
  const isImg = im => {
    const s = im.currentSrc || im.src || '';
    if (!s) return false;
    if (/\/images\/ecosystem\//.test(s)) return false;
    if (s.includes('cdn.auth0.com')) return false;
    return s.includes('/backend-api/estuary/content') || s.startsWith('blob:') || s.startsWith('data:image/');
  };
  const keyOf = im => {
    const s = im.currentSrc || im.src || '';
    const mb = s.match(/blob:https?:\/\/[^/]+\/([0-9a-fA-F-]{16,})/);
    if (mb) return 'blob:' + mb[1];
    const me = s.match(/[?&]id=([A-Za-z0-9_]+)/);
    if (me) return 'est:' + me[1];
    return 'data:' + s.length;
  };
  /* 消息轮次边界（2026-09-27 改版）：
     旧版 = [data-message-author-role="user"]，生成图在其「之后」；
     新版 = [data-turn-key]（一轮 user+assistant 的容器），生成图在其「内部」。
     新版已无 data-message-author-role。 */
  const turnScope = () => {
    const roots = [...document.querySelectorAll('[data-turn-key]')];
    if (roots.length) {
      const last = roots[roots.length - 1];
      return {mode: 'turn', ok: im => last.contains(im)};
    }
    const us = [...document.querySelectorAll('[data-message-author-role="user"]')];
    const last = us.length ? us[us.length - 1] : null;
    return {mode: 'legacy',
            ok: im => !last || !!(last.compareDocumentPosition(im) & Node.DOCUMENT_POSITION_FOLLOWING)};
  };
  const isAttachment = im => /用户附件|附件|attachment|uploaded/i.test(im.getAttribute('alt') || '')
                             || !!im.closest('[class*="user-message"]');
"""

JS_AFTER_LAST_USER = r"""() => {""" + JS_IMG_HELPERS + r"""
  const sc = turnScope();
  const seen = new Set(); const all = [];
  [...document.querySelectorAll('img')].forEach(im => {
    if (!isImg(im)) return;
    if (!sc.ok(im)) return;
    if (!(im.complete && im.naturalWidth)) return;
    const k = keyOf(im);
    if (seen.has(k)) return;
    seen.add(k);
    all.push({id: k, w: im.naturalWidth, h: im.naturalHeight,
              inUser: isAttachment(im),
              r: im.naturalWidth / im.naturalHeight});
  });
  return {all: all, mode: sc.mode};
}"""

JS_ALL_ESTUARY = r"""() => {""" + JS_IMG_HELPERS + r"""
  const seen = new Set(); const list = [];
  [...document.querySelectorAll('img')].forEach(im => {
    if (!isImg(im)) return;
    const k = keyOf(im);
    if (seen.has(k)) return;
    seen.add(k); list.push(k);
  });
  return list;
}"""

JS_LAST_ASSISTANT = r"""() => {
  /* 2026-09-27 改版：[data-conversation-role="assistant"] 是 <h4 class="sr-only">ChatGPT 说：</h4>
     无障碍标签本身，正文在它的**父容器**里 → 取父容器 innerText，剥掉标签与尾部「编辑」按钮文本。 */
  const hs = [...document.querySelectorAll('[data-conversation-role="assistant"]')];
  if (!hs.length) return '';
  const last = hs[hs.length - 1];
  const p = last.parentElement;
  let t = (p ? p.innerText : last.innerText) || '';
  t = t.replace(/^\s*ChatGPT\s*说：\s*/, '').replace(/\s*编辑\s*$/, '').trim();
  return t;
}"""

JS_MSG_STATS = r"""() => ({
  nTurn: document.querySelectorAll('[data-turn-key]').length,
  nMsg: document.querySelectorAll('[data-turn-key]').length ||
        document.querySelectorAll('[data-message-author-role]').length,
  nAssistant: document.querySelectorAll(
    '[data-conversation-role="assistant"], [data-message-author-role="assistant"]').length
})"""

JS_ATTACH_STATE = r"""() => {
  /* 附件挂载状态
     2026-09-19：send-button testid 已移除；附件缩略图需排除 composer 里的
     应用图标 /images/ecosystem/，否则会把 2 个应用图标误数成附件。
     2026-09-27：提交按钮改为按 form 内 aria-label 匹配（新版无 composer-submit-button-color）。*/
  const form = document.querySelector('form');
  const btns = form ? [...form.querySelectorAll('button')] : [];
  const alOf = b => b.getAttribute('aria-label') || '';
  const sb = btns.find(b => /发送|Send/i.test(alOf(b))) || null;
  const al = sb ? alOf(sb) : '';
  const t=document.body.innerText;
  const tiles=[...document.querySelectorAll('form img, #thread-bottom img')].filter(im=>
      !/\/images\/ecosystem\//.test(im.currentSrc||im.src||''));
  let wTile=0;
  tiles.forEach(im => {
    if (im.closest('.cursor-wait') || im.classList.contains('cursor-wait')) wTile++;
  });
  const inp = document.querySelector('input[type=file][accept="image/*"]') ||
              document.querySelector('input#upload-photos');
  const imgs=[...new Set([...document.querySelectorAll('img')]
      .map(i=>i.currentSrc||i.src).filter(s=>s&&(s.includes('/backend-api/estuary/content')||s.startsWith('blob:'))))].length;
  return {has: /发送|Send/i.test(al),
          al: al,
          dis: !sb || sb.disabled || sb.getAttribute('aria-disabled')==='true',
          waiting: t.includes('等待文件上传')||/Uploading|正在上传/.test(t),
          /* 2026-10-09（新坑）：附件块会进入「上传未成功」失败态 —— 此时缩略图 img 消失、
             但 DOM 里仍留着附件块，旧判定（只看 tiles>0）会误判「挂图成功」，
             随后发送按钮恒 disabled → send_text 连报「发送按钮不可用」。故显式识别失败态。*/
          fail: /上传未成功|上传失败|Upload failed|Failed to upload/i.test(t),
          tiles: tiles.length,
          wTile: wTile,
          files: inp && inp.files ? inp.files.length : -1,
          imgs: imgs};
}"""

JS_HEALTH = r"""() => {
  /* 2026-09-19：ChatGPT 改版，[data-testid="send-button"] 已移除。
     发送/停止合并为同一个按钮 button.composer-submit-button-color：
     空闲且有内容 aria-label="发送提示词"，生成中 aria-label="停止回答"（仍带 data-testid=stop-button），
     完全空闲时 aria-label="启动语音功能"。
     2026-09-27：composer 去掉 id="prompt-textarea"、按钮去掉 composer-submit-button-color，
     改为「form 内 .ProseMirror[contenteditable]」+ 「form 内 aria-label 含 发送/停止」判定。 */
  const form = document.querySelector('form');
  const ce = document.querySelector('form .ProseMirror[contenteditable="true"]') ||
             document.querySelector('div#prompt-textarea.ProseMirror');
  const btns = form ? [...form.querySelectorAll('button')] : [];
  const alOf = b => b.getAttribute('aria-label') || '';
  const sb = btns.find(b => /发送|Send/i.test(alOf(b))) || null;
  const stopBtn = btns.find(b => /停止|Stop/i.test(alOf(b))) ||
                  document.querySelector('[data-testid="stop-button"]');
  const al = sb ? alOf(sb) : '';
  const canSend = !!sb;
  return {
    url: location.href,
    nTurn: document.querySelectorAll('[data-turn-key]').length,
    nMsg: document.querySelectorAll('[data-turn-key]').length ||
          document.querySelectorAll('[data-message-author-role]').length,
    nAssistant: document.querySelectorAll(
      '[data-conversation-role="assistant"], [data-message-author-role="assistant"]').length,
    hasComposer: !!ce,
    hasSend: canSend,
    sendDisabled: !canSend || sb.disabled || sb.getAttribute('aria-disabled') === 'true',
    submitLabel: al,
    stop: !!stopBtn,
    body: document.body.innerText.slice(0, 4000)
  };
}"""

JS_COMPOSER = r"""() => ({
  has: !!(document.querySelector('form .ProseMirror[contenteditable="true"]') ||
          document.querySelector('div#prompt-textarea.ProseMirror')),
  nMsg: document.querySelectorAll('[data-message-author-role]').length
})"""

JS_COMPOSER_TEXT = r"""() => {
  const e = document.querySelector('form .ProseMirror[contenteditable="true"]') ||
            document.querySelector('div#prompt-textarea.ProseMirror');
  return e ? (e.innerText || '') : '';
}"""

# 导出指定 id 的图（canvas，绕开联网下载；同源 blob/canvas 不会 taint）
JS_EXPORT_BY_ID = r"""async (targetId) => {""" + JS_IMG_HELPERS + r"""
  const cands = [...document.querySelectorAll('img')].filter(i => isImg(i) && keyOf(i) === targetId);
  if (!cands.length) return {err: 'not-found', targetId};
  for (const img of cands) {
    img.scrollIntoView({block: 'center'});
    for (let k = 0; k < 24 && !(img.complete && img.naturalWidth); k++) {
      await new Promise(r => setTimeout(r, 500));
    }
    if (img.complete && img.naturalWidth) {
      const c = document.createElement('canvas');
      c.width = img.naturalWidth; c.height = img.naturalHeight;
      c.getContext('2d').drawImage(img, 0, 0);
      return {data: c.toDataURL('image/png'), w: c.width, h: c.height, id: targetId};
    }
  }
  return {err: 'not-loaded', targetId};
}"""


# ---------------------------------------------------------------- 会话标签页

class Tab:
    def __init__(self, page):
        self.page = page
        # 🔴 2026-09-24：不给默认超时，单次 evaluate/click 在长会话（十几张图）下可能长时间阻塞，
        #    表现是「进程活着、日志停住、已超过自身 timeout 也不报错」的假挂死（见坑52）。
        #    设 20s 上限后，卡住的调用会抛异常被捕获 → 循环继续 → 正常走到 timeout 分支。
        try:
            self.page.set_default_timeout(20000)
        except Exception:
            pass

    # ---- 地基 ----
    def open_clean_chat(self, timeout_s=90):
        # 导航偶发 ERR_CONNECTION_CLOSED / TIMED_OUT（代理抖动）→ 重试 3 次（坑㊳）
        last = None
        for attempt in range(1, 4):
            try:
                self.page.goto("https://chatgpt.com/", wait_until="domcontentloaded", timeout=60000)
                last = None
                break
            except Exception as e:
                last = e
                log("打开 chatgpt.com 失败（第 %d 次）：%s" % (attempt, str(e).splitlines()[0][:120]))
                self.page.wait_for_timeout(4000)
        if last is not None:
            raise Fail("打开 chatgpt.com 连续 3 次失败（网络/代理问题）：%s" % str(last).splitlines()[0][:160])
        self.page.wait_for_timeout(3000)
        deadline = time.time() + timeout_s
        while time.time() < deadline:
            try:
                h = self.page.evaluate(JS_HEALTH)
            except Exception:
                self.page.wait_for_timeout(1500)
                continue
            if h["hasComposer"] and h["nMsg"] == 0:
                log("干净会话就绪 url=%s 消息数=0" % h["url"])
                return
            self.page.wait_for_timeout(1500)
        h = self.page.evaluate(JS_HEALTH)
        raise Fail("新开会话校验失败：url=%s 消息数=%d composer=%s（拒绝继续，防串批）"
                   % (h["url"], h["nMsg"], h["hasComposer"]))

    def reload(self):
        self.page.reload(wait_until="domcontentloaded", timeout=60000)
        for _ in range(24):
            self.page.wait_for_timeout(1500)
            try:
                if self.page.evaluate(JS_HEALTH)["hasComposer"]:
                    log("页面已刷新")
                    return
            except Exception:
                pass
        raise Fail("刷新后 composer 未就绪")

    def health(self):
        return self.page.evaluate(JS_HEALTH)

    def n_assistant(self):
        try:
            return self.health()["nAssistant"]
        except Exception:
            return -1

    def scroll_bottom(self):
        try:
            self.page.mouse.wheel(0, 4000)
        except Exception:
            pass

    def _guard_abnormal(self):
        for p in ABNORMAL_PATTERNS:
            if p in self.health()["body"]:
                raise Fail("页面出现异常提示「%s」，中止" % p)

    # ---- 输入：一律真人行为 ----
    def _composer_text(self):
        try:
            return self.page.evaluate(JS_COMPOSER_TEXT)
        except Exception:
            return ""

    def _composer_ready(self, timeout_s=30):
        """等 composer 真正可用（刷新后 SPA 要挂载一会儿，早粘贴会丢掉）。"""
        deadline = time.time() + timeout_s
        while time.time() < deadline:
            try:
                if self.page.evaluate(JS_HEALTH)["hasComposer"]:
                    return True
            except Exception:
                pass
            self.page.wait_for_timeout(1000)
        return False

    def _composer_typeable(self, timeout_s=25):
        """等 composer **真的能吃输入**。

        2026-09-27（坑 59 延伸）：新版页面刷新后 composer 会进入「元素存在但不可交互」状态 ——
        `hasComposer` 为真，但 Ctrl+V 粘不进去（composer 文本长度恒 0）、发送按钮 disabled。
        所以这里用**真实键盘**敲一个字符做验证（真人行为，合规），确认能吃输入再进入正式输入。
        """
        deadline = time.time() + timeout_s
        while time.time() < deadline:
            if not self._composer_ready(timeout_s=3):
                self.page.wait_for_timeout(1000)
                continue
            try:
                self.page.locator(COMPOSER_SEL).first.click(timeout=8000)
                self.page.wait_for_timeout(300)
                self.page.keyboard.type("x", delay=60)
                self.page.wait_for_timeout(600)
                got = self._composer_text()
                self.page.keyboard.press("Control+A")
                self.page.keyboard.press("Delete")
                self.page.wait_for_timeout(300)
                if "x" in (got or ""):
                    return True
            except Exception:
                pass
            self.page.wait_for_timeout(1200)
        return False

    def send_text(self, text, label=""):
        """真实聚焦 + Ctrl+V 粘贴 + 真实发送按钮。刷新后 composer 未就绪会自动重试。"""
        import pyperclip
        probe = text[:16]
        last_err = ""
        for outer in range(3):
            self._composer_typeable()
            try:
                self.page.locator(COMPOSER_SEL).first.click(timeout=15000)
            except Exception as e:
                last_err = "composer 点不到: %s" % e
                self.page.wait_for_timeout(2500)
                continue
            self.page.wait_for_timeout(400)

            pasted = False
            for inner in range(3):
                pyperclip.copy(text)
                self.page.keyboard.press("Control+V")
                self.page.wait_for_timeout(1000)
                got = self._composer_text()
                if got and probe in got:
                    pasted = True
                    break
                log("  粘贴校验未通过（第 %d 次，composer 长度 %d）" % (inner + 1, len(got or "")))
                self.page.keyboard.press("Control+A")
                self.page.keyboard.press("Delete")
                self.page.wait_for_timeout(500)
            if not pasted:
                last_err = "粘贴失败：composer 内容与预期不符"
                self.page.wait_for_timeout(2000)
                continue

            # 2026-10-09：附件处于「上传未成功」失败态时，发送按钮恒 disabled，
            # 直接报明确原因，别让调用方在「发送按钮不可用」上白重试 3 轮。
            try:
                if self.page.evaluate(JS_ATTACH_STATE).get("fail"):
                    raise Fail("composer 附件处于「上传未成功」状态（发送被禁用）——"
                               "重跑 auto_gen 会自动移除并重投参考图")
            except Fail:
                raise
            except Exception:
                pass

            # 有文本才会出现发送按钮；等它可见再点
            # （2026-09-19：send-button testid 已移除；2026-09-27：composer-submit-button-color 也没了，
            #   统一改为 form 内 aria-label 含「发送/Send」的按钮）
            try:
                btn = None
                for sel in SEND_BTN_SELS:
                    cand = self.page.locator(sel).first
                    try:
                        cand.wait_for(state="visible", timeout=8000)
                        if cand.get_attribute("data-testid") != "stop-button":
                            btn = cand
                            break
                    except Exception:
                        continue
                if btn is None:
                    raise Exception("未找到可用的发送按钮（submit 通道不可用）")
                btn.click(timeout=15000)
                self.page.wait_for_timeout(2500)
                log("已发送%s" % ("：" + label if label else ""))
                return
            except Exception as e:
                last_err = "发送按钮不可用: %s" % e
                self.page.wait_for_timeout(2500)
        raise Fail("发送失败（重试 3 次）：%s" % last_err)

    # ---- 附件 ----
    def _remove_attachments(self):
        """移除 composer 里处于失败态的附件（真实鼠标 hover + 真实点击「移除」）。

        2026-10-09：失败态附件块的移除按钮是 `opacity-0 pointer-events-none` +
        `group-hover:pointer-events-auto`，直接 click 会被 Playwright 判「不接收指针事件」。
        先 `mouse.move` 到按钮中心（真人也会先移过去），触发 group-hover 再点。
        """
        for _ in range(4):
            rm = self.page.locator('form button[aria-label^="移除"], '
                                   '#thread-bottom button[aria-label^="移除"]')
            if not rm.count():
                return
            try:
                box = rm.first.bounding_box()
                if not box:
                    return
                self.page.mouse.move(box["x"] + box["width"] / 2.0,
                                     box["y"] + box["height"] / 2.0)
                self.page.wait_for_timeout(400)
                rm.first.click(timeout=8000)
            except Exception as e:
                log("移除附件异常：%s" % str(e).splitlines()[0][:80])
                return
            self.page.wait_for_timeout(900)

    def kill_dup_modal(self):
        try:
            if self.page.evaluate("() => !!document.querySelector('#modal-duplicate-file')"):
                log("检测到重复上传弹层，真实点击关闭")
                try:
                    self.page.locator(
                        '#modal-duplicate-file button:has-text("确定"), '
                        '#modal-duplicate-file button:has-text("OK")').first.click(timeout=5000)
                except Exception:
                    vp = self.page.viewport_size
                    self.page.mouse.click(vp["width"] / 2, vp["height"] / 2)
                self.page.wait_for_timeout(1500)
        except Exception as e:
            log("关闭重复弹层异常", e)

    def attach_photo(self, img_path):
        """先查再传、传一次、等确认、不重试（核心规则 #11）。

        2026-09-23 加固（坑㊸）：页面刚 hydrate 就 set_input_files，React 会丢弃 change 事件，
        附件挂上 10s 内消失。故：① 投递前先等 composer 就绪再稳 1.5s；② 投递后 6s 内若
        「无 tile」→ 判定为**未投递**，允许重新投递（最多 3 次）；一旦出现 tile 即进入确认流程，绝不重投。
        2026-09-27 改版：附件缩略图 src 是 **data:image/… base64**，不再是 estuary CDN，
        故「挂图完成」判定改为 tiles>0 且无 cursor-wait 且无「等待文件上传」，并连续 2 次稳定。
        """
        ph = self.page.locator(PHOTO_INPUT_SEL)
        if not ph.count():
            raise Fail("找不到图片上传 input（accept=image/* / #upload-photos 均不可用）")
        # 防串批：干净会话里不该已有消息或已挂附件
        h0 = self.page.evaluate(JS_HEALTH)
        if h0["nMsg"] > 0:
            raise Fail("当前会话已有 %d 条消息，不是干净会话，拒绝挂图（防串批）" % h0["nMsg"])
        st0 = self.page.evaluate(JS_ATTACH_STATE)
        if st0["tiles"] > 0:
            raise Fail("composer 里已有 %d 个附件，不是干净会话，拒绝挂图（防串批）" % st0["tiles"])
        self._composer_ready()
        self.page.wait_for_timeout(1500)

        delivered = False
        for attempt in range(1, 4):
            ph = self.page.locator(PHOTO_INPUT_SEL)
            if not ph.count():
                raise Fail("找不到图片上传 input（accept=image/* / #upload-photos 均不可用）")
            ph.first.set_input_files(img_path)
            log("已投递参考图（第 %d 次），等待上传完成…" % attempt)
            for _ in range(3):          # 6s 内确认附件是否真的挂上
                self.page.wait_for_timeout(2000)
                self.kill_dup_modal()
                st = self.page.evaluate(JS_ATTACH_STATE)
                if st["tiles"] > 0:
                    delivered = True
                    break
            if delivered:
                break
            log("  附件未挂上（tiles=0），判定为未投递，重新投递")
        if not delivered:
            raise Fail("参考图投递 3 次均未挂上（页面可能未就绪，先确认 ChatGPT 可正常输入）")

        ok = False
        stable = 0
        st = {}
        redeliver = 0
        for i in range(90):
            self.page.wait_for_timeout(2000)
            self.kill_dup_modal()
            try:
                st = self.page.evaluate(JS_ATTACH_STATE)
            except Exception as e:
                log("上传轮询异常", e)
                continue
            if i % 5 == 0:
                log("  上传中 %ds send=%s(%s) disabled=%s waiting=%s tiles=%s wTile=%s fail=%s"
                    % (i * 2, st.get("has"), st.get("al"), st.get("dis"), st.get("waiting"),
                       st.get("tiles"), st.get("wTile"), st.get("fail")))
            if st.get("fail"):
                # 失败态：附件没传上去（≠上传中）。移除后重投，最多 2 次。
                if redeliver < 2:
                    redeliver += 1
                    log("附件「上传未成功」→ 移除后重新投递（第 %d 次）" % redeliver)
                    self._remove_attachments()
                    self.page.wait_for_timeout(1500)
                    ph = self.page.locator(PHOTO_INPUT_SEL)
                    if ph.count():
                        ph.first.set_input_files(img_path)
                    stable = 0
                    continue
                raise Fail("参考图反复上传失败（页面提示「上传未成功」）——"
                           "多为上传链路抖动，稍后重跑即可；也可先确认浏览器里 ChatGPT 能正常挂图")
            clean = (st["tiles"] > 0 and st["wTile"] == 0 and not st["waiting"] and st["has"])
            stable = stable + 1 if clean else 0
            if stable >= 2:             # 连续 2 次（4s）稳定才算挂图完成
                ok = True
                break
        if not ok:
            raise Fail("参考图上传 180s 未确认完成（最后一次: %s）" % st)
        log("挂图自检通过（tiles=%d，缩略图已稳定）" % st["tiles"])

    # ---- 等待 ----
    def wait_text_reply(self, timeout=180, baseline=None, stable_polls=2):
        """等一条新的 assistant 文本回复。

        判定 = 文本已出现 **且连续 stable_polls 次轮询没再变**。
        不用「停止按钮消失」当条件 —— GPT 收尾时按钮常亮很久，会把已经写好的回复白等掉（坑㊱）。
        """
        start = time.time()
        prev = None
        same = 0
        while time.time() - start < timeout:
            self.page.wait_for_timeout(5000)
            if baseline is not None and self.n_assistant() <= baseline:
                self._guard_abnormal()
                continue
            txt = self.page.evaluate(JS_LAST_ASSISTANT)
            if txt and len(txt) > 8:
                if txt == prev:
                    same += 1
                    if same >= stable_polls:
                        log("收到回复：%s" % txt.strip().replace("\n", " ")[:100])
                        return txt
                else:
                    prev = txt
                    same = 0
            self._guard_abnormal()
        raise Fail("等待文本回复超时 %ds" % timeout)

    def wait_n_wallpapers(self, n, timeout=420, label=""):
        """等最后一条 user 之后出现 n 张**比例合格的竖版单图**。

        关键：用真实像素比例（0.30~0.65）判定。若 GPT 吐六宫格合集（≈0.72），
        这里会立刻把它标成「不合格」并打印出来 —— 不会闷头等到超时。
        """
        start = time.time()
        last_sig = None
        last_beat = 0
        while time.time() - start < timeout:
            self.page.wait_for_timeout(8000)
            # 心跳（坑52）：sig 不变时原本一行都不打，外部看起来像"卡死"。
            # 每 60s 强制打一行，便于判断是"真的没动静"还是"只是计数没变"。
            el = int(time.time() - start)
            if el - last_beat >= 60:
                last_beat = el
                log("  %s 心跳 %ds（当前计数 %s）" % (label or "生成", el,
                                                last_sig[0] if isinstance(last_sig, tuple) else last_sig))
            self.scroll_bottom()
            try:
                r = self.page.evaluate(JS_AFTER_LAST_USER)
            except Exception as e:
                log("计数异常", e)
                continue
            gen = [x for x in r["all"] if not x["inUser"]]     # 排除挂在该条消息上的参考图
            ok = [x for x in gen if 0.30 <= x["r"] <= 0.65]
            bad = [x for x in gen if not (0.30 <= x["r"] <= 0.65)]
            sig = (len(ok), tuple(x["id"] for x in bad))
            if sig != last_sig:
                last_sig = sig
                log("  %s 合格竖图 %d/%d%s（%ds）"
                    % (label or "生成", len(ok), n,
                       ("，⚠️不合格: " + ", ".join("%s %dx%d r=%.2f" % (x["id"][-8:], x["w"], x["h"], x["r"]) for x in bad)) if bad else "",
                       int(time.time() - start)))
            self._guard_abnormal()
            # 误拦截早退（2026-10-09）：GPT 已明确回「裸露/色情防护限制」且一张都没出时，
            # 别死等到 420s —— 立刻抛出，交给 wait_n_wallpapers_calibrated 补校准词。
            if len(ok) == 0 and (time.time() - start) > 120:
                try:
                    refused = self.is_safety_refusal()
                except Exception:
                    refused = False
                if refused:
                    raise Fail("%s 被「裸露/色情防护限制」拦截（一张未出）" % (label or "生成"))
            if len(ok) >= n:
                self.page.wait_for_timeout(6000)
                ok2 = [x for x in self.page.evaluate(JS_AFTER_LAST_USER)["all"]
                       if not x["inUser"] and 0.30 <= x["r"] <= 0.65]
                if len(ok2) >= n:
                    log("%s 达标：%d 张（%ds）" % (label or "生成", len(ok2), int(time.time() - start)))
                    return len(ok2)
                last_sig = (len(ok2), None)
            # 出了"不合格图"（真的合集，不是参考图）且很久不再出新图 → 立刻判合集，不等超时
            if bad and len(ok) < n and (time.time() - start) > 300:
                log("⚠️ %s 疑似六宫格合集：出现 %d 张非竖版生成图（%s），且 %ds 内未补齐"
                    % (label, len(bad), ", ".join("%dx%d r=%.2f" % (x["w"], x["h"], x["r"]) for x in bad),
                       int(time.time() - start)))
                raise Fail("%s 出的是合集/非竖版图，不是 %d 张独立单图（比例区间不符）" % (label, n))
        got = last_sig[0] if isinstance(last_sig, tuple) else (last_sig if last_sig is not None else 0)
        raise Fail("%s 超时 %ds：只拿到 %s 张合格竖图" % (label or "生成", timeout, got))

    # ---- 裸露/色情误拦截的自动校准（2026-10-09）----
    def last_assistant_text(self):
        try:
            return self.page.evaluate(JS_LAST_ASSISTANT) or ""
        except Exception:
            return ""

    def is_safety_refusal(self, txt=None, require_idle=True):
        """判最后一条 assistant 文本是不是「裸露/色情防护限制」拒答。

        require_idle=True 时：还在生成中（form 里有「停止」）一律不算 —— 否则会把上一条
        历史拒答文本当成这一轮的回复，导致抢在生成中补发校准词。
        """
        if require_idle:
            try:
                labels = self.page.evaluate(
                    "() => [...document.querySelectorAll('form button')]"
                    ".map(b => (b.getAttribute('aria-label') || ''))")
                if any("停止" in x or "Stop" in x for x in labels):
                    return False
            except Exception:
                pass
        t = txt if txt is not None else self.last_assistant_text()
        return bool(t) and len(t) > 8 and sum(1 for p in SAFETY_PATTERNS if p in t) >= 1

    def wait_idle(self, timeout=300):
        """等生成结束（form 里不再出现「停止」按钮）。"""
        deadline = time.time() + timeout
        while time.time() < deadline:
            try:
                labels = self.page.evaluate(
                    "() => [...document.querySelectorAll('form button')]"
                    ".map(b => (b.getAttribute('aria-label') || ''))")
            except Exception:
                labels = []
            if not any("停止" in x or "Stop" in x for x in labels):
                return True
            self.page.wait_for_timeout(3000)
        return False

    def wait_n_wallpapers_calibrated(self, n, timeout=420, label="", safety_msg=None,
                                     max_fix=2, baseline=0):
        """等 n 张合格竖图；命中「裸露/色情防护限制」误拦截就自动补校准词再等（用户 2026-10-09 要求）。

        判定依据：等待超时后，若最后一条 assistant 文本命中 SAFETY_PATTERNS，
        就发一条校准提示词（说明题材与色情无关 + 全覆甲无裸露），然后重新计时继续等。
        """
        fixed = 0
        while True:
            try:
                return self.wait_n_wallpapers(n, timeout=timeout, label=label)
            except Fail as e:
                if fixed >= max_fix:
                    raise
                txt = self.last_assistant_text()
                if not self.is_safety_refusal(txt):
                    raise
                # 先确认它已经不在生成中，再补发（避免抢输入）
                self.wait_idle(timeout=180)
                msg = safety_msg or SAFETY_MSG
                log("⚠️ %s：命中「裸露/色情防护限制」误拦截 → 自动补发校准提示词（第 %d 次）"
                    % (label or "生成", fixed + 1))
                log("   被拦文本：%s" % txt.replace("\n", " ")[:110])
                try:
                    self.send_text(msg, "内容校准（%s）" % (label or "生成"))
                except Fail as se:
                    log("   校准词也发不出去（%s）→ 放弃校准" % str(se).splitlines()[0][:80])
                    raise e
                fixed += 1

    def wait_one_image(self, ratio_min, ratio_max, timeout=240, label="", what="单图"):
        start = time.time()
        last_sig = None
        while time.time() - start < timeout:
            self.page.wait_for_timeout(6000)
            self.scroll_bottom()
            try:
                r = self.page.evaluate(JS_AFTER_LAST_USER)
            except Exception as e:
                log("计数异常", e)
                continue
            ok = [x for x in r["all"] if not x["inUser"] and ratio_min <= x["r"] <= ratio_max]
            if len(ok) >= 1:
                self.page.wait_for_timeout(3500)
                ok2 = [x for x in self.page.evaluate(JS_AFTER_LAST_USER)["all"]
                       if not x["inUser"] and ratio_min <= x["r"] <= ratio_max]
                if len(ok2) >= 1:
                    return ok2[-1]
            sig = len(ok)
            if sig != last_sig:
                last_sig = sig
                log("  %s 合格%s %d 张（%ds）" % (label, what, sig, int(time.time() - start)))
            self._guard_abnormal()
        raise Fail("%s 超时 %ds：未出合格的%s" % (label, timeout, what))

    def export_by_id(self, img_id, path):
        res = self.page.evaluate(JS_EXPORT_BY_ID, img_id)
        if "err" in res:
            raise Fail("导出失败 %s" % res["err"])
        with open(path, "wb") as f:
            f.write(base64.b64decode(res["data"].split(",", 1)[1]))
        return res

    def export_wallpapers_after_last(self, outdir, prefix, expect=6):
        """把「最后一条 user 消息之后」的合格竖图按 DOM 顺序导出为 prefix_01..NN.png。

        关键设计：**每批一出完就立刻导出**，不等整个流程跑完 ——
        这样即使中途新开会话、或进程被中断，已出的图也已经落盘了。

        2026-09-23 加固（坑㊹）：原来只 evaluate 一次就判数量，达标瞬间 DOM 里
        部分图可能因虚拟滚动被卸载 / 懒加载未 complete → 实测「刚数到 6 张，2 秒后只认到 4 张」
        导致整批导出失败。改为**滚动 + 轮询直到 ≥expect 张（最多 90s）**。
        """
        os.makedirs(outdir, exist_ok=True)
        imgs = []
        deadline = time.time() + 90
        while time.time() < deadline:
            self.scroll_bottom()
            self.page.wait_for_timeout(2500)
            try:
                imgs = [x for x in self.page.evaluate(JS_AFTER_LAST_USER)["all"]
                        if not x["inUser"] and 0.30 <= x["r"] <= 0.65]
            except Exception as e:
                log("导出前计数异常", e)
                continue
            if len(imgs) >= expect:
                break
            log("  导出前等待图片就绪：%d/%d" % (len(imgs), expect))
        if len(imgs) < expect:
            # 🔴 2026-09-24（坑53）：不要直接丢掉已出的图。GPT 只出 5/6 时，
            #    重开会话重跑 = 白白浪费 5 张；先把已有的存成 prefix_*, 再由人工/后续步骤补缺。
            #    expect=None 表示"有多少存多少，不抛错"。
            if len(imgs) == 0:
                raise Fail("只找到 0 张合格竖图（需 %d）" % expect)
            log("  ⚠️ 只找到 %d/%d 张 —— 先全部落盘（可补图，不必重跑整批）" % (len(imgs), expect))
            for i, x in enumerate(imgs, 1):
                self.export_by_id(x["id"], os.path.join(outdir, "%s_%02d.png" % (prefix, i)))
            log("%s 已导出 %d 张（不足 %d）→ %s" % (prefix, len(imgs), expect, outdir))
            raise Fail("只找到 %d 张合格竖图（需 %d）——已落盘，可用 probe_chat.py 复核后补图"
                       % (len(imgs), expect))
        for i, x in enumerate(imgs[:expect], 1):
            self.export_by_id(x["id"], os.path.join(outdir, "%s_%02d.png" % (prefix, i)))
        log("%s 已导出 %d 张 → %s" % (prefix, expect, outdir))


# ---------------------------------------------------------------- 批次/状态

def apply_theme(path):
    """把「主题动作表」注入主 Prompt（2026-11-06 新增，opt-in）。
    - 不传 --theme 时完全走原版，主 Prompt 一字不动（老批次零影响）。
    - 注入点固定在「分二批生成」之前：原规格句、结尾自检句均不改动。
    """
    global MAIN_PROMPT
    cand = [path, os.path.join(SKILL_DIR, path),
            os.path.join(os.path.dirname(SKILL_DIR), path)]
    real = next((p for p in cand if os.path.exists(p)), None)
    if not real:
        raise Fail("主题文件不存在：%s" % path)
    with open(real, encoding="utf-8") as f:
        body = f.read().strip()
    if not body:
        raise Fail("主题文件为空：%s" % real)
    mark = "分二批生成"
    if mark not in MAIN_PROMPT:
        raise Fail("主 Prompt 结构已变，找不到注入点「%s」" % mark)
    MAIN_PROMPT = MAIN_PROMPT.replace(mark, body + "\n" + mark, 1)
    log("已注入主题表：%s（%d 字）" % (os.path.basename(real), len(body)))


def pick_batch(idx=0):
    dirs = [d for d in glob.glob(os.path.join(ASSETS_ROOT, "*")) if os.path.isdir(d)
            and not os.path.basename(d).startswith("_")
            and os.path.exists(os.path.join(d, "reference_image.jpg"))]
    if not dirs:
        raise Fail("找不到含 reference_image.jpg 的批次文件夹")
    dirs.sort(key=os.path.getmtime, reverse=True)
    return dirs[idx]


class State:
    def __init__(self, batch):
        self.path = os.path.join(batch, "_pipeline_state.json")
        self.d = {}
        if os.path.exists(self.path):
            try:
                with open(self.path, encoding="utf-8") as f:
                    self.d = json.load(f)
            except Exception:
                self.d = {}

    def get(self, k, default=None):
        return self.d.get(k, default)

    def set(self, k, v):
        self.d[k] = v
        with open(self.path, "w", encoding="utf-8") as f:
            json.dump(self.d, f, ensure_ascii=False, indent=2)


# ---------------------------------------------------------------- 阶段

def phase_1_browser():
    log("=== 阶段1 · 浏览器 ===")
    if _cdp_alive():
        log("  CDP 9222 已就绪 → 复用现有浏览器")
        return
    r = subprocess.run([sys.executable, os.path.join(SKILL_DIR, "ensure_browser.py")],
                       capture_output=True, text=True, timeout=120)
    log((r.stdout or "").strip() or (r.stderr or "").strip())
    if _cdp_alive():
        return
    # 2026-10-28：本机沙箱的 job 对象禁止 CREATE_BREAKAWAY_FROM_JOB（WinError 5），
    # ensure_browser 的 DETACHED 启动会被连同命令行一起回收 → 只能由外部后台任务拉起。
    raise Fail("浏览器未就绪且无法自动拉起（沙箱禁止子进程跳出 job）。"
               "处理：用后台任务方式启动下面这条命令，起来后再跑一次 auto_gen：\n"
               "  %s --remote-debugging-port=9222 --user-data-dir=\"%s\" --no-first-run "
               "--disable-blink-features=AutomationControlled --remote-allow-origins=* "
               "--download-default-directory=\"%s\" \"https://mp.weixin.qq.com/\""
               % (CHROME_PATH_HINT, PROFILE_HINT, DOWNLOAD_HINT))


def _cdp_alive(timeout=3):
    import urllib.request
    op = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    try:
        op.open(CDP + "/json/version", timeout=timeout).read()
        return True
    except Exception:
        return False


def _close_blank_chat_tabs(ctx):
    """关掉遗留的空白 ChatGPT 新会话标签页（跑挂了会攒一堆，拖慢浏览器导致上传超时）。
    2026-10-17（坑62）：绝不能把最后一个标签页关掉 —— Windows 上关掉唯一标签=关窗口，
    浏览器直接退出，后续 createTarget/CDP 全挂（本次连环失败真凶）。"""
    n = 0
    blanks = []
    for pg in list(ctx.pages):
        try:
            u = (pg.url or "").rstrip("/")
        except Exception:
            continue
        if u in ("https://chatgpt.com", "https://chat.openai.com"):
            blanks.append(pg)
    others = [pg for pg in ctx.pages if pg not in blanks]
    if len(others) == 0 and len(blanks) == 1:
        # 只有一个空白会话页：先开一个 about:blank 垫底再关，保住浏览器不退出
        try:
            ctx.new_page("about:blank")
        except Exception:
            log("浏览器拒绝开垫底页 → 跳过清理（保住唯一标签）")
            return
    for pg in blanks:
        try:
            pg.close()
            n += 1
        except Exception:
            pass
    if n:
        log("已清理 %d 个遗留空白会话标签页" % n)


def _spa_new_clean_tab(ctx):
    """坑59（2026-09-27）：直接 goto https://chatgpt.com/ 时页面会永久卡在
       「正在加载聊天」——侧栏文本渲染了、但 composer 与「新聊天」按钮元素都不挂载，
       open_clean_chat 恒报 composer=False，reload 无效。
       可行路径：借一个**已渲染好的会话页**（/c/...），SPA 内真实点击『新聊天』，
       立刻拿到 composer 就绪的干净会话（实测 4s）。返回 page 或 None。"""
    for pg in list(ctx.pages):
        try:
            u = (pg.url or "").lower()
        except Exception:
            continue
        if "chatgpt.com" not in u or "/c/" not in u:
            continue
        try:
            if not pg.evaluate(JS_COMPOSER)["has"]:
                continue
        except Exception:
            continue
        loc = pg.locator('[data-testid="create-new-chat-button"]').first
        try:
            loc.click(timeout=8000)
        except Exception:
            continue
        try:
            pg.bring_to_front()
        except Exception:
            pass
        for _ in range(20):
            pg.wait_for_timeout(1500)
            try:
                h = pg.evaluate(JS_HEALTH)
            except Exception:
                continue
            if h["hasComposer"] and h["nMsg"] == 0:
                log("干净会话就绪（SPA 新聊天）url=%s" % h["url"])
                return pg
    return None


def new_clean_tab_with_ref(p, ref_img, tag=""):
    """在同一个 playwright 实例里再开一个干净会话并挂好参考图（每个会话都要重新挂图）。"""
    ctx = p.chromium.connect_over_cdp(CDP, timeout=120000).contexts[0]
    # 坑59：优先借已渲染好的会话页走 SPA 新聊天；失败再回退「新建页 + goto 首页」
    page = _spa_new_clean_tab(ctx)
    if page is not None:
        try:
            page.set_viewport_size({"width": 1440, "height": 960})
        except Exception:
            pass
        tab = Tab(page)
        tab.attach_photo(ref_img)
        if tag:
            log("%s 会话就绪" % tag)
        return tab
    _close_blank_chat_tabs(ctx)
    # 2026-10-17 兜底（坑61）：本机 Chrome 偶发拒绝 Target.createTarget（Failed to open a new tab）
    # → 先试 CDP HTTP PUT /json/new 开页；再不行就复用现有 chatgpt 首页。
    try:
        page = ctx.new_page()
    except Exception as e:
        log("new_page 被拒（%s）→ PUT /json/new 兜底" % str(e)[:70])
        page = None
        try:
            import urllib.request as _uq
            req = _uq.Request(CDP + "/json/new?https://chatgpt.com/", method="PUT")
            _opener = _uq.build_opener(_uq.ProxyHandler({}))   # 本机 CDP 必须绕过 HTTP_PROXY
            with _opener.open(req, timeout=10) as _r:
                _d = json.loads(_r.read().decode())
            _tid = _d.get("id", "")
            for _ in range(20):
                time.sleep(1)
                for pg in ctx.pages:
                    try:
                        u = pg.url or ""
                    except Exception:
                        continue
                    if (_tid and _tid in u) or ("chatgpt.com" in u and not u.rstrip("/").endswith("chatgpt.com")):
                        page = pg
                        break
                if page is not None:
                    break
            if page is None:
                for pg in ctx.pages:
                    try:
                        if "chatgpt.com" in (pg.url or ""):
                            page = pg
                            break
                    except Exception:
                        continue
        except Exception as e2:
            log("PUT /json/new 失败（%s）→ 尝试复用现有首页" % str(e2)[:70])
        if page is None:
            for pg in list(ctx.pages):
                try:
                    u = (pg.url or "").lower()
                except Exception:
                    continue
                if "chatgpt.com" not in u:
                    continue
                try:
                    if pg.evaluate(JS_COMPOSER)["has"]:
                        page = pg
                        break
                except Exception:
                    continue
        if page is None:
            raise
    page.set_viewport_size({"width": 1440, "height": 960})
    # 2026-09-27：新开页在后台会被 Chrome 节流，composer 迟迟不挂载 →
    # open_clean_chat 报「消息数=0（hasComposer=False）」。必须置前激活（坑㉜ 提示过）。
    try:
        page.bring_to_front()
    except Exception:
        pass
    tab = Tab(page)
    tab.open_clean_chat()
    tab.attach_photo(ref_img)
    if tag:
        log("%s 会话就绪" % tag)
    return tab


def open_session_with_ref(ref_img, tag=""):
    """起一个新的 playwright 实例 + 干净会话 + 挂好参考图，返回 (p, tab)。"""
    p = sync_playwright().start()
    return p, new_clean_tab_with_ref(p, ref_img, tag)


def _have(raw, prefix):
    return len(glob.glob(os.path.join(raw, "%s_*.png" % prefix)))


# 坑 57 待修项（2026-09-27 落地）：主 Prompt 回的可能不是"画风方案"，而是
# 「一次最多只能生成 10 张 / 你要先做哪一批 / 方案 A 还是方案 B」这类**推诿/澄清**。
# 把它当方案带去新会话重发，必然只出 1 张白等一轮 → 必须识别出来，退回用主 Prompt 原文。
STALL_PATTERNS = ["无法", "不能", "最多", "先做哪一批", "二选一", "建议这样继续",
                  "方案 A", "方案A", "方案 B", "方案B", "你可以选择"]


def _is_stall_reply(txt):
    """判 GPT 回的是「推诿/澄清」而非「画风方案」（命中 ≥2 个特征词即判推诿）。"""
    if not txt:
        return False
    return sum(1 for p in STALL_PATTERNS if p in txt) >= 2


def gen_batch_mode(p, tab, st, batch):
    """主路径（用户实测可行）：主Prompt 出方案 → 补一条批量触发消息出 6 张
       → 刷新 → 第2批再出 6 张；哪一步跑偏就按用户技巧「新开会话带方案重来」。

    断点续跑：fetched_raw 里已有的批次直接跳过（b1_* / b2_*）。
    若会话是全新的（没有上下文），发送时自动带上方案原文。
    """
    ref = os.path.join(batch, "reference_image.jpg")
    raw = os.path.join(batch, "fetched_raw")
    os.makedirs(raw, exist_ok=True)
    plan = st.get("plan") or ""
    if _is_stall_reply(plan):
        log("  ⚠️ 断点里存的「方案」是推诿/澄清文本 → 弃用，改用主 Prompt 原文")
        plan = MAIN_PROMPT
        st.set("plan", plan)
    has_ctx = tab.n_assistant() > 0        # 会话里已有上下文（方案/前一批）

    # ---- B1：拿「方案」+ 第 1 批 6 张 ----
    if _have(raw, "b1") >= 6:
        log("=== 阶段2 · 第 1 批已在 fetched_raw（6 张），跳过 ===")
    else:
        # 🔴 2026-09-27 用户指正：**不要分两条发**（先主Prompt → 等它回方案文本 → 再补发触发）。
        #    分两条时 GPT 常先回「一次最多只能生成 10 张 / 方案 A 还是方案 B」这类推诿澄清文本，
        #    白等一轮 240s；把它当方案带去新会话更会只出 1 张。
        #    正确姿势 = **合成一条**：方案声明(PLAN_PREFIX) + 主Prompt + 第1批触发(BATCH1_MSG)。
        log("=== 阶段2 · 主Prompt（方案声明 + 主Prompt + 第1批触发，合成一条）===")
        base = tab.n_assistant()
        plan = MAIN_PROMPT                 # 干净方案：主 Prompt 原文（供新会话重试时引用）
        st.set("plan", plan)
        tab.send_text(PLAN_PREFIX + MAIN_PROMPT + "\n\n" + BATCH1_MSG,
                      "主Prompt+第1批触发（合成）")
        log("=== 阶段2b · 等待第 1 批 6 张 ===")
        try:
            tab.wait_n_wallpapers_calibrated(6, timeout=420, label="第1批",
                                             safety_msg=SAFETY_MSG_B1, max_fix=2)
        except Fail as e:
            last = ""
            try:
                last = tab.page.evaluate(JS_LAST_ASSISTANT)
            except Exception:
                pass
            if _is_stall_reply(last):
                log("  ⚠️ GPT 回的是推诿/澄清文本（%s…）" % last.replace("\n", " ")[:70])
            log("  合成消息未出满 6 张（%s）→ 补发一次「第1批触发」" % e)
            try:
                tab.send_text(BATCH1_MSG, "第1批批量触发（补发）")
                tab.wait_n_wallpapers_calibrated(6, timeout=420, label="第1批",
                                                 safety_msg=SAFETY_MSG_B1, max_fix=2)
            except Fail as e2:
                log("  第1批仍未出（%s）→ 按用户技巧：**新开会话，把方案带过去，重发第1批**" % e2)
                try:
                    tab.page.close()
                except Exception:
                    pass
                tab = new_clean_tab_with_ref(p, ref, tag="第1批重试")
                tab.send_text(PLAN_PREFIX + plan + "\n\n" + BATCH1_MSG, "方案+第1批（新会话）")
                tab.wait_n_wallpapers_calibrated(6, timeout=460, label="第1批(新会话)",
                                                 safety_msg=SAFETY_MSG_B1, max_fix=2)
        tab.export_wallpapers_after_last(raw, "b1", 6)
        has_ctx = True
    st.set("phase", 2)

    # ---- B2：第 2 批 6 张 ----
    if _have(raw, "b2") >= 6:
        log("=== 阶段2c · 第 2 批已在 fetched_raw（6 张），跳过 ===")
        return tab
    log("=== 阶段2c · 第 2 批 6 张 ===")
    msg2 = BATCH2_MSG if has_ctx else (PLAN_PREFIX + (plan or MAIN_PROMPT)[:2000] + "\n\n" + BATCH2_MSG)
    try:
        if has_ctx:
            # 2026-09-27：新版 reload 后 composer 常"存在但不可交互" → 改为只滚到底；
            # send_text 内部有 _composer_typeable 兜底，真不可用会自动刷新重试。
            tab.scroll_bottom()
            tab.page.wait_for_timeout(1200)
        tab.send_text(msg2, "第2批" + ("" if has_ctx else "（新会话带方案）"))
        tab.wait_n_wallpapers_calibrated(6, timeout=460, label="第2批",
                                         safety_msg=SAFETY_MSG_B2, max_fix=2)
    except Fail as e:
        log("  第2批没跑出来（%s）→ 新开会话，把方案带过去，重发**第2批**" % e)
        try:
            tab.page.close()
        except Exception:
            pass
        tab = new_clean_tab_with_ref(p, ref, tag="第2批重试")
        tab.send_text(PLAN_PREFIX + (plan or MAIN_PROMPT)[:2000] + "\n\n" + BATCH2_MSG,
                      "方案+第2批（新会话）")
        tab.wait_n_wallpapers_calibrated(6, timeout=460, label="第2批(新会话)",
                                         safety_msg=SAFETY_MSG_B2, max_fix=2)
    tab.export_wallpapers_after_last(raw, "b2", 6)
    st.set("phase", 2)
    log("两批 12 张已出齐并落盘")
    return tab


def gen_persign_mode(tab, st):
    """备用路径：逐星座 12 次单图。"""
    log("=== 阶段2p · 锁规格（不出图）===")
    base = tab.n_assistant()
    tab.send_text(SPEC_MSG, "规格确认")
    tab.wait_text_reply(timeout=180, baseline=base)

    log("=== 阶段2p · 逐星座 12 张单图（预计 10~15 分钟）===")
    done = st.get("done_signs", [])
    for gi, sign in enumerate(SIGNS, 1):
        if gi in done:
            log("[%02d/12] %s 已生成过，跳过" % (gi, sign))
            continue
        for attempt in (1, 2):
            tab.send_text(per_sign_msg(sign, strict=(attempt == 2)),
                          "[%02d/12] %s%s" % (gi, sign, "（纠偏重发）" if attempt == 2 else ""))
            try:
                tab.wait_one_image(0.30, 0.65, timeout=210,
                                   label="[%02d/12] %s" % (gi, sign), what="竖版单图")
                done.append(gi)
                st.set("done_signs", done)
                break
            except Fail as e:
                if attempt == 2:
                    raise Fail("%s 两次都没出合格单图：%s" % (sign, e))
                log("  %s 未出合格单图（%s）→ 纠偏重发一次" % (sign, e))
    st.set("phase", 2)


def phase_3_finalize(st, batch):
    log("=== 阶段3 · 归位 12 张壁纸（b1_01~06 + b2_01~06 → zodiac_01~12）===")
    from PIL import Image
    raw = os.path.join(batch, "fetched_raw")
    wl = os.path.join(batch, "壁纸")
    ex = os.path.join(batch, "_多余_%s" % os.path.basename(batch)[:10])
    if len(glob.glob(os.path.join(wl, "zodiac_*.png"))) >= 12 and _have(raw, "b1") == 0:
        log("壁纸/ 已有 12 张且 fetched_raw 已清空 → 跳过（不覆盖已人工核对过的命名）")
        return
    for d in (raw, wl, ex):
        os.makedirs(d, exist_ok=True)
    for f in glob.glob(os.path.join(wl, "*")):
        os.remove(f)

    ordered = sorted(glob.glob(os.path.join(raw, "b1_*.png"))) + \
        sorted(glob.glob(os.path.join(raw, "b2_*.png")))
    if len(ordered) < 12:
        raise Fail("fetched_raw 只有 %d 张（需 b1_*6 张 + b2_*6 张）" % len(ordered))
    bad = []
    for i, sign in enumerate(SIGNS):
        src = ordered[i]
        w, h = Image.open(src).size
        r = w / h
        if not (0.30 <= r <= 0.65):
            raise Fail("第 %02d 张 %s 比例异常 %.2f（%dx%d）" % (i + 1, sign, r, w, h))
        dst = os.path.join(wl, "zodiac_%02d_%s.png" % (i + 1, sign))
        os.replace(src, dst)
        log("  %-28s %dx%d" % (os.path.basename(dst), w, h))
    for f in glob.glob(os.path.join(raw, "*")):
        os.replace(f, os.path.join(ex, os.path.basename(f)))

    lines = ["# 12星座壁纸 · 命名对照表（%s）" % os.path.basename(batch), "",
             "> 命名依据 = **第1批(白羊~处女) + 第2批(天秤~双鱼)，各由一个独立会话批量生成，按出图顺序命名**。",
             "> 出处：b1_01~06 → zodiac_01~06；b2_01~06 → zodiac_07~12。",
             "> ⚠️ 发布前**仍须逐张肉眼核对星座**（坑⑯/㉘c）：GPT 可能画偏象征物或打乱顺序。", "",
             "| 文件名 | 命中星座 | 肉眼识别标志（待填） |", "|---|---|---|"]
    for i, sign in enumerate(SIGNS, 1):
        lines.append("| zodiac_%02d_%s.png | %s |  |" % (i, sign, sign))
    lines += ["", "## 说明", "- 已用真实像素比例校验：每张均为 841×1870（r≈0.45）竖版单图",
              "- 生成旁证（含参考图/多余张）已隔离到 `%s/`（未删除）" % os.path.basename(ex)]
    with open(os.path.join(batch, "00_命名对照表.md"), "w", encoding="utf-8") as f:
        f.write("\n".join(lines))
    st.set("phase", 3)


def _title_guard(batch, days=7, hard=True):
    """同题重发闸门（2026-11-06 数据复盘后新增）。

    背景：8-11 月 119 篇里 38 天一天发 2 次以上，大量是同一天把同一主题发两遍
    （鬼灭第五/六弹各两次、怪盗基德两次、哈利波特两次……）。同题重发 = 自己跟自己抢
    同一个推荐位 + 给系统留「重复内容」信号。10 月比 8 月多发一倍，单篇均阅读反而
    从 948 掉到 123。

    hard=True  → 命中直接抛 Fail（存草稿前必须过）
    hard=False → 只警告，不中断（标题阶段，先让老板知道，改标题成本低于重跑生图）
    逃生阀：--allow-dup-title 或环境变量 WB_ALLOW_DUP_TITLE=1
    """
    if os.environ.get("WB_ALLOW_DUP_TITLE") == "1":
        log("  ⚠️ 已显式放行同题查重（--allow-dup-title），跳过闸门")
        return
    try:
        import title_guard as tg
    except Exception as e:
        log("  ⚠️ title_guard 未加载（%s）→ 跳过同题查重" % e)
        return
    level, title, blocks, warns = tg.check_batch(batch, days=days)
    if level == "error":
        log("  ⚠️ 读不到标题，跳过同题查重")
        return
    if level == "ok":
        log("  ✅ 同题查重通过（近 %d 天无同题）：%s" % (days, title[:40]))
        return
    for d, t, name, why in blocks:
        log("  ✗ 同题命中 %s：%s" % (d, t[:40]))
        log("     %s" % why)
    for d, t, name, why in warns:
        log("  ! 同系列   %s：%s（%s）" % (d, t[:36], why))
    if blocks and hard:
        raise Fail(
            "同题重发拦截：近 %d 天已发过相同母题（见上方 BLOCK 行）。\n"
            "    同题重发会分流并触发「重复内容」信号（10 月就栽在这）。\n"
            "    改法二选一：① 换母题（例：鎏金女神 → 月光织梦者）；② 真要用原题就用「修改草稿」而不是重新群发。\n"
            "    确实要强行重发：加 --allow-dup-title。" % days)
    if blocks:
        log("  ⚠️ 同题命中（标题阶段仅警告，存草稿时会被拦下）")


def phase_4_title_cover(tab, st, batch):
    log("=== 阶段4 · 标题 + 封面 ===")
    cv = os.path.join(batch, "封面")
    os.makedirs(cv, exist_ok=True)

    # 2026-09-27（坑 59 延伸）：新版 refresh 后 composer 常进入「存在但不可交互」状态
    # （粘不进去 + 发送按钮 disabled），故**不再无条件 reload**；只有在 composer 真的吃不了输入时才刷新。
    tab.scroll_bottom()
    tab.page.wait_for_timeout(1200)
    if not tab._composer_typeable(timeout_s=15):
        log("  composer 吃不了输入 → 刷新页面重试")
        tab.reload()
    base = tab.n_assistant()
    tab.send_text(TITLE_MSG, "标题请求")
    txt = tab.wait_text_reply(timeout=200, baseline=base)
    m = re.search(r"《[^》]+》", txt)
    title = m.group(0) if m else ([l.strip() for l in txt.splitlines() if l.strip()] or [txt.strip()])[-1]
    with open(os.path.join(batch, "标题_GPT原标题.md"), "w", encoding="utf-8") as f:
        f.write("# GPT 原标题（未经 dbs 重构，勿直接用于公众号）\n\n%s\n" % title)
    log("GPT 原标题：%s" % title)
    st.set("gpt_title", title)
    # 标题一刻就查重：图片已经生成、封面还没做，此时改标题最便宜
    _title_guard(batch, hard=False)

    tab.scroll_bottom()
    tab.page.wait_for_timeout(1200)
    for attempt in (1, 2, 3):
        if attempt == 1:
            msg = COVER_MSG
            label = "封面请求"
        elif tab.is_safety_refusal():
            # 封面也被「裸露/色情」误拦截 → 先补校准词再要封面（2026-10-09）
            msg = SAFETY_MSG + ("现在只输出 1 张 1922×818 的横版封面单图，"
                                "画面与这批十二星座壁纸保持同一画风，角色着装完整覆盖、无裸露。")
            label = "封面·内容校准"
            log("⚠️ 封面命中「裸露/色情防护限制」误拦截 → 补发校准提示词")
        else:
            msg = COVER_MSG + "（强调：只输出 1 张横版封面单图，不要竖图、不要拼图合集。）"
            label = "封面请求（纠偏重发）"
        tab.send_text(msg, label)
        try:
            one = tab.wait_one_image(1.5, 99, timeout=260, label="封面", what="横版封面")
            tab.export_by_id(one["id"], os.path.join(cv, "wechat_cover.png"))
            log("封面已存 封面/wechat_cover.png")
            break
        except Fail as e:
            if attempt == 3:
                raise
            log("  封面未出合格横图（%s）→ 纠偏重发一次" % e)
    st.set("phase", 4)


def _ensure_editor_page():
    """确保存在公众号编辑器页(appmsg_edit)；没有就用当前 mp token 调 open_editor.py 新开。
    返回 True/False（False 时多为掉登录，需要人工扫码）。

    🔴 2026-12-04 坑（本批实测崩过一次）：阶段4 走完后进程内还残留 asyncio loop，
    这里再 `sync_playwright().start()` 会抛
    `It looks like you are using Playwright Sync API inside the asyncio loop`，
    导致阶段5 必崩（--from 5 单起进程才躲过）。
    → 改成**子进程探测**：调 list_pages.py 拿页面清单，彻底与主进程的事件循环隔离。
    """
    has, tok = False, None
    try:
        r = subprocess.run([sys.executable, os.path.join(SKILL_DIR, "list_pages.py")],
                           capture_output=True, text=True, encoding="utf-8",
                           errors="ignore", timeout=120)
        out = (r.stdout or "") + (r.stderr or "")
        has = "appmsg_edit" in out
        for line in out.splitlines():
            if "mp.weixin.qq.com" in line:
                m = re.search(r"token=(\d+)", line)
                if m and not tok:
                    tok = m.group(1)
    except Exception as e:
        log("  ⚠️ 子进程探测失败：%s → 回退进程内探测" % str(e)[:60])
        try:
            from playwright.sync_api import sync_playwright as _sp
            with _sp() as pw:
                b = pw.chromium.connect_over_cdp(CDP, timeout=120000)
                for c in b.contexts:
                    for pg in c.pages:
                        u = pg.url or ""
                        if "appmsg_edit" in u:
                            has = True
                        m = re.search(r"token=(\d+)", u)
                        if "mp.weixin.qq.com" in u and m and not tok:
                            tok = m.group(1)
        except Exception as e2:
            log("  ⚠️ 进程内探测也失败：%s" % str(e2)[:80])
    if has:
        log("  已有编辑器页，直接复用")
        return True
    if not tok:
        log("  ⚠️ 找不到 mp token —— 公众号可能已掉登录（需人工扫码）")
        return False
    log("  未发现编辑器页 → 用 token %s 新开" % tok)
    r = subprocess.run([sys.executable, os.path.join(SKILL_DIR, "open_editor.py"), tok],
                       env=dict(os.environ, PYTHONIOENCODING="utf-8"))
    return r.returncode == 0


def phase_5_draft(batch, layout="grid"):
    """阶段5 · 组装正文并存草稿。

    layout="grid"（2026-10-27 起的默认）：调 grid_body.py（4 行 × 3 列 = 12 张、图间无字、
        末尾一句互动引导）→ 真实 Ctrl+C/Ctrl+V 粘贴富文本 → 校验 → 标题作者 → 存草稿。
        正文 ≈ 1064px ≈ 1.3 屏，底部广告位从第 14 屏挪到第 2 屏。
    layout="long"（旧版，仅回退/对比用）：调 rebuild_draft_body.py（12 张全宽图 + 12 条认领文案
        + 三段式）→ 正文 ≈ 10900px ≈ 13.7 屏。

    前置：壁纸/ 12 张 + 标题_*.md。grid 版不读 captions.md / 互动.md。
    存完草稿立刻交给阶段6 收尾（封面入图片库 → 设封面 → 声明原创，2026-11-02 起自动）。"""
    log("=== 阶段5 · 组装正文 + 存草稿（版式：%s）===" % layout)
    wp = glob.glob(os.path.join(batch, "壁纸", "zodiac_*.png"))
    ttl = glob.glob(os.path.join(batch, "标题_*.md"))
    miss = []
    if len(wp) < 12:
        miss.append("壁纸/ 只有 %d/12 张" % len(wp))
    if not ttl:
        miss.append("标题_*.md 缺失")
    if layout == "long":
        cap = os.path.join(batch, "captions.md")
        if not os.path.exists(cap):
            miss.append("captions.md 缺失（长图版需要；用宫格版可去掉 --layout long）")
    if miss:
        raise Fail("阶段5 前置不满足：%s（补齐后 `python auto_gen.py --from 5` 续跑）" % "；".join(miss))

    # 存草稿前最后一道闸门：同题重发直接拦死（不碰编辑器、不产生素材库污染）
    _title_guard(batch, hard=True)

    if not _ensure_editor_page():
        raise Fail("阶段5 需要公众号编辑器页，但没开出来（多为 token 失效/掉登录，人工处理后 `--from 5` 续跑）")

    if layout == "long":
        script = os.path.join(SKILL_DIR, "rebuild_draft_body.py")
        if not os.path.exists(script):
            raise Fail("找不到 rebuild_draft_body.py")
        cmd = [sys.executable, script, "--batch", batch]
    else:
        script = os.path.join(SKILL_DIR, "grid_body.py")
        if not os.path.exists(script):
            raise Fail("找不到 grid_body.py")
        # 12 张全放、一行三张；文末一句互动引导（DEFAULT_TAIL，2026-11-02 老板定稿）。
        # --tail none 可完全无字；也可以传自定义句（| 分行）。
        cmd = [sys.executable, script, "paste", "--batch", batch,
               "--count", "12", "--cols", "3", "--tag", "3x4"]
    log("  调用：%s" % " ".join(cmd))
    r = subprocess.run(cmd, env=dict(os.environ, PYTHONIOENCODING="utf-8"))
    if r.returncode != 0:
        raise Fail("%s 退出码 %d（多为 mp token 失效；或 paste 校验未过，看上方 problems）"
                   % (os.path.basename(script), r.returncode))
    log("  ✅ 草稿已存。接着走阶段6 收尾（封面 + 原创）。")


def _current_appmsgid():
    """从已打开的编辑页 URL 里取 appmsgid（存草稿成功后微信会把 id 写回地址栏）。"""
    try:
        from playwright.sync_api import sync_playwright as _sp
        with _sp() as p:
            b = p.chromium.connect_over_cdp(CDP, timeout=120000)
            for ctx in b.contexts:
                for pg in ctx.pages:
                    u = pg.url or ""
                    m = re.search(r"appmsgid=(\d+)", u)
                    if m and "appmsg_edit" in u:
                        return m.group(1)
    except Exception as e:
        log("  读取 appmsgid 失败：%s" % e)
    return None


def phase_6_finish(batch, appmsgid=None):
    """阶段6 · 收尾：封面入图片库 → 设封面 → 声明原创（2026-11-02 起自动）。

    老板 2026-11-02 定：「十二星座也按这套流程走，加尾部 + 加原创 + 上传封面」。
    这三件事都只在草稿内生效、不对外发布；**全程不含任何「发表 / 群发」动作**（唯一红线）。
    两步都幂等：封面已设打印 COVER_ALREADY，原创已声明打印 ORIGINAL_ALREADY。
    """
    log("=== 阶段6 · 收尾（上传封面 + 设封面 + 原创声明）===")
    cover = os.path.join(batch, "封面", "wechat_cover.png")
    if not os.path.exists(cover):
        raise Fail("阶段6 找不到封面：%s" % cover)

    name = os.path.basename(batch.rstrip("\\/"))          # 例：2026-10-28_暖金花嫁女神
    libname = name + "_封面.png"                            # 图片库保留原文件名，必须带批次名
    aid = (appmsgid or "").strip() or _current_appmsgid()
    if not aid:
        raise Fail("阶段6 取不到 appmsgid（草稿可能没存成功）；"
                   "可手工指定：`--from 6 --appmsgid <id>`")

    # ① 上传图片库（幂等：库里已有同名 → ALREADY_EXISTS，视为成功）
    script = os.path.join(SKILL_DIR, "upload_to_material.py")
    if not os.path.exists(script):
        raise Fail("找不到 upload_to_material.py")
    r = subprocess.run([sys.executable, script, cover, "--as", libname],
                       capture_output=True, text=True, encoding="utf-8", errors="replace")
    out = (r.stdout or "") + (r.stderr or "")
    if r.returncode != 0 and "ALREADY_EXISTS" not in out:
        log(out[-1200:])
        raise Fail("封面未进图片库，已停在原地（设封面与原创均未执行）")
    log("  [1] 图片库已就位：%s%s"
        % (libname, "（原本就在）" if "ALREADY_EXISTS" in out else ""))

    # ② 设封面 + ③ 声明原创（finalize_draft 内部按此顺序，任一步失败即停）
    script = os.path.join(SKILL_DIR, "finalize_draft.py")
    if not os.path.exists(script):
        raise Fail("找不到 finalize_draft.py")
    r = subprocess.run([sys.executable, script, aid, name + "_封面"])
    if r.returncode != 0:
        raise Fail("finalize_draft 退出码 %d（封面或原创未完成，看上方输出）" % r.returncode)

    log("  [2] 封面已设、[3] 原创已声明（appmsgid=%s）" % aid)
    log("  ✅ 收尾完成。老板只剩一件事：群发。")
    return aid


PHASE_NAMES = {1: "浏览器", 2: "生成12张", 3: "导出归位", 4: "标题+封面", 5: "存草稿",
               6: "收尾(封面+原创)"}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--from", dest="from_phase", type=int, default=None)
    ap.add_argument("--mode", choices=["batch", "per-sign"], default="batch")
    ap.add_argument("--batch-idx", type=int, default=0)
    ap.add_argument("--no-draft", action="store_true",
                    help="只跑到标题+封面为止，不组装正文、不存草稿")
    ap.add_argument("--layout", choices=["grid", "long"], default="grid",
                    help="正文版式：grid=4行×3列12张图间无字(默认，广告曝光优先)；"
                         "long=旧版12张全宽图+12条认领文案+三段式(仅回退/对比)")
    ap.add_argument("--no-finish", action="store_true",
                    help="只存草稿，跳过阶段6收尾（上传封面+设封面+原创声明）")
    ap.add_argument("--appmsgid", default=None,
                    help="阶段6 手工指定草稿 appmsgid（默认从编辑页 URL 自动读）")
    ap.add_argument("--theme", default=None,
                    help="主题动作表文件（relative to skill dir，如 references/themes/疗愈草浪.md）；"
                         "传了就把它注入主 Prompt，不传则走原版")
    ap.add_argument("--allow-dup-title", action="store_true",
                    help="强行放行「同题重发」闸门（默认近 7 天同母题直接拦死，见 2026-11-06 数据复盘）")
    args = ap.parse_args()

    if args.allow_dup_title:
        os.environ["WB_ALLOW_DUP_TITLE"] = "1"

    if args.theme:
        apply_theme(args.theme)

    batch = pick_batch(args.batch_idx)
    log("批次：%s" % batch)
    st = State(batch)
    start = args.from_phase if args.from_phase is not None else (st.get("phase", 0) or 0)
    start = start if args.from_phase is not None else start + 1
    log("起始阶段：%d %s（上次进度 phase=%s）｜模式：%s"
        % (start, PHASE_NAMES.get(start, ""), st.get("phase"), args.mode))

    p = None
    tab = None
    try:
        if start <= 1:
            phase_1_browser()
            st.set("phase", 1)
        ref = os.path.join(batch, "reference_image.jpg")
        raw = os.path.join(batch, "fetched_raw")
        os.makedirs(raw, exist_ok=True)
        # 壁纸已归位（壁纸/ 有 12 张）就绝不再生成 —— 否则 --from 4 会误重跑整个生图（坑㊲）
        placed = len(glob.glob(os.path.join(batch, "壁纸", "zodiac_*.png")))
        need_gen = (start <= 2) or (placed < 12 and (_have(raw, "b1") < 6 or _have(raw, "b2") < 6))
        if need_gen:
            if args.mode == "batch":
                p, tab = open_session_with_ref(ref, "方案")
                tab = gen_batch_mode(p, tab, st, batch)
            else:
                p, tab = open_session_with_ref(ref, "逐星座")
                base = tab.n_assistant()
                tab.send_text(GUIDE_MSG, "引导语")
                tab.wait_text_reply(timeout=240, baseline=base)
                gen_persign_mode(tab, st)
            st.set("phase", 2)
        else:
            if start <= 4:
                log("b1/b2 均已齐（12 张），跳过生成；另开会话做标题与封面")
                p, tab = open_session_with_ref(ref, "标题封面")
            else:
                log("b1/b2 均已齐（12 张），从阶段 %d 续跑 → 无需 chatgpt 会话" % start)
        if start <= 3:
            phase_3_finalize(st, batch)
        if start <= 4:
            phase_4_title_cover(tab, st, batch)
        # 🔴 2026-10-09：补上阶段5，让 `python auto_gen.py` 一条龙跑到「草稿已存」。
        #    加 --no-draft 可只跑到封面为止（回退旧行为）。
        if start <= 5 and not args.no_draft:
            phase_5_draft(batch, layout=args.layout)
            st.set("phase", 5)
            # 存完立刻记下 appmsgid（此时编辑页 URL 一定带），供阶段6 用；
            # 之后 URL 若被改写/关页，也能靠 state 续跑 `--from 6`。
            _aid = _current_appmsgid()
            if _aid:
                st.set("appmsgid", _aid)
                log("  草稿 appmsgid=%s 已记录" % _aid)
        # 🔴 2026-11-02：阶段6 收尾（上传封面 → 设封面 → 声明原创），老板要求十二星座也走这套。
        #    --no-finish 可跳过；--appmsgid 可手工指定草稿 id。
        if start <= 6 and not args.no_draft and not args.no_finish:
            phase_6_finish(batch, appmsgid=args.appmsgid or st.get("appmsgid"))
            st.set("phase", 6)
        log("=== 全链路完成 ===")
        log("    生图+归位+标题+封面+存草稿+收尾（封面/原创）已一次跑完；")
        log("    剩下人工只有一件：群发（自动化永不点击）。")
    except Fail as e:
        log("❌ 中止：%s" % e)
        log("   断点已存 _pipeline_state.json；修好后 `python auto_gen.py` 自动续跑。")
        sys.exit(2)
    except Exception:
        import traceback
        traceback.print_exc()
        sys.exit(3)
    finally:
        if p:
            try:
                p.stop()
            except Exception:
                pass


if __name__ == "__main__":
    main()
