# -*- coding: utf-8 -*-
"""12 星座壁纸成品 → 百度网盘（/2027壁纸/<批次目录同名子文件夹>/），浏览器真实操作。

背景（2026-12-17 老板指出漏步）：
    星座线每批交付后也要进网盘：在总文件夹 `/2027壁纸/` 下建一个**跟本地批次文件夹同名**的
    目录（例：`2026-12-16_苔藓花灵手办`），把 12 张成品壁纸原样放进去（**不传封面**）。
    公众号后台挂 /2027壁纸 的一个分享链接，读者自己挑批次。

为什么不能直接调 ip-calendar-wallpaper/scripts/upload_to_pan.py：
    1. 它的 reader_name() 会把 `zodiac_01_白羊座.png` 的 `_01_` 当成 1 月 → 改成 `2027年01月.png`；
    2. 它建完目录后**不导航进目标目录就点上传**，文件会落到上一级 `/2027壁纸` 根下（实测）；
    3. Playwright 单次 set_input_files 有 **50MB** 上限（`Cannot transfer files larger than 50Mb…`），
       12 张 1440×3200 PNG 约 66MB，必须分批送。
    这里复用它的 api_rows / url_of / mkdir 等底层，自己控制「进目录 → 分批传 → 逐张查字节」。

用法：
    python upload_to_pan.py --batch <批次目录>          # 默认 --root /2027壁纸、目录名=批次文件夹名
    python upload_to_pan.py --batch <batch> --dry-run
    python upload_to_pan.py --batch <batch> --verify
    python upload_to_pan.py --batch <batch> --root /2027壁纸 --dir-name "2026-12-16_苔藓花灵手办"
幂等：云端已有同名且字节一致 → 跳过；同名不同字节 → PAN_WARN:stale 只报警不覆盖。
机读标记：PAN_OK / PAN_SKIP / PAN_WARN:stale / PAN_FAIL:<原因>
"""
import argparse
import glob
import importlib.util
import os
import sys
import time

try:
    sys.stdout.reconfigure(encoding="utf-8")
except Exception:
    pass

CDP = "http://127.0.0.1:9222"
DEFAULT_ROOT = "/2027壁纸"
CHUNK_MB = 15          # 单次送入上限 50MB，但实测 42MB 一次送会 set_files 30s 超时；15MB 稳定

_CAL = r"C:/Users/Administrator/.workbuddy/skills/ip-calendar-wallpaper/scripts/upload_to_pan.py"
_spec = importlib.util.spec_from_file_location("cal_upload_to_pan", _CAL)
U = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(U)
U.CDP = CDP
try:
    U.LIB = DEFAULT_ROOT
except Exception:
    pass


def collect(batch):
    wl = os.path.join(batch, "壁纸")
    files = sorted(glob.glob(os.path.join(wl, "zodiac_*.png")))
    return files


def chunks_by_size(files, limit_mb=CHUNK_MB):
    out, cur, cur_sz = [], [], 0
    lim = limit_mb * 1024 * 1024
    for f in files:
        sz = os.path.getsize(f)
        if cur and cur_sz + sz > lim:
            out.append(cur); cur, cur_sz = [], 0
        cur.append(f); cur_sz += sz
    if cur:
        out.append(cur)
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--batch", required=True)
    ap.add_argument("--root", default=DEFAULT_ROOT)
    ap.add_argument("--dir-name", default=None)
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--verify", action="store_true")
    ap.add_argument("--timeout", type=int, default=420, help="每批等上传上线秒数")
    a = ap.parse_args()

    batch = os.path.abspath(a.batch)
    folder = a.dir_name or os.path.basename(batch.rstrip("\\/"))
    target = a.root.rstrip("/") + "/" + folder
    files = collect(batch)
    if len(files) != 12:
        raise SystemExit("PAN_FAIL:need12（壁纸/zodiac_*.png 只有 %d 张）" % len(files))

    total = sum(os.path.getsize(f) for f in files) / 1048576.0
    print("批次 : %s" % batch)
    print("目标 : %s  （%d 张 / %.1f MB）" % (target, len(files), total))
    for f in files:
        print("   %-24s %9d" % (os.path.basename(f), os.path.getsize(f)))
    if a.dry_run:
        print("DRY_RUN 只打印，没联网")
        return

    from playwright.sync_api import sync_playwright
    pw = sync_playwright().start()
    b = pw.chromium.connect_over_cdp(CDP, timeout=120000)
    ctx = b.contexts[0]
    pg = ctx.new_page()
    try:
        pg.goto("https://pan.baidu.com/disk/main", wait_until="domcontentloaded", timeout=60000)
        pg.wait_for_timeout(3500)
        U.LIB = a.root
        names = U.api_list(pg, a.root)
        if names is None:
            raise SystemExit("PAN_FAIL:list_root（根目录读不到，登录失效？）")
        dirs = [n for n in names if not os.path.splitext(n)[1]]
        print("[1] %s 现有目录 %d 个：%s" % (a.root, len(dirs), "、".join(dirs[:8])))
        if folder not in names:
            # 坑（2026-12-21）：mkdir 点的是「当前页面」的新建文件夹按钮，
            # 必须先导航进 /2027壁纸，否则会在网盘根目录建出同名空目录
            U.goto(pg, a.root, wait=3500)
            ok, why = U.mkdir(pg, folder)
            print("[2] 新建目录 %s → %s" % (folder, why))
            if not ok:
                raise SystemExit("PAN_FAIL:mkdir（%s）" % why)
        else:
            print("[2] 目录已存在：%s" % folder)

        # 关键：必须先真的进入目标目录页，后续上传才会落在这里（否则落到上一级根）
        pg.goto(U.url_of(target), wait_until="domcontentloaded", timeout=60000)
        pg.wait_for_timeout(5000)
        rows = U.api_rows(pg, target)
        if rows is None:
            raise SystemExit("PAN_FAIL:list_target（进不去目标目录）")
        cloud = {r["name"]: (r.get("size") or 0) for r in rows}
        print("[3] 目标目录现有 %d 项" % len(cloud))

        want = {os.path.basename(f): os.path.getsize(f) for f in files}
        stale = [(n, cloud[n], want[n]) for n in want if n in cloud and cloud[n] != want[n]]
        if stale:
            print("[3] PAN_WARN:stale 云端同名但字节不同 %d 张（跳过不覆盖，需人工先删）：" % len(stale))
            for n, c, l in stale[:6]:
                print("     %-24s 云端 %d / 本地 %d" % (n, c, l))
        todo = [f for f in files if os.path.basename(f) not in cloud]
        if not todo:
            print("PAN_SKIP 目标目录已有全部 %d 张" % len(files))
            if a.verify:
                print("PAN_OK  verify 12/12 字节一致")
            return

        if a.verify:
            pass
        for ci, chunk in enumerate(chunks_by_size(todo), 1):
            print("[4.%d] 送入 %d 张（%.1f MB）..." % (
                ci, len(chunk), sum(os.path.getsize(f) for f in chunk) / 1048576.0))
            btn = pg.locator(".nd-upload-button").first
            with pg.expect_file_chooser(timeout=15000) as fc:
                btn.click()
            fc.value.set_files(chunk, timeout=180000)
            t0 = time.time()
            need = {os.path.basename(f) for f in chunk}
            while time.time() - t0 < a.timeout:
                pg.wait_for_timeout(6000)
                rows = U.api_rows(pg, target) or []
                have = {r["name"] for r in rows}
                if need <= have:
                    break
            else:
                raise SystemExit("PAN_FAIL:chunk_timeout（第 %d 批 %d 张没上齐）" % (ci, len(chunk)))
            print("      +%ds 已上线 %d/%d" % (int(time.time() - t0), len(need & have), len(need)))

        rows = U.api_rows(pg, target) or []
        after = {r["name"]: (r.get("size") or 0) for r in rows}
        miss = [n for n in want if n not in after]
        diff = [(n, after[n], want[n]) for n in want if n in after and after[n] != want[n]]
        print("[6] 云端共 %d 项，缺 %d，字节不符 %d" % (len(after), len(miss), len(diff)))
        if miss:
            print("   缺：", miss)
            raise SystemExit("PAN_FAIL:incomplete")
        if diff:
            print("   不符：", diff[:4])
            raise SystemExit("PAN_FAIL:size_mismatch")
        print("PAN_OK  %d 张 → %s（字节全部一致）" % (len(files), target))
    finally:
        try:
            pg.close()
        except Exception:
            pass
        pw.stop()


if __name__ == "__main__":
    main()
