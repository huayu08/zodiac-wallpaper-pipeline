"""整理各批次文件夹：每批只保留 12 张壁纸 + 参考图 + 文案md + 一个封面。
其余调试截图/封面变体/多余子目录/调试json 移入暂存区（不删除，可恢复）。
"""
import os, shutil, sys

DRY = "--go" not in sys.argv
ROOT = r"F:\WorkBuddyAssets\12星座壁纸"
STAGE = os.path.join(ROOT, "_清理暂存_2026-08-24")

def is_keep_file(n):
    if n.startswith("zodiac_"): return True
    if n.startswith("reference_image"): return True
    if n.endswith(".md"): return True
    if "封面" in n: return True
    if n == "wechat_cover.png": return True
    return False

def is_junk_dir(n):
    return n in ("downloads", "fetched_raw") or n.startswith("_多余_") or n.startswith("_debug_")

moved = 0
for name in sorted(os.listdir(ROOT)):
    src = os.path.join(ROOT, name)
    if not os.path.isdir(src): continue
    if name.startswith("_清理暂存"): continue
    if name in ("archive_旧版",): continue
    if name == "README.md": continue
    for item in sorted(os.listdir(src)):
        ip = os.path.join(src, item)
        junk = False
        if os.path.isdir(ip):
            junk = is_junk_dir(item)
        elif os.path.isfile(ip):
            if is_junk_dir(item):
                junk = True
            elif item.lower().endswith((".png", ".jpg", ".jpeg", ".json", ".txt")):
                junk = not is_keep_file(item)
        if junk:
            dest_dir = os.path.join(STAGE, name)
            dest = os.path.join(dest_dir, item)
            print(f"{'WOULD_MOVE' if DRY else 'MOVE'}: {ip} -> {dest}")
            moved += 1
            if not DRY:
                os.makedirs(dest_dir, exist_ok=True)
                shutil.move(ip, dest)

print(f"\n{'[DRY-RUN] ' if DRY else ''}共标记 {moved} 项杂项")
if DRY:
    print("确认无误后加 --go 执行实际移动")
