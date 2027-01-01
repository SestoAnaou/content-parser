import os

"""Offline processing. Remote bytes reach codecs only through net.download."""

import math
import re
import shutil
import subprocess
import tempfile
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from functools import lru_cache
from pathlib import Path
from typing import Callable

import imageio_ffmpeg
import numpy as np
from PIL import Image, ImageDraw

from . import net
from .adapters.errors import NAMES, classify

MODELS = Path(
    os.getenv("PARSER_MODELS", Path(__file__).resolve().parents[1] / "models")
)
SV = MODELS / "sensevoice"
WHISPER = MODELS / "whisper"
LOCK = threading.Lock()
MAX_SIZE = 200 * 1024**2
MAX_TIME = 7200
SAMPLE_RATE = 16000
Check = Callable[[], None]


def _sense_ready() -> bool:
    return (SV / "model.int8.onnx").is_file() and (SV / "tokens.txt").is_file()


def asr_ready() -> bool:
    return _sense_ready() or (WHISPER / "model.bin").is_file()


@lru_cache(maxsize=1)
def _recognizer():
    import sherpa_onnx

    return sherpa_onnx.OfflineRecognizer.from_sense_voice(
        model=str(SV / "model.int8.onnx"),
        tokens=str(SV / "tokens.txt"),
        num_threads=3,
        language="auto",
        use_itn=True,
    )


def _segments(samples: np.ndarray):
    """Find the quietest 100 ms near each boundary. Offsets are in samples."""
    offset = 0
    while offset < len(samples):
        end = min(len(samples), offset + SAMPLE_RATE * 12)
        if end < len(samples):
            lo = end - 4 * SAMPLE_RATE
            windows = samples[lo:end].reshape(40, -1).astype(np.float32)
            end = lo + int(np.argmin((windows**2).mean(axis=1))) * 1600 + 800
        yield offset, end
        offset = end


def _recognize(path: Path, check: Check) -> list[dict]:
    while not LOCK.acquire(timeout=0.2):
        check()
    try:
        check()
        result = []
        if _sense_ready():
            recognizer = _recognizer()
            samples = np.memmap(path, dtype="<i2", mode="r")
            for start, end in _segments(samples):
                check()
                data = samples[start:end].astype(np.float32) / 32768
                if np.max(np.abs(data)) < 0.001:
                    continue
                stream = recognizer.create_stream()
                stream.accept_waveform(SAMPLE_RATE, data)
                recognizer.decode_stream(stream)
                text = re.sub(r"<\|[^|]*\|>", "", stream.result.text).strip()
                if text:
                    result.append(
                        dict(
                            start=start / SAMPLE_RATE, end=end / SAMPLE_RATE, text=text
                        )
                    )
            if result or not (WHISPER / "model.bin").is_file():
                return result
        from faster_whisper import WhisperModel

        model = WhisperModel(
            str(WHISPER), device="cpu", compute_type="int8", local_files_only=True
        )
        samples = np.memmap(path, dtype="<i2", mode="r")
        for start in range(0, len(samples), 30 * SAMPLE_RATE):
            check()
            data = samples[start : start + 30 * SAMPLE_RATE].astype(np.float32) / 32768
            segments, _ = model.transcribe(data, language="en", beam_size=2)
            for part in segments:
                result.append(
                    dict(
                        start=start / SAMPLE_RATE + part.start,
                        end=start / SAMPLE_RATE + part.end,
                        text=part.text.strip(),
                    )
                )
        return result
    finally:
        LOCK.release()


def _ffmpeg(src: Path, args: list[str], check: Check) -> str:
    # Exclude playlist/concat/network demuxers, and never accept user-supplied flags.
    cmd = [
        imageio_ffmpeg.get_ffmpeg_exe(),
        "-nostdin",
        "-hide_banner",
        "-nostats",
        "-loglevel",
        "info" if not args else "error",
        "-y",
        "-protocol_whitelist",
        "file",
        "-format_whitelist",
        "mov,matroska,webm,mp3,wav,aac,flac,ogg,aiff,avi,mpeg,mpegts,flv,asf,amr,ac3,caf",
        "-max_pixels",
        "36000000",
        "-threads",
        "3",
        "-i",
        str(src),
        *args,
    ]
    with tempfile.TemporaryFile() as log:
        process = subprocess.Popen(
            cmd,
            stdout=subprocess.DEVNULL,
            stderr=log,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        deadline = time.monotonic() + 240
        try:
            while process.poll() is None:
                check()
                if time.monotonic() > deadline:
                    raise ValueError("FFmpeg 处理超时，请缩短媒体。")
                try:
                    process.wait(timeout=0.1)
                except subprocess.TimeoutExpired:
                    pass
        finally:
            if process.poll() is None:
                process.kill()
                process.wait()
        log.seek(0)
        info = log.read(65536).decode(errors="replace")
        # Inspecting without an output intentionally exits with status 1.
        if args and process.returncode:
            raise ValueError("FFmpeg 无法解码，请检查媒体完整性和格式。")
        return info


def _inspect(path: Path, check: Check) -> tuple[float, bool, bool]:
    info = _ffmpeg(path, [], check)
    audio = bool(re.search(r"Stream #.*?: Audio:", info))
    video = any(
        "Stream #" in line and ": Video:" in line and "attached pic" not in line
        for line in info.splitlines()
    )
    match = re.search(r"Duration: (\d+):(\d+):([\d.]+)", info)
    if not (video or audio) or not match:
        raise ValueError(
            "无法识别音视频或时长，请使用完整的 MP4、WebM、MP3 或 WAV 文件。"
        )
    h, m, s = map(float, match.groups())
    duration = h * 3600 + m * 60 + s
    if not 0 < duration <= MAX_TIME:
        raise ValueError("仅支持 0 至 120 分钟的媒体。")
    return duration, video, audio


def _frames(source: Path, folder: Path, duration: float, check: Check) -> list[dict]:
    step = max(1, math.ceil(duration / 32))
    pattern = folder / "frame-%03d.jpg"
    _ffmpeg(
        source,
        [
            "-an",
            "-sn",
            "-dn",
            "-map",
            "0:V:0",
            "-vf",
            f"fps=1/{step}:round=up,scale='min(768,iw)':'min(1024,ih)':force_original_aspect_ratio=decrease:force_divisible_by=2",
            "-frames:v",
            "32",
            "-q:v",
            "3",
            str(pattern),
        ],
        check,
    )
    files = sorted(folder.glob("frame-*.jpg"))
    if not files:
        raise ValueError("未提取到视频帧，请检查媒体格式。")
    sheet = Image.new("RGB", (4 * 240, 168 * math.ceil(len(files) / 4)), "#171b23")
    draw = ImageDraw.Draw(sheet)
    frames = []
    for i, file in enumerate(files):
        check()
        x, y, t = i % 4 * 240, i // 4 * 168, i * step
        with Image.open(file) as frame:
            frame.thumbnail((232, 136))
            sheet.paste(
                frame, (x + (240 - frame.width) // 2, y + (140 - frame.height) // 2)
            )
        draw.text(
            (x + 10, y + 142), f"{t // 60:02d}:{t % 60:02d}", fill="white", font_size=15
        )
        frames.append(dict(start=t, path=file.name))
    sheet.save(folder / "sheet.jpg", quality=88)
    return frames


def process(
    item: dict, folder: Path, keep: bool, stage: Callable[[str], None], check: Check
) -> None:
    stage("download")
    check()
    folder.mkdir(exist_ok=True, parents=True)
    assets = item["assets"] = dict(
        images=[], frames=[], cover="", sheet="", original=""
    )
    warnings = item.setdefault("warnings", [])
    headers = item.get("headers") or {}
    item.setdefault("transcript", [])
    urls = list(item.get("images") or [])
    if len(urls) > 50:
        raise ValueError("图片超过 50 张，请分批处理。")
    with tempfile.TemporaryDirectory(dir=folder) as temp:
        tmp = Path(temp)

        def image(pair: tuple[int, str]) -> str:
            i, url = pair
            check()
            raw = tmp / f"raw-{i}"
            try:
                if item.get("platform") == "web":
                    net.article_image(url, raw, item.get("article_host"), check)
                else:
                    net.download(
                        url,
                        raw,
                        headers=headers,
                        limit=min(MAX_SIZE // max(1, len(urls)), 20 * 1024**2),
                        check=check,
                    )
                with Image.open(
                    raw, formats=["JPEG", "PNG", "WEBP", "AVIF", "GIF"]
                ) as im:
                    if im.width * im.height > 30000000:
                        raise ValueError("图片像素过多")
                    if im.format in ("JPEG", "PNG", "WEBP", "AVIF", "GIF"):
                        suffix = im.format.lower().replace("jpeg", "jpg")
                        im.verify()
                        dest = folder / f"photo-{i:03d}.{suffix}"
                        raw.replace(dest)
                        return dest.name
            except Exception as exc:
                check()
                if item.get("platform") in NAMES and isinstance(exc, net.RequestError):
                    exc = classify(item["platform"], exc)
                if item.get("platform") == "web":
                    warnings.append(f"网页第 {i} 张图片不可用，已跳过。")
                    return ""
                if i == 0:
                    warnings.append(f"封面下载失败（{exc}）")
                    return ""
                raise ValueError(f"下载第 {i} 张图片失败（{exc}）") from None
            raise ValueError("无法识别图片")

        if urls:
            with ThreadPoolExecutor(max_workers=4) as pool:
                assets["images"] = list(
                    filter(None, pool.map(image, enumerate(urls, 1)))
                )
            assets["cover"] = assets["images"][0] if assets["images"] else ""
        elif item.get("cover"):
            assets["cover"] = image((0, item["cover"]))
        local = item.get("local_path")
        src = Path(local) if local else None
        platform = item.get("platform")

        def download_stream(kind, destination, limit, optional):
            try:
                net.download(
                    item[kind], destination, headers=headers, limit=limit, check=check
                )
                return destination
            except (OSError, ValueError) as exc:
                check()
                if platform not in NAMES:
                    raise
                error = classify(platform, exc)
                if not optional:
                    raise error from None
                warnings.append(str(error))
                return None

        if not src and item.get("video_url"):
            src = download_stream(
                "video_url",
                tmp / "video.mp4",
                MAX_SIZE,
                platform == "youtube" and (item["transcript"] or item.get("audio_url")),
            )
        audio = src
        if (
            not local
            and item.get("audio_url")
            and (not src or not item["transcript"] or keep)
        ):
            audio = (
                download_stream(
                    "audio_url",
                    tmp / "audio.m4a",
                    MAX_SIZE - (src.stat().st_size if src else 0),
                    platform == "youtube" and src is not None,
                )
                or src
            )
        src = src or audio
        if not src:
            if item["transcript"]:
                item["transcript_source"] = "字幕"
            return
        if src.stat().st_size > MAX_SIZE:
            raise ValueError("文件超过 200 MiB。")
        duration, video, sound = _inspect(src, check)
        item["duration"] = round(duration, 3)
        if audio != src:
            sound = _inspect(audio, check)[2]
        stage("transcribe")
        check()
        if item["transcript"]:
            item["transcript_source"] = "字幕"
        elif not sound:
            warnings.append("未发现音轨，已跳过转写。")
        elif not asr_ready():
            warnings.append(
                "没有原生字幕。请运行 .venv/bin/python scripts/download_model.py 安装语音模型，再强制重新解析。"
            )
        else:
            pcm = tmp / "audio.pcm"
            _ffmpeg(
                audio,
                [
                    "-vn",
                    "-sn",
                    "-dn",
                    "-t",
                    str(MAX_TIME),
                    "-ac",
                    "1",
                    "-ar",
                    "16000",
                    "-f",
                    "s16le",
                    str(pcm),
                ],
                check,
            )
            if not pcm.stat().st_size:
                raise ValueError("音轨为空，无法转写。")
            item["transcript"] = _recognize(pcm, check)
            item["transcript_source"] = "本地转写"
            if not item["transcript"]:
                warnings.append("未识别到语音，请检查音轨内容或使用字幕。")
        stage("frames")
        check()
        if video:
            assets["frames"] = _frames(src, folder, duration, check)
            assets["sheet"] = "sheet.jpg"
            assets["cover"] = assets["cover"] or assets["frames"][0]["path"]
        if keep:
            for key, file in [
                ("original", src),
                ("audio", audio if audio != src else None),
            ]:
                if file:
                    suffix = file.suffix.lower()
                    if suffix not in (
                        ".mp4",
                        ".webm",
                        ".mov",
                        ".avi",
                        ".mkv",
                        ".mp3",
                        ".aac",
                        ".m4a",
                        ".wav",
                        ".ogg",
                        ".flac",
                        ".aiff",
                        ".amr",
                        ".opus",
                        ".caf",
                        ".m4v",
                        ".flv",
                        ".ts",
                        ".mpeg",
                        ".mpg",
                        ".wma",
                    ):
                        suffix = ".bin"
                    dest = folder / (key + suffix)
                    if file != dest:
                        shutil.copyfile(file, dest)
                    assets[key] = dest.name
