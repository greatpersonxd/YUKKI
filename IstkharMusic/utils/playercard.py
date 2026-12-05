"""Now-playing single-colour Apple-Music style player card + 6-song queue collage.

    path = await make_player_card(videoid)
    qpath = await make_queue_collage(upcoming_tracks)
"""

import asyncio
import colorsys
import glob
import math
import os
import random
import re
import time
from io import BytesIO

import aiohttp
import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont, ImageOps

W, H, S = 1280, 720, 2
CW, CH = W * S, H * S

ASSETS = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "assets")
CACHE_DIR = "cache"
CARD_GLOB = os.path.join(CACHE_DIR, "sanskriti_*")
KEEP_FILES = 40
MAX_AGE = 2 * 3600
JPEG_QUALITY = 90

WHITE = (255, 255, 255, 255)
SOFT_WHITE = (232, 232, 238, 220)
MUTED_WHITE = (210, 210, 220, 175)


def P(v):
    return int(round(v * S))


def _font(name, size):
    for n in (name, "pc_inter_bold.otf", "pc_bold.ttf", "font2.ttf"):
        try:
            return ImageFont.truetype(os.path.join(ASSETS, n), int(round(size * S)))
        except Exception:
            continue
    return ImageFont.load_default()


def _safe_text(text):
    text = str(text or "").strip()
    if any(ord(c) > 0x024F for c in text):
        try:
            from unidecode import unidecode
            text = unidecode(text).strip()
        except Exception:
            text = "".join(c for c in text if ord(c) <= 0x024F).strip()
    return " ".join(text.split()) or "Unknown"


def _fit(draw, text, font, max_w):
    if draw.textlength(text, font=font) <= max_w * S:
        return text
    while text and draw.textlength(text + "...", font=font) > max_w * S:
        text = text[:-1]
    return text.rstrip() + "..."


def _secs(duration):
    try:
        return sum(int(x) * 60 ** i for i, x in enumerate(reversed(str(duration).split(":"))))
    except Exception:
        return 0


def _fmt(sec):
    sec = max(0, int(sec))
    h, m, s = sec // 3600, (sec % 3600) // 60, sec % 60
    return f"{h}:{m:02d}:{s:02d}" if h else f"{m}:{s:02d}"


def _bot_meta():
    try:
        from IstkharMusic import app
        uname = getattr(app, "username", None) or (app.me.username if getattr(app, "me", None) else None)
        handle = f"@{uname}" if uname else "@SanskritiMusicBot"
        return "SANSKRITI X MUSIC", handle
    except Exception:
        return "SANSKRITI X MUSIC", "@SanskritiMusicBot"


def _track(draw, xy, text, font, fill, spacing=0.0, anchor="l"):
    spacing_px = spacing * S
    widths = [draw.textlength(ch, font=font) for ch in text]
    total = sum(widths) + spacing_px * max(0, len(text) - 1)
    x, y = P(xy[0]), P(xy[1])
    if anchor == "m":
        x -= total / 2
    elif anchor == "r":
        x -= total
    for ch, w in zip(text, widths):
        draw.text((x, y), ch, font=font, fill=fill, anchor="ls")
        x += w + spacing_px


def _dominant_theme(thumb: Image.Image):
    """Extract one cohesive rich colour from album art -> (dark_bg, mid_bg, light_glow, accent_rgb)."""
    small = thumb.convert("RGB").resize((36, 36), Image.BILINEAR)
    arr = np.asarray(small, dtype=np.float32).reshape(-1, 3) / 255.0

    best_score = -1.0
    best_hsv = (0.58, 0.55, 0.45)  # fallback deep slate-blue
    for r, g, b in arr:
        h, s, v = colorsys.rgb_to_hsv(float(r), float(g), float(b))
        if v < 0.14 or v > 0.94:
            continue
        score = s * 1.4 + (0.5 - abs(v - 0.5)) * 0.6
        if score > best_score:
            best_score = score
            best_hsv = (h, s, v)

    h, s, _ = best_hsv
    s = max(0.32, min(0.76, s))

    def _hsv255(hv, sv, vv):
        rr, gg, bb = colorsys.hsv_to_rgb(hv, sv, vv)
        return (int(rr * 255), int(gg * 255), int(bb * 255))

    dark_bg = _hsv255(h, min(0.82, s * 1.05), 0.22)
    mid_bg = _hsv255(h, s, 0.38)
    light_glow = _hsv255(h, max(0.28, s * 0.85), 0.58)
    accent = _hsv255(h, min(0.85, s * 1.1), 0.85)
    return dark_bg, mid_bg, light_glow, accent


class Mask:
    def __init__(self, x0, y0, x1, y1, pad=22):
        self.bx, self.by = int(math.floor(x0 - pad)), int(math.floor(y0 - pad))
        self.w = max(1, int(math.ceil(x1 + pad)) - self.bx)
        self.h = max(1, int(math.ceil(y1 + pad)) - self.by)
        self.img = Image.new("L", (self.w * S, self.h * S), 0)
        self.d = ImageDraw.Draw(self.img)

    def _x(self, v): return (v - self.bx) * S
    def _y(self, v): return (v - self.by) * S

    def rrect(self, x0, y0, x1, y1, r, fill=255, outline=None, width=1):
        self.d.rounded_rectangle(
            (self._x(x0), self._y(y0), self._x(x1), self._y(y1)),
            radius=r * S, fill=fill, outline=outline, width=int(round(width * S)) if outline else 0,
        )

    def ellipse(self, cx, cy, r, fill=255, outline=None, width=1):
        self.d.ellipse(
            (self._x(cx - r), self._y(cy - r), self._x(cx + r), self._y(cy + r)),
            fill=fill, outline=outline, width=int(round(width * S)) if outline else 0,
        )

    def line(self, pts, width, fill=255):
        self.d.line([(self._x(x), self._y(y)) for x, y in pts], fill=fill, width=max(1, int(round(width * S))), joint="curve")

    def poly(self, pts, fill=255, round_r=0):
        spts = [(self._x(x), self._y(y)) for x, y in pts]
        self.d.polygon(spts, fill=fill)
        if round_r > 0:
            self.d.line(spts + [spts[0]], fill=fill, width=max(1, int(round(round_r * 2 * S))), joint="curve")

    def _alpha(self, opacity=1.0):
        return self.img if opacity >= 0.999 else self.img.point(lambda p: int(p * opacity))

    def paint(self, canvas, color, opacity=1.0):
        a = self._alpha(opacity)
        fill = Image.new("RGBA", self.img.size, color[:3] + (255,))
        fill.putalpha(a)
        canvas.alpha_composite(fill, (self.bx * S, self.by * S))

    def shadow(self, canvas, color=(8, 6, 10), blur=22, opacity=0.45, dy=14):
        a = self.img.filter(ImageFilter.GaussianBlur(blur * S))
        if opacity < 1.0:
            a = a.point(lambda p: int(p * opacity))
        layer = Image.new("RGBA", self.img.size, color[:3] + (255,))
        layer.putalpha(a)
        canvas.alpha_composite(layer, (self.bx * S, (self.by + dy) * S))


def _bg_single_colour(theme, seed):
    dark_bg, mid_bg, light_glow, _ = theme
    xx = np.linspace(0, W, W, dtype=np.float32)[None, :]
    yy = np.linspace(0, H, H, dtype=np.float32)[:, None]

    # Single-colour smooth velvet gradient
    t = np.clip((xx / W) * 0.55 + (yy / H) * 0.45, 0, 1)
    c0 = np.array(mid_bg, dtype=np.float32)
    c1 = np.array(dark_bg, dtype=np.float32)
    base = c0 * (1 - t[..., None]) + c1 * t[..., None]

    # Soft radial ambient highlight behind the album art (same hue)
    d2 = ((xx - 330) / 480) ** 2 + ((yy - 340) / 420) ** 2
    glow_a = np.clip(1.0 - d2, 0, 1) ** 2.0 * 0.55
    base += glow_a[..., None] * (np.array(light_glow, dtype=np.float32) - base)

    # Fine organic film/cotton grain (like reference)
    rng = np.random.default_rng(abs(hash(str(seed))) % (2**31))
    grain = rng.normal(0.0, 5.2, (H, W, 1)).astype(np.float32)
    base = np.clip(base + grain, 0, 255)

    return Image.fromarray(base.astype(np.uint8), "RGB").resize((CW, CH), Image.BICUBIC).convert("RGBA")


def _draw_left(base, thumb):
    ax0, ay0, ax1, ay1, ar = 96, 118, 568, 590, 28
    frame = Mask(ax0, ay0, ax1, ay1, pad=36)
    frame.rrect(ax0, ay0, ax1, ay1, ar)
    frame.shadow(base, color=(8, 6, 10), blur=26, opacity=0.52, dy=18)

    size = ax1 - ax0
    art = ImageOps.fit(thumb, (size * S, size * S), Image.LANCZOS, centering=(0.5, 0.5)).convert("RGBA")
    mask = Image.new("L", (size * S, size * S), 0)
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, size * S, size * S), radius=ar * S, fill=255)
    art.putalpha(mask)
    base.alpha_composite(art, (P(ax0), P(ay0)))

    # Subtle 1px crisp highlight border around album art
    d = ImageDraw.Draw(base, "RGBA")
    d.rounded_rectangle((P(ax0), P(ay0), P(ax1), P(ay1)), radius=P(ar), outline=(255, 255, 255, 42), width=P(1.4))


def _draw_right(base, thumb, theme, title, artist, duration, bot_name, bot_handle):
    dark_bg, _, _, accent = theme
    d = ImageDraw.Draw(base, "RGBA")

    f_pill = _font("pc_inter_semibold.otf", 11)
    f_title = _font("pc_inter_bold.otf", 34)
    f_artist = _font("pc_inter_medium.otf", 21)
    f_time = _font("pc_inter_medium.otf", 14)
    f_foot = _font("pc_inter_semibold.otf", 12)

    # Top subtle frosted pill: NOW PLAYING + @username
    np_pill = Mask(640, 174, 780, 202)
    np_pill.rrect(640, 174, 780, 202, 14)
    np_pill.paint(base, (255, 255, 255), opacity=0.14)
    d = ImageDraw.Draw(base, "RGBA")
    d.ellipse((P(654), P(184), P(662), P(192)), fill=WHITE)
    _track(d, (670, 192), "NOW PLAYING", f_pill, WHITE, spacing=1.2)

    uh = _fit(d, bot_handle, f_pill, 195)
    uw = sum(d.textlength(c, font=f_pill) for c in uh) / S + 0.8 * max(0, len(uh) - 1) + 28
    ux0, ux1 = 1178 - uw, 1178
    u_pill = Mask(ux0, 174, ux1, 202)
    u_pill.rrect(ux0, 174, ux1, 202, 14)
    u_pill.paint(base, (255, 255, 255), opacity=0.12)
    d = ImageDraw.Draw(base, "RGBA")
    _track(d, ((ux0 + ux1) / 2, 192), uh, f_pill, SOFT_WHITE, spacing=0.8, anchor="m")

    # Title + Artist
    t_txt = _fit(d, _safe_text(title), f_title, 535)
    a_txt = _fit(d, _safe_text(artist), f_artist, 510)
    d.text((P(640), P(264)), t_txt, font=f_title, fill=WHITE, anchor="ls")
    d.text((P(640), P(304)), f"- {a_txt}", font=f_artist, fill=SOFT_WHITE, anchor="ls")

    # Clean single-colour progress bar
    total = _secs(duration)
    played = max(3, min(total - 5, int(total * 0.34))) if total > 10 else 3
    bx0, bx1, byc = 640, 1178, 356
    tr = Mask(bx0, byc - 4, bx1, byc + 4)
    tr.rrect(bx0, byc - 3.5, bx1, byc + 3.5, 3.5)
    tr.paint(base, (255, 255, 255), opacity=0.25)

    frac = min(1.0, played / total) if total else 0.35
    fx = bx0 + max(18, (bx1 - bx0) * frac)
    fl = Mask(bx0, byc - 4, fx, byc + 4)
    fl.rrect(bx0, byc - 3.5, fx, byc + 3.5, 3.5)
    fl.paint(base, (255, 255, 255), opacity=0.96)

    d = ImageDraw.Draw(base, "RGBA")
    d.ellipse((P(fx - 7.5), P(byc - 7.5), P(fx + 7.5), P(byc + 7.5)), fill=WHITE)

    d.text((P(640), P(392)), _fmt(played), font=f_time, fill=SOFT_WHITE, anchor="ls")
    rem = _fmt(total) if total else "LIVE"
    d.text((P(1178), P(392)), rem, font=f_time, fill=SOFT_WHITE, anchor="rs")

    # Clean Apple-Music style transport controls
    cy = 468
    sh = Mask(648, cy - 18, 692, cy + 18)
    sh.line([(652, cy + 8), (662, cy + 8), (677, cy - 8), (684, cy - 8)], 2.6)
    sh.line([(652, cy - 8), (662, cy - 8), (677, cy + 8), (684, cy + 8)], 2.6)
    sh.poly([(683, cy - 13), (691, cy - 8), (683, cy - 3)])
    sh.poly([(683, cy + 3), (691, cy + 8), (683, cy + 13)])
    sh.paint(base, (255, 255, 255), opacity=0.92)

    pv = Mask(756, cy - 22, 810, cy + 22)
    pv.rrect(760, cy - 16, 766, cy + 16, 2.5)
    pv.poly([(804, cy - 15), (804, cy + 15), (770, cy)], round_r=2.5)
    pv.paint(base, (255, 255, 255), opacity=0.96)

    px, py, pr = 909, cy, 36
    pbtn = Mask(px - pr, py - pr, px + pr, py + pr)
    pbtn.ellipse(px, py, pr)
    pbtn.shadow(base, color=(8, 6, 10), blur=12, opacity=0.30, dy=6)
    pbtn.paint(base, (255, 255, 255), opacity=0.98)
    bars = Mask(px - 14, py - 16, px + 14, py + 16)
    bars.rrect(px - 9.5, py - 12, px - 3, py + 12, 2.2)
    bars.rrect(px + 3, py - 12, px + 9.5, py + 12, 2.2)
    bars.paint(base, dark_bg, opacity=1.0)

    nx = Mask(1008, cy - 22, 1062, cy + 22)
    nx.rrect(1052, cy - 16, 1058, cy + 16, 2.5)
    nx.poly([(1014, cy - 15), (1014, cy + 15), (1048, cy)], round_r=2.5)
    nx.paint(base, (255, 255, 255), opacity=0.96)

    rp = Mask(1126, cy - 18, 1170, cy + 18)
    rp.rrect(1130, cy - 10, 1162, cy + 10, 8, fill=0, outline=255, width=2.6)
    rp.poly([(1143, cy - 15), (1151, cy - 10), (1143, cy - 5)])
    rp.poly([(1148, cy + 5), (1140, cy + 10), (1148, cy + 15)])
    rp.paint(base, (255, 255, 255), opacity=0.92)

    # Subtle bottom branding bar
    d = ImageDraw.Draw(base, "RGBA")
    d.line([(P(640), P(550)), (P(1178), P(550))], fill=(255, 255, 255, 38), width=P(1.1))
    _track(d, (640, 582), f"{bot_name}  •  @FTMBOTZX", f_foot, MUTED_WHITE, spacing=2.0)


def render_card(thumb, title, artist, duration="0:00", bot_name="SANSKRITI X MUSIC", seed="0", bot_handle="@SanskritiMusicBot"):
    if thumb is None:
        thumb = Image.new("RGB", (640, 640), (70, 52, 68))
    theme = _dominant_theme(thumb)
    base = _bg_single_colour(theme, seed)
    _draw_left(base, thumb)
    _draw_right(base, thumb, theme, title, artist, duration, bot_name, bot_handle)
    return base.resize((W, H), Image.LANCZOS).convert("RGB")


# ---------------------------------------------------------------- 6-Song Queue Collage
async def make_queue_collage(tracks: list[dict], chat_id: int = 0) -> str | None:
    """Build a 3x2 numbered collage of up to 6 upcoming YouTube thumbnails."""
    items = [t for t in (tracks or [])[:6] if t.get("vidid")]
    if not items:
        return None

    os.makedirs(CACHE_DIR, exist_ok=True)
    sig = "_".join(str(t["vidid"]) for t in items)
    out = os.path.join(CACHE_DIR, f"sanskriti_q_{chat_id}_{abs(hash(sig)) % 10**8}.jpg")
    if os.path.exists(out):
        return out

    thumbs = await asyncio.gather(*[_fetch_yt_thumb(str(t["vidid"])) for t in items])

    def _build_grid():
        tw, th, gap, pad = 400, 225, 12, 16
        cols = 3
        rows = 2 if len(items) > 3 else 1
        gw = pad * 2 + cols * tw + (cols - 1) * gap
        gh = pad * 2 + rows * th + (rows - 1) * gap
        canvas = Image.new("RGBA", (gw, gh), (18, 18, 24, 255))
        f_num = _font("pc_inter_bold.otf", 11)

        for idx, img in enumerate(thumbs):
            r, c = divmod(idx, cols)
            x = pad + c * (tw + gap)
            y = pad + r * (th + gap)
            tile_src = img or Image.new("RGB", (tw, th), (40, 42, 54))
            tile = ImageOps.fit(tile_src, (tw, th), Image.LANCZOS).convert("RGBA")

            mask = Image.new("L", (tw, th), 0)
            ImageDraw.Draw(mask).rounded_rectangle((0, 0, tw, th), radius=14, fill=255)
            tile.putalpha(mask)
            canvas.alpha_composite(tile, (x, y))

            # Pink/Coral numbered badge (1..6) at top-left of each tile
            d = ImageDraw.Draw(canvas, "RGBA")
            bx, by, br = x + 28, y + 28, 18
            d.ellipse((bx - br, by - br, bx + br, by + br), fill=(242, 62, 152, 255), outline=(255, 255, 255, 220), width=2)
            num_txt = str(idx + 1)
            d.text((bx, by), num_txt, font=f_num, fill=(255, 255, 255, 255), anchor="mm")

        tmp = out + ".tmp"
        canvas.convert("RGB").save(tmp, "JPEG", quality=90, optimize=True)
        os.replace(tmp, out)

    loop = asyncio.get_running_loop()
    await loop.run_in_executor(None, _build_grid)
    return out


# ---------------------------------------------------------------- YouTube / iTunes fetch + cache
_NOISE_RE = re.compile(
    r"(\([^)]*\)|\[[^\]]*\]|\b(official|full|video|audio|lyrical|lyrics|song|hd|4k|8k|uhd|mv|music video|ft\.?|feat\.?)\b)",
    re.IGNORECASE,
)


def _clean_song_query(title: str) -> str:
    q = str(title or "").split("|", 1)[0]
    q = _NOISE_RE.sub(" ", q)
    q = re.sub(r"[:\-–—/]+", " ", q)
    return " ".join(q.split())[:80]


async def _fetch_square_poster(title: str):
    """Fetch clean 1:1 square album/song poster directly from iTunes (1000x1000, tight timeout)."""
    query = _clean_song_query(title)
    if not query or query.lower().startswith("unknown"):
        return None

    timeout = aiohttp.ClientTimeout(total=3.5)
    try:
        async with aiohttp.ClientSession(timeout=timeout) as s:
            async with s.get(
                "https://itunes.apple.com/search",
                params={"term": query, "entity": "song", "limit": 1},
            ) as resp:
                if resp.status == 200:
                    data = await resp.json(content_type=None)
                    results = data.get("results") or []
                    art = results[0].get("artworkUrl100") if results else None
                    if art:
                        async with s.get(art.replace("100x100bb", "1000x1000bb")) as img_resp:
                            if img_resp.status == 200:
                                return Image.open(BytesIO(await img_resp.read())).convert("RGB")
    except Exception:
        pass
    return None


def _strip_bars(img):
    w, h = img.size
    if abs(w / h - 4 / 3) < 0.05:
        nh = int(w * 9 / 16)
        top = (h - nh) // 2
        img = img.crop((0, top, w, top + nh))
    return img


async def _fetch_yt_thumb(vid: str):
    timeout = aiohttp.ClientTimeout(total=3.5)
    try:
        async with aiohttp.ClientSession(timeout=timeout) as s:
            for name in ("maxresdefault", "hqdefault"):
                async with s.get(f"https://i.ytimg.com/vi/{vid}/{name}.jpg") as resp:
                    if resp.status == 200:
                        return _strip_bars(Image.open(BytesIO(await resp.read())).convert("RGB"))
    except Exception:
        pass
    return None


async def _fetch(videoid):
    from youtubesearchpython.__future__ import VideosSearch
    import config

    vid = str(videoid)
    if "youtu.be/" in vid:
        vid = vid.split("youtu.be/", 1)[1].split("?", 1)[0]
    elif "v=" in vid:
        vid = vid.split("v=", 1)[1].split("&", 1)[0]

    title, artist, duration = "Unknown Title", "Unknown Artist", "0:00"

    if title == "Unknown Title" or title.startswith(("http://", "https://")):
        try:
            data = await VideosSearch(f"https://www.youtube.com/watch?v={vid}", limit=1).next()
            r = data["result"][0]
            cand = str(r.get("title") or "")
            if cand and not cand.startswith(("http://", "https://")):
                title = cand
            artist = str((r.get("channel") or {}).get("name") or artist)
            duration = str(r.get("duration") or duration)
        except Exception as e:
            print(f"[PLAYERCARD] info fetch failed: {e}")

    poster_img, yt_img = await asyncio.gather(
        _fetch_square_poster(title),
        _fetch_yt_thumb(vid),
    )
    thumb = poster_img or yt_img or Image.new("RGB", (640, 360), (70, 52, 68))
    return title, artist, duration, thumb


def prune_cache(keep=KEEP_FILES, max_age=MAX_AGE, protect=None):
    try:
        now = time.time()
        files = []
        for f in glob.glob(CARD_GLOB):
            try:
                files.append((os.path.getmtime(f), f))
            except OSError:
                pass
        files.sort(reverse=True)
        for i, (mt, f) in enumerate(files):
            if f == protect:
                continue
            if f.endswith(".png") or i >= keep or now - mt > max_age:
                try:
                    os.remove(f)
                except OSError:
                    pass
    except Exception:
        pass


async def make_player_card(videoid, user_id=None):
    os.makedirs(CACHE_DIR, exist_ok=True)
    out = os.path.join(CACHE_DIR, f"sanskriti_{videoid}.jpg")
    if os.path.exists(out):
        os.utime(out, None)
        return out
    try:
        title, artist, duration, thumb = await _fetch(videoid)
        bot_name, bot_handle = _bot_meta()
        loop = asyncio.get_running_loop()

        def _build():
            img = render_card(thumb, title, artist, duration, bot_name, seed=str(videoid), bot_handle=bot_handle)
            tmp = out + ".tmp"
            img.save(tmp, "JPEG", quality=JPEG_QUALITY, optimize=True, progressive=True, subsampling=0)
            os.replace(tmp, out)

        await loop.run_in_executor(None, _build)
        await loop.run_in_executor(None, prune_cache, KEEP_FILES, MAX_AGE, out)
        return out
    except Exception as e:
        print(f"[PLAYERCARD] render failed: {e}")
        return None
