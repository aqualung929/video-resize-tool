import subprocess
import sys
import os
import re
from pathlib import Path


def _get_ffmpeg_path() -> str:
    if getattr(sys, 'frozen', False):
        base = sys._MEIPASS
    else:
        base = os.path.dirname(os.path.abspath(__file__))
    return os.path.join(base, 'ffmpeg', 'ffmpeg.exe')


def _get_ffprobe_path() -> str:
    if getattr(sys, 'frozen', False):
        base = sys._MEIPASS
    else:
        base = os.path.dirname(os.path.abspath(__file__))
    return os.path.join(base, 'ffmpeg', 'ffprobe.exe')


def get_video_info(input_path: str) -> dict:
    ffprobe = _get_ffprobe_path()
    cmd = [
        ffprobe, '-v', 'error',
        '-select_streams', 'v:0',
        '-show_entries', 'stream=width,height,duration',
        '-show_entries', 'format=duration',
        '-of', 'default=noprint_wrappers=1',
        input_path
    ]
    result = subprocess.run(cmd, capture_output=True, text=True)
    info = {}
    for line in result.stdout.splitlines():
        if '=' in line:
            key, _, value = line.partition('=')
            info[key.strip()] = value.strip()

    width = int(info.get('width', 0))
    height = int(info.get('height', 0))
    duration = float(info.get('duration', 0) or info.get('duration', 0))
    return {'width': width, 'height': height, 'duration': duration}


def get_output_path(input_path: str) -> str:
    p = Path(input_path)
    return str(p.parent / f"{p.stem}_1x1{p.suffix}")


def run_conversion(
    input_path: str,
    output_path: str,
    bg_color_hex: str,
    progress_callback=None,
    stop_flag=None
) -> bool:
    info = get_video_info(input_path)
    width = info['width']
    height = info['height']
    duration = info['duration']

    size = max(width, height)
    color = bg_color_hex.lstrip('#')

    vf = (
        f"scale={size}:{size}:force_original_aspect_ratio=decrease,"
        f"pad={size}:{size}:(ow-iw)/2:(oh-ih)/2:0x{color}"
    )

    ffmpeg = _get_ffmpeg_path()
    cmd = [
        ffmpeg,
        '-i', input_path,
        '-vf', vf,
        '-c:v', 'libx264',
        '-crf', '18',
        '-preset', 'slow',
        '-c:a', 'copy',
        '-pix_fmt', 'yuv420p',
        '-y',
        output_path
    ]

    process = subprocess.Popen(
        cmd,
        stderr=subprocess.PIPE,
        stdout=subprocess.DEVNULL,
        text=True,
        encoding='utf-8',
        errors='replace'
    )

    time_pattern = re.compile(r'time=(\d+):(\d+):([\d.]+)')

    for line in process.stderr:
        if stop_flag and stop_flag():
            process.terminate()
            return False

        match = time_pattern.search(line)
        if match and duration > 0 and progress_callback:
            h, m, s = int(match.group(1)), int(match.group(2)), float(match.group(3))
            elapsed = h * 3600 + m * 60 + s
            progress = min(elapsed / duration, 1.0)
            progress_callback(progress)

    process.wait()

    if process.returncode == 0:
        if progress_callback:
            progress_callback(1.0)
        return True
    return False
