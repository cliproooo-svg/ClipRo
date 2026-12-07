"""Transcripts, Romanian translation and burned-in TikTok captions.

The preferred path is cheap: reuse captions exposed by the source. If only
English captions exist they are translated with the free LLM. Whisper runs
locally only when the video has no usable captions at all.
"""
from __future__ import annotations

import difflib
import html
import json
import re
import urllib.request
import unicodedata
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable

from . import config, llm
from .styles import CaptionStyle, Style

# ------------------------------------------------------------------ data model ---


@dataclass
class Word:
    start: float
    end: float
    text: str


@dataclass
class Segment:
    start: float
    end: float
    text: str
    words: list[Word] = field(default_factory=list)


@dataclass
class Transcript:
    segments: list[Segment]
    language: str = ""
    source: str = ""          # platform-manual / platform-auto / whisper
    translated: bool = False


class TranscriptError(RuntimeError):
    pass


def normalize_segments(segments: list[Segment]) -> list[Segment]:
    """Sort subtitle cues and remove duplicate/overlapping cue windows."""
    ordered = sorted((seg for seg in segments if seg.text.strip() and seg.end - seg.start >= 0.08),
                     key=lambda seg: (seg.start, seg.end))
    clean: list[Segment] = []
    for seg in ordered:
        text_key = _match_key(seg.text)
        if clean:
            prev = clean[-1]
            prev_key = _match_key(prev.text)
            if text_key and (text_key == prev_key or text_key in prev_key or prev_key in text_key) and seg.start <= prev.end:
                if len(seg.text) > len(prev.text):
                    clean[-1] = Segment(seg.start, seg.end, seg.text, list(seg.words))
                continue
            if prev.end > seg.start:
                if seg.start - prev.start < 0.08:
                    # At effectively the same start, keep the longer complete line.
                    if len(seg.text) > len(prev.text):
                        clean[-1] = Segment(seg.start, seg.end, seg.text, list(seg.words))
                    continue
                prev.end = seg.start
                prev.words = [Word(w.start, min(w.end, prev.end), w.text) for w in prev.words
                              if w.start < prev.end and min(w.end, prev.end) > w.start]
                if prev.end - prev.start < 0.08:
                    clean.pop()
        clean.append(Segment(seg.start, seg.end, seg.text, list(seg.words)))
    # Final hard guarantee: no two exported captions share a display interval.
    result: list[Segment] = []
    for seg in clean:
        if result and result[-1].end > seg.start:
            if seg.start - result[-1].start < 0.08:
                if len(seg.text) > len(result[-1].text):
                    result[-1] = Segment(seg.start, seg.end, seg.text, list(seg.words))
                continue
            result[-1].end = seg.start
            result[-1].words = [Word(w.start, min(w.end, seg.start), w.text) for w in result[-1].words
                                if w.start < seg.start and min(w.end, seg.start) > w.start]
        if seg.end - seg.start >= 0.08:
            result.append(seg)
    return result


# --------------------------------------------------------------------- parsing ---

_SRT_TIME = re.compile(r"(\d{1,2}):(\d{2}):(\d{2})[,.](\d{1,3})")
_TAG = re.compile(r"<[^>]+>")
_VTT_WORD_TS = re.compile(r"<(\d{1,2}:\d{2}:\d{2}\.\d{3}|\d{1,2}:\d{2}\.\d{3})>")


def _seconds(match: re.Match[str]) -> float:
    h, m, s, ms = match.groups()
    return int(h) * 3600 + int(m) * 60 + int(s) + int(ms.ljust(3, "0")) / 1000


def _clock_seconds(value: str) -> float:
    match = _SRT_TIME.search(value.replace(".", ","))
    if match:
        return _seconds(match)
    short = re.search(r"(\d{1,2}):(\d{2})[,.](\d{1,3})", value.replace(".", ","))
    if short:
        m, s, ms = short.groups()
        return int(m) * 60 + int(s) + int(ms.ljust(3, "0")) / 1000
    return 0.0


def _clean_line(text: str) -> str:
    text = _TAG.sub(" ", text)
    text = html.unescape(text)
    text = text.replace("\u200b", "").replace("\ufeff", "")
    text = re.sub(r"^\s*>>\s*", "", text)
    text = re.sub(r"\[(?:muzică|music|râsete|rasete|aplauze|applause|laughter|inaudibil|inaudible)\]", " ", text, flags=re.I)
    return re.sub(r"\s+", " ", text).strip()


def _distribute(text: str, start: float, end: float) -> list[Word]:
    tokens = [t for t in text.split() if t]
    if not tokens:
        return []
    if end <= start:
        end = start + max(0.6, len(tokens) * 0.28)
    span = end - start
    weights = [len(t) + 1.6 for t in tokens]
    total = sum(weights)
    words: list[Word] = []
    cursor = start
    for token, weight in zip(tokens, weights):
        duration = span * weight / total
        words.append(Word(round(cursor, 3), round(min(end, cursor + duration), 3), token))
        cursor += duration
    if words:
        words[-1].end = end
    return words


def parse_srt(text: str) -> list[Segment]:
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    segments: list[Segment] = []
    blocks = re.split(r"\n{2,}", text)
    for block in blocks:
        lines = [line for line in block.split("\n") if line.strip()]
        if len(lines) < 2:
            continue
        time_line = next((line for line in lines if "-->" in line), None)
        if not time_line:
            continue
        left, _, right = time_line.partition("-->")
        start, end = _clock_seconds(left), _clock_seconds(right)
        body = " ".join(line for line in lines if line is not time_line and "-->" not in line and not line.strip().isdigit())
        body = _clean_line(body)
        if body and end > start:
            segments.append(Segment(start, end, body, _distribute(body, start, end)))
    return segments


def parse_vtt(text: str) -> list[Segment]:
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    text = re.sub(r"^WEBVTT.*?(\n\n|$)", "", text, flags=re.S)
    segments: list[Segment] = []
    for block in re.split(r"\n{2,}", text):
        lines = [line for line in block.split("\n") if line.strip()]
        time_line = next((line for line in lines if "-->" in line), None)
        if not time_line:
            continue
        left, _, right = time_line.partition("-->")
        start = _clock_seconds(left)
        end = _clock_seconds(right.split()[0] if right.split() else right)
        body_lines = [line for line in lines if line is not time_line and line != lines[0]]
        body = " ".join(line for line in body_lines if not line.strip().isdigit())
        words: list[Word] = []
        # YouTube auto-VTT embeds per-word timestamps: <00:00:01.234><c>word</c>
        if _VTT_WORD_TS.search(body):
            parts = _VTT_WORD_TS.split(body)
            for index in range(1, len(parts), 2):
                word_start = _clock_seconds(parts[index])
                chunk = _clean_line(parts[index + 1]) if index + 1 < len(parts) else ""
                for token in chunk.split():
                    words.append(Word(word_start, word_start, token))
            if words:
                for n, word in enumerate(words):
                    word.end = words[n + 1].start if n + 1 < len(words) else end
                    if word.end <= word.start:
                        word.end = min(end, max(word.start + 0.08, word.start + (end - word.start) / max(1, len(words) - n)))
                body_text = " ".join(w.text for w in words)
                segments.append(Segment(words[0].start, end, body_text, words))
                continue
        body = _clean_line(body)
        if body and end > start:
            segments.append(Segment(start, end, body, _distribute(body, start, end)))
    return segments


def parse_json3(text: str) -> list[Segment]:
    data = json.loads(text)
    segments: list[Segment] = []
    for event in data.get("events") or []:
        if not isinstance(event, dict):
            continue
        base = float(event.get("tStartMs") or 0) / 1000
        duration = float(event.get("dDurationMs") or 0) / 1000
        if duration <= 0:
            continue
        timed_pieces: dict[float, list[str]] = {}
        for piece in event.get("segs") or []:
            raw = str(piece.get("utf8") or "")
            tokens = raw.split()
            if not tokens:
                continue
            piece_start = base + float(piece.get("tOffsetMs") or 0) / 1000
            timed_pieces.setdefault(piece_start, []).extend(tokens)
        if not timed_pieces:
            continue

        offsets = sorted(timed_pieces)
        words: list[Word] = []
        for index, piece_start in enumerate(offsets):
            piece_end = offsets[index + 1] if index + 1 < len(offsets) else base + duration
            piece_end = max(piece_start, min(base + duration, piece_end))
            words.extend(_distribute(" ".join(timed_pieces[piece_start]), piece_start, piece_end))
        if not words:
            continue
        text = " ".join(w.text for w in words)
        segments.append(Segment(words[0].start, base + duration, text, words))
    return segments


def parse_xml_captions(text: str) -> list[Segment]:
    """Parse YouTube's srv1/srv3 timedtext XML."""
    segments: list[Segment] = []
    try:
        root = ET.fromstring(text)
    except ET.ParseError:
        root = None
    if root is not None:
        for node in root.iter():
            if not node.tag.endswith(("text", "p")):
                continue
            is_srv3 = node.tag.endswith("p")
            start_raw = node.attrib.get("t") if is_srv3 else node.attrib.get("start")
            dur_raw = node.attrib.get("d") if is_srv3 else node.attrib.get("dur")
            if start_raw is None or dur_raw is None:
                continue
            try:
                start = float(start_raw)
                duration = float(dur_raw)
                if is_srv3:  # milliseconds
                    start, duration = start / 1000, duration / 1000
            except ValueError:
                continue
            body = _clean_line("".join(node.itertext()))
            body = _clean_line(body)
            if body and duration > 0:
                segments.append(Segment(start, start + duration, body, _distribute(body, start, start + duration)))
        if segments:
            return segments
    # Regex fallback when namespaces break ElementTree iteration.
    for match in re.finditer(r"<(text|p)([^>]*)>(.*?)</\1>", text, re.S):
        tag, attrs, body = match.groups()
        start_match = re.search(r'(?:start|t)="([\d.]+)"', attrs)
        dur_match = re.search(r'(?:dur|d)="([\d.]+)"', attrs)
        if not start_match or not dur_match:
            continue
        start_f, dur_f = float(start_match.group(1)), float(dur_match.group(1))
        if tag == "p":  # srv3 uses milliseconds
            start_f, dur_f = start_f / 1000, dur_f / 1000
        body = _clean_line(body)
        if body:
            segments.append(Segment(start_f, start_f + dur_f, body, _distribute(body, start_f, start_f + dur_f)))
    return segments


def parse_caption(text: str, ext: str) -> list[Segment]:
    ext = (ext or "").lower()
    if ext in {"json3", "json"}:
        return parse_json3(text)
    if ext in {"vtt", "webvtt"}:
        return parse_vtt(text)
    if ext in {"srt"}:
        return parse_srt(text)
    if ext in {"srv1", "srv2", "srv3", "ttml", "xml"}:
        return parse_xml_captions(text)
    for parser in (parse_json3, parse_vtt, parse_srt, parse_xml_captions):
        try:
            parsed = parser(text)
        except Exception:  # noqa: BLE001
            continue
        if parsed:
            return parsed
    return []


# ------------------------------------------------------------- caption picking ---

_RO_LANGS = ("ro", "ro-ro", "ro-md", "mo")
_EN_LANGS = ("en", "en-us", "en-gb", "en-orig")
_FORMAT_ORDER = ("json3", "srv3", "srv1", "vtt", "srt", "ttml", "srv2")
_MIN_WORDS = 8


def _find_lang(table: dict[str, Any], wanted: tuple[str, ...]) -> str | None:
    if not isinstance(table, dict):
        return None
    lowered = {str(key).lower(): key for key in table}
    for lang in wanted:
        if lang in lowered:
            return lowered[lang]
    for key_lower, key in lowered.items():
        if key_lower.split("-")[0] in {w.split("-")[0] for w in wanted}:
            return key
    return None


def _caption_track(table: dict[str, Any], lang: str, automatic: bool) -> tuple[str, str, str, bool] | None:
    formats = table.get(lang) or []
    by_ext = {str(fmt.get("ext", "")).lower(): fmt for fmt in formats if fmt.get("url")}
    for ext in _FORMAT_ORDER:
        if ext in by_ext:
            return by_ext[ext]["url"], ext, lang, automatic
    if by_ext:
        ext, fmt = next(iter(by_ext.items()))
        return fmt["url"], ext, lang, automatic
    return None


def pick_caption(info: dict[str, Any], mode: str = "auto") -> tuple[str, str, str, bool] | None:
    """Return (url, ext, lang, automatic) for the best caption track.

    ``auto`` prefers any Romanian track (manual then automatic) before English,
    so a Romanian video with auto-captions is not translated needlessly.
    ``source`` returns the best available source track in any language, and ``whisper``
    returns nothing so the caller transcribes the audio locally.
    """
    if mode == "whisper":
        return None
    manual = info.get("subtitles") or {}
    auto = info.get("automatic_captions") or {}
    tables = ((manual, False), (auto, True))

    if mode == "source":
        for table, is_auto in tables:
            if not isinstance(table, dict):
                continue
            lang = _find_lang(table, _RO_LANGS)
            if lang:
                choice = _caption_track(table, lang, is_auto)
                if choice:
                    return choice
        for table, is_auto in tables:
            if not isinstance(table, dict):
                continue
            for lang in table:
                choice = _caption_track(table, lang, is_auto)
                if choice:
                    return choice
        return None

    # Romanian first (manual, then automatic), English only after that.
    for wanted in (_RO_LANGS, _EN_LANGS):
        for table, is_auto in tables:
            if not isinstance(table, dict):
                continue
            lang = _find_lang(table, wanted)
            if not lang:
                continue
            choice = _caption_track(table, lang, is_auto)
            if choice:
                return choice
    return None


def fetch_source_captions(
    info: dict[str, Any],
    download_dir: Path,
    log: Callable[[str], None] | None = None,
    mode: str = "auto",
) -> Transcript | None:
    choice = pick_caption(info, mode)
    if not choice:
        if log and mode == "source":
            log("Video-ul nu are nicio subtitrare disponibilă pe platformă.")
        return None
    url, ext, lang, automatic = choice
    headers = {"User-Agent": "Mozilla/5.0", "Accept-Encoding": "identity"}
    headers.update({str(k): str(v) for k, v in (info.get("http_headers") or {}).items()})
    try:
        request = urllib.request.Request(url, headers=headers)
        with urllib.request.urlopen(request, timeout=45) as response:
            raw = response.read().decode("utf-8", "replace")
    except Exception as error:  # noqa: BLE001
        if log:
            log(f"Nu am putut descărca subtitrarea {lang}: {type(error).__name__}")
        return None
    segments = normalize_segments(parse_caption(raw, ext))
    words = sum(len(seg.text.split()) for seg in segments)
    if not segments or words < _MIN_WORDS:
        if log:
            log(f"Subtitrarea {lang} e prea scurtă; trec pe Whisper.")
        return None
    (download_dir / f"captions.{lang}.{ext}").write_text(raw, encoding="utf-8")
    if log:
        origin = "automate" if automatic else "manuale"
        log(f"Subtitrări {lang} ({origin}, din sursă) — {len(segments)} replici.")
    return Transcript(segments, language=lang, source="platform-auto" if automatic else "platform-manual")


# ----------------------------------------------------------------- transcription ---

_MODEL: Any = None


def _whisper(log: Callable[[str], None] | None = None):
    global _MODEL
    if _MODEL is not None:
        return _MODEL
    try:
        from faster_whisper import WhisperModel
    except ImportError as error:  # pragma: no cover
        raise TranscriptError("faster-whisper nu este instalat") from error
    model_dir = config.DATA / "models"
    model_dir.mkdir(parents=True, exist_ok=True)
    if log:
        log(f"Încarc modelul Whisper „{config.WHISPER_MODEL}” (doar prima dată descarcă ~500 MB)…")
    _MODEL = WhisperModel(
        config.WHISPER_MODEL,
        device="cpu",
        compute_type="int8",
        cpu_threads=config.WHISPER_THREADS,
        download_root=str(model_dir),
    )
    return _MODEL


def transcribe(path: Path, log: Callable[[str], None] | None = None,
               progress: Callable[[float], None] | None = None,
               cancelled: Callable[[], bool] | None = None) -> Transcript:
    model = _whisper(log)
    if log:
        log("Transcriu audio local cu Whisper…")
    segments_iter, info = model.transcribe(
        str(path),
        language=None,
        beam_size=1,
        vad_filter=True,
        vad_parameters={"min_silence_duration_ms": 350},
        word_timestamps=True,
        condition_on_previous_text=False,
    )
    total = max(1.0, float(getattr(info, "duration", 0) or 1.0))
    segments: list[Segment] = []
    for item in segments_iter:
        if cancelled and cancelled():
            raise TranscriptError("anulat")
        text = (item.text or "").strip()
        if not text:
            continue
        words = [Word(float(w.start), float(w.end), str(w.word).strip()) for w in (item.words or []) if str(w.word).strip()]
        if not words:
            words = _distribute(text, float(item.start), float(item.end))
        segments.append(Segment(float(item.start), float(item.end), text, words))
        if progress:
            progress(min(1.0, float(item.end) / total))
    if not segments:
        raise TranscriptError("nu am detectat voce în video")
    language = str(getattr(info, "language", "") or "")
    if log:
        log(f"Whisper a terminat: {len(segments)} replici, limba {language or 'necunoscută'}.")
    return Transcript(segments, language=language, source="whisper")


def transcribe_windows(path: Path, windows: list[tuple[float, float]],
                       log: Callable[[str], None] | None = None,
                       cancelled: Callable[[], bool] | None = None) -> Transcript:
    """Transcribe only selected timeline windows, split into Whisper-safe chunks."""
    chunks: list[dict[str, float]] = []
    for start, end in windows:
        left, right = max(0.0, start - 0.35), max(start + 0.2, end + 0.35)
        cursor = left
        while cursor < right:
            stop = min(right, cursor + 24.0)
            chunks.append({"start": cursor, "end": stop})
            cursor = stop
    if not chunks:
        raise TranscriptError("nu există ferestre de sincronizat")
    model = _whisper(log)
    if log:
        log(f"Sincronizez subtitrările cu audio în {len(chunks)} secțiuni scurte…")
    items, info = model.transcribe(
        str(path), language=None, beam_size=1, vad_filter=False,
        word_timestamps=True,
        clip_timestamps=[value for chunk in chunks for value in (chunk["start"], chunk["end"])],
        condition_on_previous_text=False,
    )
    result: list[Segment] = []
    for item in items:
        if cancelled and cancelled():
            raise TranscriptError("anulat")
        text = (item.text or "").strip()
        if not text:
            continue
        words = [Word(float(w.start), float(w.end), str(w.word).strip())
                 for w in (item.words or []) if str(w.word).strip()]
        if not words:
            words = _distribute(text, float(item.start), float(item.end))
        result.append(Segment(float(item.start), float(item.end), text, words))
    return Transcript(result, language=str(getattr(info, "language", "") or ""), source="whisper-sync")


def _match_key(value: str) -> str:
    normalized = unicodedata.normalize("NFKD", value).casefold()
    return "".join(ch for ch in normalized if not unicodedata.combining(ch) and ch.isalnum())


def sync_segments_to_audio(source: list[Segment], target: list[Segment],
                           audio: list[Segment], windows: list[tuple[float, float]],
                           log: Callable[[str], None] | None = None) -> list[Segment]:
    """Transfer Whisper word timing to source captions and their translated cues."""
    output = [Segment(seg.start, seg.end, seg.text, list(seg.words)) for seg in target]
    audio_words = [word for seg in audio for word in (seg.words or _distribute(seg.text, seg.start, seg.end))]
    audio_words = [word for word in audio_words if _match_key(word.text)]
    if not audio_words:
        return output
    asr_keys = [_match_key(word.text) for word in audio_words]
    for start, end in windows:
        src_refs: list[tuple[int, int, Word]] = []
        for seg_index, seg in enumerate(source):
            if seg.end < start or seg.start > end:
                continue
            words = seg.words or _distribute(seg.text, seg.start, seg.end)
            src_refs.extend((seg_index, wi, word) for wi, word in enumerate(words) if _match_key(word.text))
        if not src_refs:
            continue
        src_keys = [_match_key(ref[2].text) for ref in src_refs]
        candidates = [i for i, word in enumerate(audio_words) if word.end >= start - 1 and word.start <= end + 1]
        if not candidates:
            continue
        lo, hi = candidates[0], candidates[-1] + 1
        matcher = difflib.SequenceMatcher(None, src_keys, asr_keys[lo:hi], autojunk=False)
        mapped: dict[int, Word] = {}
        for a, b, size in matcher.get_matching_blocks():
            for k in range(size):
                mapped[a+k] = audio_words[lo+b+k]
        if len(mapped) < max(3, min(8, round(len(src_refs) * 0.06))):
            # YouTube may provide translated captions whose wording differs from
            # the spoken language. Preserve order and map their cue positions to
            # the audio word timeline as a timing-only fallback.
            if log:
                log("Textul subtitrării diferă de voce; aliniez secțiunea după ordinea replicilor.")
            mapped = {
                i: audio_words[lo + round(i * max(0, hi - lo - 1) / max(1, len(src_refs) - 1))]
                for i in range(len(src_refs))
            }
        for seg_index in {ref[0] for ref in src_refs}:
            indices = [i for i, ref in enumerate(src_refs) if ref[0] == seg_index]
            hits = [(i, mapped[i]) for i in indices if i in mapped]
            if not hits or seg_index >= len(output):
                continue
            cue = output[seg_index]
            cue_hits = [(i, w) for i, w in hits]
            new_start = min(w.start for _, w in cue_hits)
            new_end = max(w.end for _, w in cue_hits)
            cue.start = max(start - 0.35, new_start - 0.06)
            cue.end = min(end + 0.35, max(new_end + 0.08, cue.start + 0.12))
            target_words = _distribute(cue.text, cue.start, cue.end)
            source_word_indices = [i for i in indices]
            source_map = {src_refs[i][1]: mapped[i] for i in source_word_indices if i in mapped}
            original_source_words = source[seg_index].words or _distribute(source[seg_index].text, source[seg_index].start, source[seg_index].end)
            if len(target_words) == len(original_source_words) and all(
                _match_key(a.text) == _match_key(b.text) for a, b in zip(target_words, original_source_words)
            ):
                cue.words = []
                for wi, word in enumerate(target_words):
                    matched = source_map.get(wi)
                    cue.words.append(Word(matched.start, matched.end, word.text) if matched else word)
            else:
                # For translated captions, preserve each spoken word's timing span
                # while distributing the translated words in their original order.
                mapped_words = [w for _, w in sorted(cue_hits)]
                cue.words = []
                for wi, word in enumerate(target_words):
                    pick = round(wi * (len(mapped_words) - 1) / max(1, len(target_words) - 1))
                    matched = mapped_words[pick]
                    cue.words.append(Word(matched.start, matched.end, word.text))
            serial_words: list[Word] = []
            cursor = cue.start
            for word in cue.words:
                word_start = max(cursor, cue.start, min(cue.end, word.start))
                word_end = min(cue.end, max(word_start + 0.04, word.end))
                if word_end > word_start:
                    serial_words.append(Word(word_start, word_end, word.text))
                    cursor = word_end
            cue.words = serial_words
    return normalize_segments(output)


# ------------------------------------------------------------------ translation ---

_TRANSLATE_PROMPT = """Ești traducător profesionist român. Primești un array JSON cu replici scurte
dintr-un video. Tradu fiecare replică în română naturală, păstrând sensul, tonul și numărul exact de
elemente. Nu adăuga explicații, nu comasa replici. Răspunde DOAR cu JSON valid:
{"lines": ["traducerea 1", "traducerea 2", "..."]}"""


def _is_romanian(language: str) -> bool:
    return (language or "").lower().split("-")[0] in {"ro", "mo"}


def translate_ro(segments: list[Segment], language: str,
                 log: Callable[[str], None] | None = None,
                 cancelled: Callable[[], bool] | None = None) -> list[Segment]:
    if _is_romanian(language):
        return segments
    texts = [seg.text for seg in segments]
    batches: list[list[int]] = []
    current: list[int] = []
    chars = 0
    for index, text in enumerate(texts):
        if current and chars + len(text) > 3200:
            batches.append(current)
            current, chars = [], 0
        current.append(index)
        chars += len(text) + 2
    if current:
        batches.append(current)

    translated = list(texts)
    for number, batch in enumerate(batches, 1):
        if cancelled and cancelled():
            raise TranscriptError("anulat")
        payload = [texts[i] for i in batch]
        messages = [
            {"role": "system", "content": _TRANSLATE_PROMPT},
            {"role": "user", "content": json.dumps(payload, ensure_ascii=False)},
        ]
        result = None
        for attempt, prefer_local in enumerate((False, True)):
            try:
                data = llm.chat_json(messages, max_tokens=min(3600, 80 + sum(len(t) for t in payload)),
                                     temperature=0.15, prefer_local=prefer_local)
                lines = data.get("lines") if isinstance(data, dict) else data
                if isinstance(lines, list) and len(lines) == len(batch):
                    result = [str(line).strip() for line in lines]
                    break
            except Exception as error:  # noqa: BLE001
                if log and attempt == 1:
                    log(f"Traducerea lotului {number} a eșuat: {type(error).__name__}")
        if result:
            for index, line in zip(batch, result):
                if line:
                    translated[index] = line
            if log:
                log(f"Traducere română: lotul {number}/{len(batches)} gata.")
        elif log:
            log(f"Lotul {number} rămâne în limba originală.")
    out: list[Segment] = []
    for seg, text in zip(segments, translated):
        # Keep the precise word timings when nothing changed; otherwise spread
        # the translated words over the original cue.
        words = seg.words if text == seg.text and seg.words else _distribute(text, seg.start, seg.end)
        out.append(Segment(seg.start, seg.end, text, words))
    return out


# --------------------------------------------------------------------- helpers ---

def to_entries(segments: list[Segment]) -> list[dict[str, Any]]:
    """AutoClip-shaped SRT rows."""
    rows = []
    for seg in segments:
        if not seg.text.strip():
            continue
        rows.append({
            "start_time": srt_time(seg.start),
            "end_time": srt_time(seg.end),
            "text": seg.text.strip(),
        })
    return rows


def srt_time(seconds: float) -> str:
    seconds = max(0.0, seconds)
    ms = int(round((seconds - int(seconds)) * 1000))
    total = int(seconds)
    if ms >= 1000:
        total += 1
        ms -= 1000
    return f"{total // 3600:02d}:{total % 3600 // 60:02d}:{total % 60:02d},{ms:03d}"


def to_srt(segments: list[Segment]) -> str:
    out = []
    for index, seg in enumerate(segments, 1):
        out.append(f"{index}\n{srt_time(seg.start)} --> {srt_time(seg.end)}\n{seg.text.strip()}\n")
    return "\n".join(out)


def write_srt(segments: list[Segment], path: Path) -> Path:
    path.write_text(to_srt(segments), encoding="utf-8")
    return path


def write_transcript(segments: list[Segment], path: Path) -> Path:
    """Store readable SRT plus word-level timings for future re-renders."""
    write_srt(segments, path)
    payload = [{
        "start": seg.start, "end": seg.end, "text": seg.text,
        "words": [{"start": word.start, "end": word.end, "text": word.text} for word in seg.words],
    } for seg in segments]
    path.with_name("transcript.json").write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
    return path


def read_transcript(path: Path) -> list[Segment]:
    timing_path = path.with_name("transcript.json")
    if timing_path.is_file():
        try:
            data = json.loads(timing_path.read_text(encoding="utf-8"))
            result = [Segment(float(item["start"]), float(item["end"]), str(item["text"]),
                              [Word(float(word["start"]), float(word["end"]), str(word["text"]))
                               for word in item.get("words", [])]) for item in data]
            if result:
                return result
        except (ValueError, KeyError, TypeError):
            pass
    return parse_srt(path.read_text(encoding="utf-8"))


def clip_text(segments: list[Segment], start: float, end: float, max_chars: int = 220) -> str:
    parts = [seg.text.strip() for seg in segments if seg.end > start and seg.start < end and seg.text.strip()]
    text = " ".join(parts)
    text = re.sub(r"\s+", " ", text).strip()
    if len(text) <= max_chars:
        return text
    cut = text[:max_chars]
    if " " in cut:
        cut = cut.rsplit(" ", 1)[0]
    return cut.rstrip(" ,;:-") + "…"


def _words_between(segments: list[Segment], start: float, end: float) -> list[Word]:
    words: list[Word] = []
    for seg in segments:
        if seg.end <= start + 0.02 or seg.start >= end - 0.02:
            continue
        source = seg.words or _distribute(seg.text, seg.start, seg.end)
        for word in source:
            if word.end <= start + 0.01 or word.start >= end - 0.01:
                continue
            text = word.text.strip()
            if not text:
                continue
            words.append(Word(max(start, word.start), min(end, word.end), text))
    words.sort(key=lambda w: (w.start, w.end))
    normalized: list[Word] = []
    cursor = start
    for word in words:
        word_start = max(start, word.start, cursor)
        if word_start >= end:
            continue
        word_end = min(end, max(word.end, word_start + 0.08))
        if word_end <= word_start:
            continue
        normalized.append(Word(round(word_start, 3), round(word_end, 3), word.text))
        cursor = word_end
    return normalized


# ------------------------------------------------------------------------- ASS ---

def _ass_time(seconds: float) -> str:
    seconds = max(0.0, seconds)
    cs = int(round(seconds * 100))
    h, rest = divmod(cs, 360000)
    m, rest = divmod(rest, 6000)
    s, cs = divmod(rest, 100)
    return f"{h}:{m:02d}:{s:02d}.{cs:02d}"


def _ass_escape(text: str) -> str:
    return text.replace("\\", "\\\\").replace("{", "\\{").replace("}", "\\}")


def _hex_to_ass(color: str, alpha: str = "00") -> str:
    color = color.strip().lstrip("#")
    if len(color) != 6:
        return "&H00FFFFFF"
    r, g, b = color[0:2], color[2:4], color[4:6]
    return f"&H{alpha}{b}{g}{r}".upper()


def _wrap(text: str, limit: int) -> str:
    words = text.split()
    lines: list[str] = []
    current = ""
    for word in words:
        if current and len(current) + 1 + len(word) > limit:
            lines.append(current)
            current = word
        else:
            current = f"{current} {word}".strip()
    if current:
        lines.append(current)
    return "\\N".join(lines[:3])


def _group_words(words: list[Word], cap: CaptionStyle) -> list[list[Word]]:
    groups: list[list[Word]] = []
    current: list[Word] = []
    for word in words:
        if current:
            gap = word.start - current[-1].end
            projected = sum(len(w.text) + 1 for w in current) + len(word.text)
            if gap > 0.75 or len(current) >= cap.max_words or projected > cap.max_chars:
                groups.append(current)
                current = []
        current.append(word)
        if word.text and word.text[-1] in ".!?…":
            groups.append(current)
            current = []
    if current:
        groups.append(current)
    return groups


def build_ass(segments: list[Segment], start: float, end: float, style: Style,
              path: Path, hook: str = "", title: str = "", subtitle_offset: float = 0.0,
              hook_mode: str = "bold") -> Path:
    cap = style.caption
    duration = max(0.4, end - start)
    offset = max(-10.0, min(10.0, float(subtitle_offset)))
    words = _words_between(segments, start - offset, end - offset)
    if not words:
        words = _distribute(title or " ", start, end)

    accent = _hex_to_ass(style.accent)
    hook_mode = hook_mode if hook_mode in {"bold", "classic", "off"} else "bold"
    hook_size = 96 if hook_mode == "bold" else 66
    hook_outline = 18 if hook_mode == "bold" else 14
    hook_back = "&H66000000" if hook_mode == "bold" else "&H00000000"
    hook_color = cap.hook_color or accent
    outline_color = cap.back_color if cap.boxed else cap.outline_color
    outline = 12 if cap.boxed else cap.outline

    lines = [
        "[Script Info]",
        "ScriptType: v4.00+",
        "PlayResX: 1080",
        "PlayResY: 1920",
        "WrapStyle: 0",
        "ScaledBorderAndShadow: yes",
        "YCbCr Matrix: TV.709",
        "",
        "[V4+ Styles]",
        "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, "
        "Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, "
        "Alignment, MarginL, MarginR, MarginV, Encoding",
        f"Style: Cap,{cap.font},{cap.size},{cap.primary},{cap.primary},{outline_color},{cap.back_color},"
        f"{-1 if cap.bold else 0},0,0,0,100,100,1,0,{3 if cap.boxed else 1},{outline},{cap.shadow},2,60,60,0,1",
        f"Style: Hook,Anton,{hook_size},&H00FFFFFF,&H00FFFFFF,{hook_color},{hook_back},-1,0,0,0,100,100,0,0,3,{hook_outline},1,8,36,36,0,1",
        "",
        "[Events]",
        "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text",
    ]

    def t(seconds: float) -> float:
        return max(0.0, min(duration, seconds - start + offset))

    hook_text = (hook or title or "").strip()
    show_hook = hook_mode in {"bold", "classic"}
    if show_hook and hook_text:
        text = hook_text.upper() if cap.uppercase else hook_text
        text = _wrap(_ass_escape(text), 16 if hook_mode == "bold" else 22)
        hook_end = min(duration - 0.05, 3.0)
        if hook_end > 0.4:
            animation = r"\fs96\bord18\shad1\fscx84\fscy84\t(0,160,\fscx100\fscy100)\fad(100,180)" if hook_mode == "bold" else r"\fad(180,220)"
            lines.append(
                f"Dialogue: 1,{_ass_time(0.05)},{_ass_time(hook_end)},Hook,,0,0,0,,"
                f"{{\\an8\\pos(540,260){animation}}}{text}"
            )

    for group in _group_words(words, cap):
        if not group:
            continue
        group_start = t(group[0].start)
        group_end = t(group[-1].end)
        if group_end <= group_start:
            group_end = min(duration, group_start + 0.5)
        texts = [w.text.upper() if cap.uppercase else w.text for w in group]
        for index, word in enumerate(group):
            event_start = t(word.start) if index else group_start
            event_end = t(group[index + 1].start) if index + 1 < len(group) else group_end
            if event_end <= event_start:
                event_end = min(duration, event_start + 0.08)
            marked = (
                f"{' '.join(_ass_escape(x) for x in texts[:index])} "
                f"{{\\c{cap.highlight}\\bord{cap.outline + 1}}}{_ass_escape(texts[index])}{{\\r}} "
                f"{' '.join(_ass_escape(x) for x in texts[index + 1:])}"
            ).strip()
            fade = "\\fad(60,0)" if index == 0 else ("\\fad(0,70)" if index == len(group) - 1 else "")
            lines.append(
                f"Dialogue: 0,{_ass_time(event_start)},{_ass_time(event_end)},Cap,,0,0,0,,"
                f"{{\\pos(540,{cap.y})\\an2{fade}}}{marked}"
            )

    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path
