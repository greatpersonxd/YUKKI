"""Queue command with 6-song YouTube thumbnail collage & interactive song buttons."""

import html
import os

from ftmgram import filters
from ftmgram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, Message

from IstkharMusic import app
from IstkharMusic.misc import db
from IstkharMusic.utils.database import get_cmode, is_active_chat
from IstkharMusic.utils.decorators.language import language
from IstkharMusic.utils.playercard import make_queue_collage
from config import BANNED_USERS, STREAM_IMG_URL


def _build_queue_view(chat_id: int, queue_list: list[dict]):
    now = queue_list[0]
    upcoming = queue_list[1:7]
    total_up = max(0, len(queue_list) - 1)

    now_title = html.escape(str(now.get("title") or "Unknown")[:48])
    now_dur = html.escape(str(now.get("dur") or "0:00"))
    now_by = html.escape(str(now.get("by") or "User"))

    caption = (
        f"🎶 <b>ɴᴏᴡ ᴘʟᴀʏɪɴɢ</b><br/>"
        f"<blockquote>"
        f"• <b>ᴛʀᴀᴄᴋ:</b> {now_title}<br/>"
        f"• <b>ᴅᴜʀᴀᴛɪᴏɴ:</b> <code>{now_dur}</code> | <b>ʙʏ:</b> {now_by}<br/>"
        f"• <b>ᴜᴘ ɴᴇxᴛ:</b> <code>{total_up}</code> song(s) in queue"
        f"</blockquote>"
    )

    rows = []
    for idx, track in enumerate(upcoming, 1):
        t_name = str(track.get("title") or "Unknown").strip()
        short = (t_name[:28] + "...") if len(t_name) > 28 else t_name
        dur = str(track.get("dur") or "0:00")
        rows.append([
            InlineKeyboardButton(
                f"{idx}. {short} • {dur}",
                callback_data=f"q_track:{chat_id}:{idx}",
            )
        ])

    if not upcoming:
        caption += "<br/><i>ɴᴏ ᴜᴘᴄᴏᴍɪɴɢ sᴏɴɢs ɪɴ ǫᴜᴇᴜᴇ.</i>"

    rows.append([
        InlineKeyboardButton("⏭ sᴋɪᴘ", callback_data=f"ADMIN Skip|{chat_id}"),
        InlineKeyboardButton("🔀 sʜᴜғғʟᴇ", callback_data=f"ADMIN Shuffle|{chat_id}"),
        InlineKeyboardButton("🔄 ʀᴇғʀᴇsʜ", callback_data=f"q_refresh:{chat_id}"),
    ])
    rows.append([InlineKeyboardButton("✖️ ᴄʟᴏsᴇ", callback_data="close")])
    return caption, upcoming, InlineKeyboardMarkup(rows)


@app.on_message(
    filters.command(["queue", "cqueue", "q"], prefixes=["/", "!", "#"])
    & filters.group
    & ~BANNED_USERS
)
@language
async def queue_cmd(client, message: Message, _):
    chat_id = message.chat.id
    if message.command[0].lower().startswith("c"):
        cmode = await get_cmode(chat_id)
        if not cmode:
            return await message.reply_text(_["cplay_4"])
        chat_id = cmode

    if not await is_active_chat(chat_id):
        return await message.reply_text(_["general_5"])

    queue_list = db.get(chat_id)
    if not queue_list:
        return await message.reply_text(_["queue_2"])

    caption, upcoming, kb = _build_queue_view(chat_id, queue_list)
    collage = await make_queue_collage(upcoming, chat_id)
    photo = collage or (STREAM_IMG_URL[0] if isinstance(STREAM_IMG_URL, list) else STREAM_IMG_URL)

    try:
        await client.send_photo(
            chat_id=message.chat.id,
            photo=photo,
            caption=caption,
            reply_markup=kb,
        )
    except Exception:
        await client.send_message(
            chat_id=message.chat.id,
            text=caption,
            reply_markup=kb,
            disable_web_page_preview=True,
        )


@app.on_callback_query(filters.regex(r"^q_track:(-?\d+):(\d+)$") & ~BANNED_USERS)
async def queue_track_cb(client, query: CallbackQuery):
    _, cid_s, idx_s = query.data.split(":", 2)
    chat_id, idx = int(cid_s), int(idx_s)
    queue_list = db.get(chat_id) or []
    if idx <= 0 or idx >= len(queue_list):
        return await query.answer("Track is no longer in queue.", show_alert=True)
    tr = queue_list[idx]
    title = str(tr.get("title") or "Unknown")[:80]
    dur = str(tr.get("dur") or "0:00")
    by = str(tr.get("by") or "User")
    await query.answer(f"#{idx}: {title}\nDuration: {dur} • By: {by}", show_alert=True)


@app.on_callback_query(filters.regex(r"^q_refresh:(-?\d+)$") & ~BANNED_USERS)
async def queue_refresh_cb(client, query: CallbackQuery):
    chat_id = int(query.data.split(":", 1)[1])
    queue_list = db.get(chat_id)
    if not queue_list:
        return await query.answer("Queue is empty now.", show_alert=True)
    caption, _, kb = _build_queue_view(chat_id, queue_list)
    try:
        await query.message.edit_caption(caption=caption, reply_markup=kb)
    except Exception:
        pass
    await query.answer("Queue refreshed!")
