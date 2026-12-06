"""Local AI-assisted vertical cover creation from source-video frames."""
from __future__ import annotations

import base64
import json
import re
import tempfile
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

from PIL import Image, ImageDraw, ImageFont, ImageOps

from . import config, media, styles


def _ask_local_ai(context: dict[str, Any]) -> str:
    prompt = (
        "Scrie un titlu scurt de copertă, în română, din 2-5 cuvinte, fidel clipului și curios fără clickbait. "
        "Evită semnele de exclamare multiple, ghilimelele și formulările generice. "
        f"Context real: titlu={context.get('title','')}; hook={context.get('hook','')}; "
        f"descriere={context.get('description','')}. Răspunde strict JSON: {{\"headline\":\"...\"}}."
    )
    body = json.dumps({
        "model": config.OLLAMA_MODEL,
        "messages": [{"role": "user", "content": prompt}],
        "stream": False,
        "format": "json",
        "options": {"temperature": 0.25, "num_predict": 100},
    }, ensure_ascii=False).encode("utf-8")
    request = urllib.request.Request(config.OLLAMA_CHAT_URL, data=body,
                                     headers={"Content-Type": "application/json"}, method="POST")
    try:
        with urllib.request.urlopen(request, timeout=120) as response:
            data = json.loads(response.read().decode("utf-8", "replace"))
    except (urllib.error.URLError, TimeoutError, OSError) as error:
        raise RuntimeError(f"Modelul AI local nu răspunde: {error}") from None
    message = data.get("message") or {}
    try:
        result = json.loads(str(message.get("content") or ""))
        headline = re.sub(r"\s+", " ", str(result.get("headline") or "")).strip()
    except (ValueError, TypeError, AttributeError) as error:
        raise RuntimeError("Modelul local a răspuns cu un format neașteptat.") from error
    context_words = {word.casefold() for word in re.findall(r"[\wĂÂÎȘȚăâîșț]+", " ".join(str(context.get(key) or "") for key in ("title", "hook", "description")), flags=re.UNICODE)}
    headline_words = [word.casefold() for word in re.findall(r"[\wĂÂÎȘȚăâîșț]+", headline, flags=re.UNICODE)
                      if word.casefold() not in {"de", "la", "și", "si", "să", "sa", "în", "din", "pe", "un", "o", "ce", "cum", "care", "the", "a", "an", "of"}]
    title = str(context.get("title") or "Clip nou").strip()
    hook = str(context.get("hook") or "").strip()
    trusted_options = {title, hook} - {""}
    if headline not in trusted_options or any(word not in context_words for word in headline_words):
        headline = hook if hook and len(hook) <= 36 and "bunăciune" not in hook.casefold() else title
    return headline[:64]


def _choose_frame(candidates: list[Path]) -> int:
    import cv2

    cascade = cv2.CascadeClassifier(cv2.data.haarcascades + "haarcascade_frontalface_default.xml")
    scores: list[float] = []
    for path in candidates:
        frame = cv2.imread(str(path))
        if frame is None:
            scores.append(-1.0)
            continue
        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        sharpness = float(cv2.Laplacian(gray, cv2.CV_64F).var())
        faces = cascade.detectMultiScale(gray, scaleFactor=1.1, minNeighbors=4, minSize=(28, 28))
        face_area = max((w * h for _, _, w, h in faces), default=0)
        area_ratio = face_area / max(1, frame.shape[0] * frame.shape[1])
        scores.append(min(1200.0, sharpness) + area_ratio * 9000.0)
    return max(range(len(scores)), key=scores.__getitem__)


def _font(path: Path, size: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    for candidate in (path,):
        try:
            return ImageFont.truetype(str(candidate), size=size)
        except OSError:
            continue
    return ImageFont.load_default()


def _cover_image(frame: Path, target: Path, headline: str, clip_index: int, style_id: str) -> None:
    image = Image.open(frame).convert("RGB")
    image = ImageOps.fit(image, (1080, 1920), method=Image.Resampling.LANCZOS, centering=(0.5, 0.48))
    overlay = Image.new("RGBA", image.size, (0, 0, 0, 0))
    shade = ImageDraw.Draw(overlay)
    for y in range(0, 950):
        alpha = int(170 * (1 - y / 950) ** 1.6)
        shade.line((0, y, 1080, y), fill=(0, 0, 0, alpha))
    for y in range(1450, 1920):
        alpha = int(125 * ((y - 1450) / 470) ** 1.4)
        shade.line((0, y, 1080, y), fill=(0, 0, 0, alpha))
    image = Image.alpha_composite(image.convert("RGBA"), overlay)
    draw = ImageDraw.Draw(image)
    style = styles.get(style_id)
    accent = style.accent if re.fullmatch(r"#[0-9a-fA-F]{6}", style.accent or "") else "#FACC15"
    accent_rgb = tuple(int(accent[i:i + 2], 16) for i in (1, 3, 5))
    font_size = 100
    lines: list[str] = []
    while font_size >= 58:
        font = _font(config.FONTS / "Anton-Regular.ttf", font_size)
        lines, current = [], ""
        for word in headline.split():
            candidate = f"{current} {word}".strip()
            if current and draw.textbbox((0, 0), candidate, font=font, stroke_width=2)[2] > 940:
                lines.append(current)
                current = word
            else:
                current = candidate
        if current:
            lines.append(current)
        if max((draw.textbbox((0, 0), line, font=font, stroke_width=2)[2] for line in lines), default=0) <= 940 and len(lines) <= 3:
            break
        font_size -= 4
    font = _font(config.FONTS / "Anton-Regular.ttf", font_size)
    y = 180
    draw.rounded_rectangle((70, 132, 340, 144), radius=6, fill=accent_rgb + (255,))
    for line in lines[:3]:
        box = draw.textbbox((0, 0), line, font=font, stroke_width=3)
        width, height = box[2] - box[0], box[3] - box[1]
        x = (1080 - width) // 2
        draw.text((x, y), line, font=font, fill="white", stroke_width=6,
                  stroke_fill=(0, 0, 0, 235))
        y += height + 24
    label_font = _font(config.FONTS / "Roboto-Variable.ttf", 32)
    draw.rounded_rectangle((72, 1790, 336, 1856), radius=18, fill=(0, 0, 0, 155))
    draw.text((94, 1805), f"CLIPRO  ·  #{clip_index:02d}", font=label_font,
              fill=(255, 255, 255, 240))
    image.convert("RGB").save(target, "JPEG", quality=94, optimize=True)


def generate(job_folder: Path, clip: dict[str, Any], style_id: str = "viral") -> dict[str, str]:
    source_files = [path for path in (job_folder / "raw").glob("source.*")
                    if path.is_file() and path.suffix.lower() in media.VIDEO_EXTS]
    if not source_files:
        raise RuntimeError("Video-ul sursă nu mai există pe disc.")
    source = max(source_files, key=lambda path: path.stat().st_size)
    meta = media.probe(source)
    start, end = float(clip["start"]), float(clip["end"])
    times = [start + (end - start) * ratio for ratio in (0.12, 0.31, 0.5, 0.69, 0.88)]
    output = job_folder / "output"
    output.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="clipro-cover-", dir=str(config.DATA / "tmp")) as temp:
        candidates: list[Path] = []
        for index, moment in enumerate(times):
            frame = Path(temp) / f"frame_{index + 1}.jpg"
            center = media.detect_center_x(source, moment, min(end, moment + 0.2))
            crop = media._crop_filter(meta, center)
            result = media._run([
                config.FFMPEG, "-hide_banner", "-loglevel", "error", "-nostdin",
                "-ss", f"{moment:.3f}", "-i", str(source), "-frames:v", "1",
                "-vf", f"{crop},scale=540:960:flags=lanczos", "-q:v", "4", "-y", str(frame),
            ], timeout=30)
            if result.returncode == 0 and frame.is_file():
                candidates.append(frame)
        if not candidates:
            raise RuntimeError("Nu am putut extrage cadre din clip pentru copertă.")
        frame_index = _choose_frame(candidates)
        headline = _ask_local_ai(clip)
        moment = times[min(frame_index, len(times) - 1)]
        center = media.detect_center_x(source, moment, min(end, moment + 0.2))
        crop = media._crop_filter(meta, center)
        full_frame = Path(temp) / "chosen-full.jpg"
        result = media._run([
            config.FFMPEG, "-hide_banner", "-loglevel", "error", "-nostdin",
            "-ss", f"{moment:.3f}", "-i", str(source), "-frames:v", "1",
            "-vf", f"{crop},scale=1080:1920:flags=lanczos", "-q:v", "2", "-y", str(full_frame),
        ], timeout=30)
        if result.returncode != 0 or not full_frame.is_file():
            raise RuntimeError("Nu am putut pregăti cadrul final al copertei.")
        name = f"cover_{int(clip['index']):02d}.jpg"
        path = output / name
        _cover_image(full_frame, path, headline, int(clip["index"]), style_id)
    return {"file": name, "title": headline, "ai_model": config.OLLAMA_MODEL}
