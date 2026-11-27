# -*- coding: utf-8 -*-
"""
星笺 · 特效素材打包器

把 effects.json 里登记的全部特效（含它们的图片/音乐/JS/视频依赖）整理进 fx/，
并把超大视频压成轻量预览片（保持原文件名与原相对路径，特效 HTML 无需修改）。

开源仓库里已经附带生成好的 fx/；若你要换用自己的素材，改 ROOTS 后重跑本脚本即可。

用法：  python scripts/build_fx.py
依赖：  pip install imageio-ffmpeg    （仅压缩视频时需要；没有则跳过压缩、直接略过大视频）
"""
import os
import io
import json
import shutil
import hashlib
import subprocess
import sys

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FX = os.path.join(BASE, 'fx')
SRC_JSON = os.environ.get('STARLIT_EFFECTS_JSON',
                          os.path.join(os.path.dirname(BASE), 'effects', 'effects.json'))
EXTRACTED = os.environ.get('STARLIT_EXTRACTED',
                           os.path.join(os.path.dirname(BASE), 'effects', 'extracted'))

ROOTS = [
    os.environ.get('STARLIT_SRC0', r'D:/迅雷下载/我的转存'),
    os.environ.get('STARLIT_SRC1', r'C:/Users/24808/Downloads/表白代码合集'),
    os.environ.get('STARLIT_SRC2', r'D:/Download/表白代码合集'),
    os.environ.get('STARLIT_SRC3', r'D:/Download/爱心代码合集'),
]
VIDEO_EXT = {'.mp4', '.mov', '.webm', '.m4v', '.avi', '.mkv'}
AUDIO_EXT = {'.mp3', '.wav', '.m4a', '.ogg', '.aac', '.flac'}
BIG = 3 * 1024 * 1024


def ffmpeg_bin():
    try:
        import imageio_ffmpeg
        return imageio_ffmpeg.get_ffmpeg_exe()
    except Exception:
        return shutil.which('ffmpeg')


FF = ffmpeg_bin()


def shrink(src, dst):
    """把大视频压成 480p / 8 秒 / 静音预览片，覆盖同名文件。"""
    if not FF:
        return False
    tmp = dst + '.tmp.mp4'
    try:
        subprocess.run([FF, '-y', '-loglevel', 'error', '-i', src,
                        '-t', '8', '-vf', 'scale=480:-2', '-an',
                        '-c:v', 'libx264', '-crf', '32', '-preset', 'veryfast',
                        '-movflags', '+faststart', tmp],
                       check=True, timeout=180,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        if os.path.getsize(tmp) < os.path.getsize(src):
            os.replace(tmp, dst)
            return True
        os.remove(tmp)
    except Exception as e:
        print('  ! compress failed', os.path.basename(src), str(e)[:60])
        if os.path.exists(tmp):
            os.remove(tmp)
    return False


def shrink_audio(src, dst):
    """把超大背景音乐压成 20 秒 / 64k 单声道循环片段，保持原文件名。"""
    if not FF or os.path.splitext(dst)[1].lower() != '.mp3':
        return False
    tmp = dst + '.tmp.mp3'
    try:
        subprocess.run([FF, '-y', '-loglevel', 'error', '-i', src,
                        '-t', '20', '-ac', '1', '-b:a', '64k', tmp],
                       check=True, timeout=120,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        if os.path.getsize(tmp) < os.path.getsize(src):
            os.replace(tmp, dst)
            return True
        os.remove(tmp)
    except Exception as e:
        print('  ! audio compress failed', os.path.basename(src), str(e)[:60])
        if os.path.exists(tmp):
            os.remove(tmp)
    return False


def copy_tree(src, dst, shallow=False):
    """复制特效依赖目录；大视频压缩后保留原文件名。"""
    os.makedirs(dst, exist_ok=True)
    copied = compressed = skipped = 0
    for dp, dn, fn in os.walk(src):
        if shallow and dp != src:
            dn[:] = []
            continue
        rel_dir = os.path.relpath(dp, src)
        target_dir = dst if rel_dir == '.' else os.path.join(dst, rel_dir)
        os.makedirs(target_dir, exist_ok=True)
        for f in fn:
            sp = os.path.join(dp, f)
            tp = os.path.join(target_dir, f)
            try:
                sz = os.path.getsize(sp)
            except OSError:
                continue
            ext = os.path.splitext(f)[1].lower()
            if ext in VIDEO_EXT and sz > BIG:
                shutil.copy2(sp, tp)
                if shrink(sp, tp):
                    compressed += 1
                else:
                    os.remove(tp)   # 没有 ffmpeg 就略过超大视频，避免仓库膨胀
                    skipped += 1
                copied += 1
                continue
            if ext in AUDIO_EXT and sz > 8 * 1024 * 1024:
                shutil.copy2(sp, tp)
                if shrink_audio(sp, tp):
                    compressed += 1
                else:
                    os.remove(tp)
                    skipped += 1
                copied += 1
                continue
            if sz > 25 * 1024 * 1024:      # 其它异常大文件也略过
                skipped += 1
                continue
            shutil.copy2(sp, tp)
            copied += 1
    return copied, compressed, skipped


def main():
    os.makedirs(FX, exist_ok=True)
    if not os.path.exists(SRC_JSON):
        print('找不到 effects.json:', SRC_JSON)
        print('请把特效清单放到该路径，或用 STARLIT_EFFECTS_JSON 指定。')
        sys.exit(1)
    items = json.load(io.open(SRC_JSON, encoding='utf-8'))['items']
    print('特效总数', len(items), '| ffmpeg:', '有' if FF else '无')

    # 1. 收集需要复制的顶层目录（去掉被父目录包含的）
    dirs = []
    for x in items:
        u = x.get('url', '')
        if u.startswith('/src') and len(u) > 5 and u[4].isdigit():
            b = int(u[4])
            d = os.path.dirname(x['path'].replace('\\', '/'))
            dirs.append((b, d))
    tops = set()
    for b, d in sorted(set(dirs), key=lambda z: len(z[1])):
        if any(bb == b and (d == p or d.startswith(p + '/')) for bb, p in tops):
            continue
        tops.add((b, d))

    stat = {'copied': 0, 'compressed': 0, 'skipped': 0}
    for b, d in sorted(tops):
        rel = d.replace('/', os.sep)
        src = None
        # 优先登记的源目录；若该目录已移动/不存在，则在其它素材目录按相对路径回退
        cands = [ROOTS[b]] + [ROOTS[i] for i in range(len(ROOTS)) if i != b]
        for cand in cands:
            if not cand or not os.path.isdir(cand):
                continue
            p = os.path.join(cand, rel) if rel else cand
            if os.path.isdir(p):
                src = p
                break
        if not src:
            print('  ! 缺少目录', d[:90])
            continue
        shallow = (d == '' or '/' not in d)
        c, k, s = copy_tree(src, os.path.join(FX, 'src%d' % b, rel), shallow)
        stat['copied'] += c; stat['compressed'] += k; stat['skipped'] += s
    print('src 目录', len(tops), '| 复制', stat['copied'], '压缩视频', stat['compressed'],
          '略过大文件', stat['skipped'])

    # 2. 压缩包解出的轻量特效
    if os.path.isdir(EXTRACTED):
        c, k, s = copy_tree(EXTRACTED, os.path.join(FX, 'extracted'))
        print('extracted | 复制', c, '压缩视频', k, '略过', s)
        stat['copied'] += c; stat['compressed'] += k; stat['skipped'] += s

    # 3. 清单
    shutil.copy2(SRC_JSON, os.path.join(FX, 'effects.json'))
    io.open(os.path.join(FX, 'README.md'), 'w', encoding='utf-8').write(
        '# 特效素材\n\n'
        '本目录由 `scripts/build_fx.py` 自动生成，存放 `effects.json` 登记的全部网页特效及其依赖。\n\n'
        '- `src0/` ~ `src3/`：按原始相对路径整理，保持特效 HTML 的相对引用可用\n'
        '- `extracted/`：从压缩包解出的网页特效\n'
        '- 体积较大的视频已压成 480p / 8 秒预览片（文件名不变）；'
        '如需原画质，把原文件覆盖回同名路径即可。\n\n'
        '这些特效来自公开收集的网页示例，版权归各自作者所有；本仓库仅作索引与学习之用。\n')

    total = 0
    for dp, _, fn in os.walk(FX):
        for f in fn:
            try: total += os.path.getsize(os.path.join(dp, f))
            except OSError: pass
    print('fx 完成：%.1f MB / %d 特效' % (total / 1024 / 1024, len(items)))


if __name__ == '__main__':
    main()
