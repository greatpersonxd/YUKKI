"""📻 Live Radio — non-stop station playback with a mood-style station grid.

/radio      -> station picker (group owner, admins & sudo only can pick)
/stopradio  -> stops the radio in this group

Jab ek station chuna jaata hai, bot us station ke mood ka ek random gaana
dhoondh ke voice chat me daal deta hai. Gaana khatam hote hi (queue khali
hote hi) radio_advance() khud agla gaana station se utha ke chala deta hai
— isliye /skip bhi radio ko normally aage badha deta hai (change_stream
hi call hota hai /skip se bhi).
"""

import asyncio
import random

from ftmgram import filters
from ftmgram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, Message

from IstkharMusic import YouTube, app
from IstkharMusic.core.call import IstkharMUSIC
from IstkharMusic.misc import db
from IstkharMusic.utils.database import get_lang, is_active_chat
from IstkharMusic.utils.decorators.admins import ActualAdminCB
from IstkharMusic.utils.decorators.language import language
from IstkharMusic.utils.playercard import make_player_card
from IstkharMusic.utils.stream.queue import put_queue
from config import BANNED_USERS
from strings import get_string

# chat_id -> station key (jab tak radio on hai)
RADIO_CHATS = {}

# key -> (emoji, label, [search queries is mood ke liye])
STATIONS = {
    "sad": ("😢", "SAD", ["sad hindi songs", "sad bollywood songs", "dard bhare gaane"]),
    "romantic": ("🌹", "ROMANTIC", ["romantic hindi songs", "love bollywood songs"]),
    "love": ("❤️", "LOVE", ["love songs hindi", "hindi romantic ballad"]),
    "party": ("🎉", "PARTY", ["party songs hindi", "bollywood dance songs"]),
    "bhakti": ("🙏", "BHAKTI", ["bhakti songs hindi", "devotional songs hindi"]),
    "bhojpuri": ("🎤", "BHOJPURI", ["bhojpuri hit songs", "bhojpuri dance songs"]),
    "sadabahar": ("📻", "SADABAHAR", ["old hindi evergreen songs", "purane sadabahar gaane"]),
    "haryanvi": ("🔥", "HARYANVI", ["haryanvi songs", "haryanvi dj songs"]),
    "harendra_nagar": ("🎙", "HARENDRA NAGAR", ["harendra nagar bhojpuri songs"]),
    "hiphop": ("🎧", "HIP HOP", ["hip hop songs hindi", "desi hip hop songs"]),
    "lofi": ("🎧", "LOFI", ["lofi hindi songs", "lofi chill songs"]),
}

# Mood-detector jaisa hi grid layout (screenshot wale UI jaisa)
_LAYOUT = [
    ["sad", "romantic"],
    ["love", "party"],
    ["bhakti", "bhojpuri"],
    ["sadabahar", "haryanvi"],
    ["harendra_nagar"],
    ["hiphop", "lofi"],
]


def _station_markup():
    rows = []
    for row in _LAYOUT:
        rows.append(
            [
                InlineKeyboardButton(
                    f"{STATIONS[key][0]} {STATIONS[key][1]}",
                    callback_data=f"radio_start:{key}",
                )
                for key in row
            ]
        )
    rows.append([InlineKeyboardButton("CLOSE", callback_data="radio_close")])
    return InlineKeyboardMarkup(rows)


@app.on_message(filters.command(["radio"], prefixes=["/", "!"]) & filters.group & ~BANNED_USERS)
@language()
async def radio_cmd(client, message: Message, _):
    text = (
        "📻 <b>RADIO</b>\n"
        "<i>Non-stop live radio, just like a real FM station.</i>\n\n"
        "<b>Aaj ka mood chuno, waise hi gaane milenge 🎭</b>"
    )
    await message.reply_text(text, reply_markup=_station_markup())


@app.on_message(filters.command(["stopradio"], prefixes=["/", "!"]) & filters.group & ~BANNED_USERS)
@language()
async def stopradio_cmd(client, message: Message, _):
    chat_id = message.chat.id
    if RADIO_CHATS.pop(chat_id, None):
        await message.reply_text("📻 <b>Radio stopped for this group.</b>")
    else:
        await message.reply_text("📻 Radio is not running here.")


@app.on_callback_query(filters.regex(r"^radio_start:"))
@ActualAdminCB
async def radio_pick(client, cb: CallbackQuery, _):
    key = cb.data.split(":", 1)[1]
    station = STATIONS.get(key)
    if not station:
        return await cb.answer("Unknown station", show_alert=True)

    chat_id = cb.message.chat.id
    RADIO_CHATS[chat_id] = key
    await cb.answer(f"Starting {station[1]} radio…")
    try:
        await cb.message.edit_text(f"📻 <b>{station[1]} radio starting…</b>")
    except Exception:
        pass

    ok = await radio_play_next(chat_id, chat_id)
    if not ok:
        RADIO_CHATS.pop(chat_id, None)
        try:
            await cb.message.edit_text(
                f"❌ <b>Couldn't start {station[1]} radio.</b> Try again or pick another station."
            )
        except Exception:
            pass


@app.on_callback_query(filters.regex(r"^radio_close$"))
async def radio_close(client, cb: CallbackQuery):
    try:
        await cb.message.delete()
    except Exception:
        await cb.answer()


def is_radio_active(chat_id) -> bool:
    return chat_id in RADIO_CHATS


async def radio_play_next(chat_id: int, original_chat_id: int) -> bool:
    """Station se ek random gaana dhoond ke voice chat me daal deta hai."""
    key = RADIO_CHATS.get(chat_id)
    station = STATIONS.get(key)
    if not station:
        return False

    query = random.choice(station[2])
    try:
        info, vidid = await YouTube.track(query)
    except Exception:
        info, vidid = None, None
    if not vidid or not info:
        return False

    try:
        file_path, direct = await YouTube.download(vidid, None, videoid=True)
    except Exception:
        return False
    if not file_path:
        return False

    title = str(info.get("title") or "Unknown").title()
    duration_min = info.get("duration_min") or "0:00"

    await put_queue(
        chat_id,
        original_chat_id,
        file_path if direct else f"vid_{vidid}",
        title,
        duration_min,
        f"📻 {station[1]} Radio",
        vidid,
        0,
        "audio",
        forceplay=True,
    )
    if db.get(chat_id):
        db[chat_id][-1]["client"] = app

    try:
        if not await is_active_chat(chat_id):
            await IstkharMUSIC.join_call(chat_id, original_chat_id, file_path, video=False)
        else:
            active = await IstkharMUSIC.get_active_clients(chat_id)
            assistant = active[0] if active else IstkharMUSIC.one
            await IstkharMUSIC._safe_change_stream(assistant, chat_id, file_path, video=False)
    except Exception:
        return False

    asyncio.create_task(_radio_now_playing(original_chat_id, vidid, title, duration_min, station[1]))
    return True


async def _radio_now_playing(original_chat_id, vidid, title, duration_min, station_name):
    """Thumbnail ke saath rich 'Now On Air' card bhejta hai (same play panel style)."""
    try:
        path = await make_player_card(vidid)
        caption = (
            "🎶 <b>Now On Air</b>\n"
            f"<blockquote>📻 <b>Station:</b> {station_name}\n"
            f"🎵 <b>Title:</b> {title}\n"
            f"⏱ <b>Duration:</b> {duration_min}</blockquote>"
        )
        if path:
            await app.send_photo(original_chat_id, photo=path, caption=caption)
        else:
            await app.send_message(original_chat_id, caption)
    except Exception:
        pass


async def radio_advance(chat_id: int, original_chat_id: int) -> bool:
    """IstkharMUSIC.change_stream se call hota hai jab queue khali ho jaaye.
    Radio on ho to agla gaana khud chala deta hai (station nahi rukta)."""
    if not is_radio_active(chat_id):
        return False
    return await radio_play_next(chat_id, original_chat_id)
