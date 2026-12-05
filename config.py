import re
from os import getenv
from dotenv import load_dotenv
from ftmgram import filters

load_dotenv()

# Normalize values copied into deployment environment files.
import os as _os
for _k, _v in list(_os.environ.items()):
    if isinstance(_v, str) and _v != _v.strip():
        _os.environ[_k] = _v.strip()
    if _k.endswith("_IMG_URL") and isinstance(_v, str):
        _os.environ[_k] = _v.strip().strip("'\"").rstrip(":").strip("'\"")

API_ID = int(getenv("API_ID", "0"))
API_HASH = getenv("API_HASH")
BOT_TOKEN = getenv("BOT_TOKEN")
BOT_ID = getenv("BOT_ID")
OWNER_USERNAME = getenv("OWNER_USERNAME", "")
BOT_USERNAME = getenv("BOT_USERNAME", "")
BOT_NAME = getenv("BOT_NAME", "")
ASSUSERNAME = getenv("ASSUSERNAME", "")
BOT_LINK = getenv("BOT_LINK", "https://t.me/SanskritiMusicBot")
MONGO_DB_URI = getenv("MONGO_DB_URI")

# Only the two supported YouTube download APIs are configured.
RITESH_API_URL = getenv("RITESH_API_URL", "https://yt.riteshyt.in")
RITESH_API_KEY = getenv("RITESH_API_KEY", "")
SHRUTI_API_URL = getenv("SHRUTI_API_URL", "https://api.shrutibots.in")
SHRUTI_API_KEY = getenv("SHRUTI_API_KEY", "")

DURATION_LIMIT_MIN = int(getenv("DURATION_LIMIT", 17000))
LOGGER_ID = int(getenv("LOGGER_ID", "0"))
DUMP_CHANNEL_ID = int(getenv("DUMP_CHANNEL_ID", "-1003997479200") or -1003997479200)
ERROR_LOGGER_ID = int(getenv("ERROR_LOGGER_ID", "-1004392214389"))
LOGGER_2_ID = int(getenv("LOGGER_2_ID", "-1003255930328"))
OWNER_ID = int(getenv("OWNER_ID", "8418584090"))
SUDOERS = [8418584090, 8723235165]
HEROKU_APP_NAME = getenv("HEROKU_APP_NAME")
HEROKU_API_KEY = getenv("HEROKU_API_KEY")
UPSTREAM_REPO = getenv("UPSTREAM_REPO", "https://github.com/mehukonm/sansu")
UPSTREAM_BRANCH = getenv("UPSTREAM_BRANCH", "main")
GIT_TOKEN = getenv("GIT_TOKEN", "")
SUPPORT_CHANNEL = getenv("SUPPORT_CHANNEL", "https://t.me/Betabot_hub")
SUPPORT_CHAT = getenv("SUPPORT_CHAT", "https://t.me/Betabot_hub")
GITHUB = getenv("GITHUB", "https://github.com/mehukonm/sansu")
REPO_URL = getenv("REPO_URL", "")
BUTTON_ICONS = getenv("BUTTON_ICONS", "False").lower() in ("true", "1", "yes", "on")
FSUB_CHANNEL = getenv("FSUB_CHANNEL") or SUPPORT_CHANNEL
FSUB_GROUP = getenv("FSUB_GROUP") or SUPPORT_CHAT
AUTO_LEAVING_ASSISTANT = getenv("AUTO_LEAVING_ASSISTANT", "False")
AUTO_LEAVE_ASSISTANT_TIME = int(getenv("ASSISTANT_LEAVE_TIME", "9000"))
SONG_DOWNLOAD_DURATION = int(getenv("SONG_DOWNLOAD_DURATION", "9999999"))
SONG_DOWNLOAD_DURATION_LIMIT = int(getenv("SONG_DOWNLOAD_DURATION_LIMIT", "9999999"))
PLAYLIST_FETCH_LIMIT = int(getenv("PLAYLIST_FETCH_LIMIT", 25))
PLAYLIST_ID = -1003812209413
TG_AUDIO_FILESIZE_LIMIT = int(getenv("TG_AUDIO_FILESIZE_LIMIT", "5242880000"))
TG_VIDEO_FILESIZE_LIMIT = int(getenv("TG_VIDEO_FILESIZE_LIMIT", "5242880000"))

# Assistant sessions

def _clean_session(name):
    """Remove spaces/quotes from session strings and restore '=' padding."""
    val = "".join(str(getenv(name, "") or "").split()).strip("'\"")
    if val and val.lower() != "none":
        return val + "=" * (-len(val) % 4)
    return ""

STRING1 = _clean_session("STRING_SESSION")
STRING2 = _clean_session("STRING_SESSION2")
STRING3 = _clean_session("STRING_SESSION3")
STRING4 = _clean_session("STRING_SESSION4")

_POSES_DIR = "IstkharMusic/assets/poses"
_POSE_ORIGINAL = f"{_POSES_DIR}/pose_original.jpg"
_POSE_START = f"{_POSES_DIR}/pose_start.jpg"
_POSE_HELP = f"{_POSES_DIR}/pose_help.jpg"
_POSE_PING = f"{_POSES_DIR}/pose_ping.jpg"
_POSE_STREAM = f"{_POSES_DIR}/pose_stream.jpg"
_POSE_SUPPORT = f"{_POSES_DIR}/pose_support.jpg"
_POSE_ADMIN = f"{_POSES_DIR}/pose_admin.jpg"
_POSE_SOUNDCLOUD = f"{_POSES_DIR}/pose_soundcloud.jpg"
_POSE_PROMO = f"{_POSES_DIR}/pose_promo.jpg"
_POSE_WELCOME = f"{_POSES_DIR}/pose_welcome.jpg"
START_IMG_URL = getenv("START_IMG_URL", f"{_POSE_WELCOME} {_POSE_START} {_POSE_PROMO} {_POSE_STREAM}").split()
HELP_IMG_URL = getenv("HELP_IMG_URL", _POSE_HELP).split()
PING_IMG_URL = getenv("PING_IMG_URL", _POSE_PING).split()
PLAYLIST_IMG_URL = getenv("PLAYLIST_IMG_URL", f"{_POSE_STREAM} {_POSE_PROMO} {_POSE_WELCOME}").split()
STATS_IMG_URL = getenv("STATS_IMG_URL", _POSE_ADMIN)
TELEGRAM_AUDIO_URL = getenv("TELEGRAM_AUDIO_URL", _POSE_STREAM).split()
TELEGRAM_VIDEO_URL = getenv("TELEGRAM_VIDEO_URL", _POSE_STREAM).split()
STREAM_IMG_URL = getenv("STREAM_IMG_URL", _POSE_STREAM).split()
SOUNCLOUD_IMG_URL = getenv("SOUNCLOUD_IMG_URL", _POSE_SOUNDCLOUD).split()
YOUTUBE_IMG_URL = getenv("YOUTUBE_IMG_URL", _POSE_STREAM).split()
SPOTIFY_ARTIST_IMG_URL = getenv("SPOTIFY_ARTIST_IMG_URL", "IstkharMusic/assets/spotify.png").split()
SPOTIFY_ALBUM_IMG_URL = getenv("SPOTIFY_ALBUM_IMG_URL", "IstkharMusic/assets/spotify.png").split()
SPOTIFY_PLAYLIST_IMG_URL = getenv("SPOTIFY_PLAYLIST_IMG_URL", "IstkharMusic/assets/spotify.png").split()

BANNED_USERS = filters.user()
adminlist = {}
lyrical = {}
votemode = {}
autoclean = []
confirmer = {}

def time_to_seconds(time):
    return sum(int(x) * 60**i for i, x in enumerate(reversed(str(time).split(":"))))

DURATION_LIMIT = int(time_to_seconds(f"{DURATION_LIMIT_MIN}:00"))
if SUPPORT_CHANNEL and not re.match(r"(?:http|https)://", SUPPORT_CHANNEL):
    raise SystemExit("[ERROR] - SUPPORT_CHANNEL url must start with https://")
if SUPPORT_CHAT and not re.match(r"(?:http|https)://", SUPPORT_CHAT):
    raise SystemExit("[ERROR] - SUPPORT_CHAT url must start with https://")

CMBOT = ["💞", "🥂", "🔍", "🧪", "⚡️", "🔥", "🦋", "🎩", "🌈", "🍷", "🥃", "🥤", "🕊️", "💌", "🧨", "✨", "💥", "💯", "🌟", "❤️", "😍", "🥰", "😘", "😂", "🤣", "😱", "😡", "👏", "🙏", "🎉", "🎊", "🎶", "🎵", "🎧", "🎸", "🎹", "🥁", "🎺", "🎷", "💫", "🌙", "☀️", "❄️", "🌸", "🌺", "🌹", "🐍", "🐯", "🦁", "🐺", "🐉", "🦅", "🦄", "🐎"]
EFFECT_ID = [5046509860389126442, 5107584321108051014, 5104841245755180586, 5159385139981059251]
