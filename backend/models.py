"""Request/response contracts."""
from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field


class CreateJob(BaseModel):
    url: str = Field(min_length=8, max_length=2048)
    style: str = Field(default="viral", max_length=40)
    clip_count: int = Field(default=5, ge=1, le=10)
    framing: Literal["smart", "blur"] = "smart"
    quality: Literal["rapid", "hd"] = "hd"
    captions: Literal["auto", "source", "whisper"] = "auto"
    sync_subtitles: bool = True


class UploadJobOptions(BaseModel):
    style: str = Field(default="viral", max_length=40)
    clip_count: int = Field(default=5, ge=1, le=10)
    framing: Literal["smart", "blur"] = "smart"
    quality: Literal["rapid", "hd"] = "hd"


class StyleInfo(BaseModel):
    id: str
    name: str
    tagline: str
    badge: str = ""
    accent: str
    accent2: str
    uppercase: bool
    sample: str


class ClipInfo(BaseModel):
    id: str
    index: int
    title: str = ""
    hook: str = ""
    description: str = ""
    tags: list[str] = []
    start: float = 0
    end: float = 0
    duration: float = 0
    score: float = 0
    file: str = ""
    thumb: str = ""
    caption: str = ""
    postiz: dict = {}
    hook_mode: Literal["bold", "classic", "off"] = "bold"


class PostizSettings(BaseModel):
    url: str = Field(default="", max_length=2048)
    api_key: str | None = Field(default=None, max_length=4096)


class PostizPublish(BaseModel):
    integration_id: str = Field(min_length=1, max_length=120)
    mode: Literal["draft", "schedule", "now"] = "draft"
    date: str | None = Field(default=None, max_length=64)
    caption: str = Field(default="", max_length=4000)
    title: str = Field(default="", max_length=150)
    privacy: Literal[
        "PUBLIC_TO_EVERYONE",
        "MUTUAL_FOLLOW_FRIENDS",
        "FOLLOWER_OF_CREATOR",
        "SELF_ONLY",
    ] = "PUBLIC_TO_EVERYONE"
    allow_comments: bool = True
    allow_duet: bool = False
    allow_stitch: bool = False
    made_with_ai: bool = False
    upload_only: bool = False


class ReRenderClip(BaseModel):
    style: str = Field(default="viral", max_length=40)
    framing: Literal["smart", "blur"] = "smart"
    quality: Literal["rapid", "hd"] = "hd"
    subtitle_offset: float = Field(default=0, ge=-10, le=10)
    hook: str | None = Field(default=None, max_length=60)
    hook_mode: Literal["bold", "classic", "off"] = "bold"


class JobInfo(BaseModel):
    id: str
    status: str
    stage: str
    message: str
    progress: float = 0
    created_at: float
    updated_at: float
    url: str = ""
    style: str = "viral"
    clip_count: int = 5
    framing: str = "smart"
    quality: str = "hd"
    title: str = ""
    duration: float = 0
    clip_total: int = 0
    clips: list[ClipInfo] = []
    warnings: list[str] = []
    logs: list[str] = []
    error: str = ""
