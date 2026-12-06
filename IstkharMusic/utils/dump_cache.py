"""Telegram Dump Channel + MongoDB media index cache to avoid re-downloading songs."""

import asyncio
import os
import re
import tempfile
from typing import Optional

import aiohttp
import config
from IstkharMusic import LOGGER, app
from IstkharMusic.core.mongo import mongodb

_collection = mongodb.media_dump
_UPLOADING = set()

_NOISE_RE = re.compile(
    r"(\(|\[)[^\)\]]*(official|video|audio|lyric|lyrics|hd|4k|full|song|mv|teaser|remix)[^\)\]]*(\)|\])",
    re.IGNORECASE,
)


def normalize_title(title: Optional[str]) -> str:
    """Normalize a track title for fuzzy cache matching."""
    if not title:
        return ""
    cleaned = _NOISE_RE.sub("", str(title))
    cleaned = cleaned.split("|", 1)[0]
    cleaned = re.sub(r"[^a-zA-Z0-9\s]", " ", cleaned)
    return re.sub(r"\s+", " ", cleaned).strip().lower()


def _dump_chat_id() -> int:
    return int(
        getattr(config, "DUMP_CHAT_ID", 0)
        or getattr(config, "DUMP_CHANNEL_ID", 0)
        or getattr(config, "LOGGER_ID", 0)
        or 0
    )


async def find_in_dump(
    yt_id: Optional[str] = None,
    jiosaavn_id: Optional[str] = None,
    spotify_id: Optional[str] = None,
    title: Optional[str] = None,
    media_type: str = "audio",
) -> Optional[dict]:
    """Look up an already-dumped media entry by platform ID or normalized title."""
    queries = []
    if yt_id:
        queries.append({"media_type": media_type, "yt_id": str(yt_id)})
    if jiosaavn_id:
        queries.append({"media_type": media_type, "jiosaavn_id": str(jiosaavn_id)})
    if spotify_id:
        queries.append({"media_type": media_type, "spotify_id": str(spotify_id)})
    title_norm = normalize_title(title)
    if title_norm and len(title_norm) >= 3:
        queries.append({"media_type": media_type, "title_norm": title_norm})

    for q in queries:
        try:
            doc = await _collection.find_one(q)
            if doc and doc.get("file_id"):
                return doc
        except Exception:
            pass
    return None


async def download_from_dump(doc: dict, dest_dir: str = "downloads") -> Optional[str]:
    """Download a cached track from Telegram Dump Channel."""
    os.makedirs(dest_dir, exist_ok=True)
    ext = doc.get("ext") or ("mp4" if doc.get("media_type") == "video" else "m4a")
    base_name = doc.get("yt_id") or doc.get("jiosaavn_id") or doc.get("spotify_id") or "cached"
    dest_path = os.path.join(dest_dir, f"{base_name}.{ext}")

    if os.path.exists(dest_path) and os.path.getsize(dest_path) > 50000:
        return dest_path

    file_id = doc.get("file_id")
    try:
        out = await app.download_media(file_id, file_name=dest_path)
        if out and os.path.exists(out) and os.path.getsize(out) > 50000:
            return out
    except Exception:
        pass

    # Fallback: fetch message from dump channel if file_id refreshed
    chat_id = doc.get("dump_chat_id")
    msg_id = doc.get("dump_message_id")
    if chat_id and msg_id:
        try:
            msg = await app.get_messages(int(chat_id), int(msg_id))
            out = await app.download_media(msg, file_name=dest_path)
            if out and os.path.exists(out) and os.path.getsize(out) > 50000:
                return out
        except Exception as ex:
            LOGGER(__name__).warning(f"Dump channel fetch failed: {ex}")
    return None


async def _download_thumb(thumb_url: Optional[str], yt_id: Optional[str]) -> Optional[str]:
    """Download a JPEG thumbnail for Telegram audio/video metadata."""
    urls = []
    if yt_id:
        urls.append(f"https://i.ytimg.com/vi/{yt_id}/hqdefault.jpg")
    if thumb_url and str(thumb_url).startswith(("http://", "https://")):
        urls.append(str(thumb_url))
    for url in urls:
        try:
            async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=10)) as session:
                async with session.get(url) as resp:
                    if resp.status == 200:
                        data = await resp.read()
                        if len(data) > 1000:
                            fd, path = tempfile.mkstemp(suffix=".jpg")
                            with os.fdopen(fd, "wb") as f:
                                f.write(data)
                            if url.endswith(".webp") or b"WEBP" in data[:16]:
                                from PIL import Image

                                with Image.open(path) as im:
                                    im.convert("RGB").save(path, "JPEG")
                            return path
        except Exception:
            continue
    return None
def _safe_dump_filename(title: str, ext: str) -> str:
    clean = re.sub(r'[\\/*?:"<>|\r\n]+', "", str(title or "Track")).strip()
    clean = re.sub(r"\s+", " ", clean)[:60].strip() or "Track"
    return f"{clean} [@Betabot_hub].{ext}"


async def upload_to_dump(
    file_path: str,
    media_type: str = "audio",
    title: Optional[str] = None,
    yt_id: Optional[str] = None,
    jiosaavn_id: Optional[str] = None,
    spotify_id: Optional[str] = None,
    duration: int = 0,
    artist: Optional[str] = None,
    thumb_url: Optional[str] = None,
) -> None:
    """Upload a newly downloaded track to the Dump Channel and index it in MongoDB."""
    chat_id = _dump_chat_id()
    if not chat_id or not file_path or not os.path.exists(file_path):
        return

    if not title or str(title).startswith(("http://", "https://")):
        title = yt_id or jiosaavn_id or "Mahi Music Track"

    cache_key = (media_type, yt_id or jiosaavn_id or spotify_id or file_path)
    if cache_key in _UPLOADING:
        return
    _UPLOADING.add(cache_key)

    thumb_path = None
    try:
        if await find_in_dump(
            yt_id=yt_id,
            jiosaavn_id=jiosaavn_id,
            spotify_id=spotify_id,
            media_type=media_type,
        ):
            return

        ext = os.path.splitext(file_path)[1].lstrip(".") or ("mp4" if media_type == "video" else "m4a")
        dl_name = _safe_dump_filename(title, ext)
        audio_title = f"{title} | @Betabot_hub"
        performer = f"{artist} | NotyAlex" if artist else "NotyAlex"
        thumb_path = await _download_thumb(thumb_url, yt_id)

        caption_lines = [f"🎵 <b>{title}</b>"]
        ids = []
        if yt_id:
            ids.append(f"YT: <code>{yt_id}</code>")
        if jiosaavn_id:
            ids.append(f"JioSaavn: <code>{jiosaavn_id}</code>")
        if spotify_id:
            ids.append(f"Spotify: <code>{spotify_id}</code>")
        if ids:
            caption_lines.append(" | ".join(ids))
        caption_lines.append("⚡ <b>@Betabot_hub</b>")
        caption = "\n".join(caption_lines)

        if media_type == "video":
            sent = await app.send_video(
                chat_id=chat_id,
                video=file_path,
                file_name=dl_name,
                duration=int(duration or 0),
                thumb=thumb_path,
                caption=caption,
                supports_streaming=True,
            )
            media_obj = getattr(sent, "video", None) or getattr(sent, "document", None)
        else:
            sent = await app.send_audio(
                chat_id=chat_id,
                audio=file_path,
                file_name=dl_name,
                title=audio_title,
                performer=performer,
                duration=int(duration or 0),
                thumb=thumb_path,
                caption=caption,
            )
            media_obj = (
                getattr(sent, "audio", None)
                or getattr(sent, "document", None)
                or getattr(sent, "voice", None)
            )

        file_id = getattr(media_obj, "file_id", None)
        if not file_id:
            return

        doc = {
            "media_type": media_type,
            "yt_id": str(yt_id) if yt_id else None,
            "jiosaavn_id": str(jiosaavn_id) if jiosaavn_id else None,
            "spotify_id": str(spotify_id) if spotify_id else None,
            "title": title,
            "title_norm": normalize_title(title),
            "duration": int(duration or 0),
            "artist": performer,
            "file_id": file_id,
            "ext": ext,
            "dump_chat_id": int(chat_id),
            "dump_message_id": int(sent.id),
        }
        filter_q = {"media_type": media_type}
        if yt_id:
            filter_q["yt_id"] = str(yt_id)
        elif jiosaavn_id:
            filter_q["jiosaavn_id"] = str(jiosaavn_id)
        elif spotify_id:
            filter_q["spotify_id"] = str(spotify_id)
        else:
            filter_q["title_norm"] = doc["title_norm"]

        await _collection.update_one(filter_q, {"$set": doc}, upsert=True)
        LOGGER(__name__).info(f"📦 Cached '{title}' to Dump Channel ({chat_id})")
    except Exception as ex:
        LOGGER(__name__).warning(f"Dump upload failed for '{title or yt_id}': {ex}")
    finally:
        _UPLOADING.discard(cache_key)
        if thumb_path and os.path.exists(thumb_path):
            try:
                os.remove(thumb_path)
            except Exception:
                pass


def schedule_dump_upload(
    file_path: str,
    media_type: str = "audio",
    title: Optional[str] = None,
    yt_id: Optional[str] = None,
    jiosaavn_id: Optional[str] = None,
    spotify_id: Optional[str] = None,
    duration: int = 0,
    artist: Optional[str] = None,
    thumb_url: Optional[str] = None,
) -> None:
    """Fire-and-forget background upload to Dump Channel."""
    try:
        asyncio.create_task(
            upload_to_dump(
                file_path=file_path,
                media_type=media_type,
                title=title,
                yt_id=yt_id,
                jiosaavn_id=jiosaavn_id,
                spotify_id=spotify_id,
                duration=duration,
                artist=artist,
                thumb_url=thumb_url,
            )
        )
    except Exception:
        pass
