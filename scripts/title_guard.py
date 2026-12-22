# -*- coding: utf-8 -*-
"""标题查重闸门 · 防止「同题重发」摊薄推荐流量。

背景（2026-11-06 数据复盘）：
    8-11 月 119 篇里有 38 天是一天发 2 次以上，其中大量是把同一个主题当天发两遍
    （鬼灭第五/六弹各发两次、怪盗基德发两次、哈利波特发两次……）。
    同题重发 = 自己跟自己抢同一个推荐位，还给系统留下「重复内容」信号。
    10 月比 8 月多发一倍，单篇均阅读却从 948 掉到 123，频率与均阅读是负相关。

判定规则（三层）：
    1) 归一化后标题完全相同                          → BLOCK
    2) 全串相似度 >= 0.92（抓「只差截断/后缀」的重复）→ BLOCK
    3) 剥掉模板壳后的「母题」相同：
         - 母题同 + 序号同（含都无序号）             → BLOCK
         - 母题同 + 序号不同（第一弹/第二弹）        → WARN（连载放行，仅提示）
    母题不同 = 换了视觉母题（鎏金女神 / 紫晶仙灵 / 春日花仙子），一律放行。

数据来源：本地批次目录 F:\\WorkBuddyAssets\\12星座壁纸\\<日期>_<风格>\\标题_*.md
    零网络请求、不碰后台接口，纯粹读自己磁盘上的历史批次。

用法：
    python title_guard.py check --batch <批次目录> [--days 7] [--quiet]
    python title_guard.py check --title "某个标题" [--days 7]
    python title_guard.py list [--days 30]

退出码：0 = 通过（可能带 WARN） · 3 = 拦截 · 2 = 参数/环境错误
机读标记：TITLE_GUARD_OK / TITLE_GUARD_WARN / TITLE_GUARD_BLOCK
"""
import argparse
import datetime as dt
import difflib
import glob
import json
import os
import re
import sys

try:
    sys.stdout.reconfigure(encoding="utf-8")
except Exception:
    pass

HIST_ROOT = r"F:\WorkBuddyAssets\12星座壁纸"
EXTRA_JSON = os.path.join(HIST_ROOT, "_extra_titles.json")

# 模板壳：按长度降序替换，越长越先剥，避免「可保存」先吃掉「可直接保存」
TEMPLATE_WORDS = [
    "高清可直接保存", "十二星座", "12星座", "都变成", "都换上", "都披上", "都住进", "都戴上",
    "可直接保存", "直接保存", "会是什么样", "也太适合保存了", "属于你的", "你的是哪一位",
    "你的是哪一张", "哪张是你的本命", "整理好了", "整理好", "也太适合", "太适合保存",
    "可保存", "手机壁纸", "高清壁纸", "系列之", "专属", "领取", "认领", "神谕",
    "壁纸", "图鉴", "高清", "手机", "锁屏", "封面", "合集",
    "你的本命", "本命", "哪一张", "哪一位", "你的", "你是", "请按", "都有", "自己的",
    "变成", "换上", "披上", "住进", "戴上", "终于", "上线", "走进", "来了", "属于你",
    "星星", "星座", "系列", "那一个", "一个", "这次", "已经", "全部", "全都",
    "如果", "什么样", "哪张", "哪", "了", "都", "的",
]
TEMPLATE_RE = re.compile("|".join(re.escape(w) for w in sorted(TEMPLATE_WORDS, key=len, reverse=True)))
NUM_RE = re.compile(r"\d+\s*[张幅]")
ORD_RE = re.compile(r"第\s*([一二三四五六七八九十百零\d]+)\s*[弹期批辑]")
PUNCT_RE = re.compile(r"[\s\u3000《》〈〉（）()【】\[\]「」『』｜|丨·，,。.？?！!：:；;、—\-~～\"'“”‘’…*#]+")
CN_NUM = {"一": 1, "二": 2, "三": 3, "四": 4, "五": 5, "六": 6, "七": 7, "八": 8, "九": 9, "十": 10}


def norm_full(t):
    """整串归一化：去标点、去张数，保留文字。"""
    t = NUM_RE.sub("", t or "")
    return PUNCT_RE.sub("", t)


def extract_ord(t):
    m = ORD_RE.search(t or "")
    if not m:
        return None
    s = m.group(1)
    if s.isdigit():
        return s
    return str(CN_NUM.get(s, s))


def extract_motif(t):
    """剥掉模板壳，留下「视觉母题」。"""
    s = NUM_RE.sub("", t or "")
    s = ORD_RE.sub("", s)
    s = PUNCT_RE.sub("", s)
    s = TEMPLATE_RE.sub("", s)
    s = PUNCT_RE.sub("", s)
    return s


def ratio(a, b):
    if not a or not b:
        return 0.0
    return difflib.SequenceMatcher(None, a, b).ratio()


CJK_RE = re.compile(r"[\u4e00-\u9fff]")
META_RE = re.compile(r"(批次|状态|来源|重构|拟定|未返回|备注|说明|请勿|标题：|原标题)")


def clean_title_line(s):
    """从 md 行里判断是不是真标题。

    历史上有几类脏行会被「取第一个非 # 行」误当成标题：
        `> **状态：已重构（dbs-xhs-title）`、`（GPT 限速未返回，用拟定版）`、`- 批次：2026-08-19 …`
    这类行无法用于查重，也会让流水线把说明文字当标题发出去。
    """
    s = (s or "").strip().strip("*").strip()
    if not s or s.startswith("#"):
        return None
    if s[0] in ">-+*|`":
        return None
    if s[0] in "（(" and s[-1] in "）)":
        return None
    if not CJK_RE.search(s) or len(s) < 6:
        return None
    if META_RE.search(s) and len(s) < 40:
        return None
    return s


def parse_title(d):
    """与 grid_body.parse_title 保持一致，保证「查重用的标题」= 「真正发出去的标题」。"""
    files = glob.glob(os.path.join(d, "标题_*.md"))
    if not files:
        return None
    dated = [f for f in files if re.search(r"20\d{2}", os.path.basename(f))]
    files = sorted(dated) if dated else sorted(files)
    for fp in files:
        with open(fp, encoding="utf-8") as f:
            for line in f:
                s = clean_title_line(line)
                if s:
                    return s
    return None


def dir_date(name):
    m = re.match(r"(\d{4})-(\d{2})-(\d{2})", name)
    if not m:
        return None
    try:
        return dt.date(int(m.group(1)), int(m.group(2)), int(m.group(3)))
    except ValueError:
        return None


def scan_history(root=HIST_ROOT, exclude_dir=None):
    """扫本地批次目录 + 后台已发表补录库，返回 [(date, title, dirname)]。

    本地目录只覆盖走了本流水线的批次（星座线）；
    非本流水线产出的（IP 二创那批、手工发的）靠 _extra_titles.json 补录。
    """
    out = []
    seen = set()

    if os.path.isdir(root):
        for name in sorted(os.listdir(root)):
            p = os.path.join(root, name)
            if not os.path.isdir(p) or name.startswith("_"):
                continue
            if exclude_dir and os.path.abspath(p) == os.path.abspath(exclude_dir):
                continue
            d = dir_date(name)
            if not d:
                continue
            t = parse_title(p)
            if t:
                out.append((d, t, name))
                seen.add(norm_full(t))

    if os.path.exists(EXTRA_JSON):
        try:
            with open(EXTRA_JSON, encoding="utf-8") as f:
                items = json.load(f)
            for it in items if isinstance(items, list) else items.get("items", []):
                t = (it.get("title") or "").strip()
                ds = (it.get("date") or "").strip()
                if not t or not ds:
                    continue
                try:
                    d = dt.date(*[int(x) for x in ds.split("-")[:3]])
                except Exception:
                    continue
                if norm_full(t) in seen:
                    continue
                out.append((d, t, it.get("src") or "backstage"))
                seen.add(norm_full(t))
        except Exception as e:
            print("（提示：%s 读取失败 %s）" % (EXTRA_JSON, e))
    return out


def judge(new_title, hist_title):
    """返回 (level, reason)。level ∈ {'ok','warn','block'}"""
    nf, hf = norm_full(new_title), norm_full(hist_title)
    if nf and nf == hf:
        return "block", "归一化后标题完全相同"

    # 母题优先：母题相同但序号不同 = 正常连载，不能被「全串相似」误判成重复。
    # （鬼灭第五弹 vs 第六弹 全串只差一个字，相似度 0.93，必须走这条先判）
    mn, mh = extract_motif(new_title), extract_motif(hist_title)
    if len(mn) >= 2 and len(mh) >= 2:
        ms = ratio(mn, mh)
        if ms >= 0.80:
            on, oh = extract_ord(new_title), extract_ord(hist_title)
            if on == oh:
                return "block", "同一视觉母题「%s」（相似度 %.2f，序号同为 %s）" % (mn, ms, on or "无")
            return "warn", "同系列连载：母题「%s」相同，序号 %s→%s" % (mn, on, oh)

    sim = ratio(nf, hf)
    if sim >= 0.92:
        return "block", "标题几乎一致（相似度 %.2f，多为只差截断/后缀）" % sim
    return "ok", ""


def _load_extra():
    if os.path.exists(EXTRA_JSON):
        try:
            with open(EXTRA_JSON, encoding="utf-8") as f:
                d = json.load(f)
            return d if isinstance(d, list) else d.get("items", [])
        except Exception:
            return []
    return []


def _save_extra(items):
    os.makedirs(os.path.dirname(EXTRA_JSON), exist_ok=True)
    tmp = EXTRA_JSON + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(items, f, ensure_ascii=False, indent=1)
    os.replace(tmp, EXTRA_JSON)


def _norm_date(s):
    s = (s or "").strip()
    if re.fullmatch(r"\d{8}", s):
        return "%s-%s-%s" % (s[:4], s[4:6], s[6:])
    if re.fullmatch(r"\d{4}-\d{2}-\d{2}", s):
        return s
    raise SystemExit("日期格式不对（要 YYYY-MM-DD 或 YYYYMMDD）：%s" % s)


def cmd_add(args):
    items = _load_extra()
    seen = set(norm_full(x.get("title", "")) for x in items)
    t = (args.title or "").strip()
    if not t:
        raise SystemExit("--title 不能为空")
    if norm_full(t) in seen:
        print("已存在，跳过：%s" % t)
        return 0
    items.append({"date": _norm_date(args.date or str(dt.date.today())),
                  "title": t, "src": args.src or "manual"})
    _save_extra(items)
    print("已补录：%s  %s（共 %d 条）" % (_norm_date(args.date or str(dt.date.today())), t, len(items)))
    return 0


def cmd_import(args):
    with open(args.file, encoding="utf-8") as f:
        rows = json.load(f)
    items = _load_extra()
    seen = set(norm_full(x.get("title", "")) for x in items)
    added = 0
    for r in rows:
        t = (r.get("title") or "").strip()
        d = (r.get("refdate") or r.get("date") or "").strip()
        if not t or not d:
            continue
        try:
            d = _norm_date(d)
        except SystemExit:
            continue
        if norm_full(t) in seen:
            continue
        items.append({"date": d, "title": t, "src": args.src or "backstage"})
        seen.add(norm_full(t))
        added += 1
    _save_extra(items)
    print("导入完成：新增 %d 条，库内共 %d 条 → %s" % (added, len(items), EXTRA_JSON))
    return 0


def check_batch(batch, days=7, exclude_self=True):
    """供 auto_gen / grid_body 直接调用的 API。

    返回 (level, title, blocks, warns)
        level  ∈ 'ok' / 'warn' / 'block' / 'error'
        blocks = [(日期, 历史标题, 批次名, 原因)]
        warns  = 同上结构
    """
    title = parse_title(batch)
    if not title:
        return "error", None, [], []
    today = dt.date.today()
    hist = scan_history(exclude_dir=batch if exclude_self else None)
    blocks, warns = [], []
    for d, t, name in hist:
        gap = (today - d).days
        if gap < 0 or gap > days:
            continue
        lvl, why = judge(title, t)
        if lvl == "block":
            blocks.append((d, t, name, why))
        elif lvl == "warn":
            warns.append((d, t, name, why))
    level = "block" if blocks else ("warn" if warns else "ok")
    return level, title, blocks, warns


def cmd_check(args):
    if args.batch:
        batch = os.path.abspath(args.batch)
        if not os.path.isdir(batch):
            print("批量目录不存在：%s" % batch)
            return 2
        level, title, blocks, warns = check_batch(batch, days=args.days)
        if level == "error":
            print("TITLE_GUARD_ERROR: %s 下找不到可用的 标题_*.md" % batch)
            return 2
        hist_n = len(scan_history(exclude_dir=batch))
    else:
        batch = None
        title = (args.title or "").strip()
        if not title:
            print("TITLE_GUARD_ERROR: 需要 --batch 或 --title")
            return 2
        today = dt.date.today()
        hist = scan_history()
        blocks, warns = [], []
        for d, t, name in hist:
            gap = (today - d).days
            if gap < 0 or gap > args.days:
                continue
            lvl, why = judge(title, t)
            if lvl == "block":
                blocks.append((d, t, name, why))
            elif lvl == "warn":
                warns.append((d, t, name, why))
        hist_n = len(hist)

    if not args.quiet:
        print("待发标题：%s" % title)
        print("母题识别：%s   序号：%s" % (extract_motif(title) or "(空)", extract_ord(title) or "无"))
        print("本地历史批次：%d 条（比对窗口 %d 天）" % (hist_n, args.days))

    for d, t, name, why in blocks:
        print("  ✗ BLOCK  %s  %s" % (d, t[:46]))
        print("          %s（批次：%s）" % (why, name))
    for d, t, name, why in warns:
        print("  ! WARN   %s  %s" % (d, t[:46]))
        print("          %s" % why)

    if blocks:
        print("TITLE_GUARD_BLOCK")
        print("拦截原因：近 %d 天已发过同题。同题重发会分流并触发「重复内容」信号。" % args.days)
        print("处理方式：换一个视觉母题（例：鎏金女神→月光织梦者），或改用「修改草稿」而不是重新群发。")
        return 3
    if warns:
        print("TITLE_GUARD_WARN")
        print("提示：同系列连载放行。但注意间隔——同系列 7 天内连发 2 弹以上会互相分流。")
        return 0
    print("TITLE_GUARD_OK")
    return 0


def cmd_list(args):
    today = dt.date.today()
    hist = scan_history()
    hist.sort(key=lambda x: x[0], reverse=True)
    shown = 0
    for d, t, name in hist:
        gap = (today - d).days
        if args.days and (gap < 0 or gap > args.days):
            continue
        print("%s  %-40s  %s" % (d, t[:40], name))
        shown += 1
    print("--- 共 %d 条（历史总计 %d 条）" % (shown, len(hist)))
    return 0


def main():
    ap = argparse.ArgumentParser(add_help=False)
    sub = ap.add_subparsers(dest="cmd")
    c = sub.add_parser("check")
    c.add_argument("--batch", default=None)
    c.add_argument("--title", default=None)
    c.add_argument("--days", type=int, default=7)
    c.add_argument("--quiet", action="store_true")
    l = sub.add_parser("list")
    l.add_argument("--days", type=int, default=30)
    a = sub.add_parser("add")
    a.add_argument("--title", required=True)
    a.add_argument("--date", default=None)
    a.add_argument("--src", default="manual")
    i = sub.add_parser("import-json")
    i.add_argument("--file", required=True)
    i.add_argument("--src", default="backstage")
    args = ap.parse_args()
    if args.cmd == "check":
        sys.exit(cmd_check(args))
    if args.cmd == "list":
        sys.exit(cmd_list(args))
    if args.cmd == "add":
        sys.exit(cmd_add(args))
    if args.cmd == "import-json":
        sys.exit(cmd_import(args))
    print(__doc__)
    sys.exit(2)


if __name__ == "__main__":
    main()
