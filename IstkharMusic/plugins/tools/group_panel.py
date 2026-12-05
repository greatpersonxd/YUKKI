"""Rose & GroupHelp style full group management + interactive no-command control panel."""

import asyncio
import html
import re
import time
from collections import defaultdict, deque

from ftmgram import enums, filters
from ftmgram.errors import RPCError
from ftmgram.types import (
    CallbackQuery,
    ChatPermissions,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    Message,
)

from IstkharMusic import app
from IstkharMusic.core.mongo import mongodb
from IstkharMusic.misc import SUDOERS
from IstkharMusic.plugins.tools.manage import (
    _is_privileged,
    _mention,
    _require_admin,
    _safe_delete,
    warns_db,
)
from config import BANNED_USERS, OWNER_ID

settings_db = mongodb.group_settings
notes_db = mongodb.group_notes
filters_db = mongodb.group_filters

DEFAULT_WELCOME = (
    "👋 <b>ᴡᴇʟᴄᴏᴍᴇ {mention} ᴛᴏ {chat}!</b>\n"
    "✨ ʏᴏᴜ ᴀʀᴇ ᴍᴇᴍʙᴇʀ <code>#{count}</code>. ᴇɴᴊᴏʏ ʏᴏᴜʀ sᴛᴀʏ!"
)
DEFAULT_GOODBYE = "👋 <b>{first}</b> ʟᴇғᴛ {chat}. sᴇᴇ ʏᴏᴜ sᴏᴏɴ!"

_BTN_URL_RE = re.compile(r"\[([^\[\]]+)\]\(buttonurl://(https?://[^\s)]+)\)")
_URL_RE = re.compile(r"(https?://\S+|t\.me/\S+|telegram\.me/\S+)", re.IGNORECASE)

# Interactive no-command input state: {(user_id): {"chat_id": int, "field": str, "panel_msg": Message}}
_PENDING_INPUT: dict[int, dict] = {}
# Flood tracker: {(chat_id, user_id): deque([timestamps])}
_FLOOD_TRACKER: dict[tuple[int, int], deque] = defaultdict(deque)
# Active tagall chats
_TAGALL_ACTIVE: set[int] = set()


async def get_group_cfg(chat_id: int) -> dict:
    doc = await settings_db.find_one({"chat_id": chat_id}) or {}
    return {
        "chat_id": chat_id,
        "welcome_enabled": doc.get("welcome_enabled", True),
        "welcome_text": doc.get("welcome_text", DEFAULT_WELCOME),
        "clean_welcome": doc.get("clean_welcome", False),
        "last_welcome_id": doc.get("last_welcome_id"),
        "goodbye_enabled": doc.get("goodbye_enabled", False),
        "goodbye_text": doc.get("goodbye_text", DEFAULT_GOODBYE),
        "rules": doc.get("rules", ""),
        "antilink": doc.get("antilink", False),
        "antiforward": doc.get("antiforward", False),
        "flood_limit": int(doc.get("flood_limit", 0) or 0),
        "flood_mode": doc.get("flood_mode", "mute"),
        "max_warns": int(doc.get("max_warns", 3) or 3),
        "warn_mode": doc.get("warn_mode", "ban"),
    }


async def _set_cfg(chat_id: int, **updates):
    await settings_db.update_one({"chat_id": chat_id}, {"$set": updates}, upsert=True)


async def _is_chat_admin(client, chat_id: int, user_id: int) -> bool:
    if user_id == OWNER_ID or user_id in SUDOERS:
        return True
    try:
        m = await client.get_chat_member(chat_id, user_id)
        return _is_privileged(user_id, m)
    except RPCError:
        return False


def _format_template(template: str, user, chat, count: int | str = "?") -> tuple[str, list[list[InlineKeyboardButton]]]:
    rows: list[list[InlineKeyboardButton]] = []

    def _collect_btn(match):
        label, url = match.group(1).strip(), match.group(2).strip()
        rows.append([InlineKeyboardButton(label, url=url)])
        return ""

    cleaned = _BTN_URL_RE.sub(_collect_btn, template or "")
    first = html.escape(getattr(user, "first_name", None) or "User")
    last = html.escape(getattr(user, "last_name", None) or "")
    fullname = f"{first} {last}".strip()
    username = f"@{user.username}" if getattr(user, "username", None) else _mention(user)
    chat_title = html.escape(getattr(chat, "title", None) or "Group")

    rendered = (
        cleaned.replace("{mention}", _mention(user))
        .replace("{first}", first)
        .replace("{fullname}", fullname)
        .replace("{username}", username)
        .replace("{id}", str(user.id))
        .replace("{chat}", chat_title)
        .replace("{count}", str(count))
        .strip()
    )
    return rendered or DEFAULT_WELCOME, rows


# ---------------------------------------------------------------------------
# Interactive Control Panel (Group + PM deep-link)
# ---------------------------------------------------------------------------
async def _panel_text_and_kb(client, chat_id: int, page: str = "main"):
    cfg = await get_group_cfg(chat_id)
    try:
        chat = await client.get_chat(chat_id)
        title = html.escape(chat.title or str(chat_id))
        perms = chat.permissions or ChatPermissions()
    except RPCError:
        title = f"Group {chat_id}"
        perms = ChatPermissions()

    notes_count = await notes_db.count_documents({"chat_id": chat_id})
    filters_count = await filters_db.count_documents({"chat_id": chat_id})

    def _onoff(val: bool) -> str:
        return "✅ ON" if val else "❌ OFF"

    if page == "welcome":
        text = (
            f"👋 <b>ᴡᴇʟᴄᴏᴍᴇ & ɢᴏᴏᴅʙʏᴇ — {title}</b><br/><br/>"
            f"<blockquote>"
            f"• <b>ᴡᴇʟᴄᴏᴍᴇ:</b> {_onoff(cfg['welcome_enabled'])}<br/>"
            f"• <b>ᴄʟᴇᴀɴ ᴡᴇʟᴄᴏᴍᴇ:</b> {_onoff(cfg['clean_welcome'])}<br/>"
            f"• <b>ɢᴏᴏᴅʙʏᴇ:</b> {_onoff(cfg['goodbye_enabled'])}"
            f"</blockquote><br/>"
            f"<i>ᴘʟᴀᴄᴇʜᴏʟᴅᴇʀs:</i> <code>{{mention}}</code>, <code>{{first}}</code>, "
            f"<code>{{chat}}</code>, <code>{{count}}</code><br/>"
            f"<i>ʙᴜᴛᴛᴏɴ:</i> <code>[Text](buttonurl://https://t.me/...)</code>"
        )
        kb = InlineKeyboardMarkup([
            [
                InlineKeyboardButton(f"👋 Welcome: {_onoff(cfg['welcome_enabled'])}", callback_data=f"gp:{chat_id}:tog_welcome"),
                InlineKeyboardButton(f"🧹 Clean: {_onoff(cfg['clean_welcome'])}", callback_data=f"gp:{chat_id}:tog_cleanw"),
            ],
            [
                InlineKeyboardButton(f"🚪 Goodbye: {_onoff(cfg['goodbye_enabled'])}", callback_data=f"gp:{chat_id}:tog_goodbye"),
                InlineKeyboardButton("👁️ Preview", callback_data=f"gp:{chat_id}:prev_welcome"),
            ],
            [
                InlineKeyboardButton("✏️ Edit Welcome", callback_data=f"gp:{chat_id}:edit_welcome"),
                InlineKeyboardButton("✏️ Edit Goodbye", callback_data=f"gp:{chat_id}:edit_goodbye"),
            ],
            [
                InlineKeyboardButton("♻️ Reset Welcome", callback_data=f"gp:{chat_id}:reset_welcome"),
                InlineKeyboardButton("⬅️ Back", callback_data=f"gp:{chat_id}:main"),
            ],
        ])
        return text, kb

    if page == "antispam":
        flood_lbl = f"{cfg['flood_limit']} msgs" if cfg["flood_limit"] > 0 else "OFF"
        media_locked = not bool(perms.can_send_media_messages)
        stickers_locked = not bool(perms.can_send_other_messages)
        links_locked = not bool(perms.can_add_web_page_previews)
        all_locked = not bool(perms.can_send_messages)

        text = (
            f"🛡️ <b>ᴀɴᴛɪ-sᴘᴀᴍ & ʟᴏᴄᴋs — {title}</b><br/><br/>"
            f"<blockquote>"
            f"• <b>ᴀɴᴛɪ-ʟɪɴᴋ:</b> {_onoff(cfg['antilink'])}<br/>"
            f"• <b>ᴀɴᴛɪ-ғᴏʀᴡᴀʀᴅ:</b> {_onoff(cfg['antiforward'])}<br/>"
            f"• <b>ᴀɴᴛɪ-ғʟᴏᴏᴅ:</b> <code>{flood_lbl}</code> (<code>{cfg['flood_mode']}</code>)<br/>"
            f"• <b>ʟᴏᴄᴋs:</b> Media {'🔒' if media_locked else '🔓'} | "
            f"Stickers {'🔒' if stickers_locked else '🔓'} | "
            f"Links {'🔒' if links_locked else '🔓'} | "
            f"All {'🔒' if all_locked else '🔓'}"
            f"</blockquote>"
        )
        kb = InlineKeyboardMarkup([
            [
                InlineKeyboardButton(f"🔗 Anti-Link: {_onoff(cfg['antilink'])}", callback_data=f"gp:{chat_id}:tog_antilink"),
                InlineKeyboardButton(f"↪️ Anti-Fwd: {_onoff(cfg['antiforward'])}", callback_data=f"gp:{chat_id}:tog_antifwd"),
            ],
            [
                InlineKeyboardButton(f"🌊 Flood: {flood_lbl}", callback_data=f"gp:{chat_id}:cyc_flood"),
                InlineKeyboardButton(f"⚡ Mode: {cfg['flood_mode'].upper()}", callback_data=f"gp:{chat_id}:cyc_floodmode"),
            ],
            [
                InlineKeyboardButton(f"{'🔒' if media_locked else '🔓'} Media", callback_data=f"gp:{chat_id}:lock_media"),
                InlineKeyboardButton(f"{'🔒' if stickers_locked else '🔓'} Stickers", callback_data=f"gp:{chat_id}:lock_stickers"),
            ],
            [
                InlineKeyboardButton(f"{'🔒' if links_locked else '🔓'} Previews", callback_data=f"gp:{chat_id}:lock_links"),
                InlineKeyboardButton(f"{'🔒' if all_locked else '🔓'} Chat All", callback_data=f"gp:{chat_id}:lock_all"),
            ],
            [InlineKeyboardButton("⬅️ Back", callback_data=f"gp:{chat_id}:main")],
        ])
        return text, kb

    if page == "rules":
        preview = html.escape(cfg["rules"][:400]) if cfg["rules"] else "<i>No rules set yet.</i>"
        text = f"📜 <b>ɢʀᴏᴜᴘ ʀᴜʟᴇs — {title}</b><br/><br/><blockquote>{preview}</blockquote>"
        kb = InlineKeyboardMarkup([
            [
                InlineKeyboardButton("✏️ Edit Rules", callback_data=f"gp:{chat_id}:edit_rules"),
                InlineKeyboardButton("🗑️ Clear Rules", callback_data=f"gp:{chat_id}:clear_rules"),
            ],
            [InlineKeyboardButton("⬅️ Back", callback_data=f"gp:{chat_id}:main")],
        ])
        return text, kb

    if page == "warns":
        text = (
            f"⚠️ <b>ᴡᴀʀɴ sᴇᴛᴛɪɴɢs — {title}</b><br/><br/>"
            f"<blockquote>"
            f"• <b>ᴍᴀx ᴡᴀʀɴs:</b> <code>{cfg['max_warns']}</code><br/>"
            f"• <b>ᴀᴄᴛɪᴏɴ ᴏɴ ᴍᴀx:</b> <code>{cfg['warn_mode'].upper()}</code>"
            f"</blockquote><br/>"
            f"<i>ᴜsᴇ <code>/warn</code>, <code>/unwarn</code>, <code>/warns</code> ɪɴ ɢʀᴏᴜᴘ.</i>"
        )
        kb = InlineKeyboardMarkup([
            [
                InlineKeyboardButton(f"🔢 Max Warns: {cfg['max_warns']}", callback_data=f"gp:{chat_id}:cyc_maxwarn"),
                InlineKeyboardButton(f"⚡ Action: {cfg['warn_mode'].upper()}", callback_data=f"gp:{chat_id}:cyc_warnmode"),
            ],
            [InlineKeyboardButton("⬅️ Back", callback_data=f"gp:{chat_id}:main")],
        ])
        return text, kb

    if page == "notes":
        notes = await notes_db.find({"chat_id": chat_id}).to_list(length=20)
        flts = await filters_db.find({"chat_id": chat_id}).to_list(length=20)
        n_list = ", ".join(f"<code>#{html.escape(n['name'])}</code>" for n in notes) or "<i>None</i>"
        f_list = ", ".join(f"<code>{html.escape(x['keyword'])}</code>" for x in flts) or "<i>None</i>"
        text = (
            f"📝 <b>ɴᴏᴛᴇs & ғɪʟᴛᴇʀs — {title}</b><br/><br/>"
            f"<blockquote>"
            f"• <b>ɴᴏᴛᴇs ({notes_count}):</b> {n_list}<br/>"
            f"• <b>ғɪʟᴛᴇʀs ({filters_count}):</b> {f_list}"
            f"</blockquote><br/>"
            f"<i>ᴀᴅᴅ ɴᴏᴛᴇ:</i> <code>/save name text</code><br/>"
            f"<i>ᴀᴅᴅ ғɪʟᴛᴇʀ:</i> <code>/filter word reply</code>"
        )
        rows = []
        for n in notes[:4]:
            rows.append([InlineKeyboardButton(f"🗑️ Note #{n['name']}", callback_data=f"gp:{chat_id}:delnote:{n['name'][:24]}")])
        for x in flts[:4]:
            rows.append([InlineKeyboardButton(f"🗑️ Filter {x['keyword']}", callback_data=f"gp:{chat_id}:delflt:{x['keyword'][:24]}")])
        rows.append([InlineKeyboardButton("⬅️ Back", callback_data=f"gp:{chat_id}:main")])
        return text, InlineKeyboardMarkup(rows)

    # Main dashboard
    flood_lbl = f"{cfg['flood_limit']}" if cfg["flood_limit"] > 0 else "OFF"
    text = (
        f"⚙️ <b>ɢʀᴏᴜᴘ ᴍᴀɴᴀɢᴇᴍᴇɴᴛ ᴘᴀɴᴇʟ</b><br/>"
        f"🏷️ <b>ᴄʜᴀᴛ:</b> {title} (<code>{chat_id}</code>)<br/><br/>"
        f"<blockquote>"
        f"• <b>ᴡᴇʟᴄᴏᴍᴇ:</b> {_onoff(cfg['welcome_enabled'])} | <b>ɢᴏᴏᴅʙʏᴇ:</b> {_onoff(cfg['goodbye_enabled'])}<br/>"
        f"• <b>ᴀɴᴛɪ-ʟɪɴᴋ:</b> {_onoff(cfg['antilink'])} | <b>ᴀɴᴛɪ-ғᴡᴅ:</b> {_onoff(cfg['antiforward'])}<br/>"
        f"• <b>ғʟᴏᴏᴅ:</b> <code>{flood_lbl}</code> | <b>ᴡᴀʀɴs:</b> <code>{cfg['max_warns']} ({cfg['warn_mode']})</code><br/>"
        f"• <b>ʀᴜʟᴇs:</b> {'✅ Set' if cfg['rules'] else '❌ Empty'} | "
        f"<b>ɴᴏᴛᴇs:</b> <code>{notes_count}</code> | <b>ғɪʟᴛᴇʀs:</b> <code>{filters_count}</code>"
        f"</blockquote>"
    )
    kb = InlineKeyboardMarkup([
        [
            InlineKeyboardButton("👋 Welcome / Bye", callback_data=f"gp:{chat_id}:welcome"),
            InlineKeyboardButton("🛡️ Anti-Spam & Locks", callback_data=f"gp:{chat_id}:antispam"),
        ],
        [
            InlineKeyboardButton("📜 Rules", callback_data=f"gp:{chat_id}:rules"),
            InlineKeyboardButton("⚠️ Warn Settings", callback_data=f"gp:{chat_id}:warns"),
        ],
        [
            InlineKeyboardButton("📝 Notes & Filters", callback_data=f"gp:{chat_id}:notes"),
            InlineKeyboardButton("🔧 Open in PM", url=f"https://t.me/{app.username}?start=gm_{chat_id}"),
        ],
        [InlineKeyboardButton("✖️ Close", callback_data="close")],
    ])
    return text, kb


async def open_group_panel(client, chat_id: int, target_message: Message, edit: bool = False):
    text, kb = await _panel_text_and_kb(client, chat_id, "main")
    if edit:
        await target_message.edit_text(text, reply_markup=kb, disable_web_page_preview=True)
    else:
        await target_message.reply_text(text, reply_markup=kb, disable_web_page_preview=True)


@app.on_message(filters.command(["panel", "manage", "gsettings"], prefixes=["/", "!"]) & ~BANNED_USERS)
async def panel_cmd(client, message: Message):
    if message.chat.type in (enums.ChatType.GROUP, enums.ChatType.SUPERGROUP):
        if not await _require_admin(client, message):
            return
        return await open_group_panel(client, message.chat.id, message)

    # PM usage: /panel <chat_id>
    if len(message.command) > 1 and message.command[1].lstrip("-").isdigit():
        cid = int(message.command[1])
        if not message.from_user or not await _is_chat_admin(client, cid, message.from_user.id):
            return await message.reply_text("❖ ʏᴏᴜ ᴀʀᴇ ɴᴏᴛ ᴀɴ ᴀᴅᴍɪɴ ɪɴ ᴛʜᴀᴛ ɢʀᴏᴜᴘ.")
        return await open_group_panel(client, cid, message)

    await message.reply_text(
        "⚙️ <b>ɢʀᴏᴜᴘ ᴍᴀɴᴀɢᴇᴍᴇɴᴛ ᴘᴀɴᴇʟ</b>\n\n"
        "• Use <code>/panel</code> inside your group, OR tap <b>🔧 Open in PM</b> inside any group's <code>/panel</code> or <code>/settings</code>!"
    )


@app.on_callback_query(filters.regex(r"^open_gm_panel$") & ~BANNED_USERS)
async def open_gm_panel_cb(client, query: CallbackQuery):
    if not query.from_user or not query.message:
        return
    chat_id = query.message.chat.id
    if not await _is_chat_admin(client, chat_id, query.from_user.id):
        return await query.answer("Only group admins can open the Group Panel!", show_alert=True)
    await query.answer()
    await open_group_panel(client, chat_id, query.message, edit=True)


@app.on_callback_query(filters.regex(r"^gp:(-?\d+):(.+)$") & ~BANNED_USERS)
async def group_panel_cb(client, query: CallbackQuery):
    if not query.from_user or not query.message:
        return
    parts = query.data.split(":", 3)
    chat_id = int(parts[1])
    action = parts[2]
    arg = parts[3] if len(parts) > 3 else ""

    if not await _is_chat_admin(client, chat_id, query.from_user.id):
        return await query.answer("Only group admins can customize this!", show_alert=True)

    cfg = await get_group_cfg(chat_id)
    next_page = "main"

    if action in ("main", "welcome", "antispam", "rules", "warns", "notes"):
        next_page = action
    elif action == "tog_welcome":
        await _set_cfg(chat_id, welcome_enabled=not cfg["welcome_enabled"])
        next_page = "welcome"
    elif action == "tog_cleanw":
        await _set_cfg(chat_id, clean_welcome=not cfg["clean_welcome"])
        next_page = "welcome"
    elif action == "tog_goodbye":
        await _set_cfg(chat_id, goodbye_enabled=not cfg["goodbye_enabled"])
        next_page = "welcome"
    elif action == "reset_welcome":
        await _set_cfg(chat_id, welcome_text=DEFAULT_WELCOME, goodbye_text=DEFAULT_GOODBYE)
        await query.answer("Welcome & Goodbye reset!", show_alert=True)
        next_page = "welcome"
    elif action == "prev_welcome":
        rendered, btn_rows = _format_template(cfg["welcome_text"], query.from_user, query.message.chat, "99")
        if cfg["rules"]:
            btn_rows.append([InlineKeyboardButton("📜 Rules", callback_data=f"gp_showrules:{chat_id}")])
        await query.message.reply_text(
            rendered,
            reply_markup=InlineKeyboardMarkup(btn_rows) if btn_rows else None,
            disable_web_page_preview=True,
        )
        return await query.answer("Preview sent!")
    elif action in ("edit_welcome", "edit_goodbye", "edit_rules"):
        _PENDING_INPUT[query.from_user.id] = {
            "chat_id": chat_id,
            "field": action,
            "panel_msg": query.message,
        }
        label = {"edit_welcome": "Welcome Message", "edit_goodbye": "Goodbye Message", "edit_rules": "Group Rules"}[action]
        kb = InlineKeyboardMarkup([[InlineKeyboardButton("❌ Cancel", callback_data=f"gp:{chat_id}:cancel_input")]])
        await query.message.edit_text(
            f"✏️ <b>sᴇɴᴅ ɴᴇᴡ {label} ɴᴏᴡ</b>\n\n"
            f"Just reply with your text in this chat (no command needed).\n"
            f"<i>Placeholders (welcome/bye):</i> <code>{{mention}}</code>, <code>{{first}}</code>, <code>{{chat}}</code>, <code>{{count}}</code>",
            reply_markup=kb,
        )
        return await query.answer()
    elif action == "cancel_input":
        _PENDING_INPUT.pop(query.from_user.id, None)
        next_page = "main"
    elif action == "clear_rules":
        await _set_cfg(chat_id, rules="")
        await query.answer("Rules cleared!", show_alert=True)
        next_page = "rules"
    elif action == "tog_antilink":
        await _set_cfg(chat_id, antilink=not cfg["antilink"])
        next_page = "antispam"
    elif action == "tog_antifwd":
        await _set_cfg(chat_id, antiforward=not cfg["antiforward"])
        next_page = "antispam"
    elif action == "cyc_flood":
        cycle = [0, 3, 5, 8, 10]
        cur = cfg["flood_limit"] if cfg["flood_limit"] in cycle else 0
        nxt = cycle[(cycle.index(cur) + 1) % len(cycle)]
        await _set_cfg(chat_id, flood_limit=nxt)
        next_page = "antispam"
    elif action == "cyc_floodmode":
        modes = ["mute", "ban", "kick"]
        cur = cfg["flood_mode"] if cfg["flood_mode"] in modes else "mute"
        await _set_cfg(chat_id, flood_mode=modes[(modes.index(cur) + 1) % len(modes)])
        next_page = "antispam"
    elif action.startswith("lock_"):
        kind = action.split("_", 1)[1]
        try:
            chat = await client.get_chat(chat_id)
            cur = chat.permissions or ChatPermissions()
            kwargs = {
                "can_send_messages": bool(cur.can_send_messages),
                "can_send_media_messages": bool(cur.can_send_media_messages),
                "can_send_other_messages": bool(cur.can_send_other_messages),
                "can_add_web_page_previews": bool(cur.can_add_web_page_previews),
                "can_send_polls": bool(cur.can_send_polls),
                "can_change_info": bool(cur.can_change_info),
                "can_invite_users": bool(cur.can_invite_users),
                "can_pin_messages": bool(cur.can_pin_messages),
            }
            field_map = {
                "media": "can_send_media_messages",
                "stickers": "can_send_other_messages",
                "links": "can_add_web_page_previews",
                "all": "can_send_messages",
            }
            if kind in field_map:
                kwargs[field_map[kind]] = not kwargs[field_map[kind]]
                await client.set_chat_permissions(chat_id, ChatPermissions(**kwargs))
        except RPCError as exc:
            return await query.answer(f"Failed: {exc}", show_alert=True)
        next_page = "antispam"
    elif action == "cyc_maxwarn":
        opts = [2, 3, 5, 7]
        cur = cfg["max_warns"] if cfg["max_warns"] in opts else 3
        await _set_cfg(chat_id, max_warns=opts[(opts.index(cur) + 1) % len(opts)])
        next_page = "warns"
    elif action == "cyc_warnmode":
        modes = ["ban", "mute", "kick"]
        cur = cfg["warn_mode"] if cfg["warn_mode"] in modes else "ban"
        await _set_cfg(chat_id, warn_mode=modes[(modes.index(cur) + 1) % len(modes)])
        next_page = "warns"
    elif action == "delnote" and arg:
        await notes_db.delete_one({"chat_id": chat_id, "name": arg})
        next_page = "notes"
    elif action == "delflt" and arg:
        await filters_db.delete_one({"chat_id": chat_id, "keyword": arg})
        next_page = "notes"
    elif action == "open_settings":
        next_page = "main"

    text, kb = await _panel_text_and_kb(client, chat_id, next_page)
    try:
        await query.message.edit_text(text, reply_markup=kb, disable_web_page_preview=True)
    except RPCError:
        pass
    await query.answer()


@app.on_callback_query(filters.regex(r"^gp_showrules:(-?\d+)$") & ~BANNED_USERS)
async def show_rules_cb(client, query: CallbackQuery):
    chat_id = int(query.data.split(":", 1)[1])
    cfg = await get_group_cfg(chat_id)
    if not cfg["rules"]:
        return await query.answer("No rules set for this group.", show_alert=True)
    await query.answer()
    await query.message.reply_text(f"📜 <b>ɢʀᴏᴜᴘ ʀᴜʟᴇs:</b>\n\n{html.escape(cfg['rules'])}")


# ---------------------------------------------------------------------------
# Welcome / Goodbye Commands & Listeners
# ---------------------------------------------------------------------------
@app.on_message(filters.command(["welcome", "goodbye", "cleanwelcome"], prefixes=["/", "!"]) & filters.group & ~BANNED_USERS)
async def toggle_welcome_cmd(client, message: Message):
    if not await _require_admin(client, message):
        return
    cmd = message.command[0].lower()
    arg = message.command[1].lower() if len(message.command) > 1 else ""
    if arg not in ("on", "off", "yes", "no"):
        return await message.reply_text(f"❖ ᴜsᴀɢᴇ: <code>/{cmd} on|off</code>")
    val = arg in ("on", "yes")
    field = {"welcome": "welcome_enabled", "goodbye": "goodbye_enabled", "cleanwelcome": "clean_welcome"}[cmd]
    await _set_cfg(message.chat.id, **{field: val})
    await message.reply_text(f"✅ <code>{cmd}</code> ɪs ɴᴏᴡ <b>{'ON' if val else 'OFF'}</b>.")


@app.on_message(filters.command(["setwelcome", "setgoodbye", "setrules"], prefixes=["/", "!"]) & filters.group & ~BANNED_USERS)
async def set_text_cfg_cmd(client, message: Message):
    if not await _require_admin(client, message):
        return
    cmd = message.command[0].lower()
    body = message.text.split(None, 1)[1].strip() if len(message.text.split(None, 1)) > 1 else ""
    if not body and message.reply_to_message:
        body = message.reply_to_message.text or message.reply_to_message.caption or ""
    if not body:
        return await message.reply_text(f"❖ ᴜsᴀɢᴇ: <code>/{cmd} &lt;text&gt;</code> (or reply to a message).")

    field = {"setwelcome": "welcome_text", "setgoodbye": "goodbye_text", "setrules": "rules"}[cmd]
    await _set_cfg(message.chat.id, **{field: body})
    await message.reply_text(f"✅ <b>{cmd[3:].title()}</b> ᴜᴘᴅᴀᴛᴇᴅ!")


@app.on_message(filters.command(["resetwelcome", "resetgoodbye", "clearrules"], prefixes=["/", "!"]) & filters.group & ~BANNED_USERS)
async def reset_text_cfg_cmd(client, message: Message):
    if not await _require_admin(client, message):
        return
    cmd = message.command[0].lower()
    if cmd == "resetwelcome":
        await _set_cfg(message.chat.id, welcome_text=DEFAULT_WELCOME)
        await message.reply_text("♻️ Welcome message reset to default.")
    elif cmd == "resetgoodbye":
        await _set_cfg(message.chat.id, goodbye_text=DEFAULT_GOODBYE)
        await message.reply_text("♻️ Goodbye message reset to default.")
    else:
        await _set_cfg(message.chat.id, rules="")
        await message.reply_text("🗑️ Group rules cleared.")


@app.on_message(filters.command(["rules"], prefixes=["/", "!"]) & filters.group & ~BANNED_USERS)
async def get_rules_cmd(client, message: Message):
    cfg = await get_group_cfg(message.chat.id)
    if not cfg["rules"]:
        return await message.reply_text("❖ No rules have been set in this group yet.")
    await message.reply_text(f"📜 <b>ɢʀᴏᴜᴘ ʀᴜʟᴇs:</b>\n\n{html.escape(cfg['rules'])}")


@app.on_message(filters.new_chat_members & filters.group, group=2)
async def welcome_members_listener(client, message: Message):
    cfg = await get_group_cfg(message.chat.id)
    if not cfg["welcome_enabled"]:
        return

    try:
        count = await client.get_chat_members_count(message.chat.id)
    except RPCError:
        count = "?"

    if cfg["clean_welcome"] and cfg.get("last_welcome_id"):
        try:
            await client.delete_messages(message.chat.id, cfg["last_welcome_id"])
        except RPCError:
            pass

    for member in message.new_chat_members:
        if member.id == app.id:
            continue
        rendered, btn_rows = _format_template(cfg["welcome_text"], member, message.chat, count)
        if cfg["rules"]:
            btn_rows.append([InlineKeyboardButton("📜 Rules", callback_data=f"gp_showrules:{message.chat.id}")])
        try:
            sent = await message.reply_text(
                rendered,
                reply_markup=InlineKeyboardMarkup(btn_rows) if btn_rows else None,
                disable_web_page_preview=True,
            )
            await _set_cfg(message.chat.id, last_welcome_id=sent.id)
        except RPCError:
            pass


@app.on_message(filters.left_chat_member & filters.group, group=2)
async def goodbye_member_listener(client, message: Message):
    cfg = await get_group_cfg(message.chat.id)
    if not cfg["goodbye_enabled"] or not message.left_chat_member:
        return
    if message.left_chat_member.id == app.id:
        return
    rendered, btn_rows = _format_template(cfg["goodbye_text"], message.left_chat_member, message.chat, "?")
    try:
        await message.reply_text(
            rendered,
            reply_markup=InlineKeyboardMarkup(btn_rows) if btn_rows else None,
            disable_web_page_preview=True,
        )
    except RPCError:
        pass


# ---------------------------------------------------------------------------
# Notes & Filters
# ---------------------------------------------------------------------------
@app.on_message(filters.command(["save"], prefixes=["/", "!"]) & filters.group & ~BANNED_USERS)
async def save_note_cmd(client, message: Message):
    if not await _require_admin(client, message):
        return
    if len(message.command) < 2:
        return await message.reply_text("❖ ᴜsᴀɢᴇ: <code>/save &lt;name&gt; &lt;text&gt;</code> (or reply to a message).")

    name = message.command[1].lower().lstrip("#")
    text = message.text.split(None, 2)[2].strip() if len(message.text.split(None, 2)) > 2 else ""
    if not text and message.reply_to_message:
        text = message.reply_to_message.text or message.reply_to_message.caption or ""
    if not text:
        return await message.reply_text("❖ ᴘʀᴏᴠɪᴅᴇ ɴᴏᴛᴇ ᴄᴏɴᴛᴇɴᴛ ᴏʀ ʀᴇᴘʟʏ ᴛᴏ ᴀ ᴍᴇssᴀɢᴇ.")

    await notes_db.update_one(
        {"chat_id": message.chat.id, "name": name},
        {"$set": {"text": text}},
        upsert=True,
    )
    await message.reply_text(f"📝 Saved note <code>#{html.escape(name)}</code>.")


@app.on_message(filters.command(["clear"], prefixes=["/", "!"]) & filters.group & ~BANNED_USERS)
async def clear_note_cmd(client, message: Message):
    if not await _require_admin(client, message):
        return
    if len(message.command) < 2:
        return await message.reply_text("❖ ᴜsᴀɢᴇ: <code>/clear &lt;note_name&gt;</code>")
    name = message.command[1].lower().lstrip("#")
    res = await notes_db.delete_one({"chat_id": message.chat.id, "name": name})
    if res.deleted_count:
        await message.reply_text(f"🗑️ Deleted note <code>#{html.escape(name)}</code>.")
    else:
        await message.reply_text(f"❖ Note <code>#{html.escape(name)}</code> not found.")


@app.on_message(filters.command(["notes"], prefixes=["/", "!"]) & filters.group & ~BANNED_USERS)
async def list_notes_cmd(client, message: Message):
    docs = await notes_db.find({"chat_id": message.chat.id}).to_list(length=50)
    if not docs:
        return await message.reply_text("❖ No notes saved in this group.")
    items = "\n".join(f"• <code>#{html.escape(d['name'])}</code>" for d in docs)
    await message.reply_text(f"📝 <b>ɢʀᴏᴜᴘ ɴᴏᴛᴇs</b>\n\n{items}\n\n<i>Send <code>#name</code> or <code>/get name</code> to view.</i>")


@app.on_message(filters.command(["get"], prefixes=["/", "!"]) & filters.group & ~BANNED_USERS)
async def get_note_cmd(client, message: Message):
    if len(message.command) < 2:
        return
    name = message.command[1].lower().lstrip("#")
    doc = await notes_db.find_one({"chat_id": message.chat.id, "name": name})
    if doc:
        await message.reply_text(doc["text"], disable_web_page_preview=True)


@app.on_message(filters.command(["filter"], prefixes=["/", "!"]) & filters.group & ~BANNED_USERS)
async def add_filter_cmd(client, message: Message):
    if not await _require_admin(client, message):
        return
    if len(message.command) < 2:
        return await message.reply_text("❖ ᴜsᴀɢᴇ: <code>/filter &lt;keyword&gt; &lt;reply&gt;</code>")
    kw = message.command[1].lower()
    reply_text = message.text.split(None, 2)[2].strip() if len(message.text.split(None, 2)) > 2 else ""
    if not reply_text and message.reply_to_message:
        reply_text = message.reply_to_message.text or message.reply_to_message.caption or ""
    if not reply_text:
        return await message.reply_text("❖ ᴘʀᴏᴠɪᴅᴇ ʀᴇᴘʟʏ ᴛᴇxᴛ ᴏʀ ʀᴇᴘʟʏ ᴛᴏ ᴀ ᴍᴇssᴀɢᴇ.")
    await filters_db.update_one(
        {"chat_id": message.chat.id, "keyword": kw},
        {"$set": {"text": reply_text}},
        upsert=True,
    )
    await message.reply_text(f"⚡ Filter added for <code>{html.escape(kw)}</code>.")


@app.on_message(filters.command(["stop"], prefixes=["/", "!"]) & filters.group & ~BANNED_USERS)
async def stop_filter_cmd(client, message: Message):
    if not await _require_admin(client, message):
        return
    if len(message.command) < 2:
        return await message.reply_text("❖ ᴜsᴀɢᴇ: <code>/stop &lt;keyword&gt;</code>")
    kw = message.command[1].lower()
    res = await filters_db.delete_one({"chat_id": message.chat.id, "keyword": kw})
    if res.deleted_count:
        await message.reply_text(f"🗑️ Removed filter <code>{html.escape(kw)}</code>.")
    else:
        await message.reply_text(f"❖ Filter <code>{html.escape(kw)}</code> not found.")


@app.on_message(filters.command(["filters"], prefixes=["/", "!"]) & filters.group & ~BANNED_USERS)
async def list_filters_cmd(client, message: Message):
    docs = await filters_db.find({"chat_id": message.chat.id}).to_list(length=50)
    if not docs:
        return await message.reply_text("❖ No filters set in this group.")
    items = "\n".join(f"• <code>{html.escape(d['keyword'])}</code>" for d in docs)
    await message.reply_text(f"⚡ <b>ᴀᴄᴛɪᴠᴇ ғɪʟᴛᴇʀs</b>\n\n{items}")


# ---------------------------------------------------------------------------
# Anti-Flood / Anti-Link / Anti-Forward / TagAll / Report
# ---------------------------------------------------------------------------
@app.on_message(filters.command(["antilink", "antiforward"], prefixes=["/", "!"]) & filters.group & ~BANNED_USERS)
async def toggle_antispam_cmd(client, message: Message):
    if not await _require_admin(client, message):
        return
    cmd = message.command[0].lower()
    arg = message.command[1].lower() if len(message.command) > 1 else ""
    if arg not in ("on", "off"):
        return await message.reply_text(f"❖ ᴜsᴀɢᴇ: <code>/{cmd} on|off</code>")
    await _set_cfg(message.chat.id, **{cmd: arg == "on"})
    await message.reply_text(f"🛡️ <code>{cmd}</code> ɪs ɴᴏᴡ <b>{arg.upper()}</b>.")


@app.on_message(filters.command(["setflood", "setfloodmode"], prefixes=["/", "!"]) & filters.group & ~BANNED_USERS)
async def flood_cfg_cmd(client, message: Message):
    if not await _require_admin(client, message):
        return
    cmd = message.command[0].lower()
    arg = message.command[1].lower() if len(message.command) > 1 else ""
    if cmd == "setflood":
        if arg in ("off", "0", "no"):
            await _set_cfg(message.chat.id, flood_limit=0)
            return await message.reply_text("🌊 Anti-Flood disabled.")
        if not arg.isdigit() or int(arg) < 2:
            return await message.reply_text("❖ ᴜsᴀɢᴇ: <code>/setflood &lt;2-20|off&gt;</code>")
        await _set_cfg(message.chat.id, flood_limit=min(20, int(arg)))
        return await message.reply_text(f"🌊 Anti-Flood set to <code>{min(20, int(arg))}</code> msgs / 5s.")

    if arg not in ("mute", "ban", "kick"):
        return await message.reply_text("❖ ᴜsᴀɢᴇ: <code>/setfloodmode &lt;mute|ban|kick&gt;</code>")
    await _set_cfg(message.chat.id, flood_mode=arg)
    await message.reply_text(f"🌊 Flood mode set to <b>{arg.upper()}</b>.")


@app.on_message(filters.command(["tagall", "all"], prefixes=["/", "!"]) & filters.group & ~BANNED_USERS)
async def tagall_cmd(client, message: Message):
    if not await _require_admin(client, message):
        return
    if message.chat.id in _TAGALL_ACTIVE:
        return await message.reply_text("❖ Tagging is already running. Use <code>/canceltag</code>.")

    reason = message.text.split(None, 1)[1].strip() if len(message.text.split(None, 1)) > 1 else "📢 Attention everyone!"
    _TAGALL_ACTIVE.add(message.chat.id)
    try:
        batch = []
        async for m in client.get_chat_members(message.chat.id):
            if message.chat.id not in _TAGALL_ACTIVE:
                break
            if m.user.is_bot or m.user.is_deleted:
                continue
            batch.append(_mention(m.user))
            if len(batch) >= 5:
                await client.send_message(message.chat.id, f"{html.escape(reason)}\n\n{' • '.join(batch)}")
                batch.clear()
                await asyncio.sleep(1.5)
        if batch and message.chat.id in _TAGALL_ACTIVE:
            await client.send_message(message.chat.id, f"{html.escape(reason)}\n\n{' • '.join(batch)}")
    finally:
        _TAGALL_ACTIVE.discard(message.chat.id)


@app.on_message(filters.command(["canceltag"], prefixes=["/", "!"]) & filters.group & ~BANNED_USERS)
async def cancel_tagall_cmd(client, message: Message):
    if not await _require_admin(client, message):
        return
    _TAGALL_ACTIVE.discard(message.chat.id)
    await message.reply_text("🛑 TagAll stopped.")


@app.on_message(filters.command(["report"], prefixes=["/", "!"]) & filters.group & ~BANNED_USERS)
async def report_cmd(client, message: Message):
    if not message.reply_to_message:
        return await message.reply_text("❖ Reply to a message with <code>/report</code> to alert admins.")
    admins = []
    try:
        async for m in client.get_chat_members(message.chat.id, filter=enums.ChatMembersFilter.ADMINISTRATORS):
            if not m.user.is_bot:
                admins.append(f'<a href="tg://user?id={m.user.id}">\u200b</a>')
    except RPCError:
        pass
    await message.reply_to_message.reply_text(
        f"🚨 <b>ʀᴇᴘᴏʀᴛᴇᴅ ᴛᴏ ᴀᴅᴍɪɴs</b>{''.join(admins)}"
    )


# ---------------------------------------------------------------------------
# Passive Watcher: No-command input + Notes (#name) + Filters + Anti-Spam
# ---------------------------------------------------------------------------
@app.on_message((filters.text | filters.caption) & ~filters.bot, group=5)
async def group_automation_watcher(client, message: Message):
    if not message.from_user:
        return

    uid = message.from_user.id
    text = message.text or message.caption or ""

    # 1. Interactive no-command edit flow from /panel
    pending = _PENDING_INPUT.get(uid)
    if pending and text and not text.startswith("/"):
        _PENDING_INPUT.pop(uid, None)
        cid = pending["chat_id"]
        field_map = {"edit_welcome": "welcome_text", "edit_goodbye": "goodbye_text", "edit_rules": "rules"}
        db_field = field_map.get(pending["field"])
        if db_field:
            await _set_cfg(cid, **{db_field: text})
            await _safe_delete(message)
            try:
                page = "rules" if db_field == "rules" else "welcome"
                p_text, p_kb = await _panel_text_and_kb(client, cid, page)
                await pending["panel_msg"].edit_text(
                    f"✅ <b>Saved!</b>\n\n{p_text}",
                    reply_markup=p_kb,
                    disable_web_page_preview=True,
                )
            except RPCError:
                await client.send_message(message.chat.id, "✅ Updated!")
        return

    if message.chat.type not in (enums.ChatType.GROUP, enums.ChatType.SUPERGROUP):
        return

    is_admin = await _is_chat_admin(client, message.chat.id, uid)
    cfg = await get_group_cfg(message.chat.id)

    # 2. Anti-Forward / Anti-Link / Anti-Flood for non-admins
    if not is_admin:
        if cfg["antiforward"] and (message.forward_date or message.forward_from or message.forward_from_chat):
            await _safe_delete(message)
            return
        if cfg["antilink"] and _URL_RE.search(text):
            await _safe_delete(message)
            return
        if cfg["flood_limit"] >= 2:
            now = time.monotonic()
            dq = _FLOOD_TRACKER[(message.chat.id, uid)]
            dq.append(now)
            while dq and now - dq[0] > 5.0:
                dq.popleft()
            if len(dq) >= cfg["flood_limit"]:
                dq.clear()
                mode = cfg["flood_mode"]
                try:
                    if mode == "ban":
                        await client.ban_chat_member(message.chat.id, uid)
                    elif mode == "kick":
                        await client.ban_chat_member(message.chat.id, uid)
                        await client.unban_chat_member(message.chat.id, uid)
                    else:
                        await client.restrict_chat_member(message.chat.id, uid, ChatPermissions(can_send_messages=False))
                    await message.reply_text(f"🌊 {_mention(message.from_user)} <b>{mode}d</b> for flooding.")
                except RPCError:
                    pass
                return

    # 3. #note lookup
    if text.startswith("#") and len(text) > 1:
        note_name = text[1:].split()[0].lower()
        doc = await notes_db.find_one({"chat_id": message.chat.id, "name": note_name})
        if doc:
            await message.reply_text(doc["text"], disable_web_page_preview=True)
            return

    # 4. Word filters
    if text and not text.startswith("/"):
        flts = await filters_db.find({"chat_id": message.chat.id}).to_list(length=50)
        lowered = text.lower()
        for f in flts:
            kw = f.get("keyword", "")
            if kw and re.search(rf"(?<!\w){re.escape(kw)}(?!\w)", lowered):
                await message.reply_text(f["text"], disable_web_page_preview=True)
                break
