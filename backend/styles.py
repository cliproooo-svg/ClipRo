"""Editing styles: caption look + video grade, all rendered with FFmpeg/libass.

Each style is deliberately cheap to render (no vignette/unsharp: they halve
throughput on a laptop CPU) so a clip of 60 s finishes in a few seconds.
"""
from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True)
class CaptionStyle:
    font: str
    size: int
    bold: bool = True
    uppercase: bool = True
    primary: str = "&H00FFFFFF"      # ASS AABBGGRR
    highlight: str = "&H0000FFFF"    # ASS BBGGRR (yellow)
    outline_color: str = "&H00000000"
    back_color: str = "&H00000000"
    outline: int = 6
    shadow: int = 2
    boxed: bool = False
    y: int = 1250
    max_words: int = 3
    max_chars: int = 18
    hook: bool = True
    hook_color: str = "&H0000FFFF"


@dataclass(frozen=True)
class Style:
    id: str
    name: str
    tagline: str
    badge: str
    accent: str
    accent2: str
    sample: str
    caption: CaptionStyle
    filters: tuple[str, ...] = ()
    # Slightly stronger grade for some styles, expressed as an FFmpeg eq filter.
    grade: str = "eq=contrast=1.05:saturation=1.1"


STYLES: dict[str, Style] = {
    "viral": Style(
        id="viral",
        name="Viral",
        tagline="Contrast puternic, cuvinte evidențiate, hook sus",
        badge="Cel mai popular",
        accent="#facc15",
        accent2="#22c55e",
        sample="ATUNCI AM ÎNȚELES TOT",
        caption=CaptionStyle(
            font="Anton", size=94, highlight="&H0015CCFA",
            y=1360, max_words=3, max_chars=18, hook=True, hook_color="&H0015CCFA",
        ),
        grade="eq=contrast=1.12:saturation=1.28:brightness=0.01",
    ),
    "hype": Style(
        id="hype",
        name="Hype",
        tagline="Literă mare, energie maximă, verde neon",
        badge="Pentru gaming & reaction",
        accent="#22e06b",
        accent2="#0ea5e9",
        sample="NU O SĂ CREZI ASTA",
        caption=CaptionStyle(
            font="Anton", size=104, highlight="&H006BE022",
            y=1340, max_words=3, max_chars=15, hook=True, hook_color="&H006BE022",
        ),
        grade="eq=contrast=1.16:saturation=1.35:brightness=0.02",
    ),
    "clean": Style(
        id="clean",
        name="Clean",
        tagline="Elegant, lizibil, fără aglomerație",
        badge="Business & educație",
        accent="#38bdf8",
        accent2="#818cf8",
        sample="Ideea care schimbă tot",
        caption=CaptionStyle(
            font="Roboto", size=82, uppercase=False, highlight="&H00F8BD38",
            y=1390, max_words=4, max_chars=24, hook=False, outline=5, shadow=2,
        ),
        grade="eq=contrast=1.04:saturation=1.06",
    ),
    "neon": Style(
        id="neon",
        name="Neon",
        tagline="Roz electric și vibe de noapte",
        badge="Lifestyle & muzică",
        accent="#f472b6",
        accent2="#8b5cf6",
        sample="SE ÎNTÂMPLĂ ACUM",
        caption=CaptionStyle(
            font="Roboto", size=92, highlight="&H00B672F4",
            y=1360, max_words=3, max_chars=17, hook=True, hook_color="&H00B672F4",
            outline=5, shadow=3,
        ),
        grade="eq=contrast=1.12:saturation=1.45:brightness=0.01,colorbalance=bs=0.08:rs=-0.02",
    ),
    "cinema": Style(
        id="cinema",
        name="Cinema",
        tagline="Teal & orange, aer de film",
        badge="Povești & documentar",
        accent="#f59e0b",
        accent2="#0ea5e9",
        sample="Povestea adevărată",
        caption=CaptionStyle(
            font="Roboto", size=76, uppercase=False, highlight="&H000BAEF5",
            y=1400, max_words=4, max_chars=26, hook=False, outline=4, shadow=3,
        ),
        grade="eq=contrast=1.1:saturation=0.96,colorbalance=rs=0.06:bs=-0.05:gh=0.02",
    ),
    "podcast": Style(
        id="podcast",
        name="Podcast",
        tagline="Text pe fundal negru, stil talk-show",
        badge="Interviuri & podcast",
        accent="#fb923c",
        accent2="#f43f5e",
        sample="Hai să vorbim serios",
        caption=CaptionStyle(
            font="Roboto", size=78, uppercase=False, highlight="&H003C92FB",
            y=1330, max_words=5, max_chars=30, hook=False, outline=0, shadow=0,
            boxed=True, back_color="&H99000000",
        ),
        grade="eq=contrast=1.06:saturation=1.08",
    ),
    "retro": Style(
        id="retro",
        name="Retro",
        tagline="Film cald, granulație de aparat vechi",
        badge="Nostalgie & storytime",
        accent="#ef4444",
        accent2="#f59e0b",
        sample="PE VREMEA ACEUA",
        caption=CaptionStyle(
            font="Anton", size=86, highlight="&H004444EF",
            y=1360, max_words=3, max_chars=18, hook=True, hook_color="&H004444EF",
            outline=5, shadow=3,
        ),
        grade="eq=contrast=1.06:saturation=0.86:brightness=0.01,colorbalance=rs=0.08:gs=0.02:bs=-0.06",
    ),
}

DEFAULT_STYLE = "viral"


def get(style_id: str | None) -> Style:
    return STYLES.get((style_id or "").lower(), STYLES[DEFAULT_STYLE])


def public() -> list[dict]:
    return [
        {
            "id": s.id,
            "name": s.name,
            "tagline": s.tagline,
            "badge": s.badge,
            "accent": s.accent,
            "accent2": s.accent2,
            "sample": s.sample,
            "uppercase": s.caption.uppercase,
        }
        for s in STYLES.values()
    ]
