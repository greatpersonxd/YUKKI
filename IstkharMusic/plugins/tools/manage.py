"""Group management and moderation commands for SansKriti X Music."""

import html
import re
from datetime import datetime, timedelta, timezone

from ftmgram import enums, filters
from ftmgram.errors import ChatAdminRequired, RPCError, UserAdminInvalid
from ftmgram.types import (
    CallbackQuery,
    ChatPermissions,
    ChatPrivileges,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    Message,
)

from IstkharMusic import app
from IstkharMusic.core.mongo import mongodb
from IstkharMusic.misc import SUDOERS
from config import BANNED_USERS, OWNER_ID

warns_db = mongodb.group_warns
MAX_WARNS = 3

_DURATION_RE = re.compile(r"^(\d+)([smhdw])$", re.IGNORECASE)
_UNIT_SECONDS = {"s": 1, "m": 60, "h": 3600, "d": 86400, "w": 604800}

_LOCK_FIELDS = {
    "all": (
        "can_send_messages",
        "can_send_media_messages",
        "can_send_other_messages",
        "can_add_web_page_previews",
        "can_send_polls",
    ),
    "text": ("can_send_messages",),
    "media": ("can_send_media_messages",),
    "stickers": ("can_send_other_messages",),
    "gifs": ("can_send_other_messages",),
    "links": ("can_add_web_page_previews",),
    "polls": ("can_send_polls",),
    "invite": ("can_invite_users",),
    "pin": ("can_pin_messages",),
    "info": ("can_change_info",),
}


def _mention(user) -> str:
    name = html.escape(getattr(user, "first_name", None) or getattr(user, "title", None) or "User")
    return f'<a href="tg://user?id={user.id}">{name}</a>'


def _is_privileged(user_id: int, member) -> bool:
    if user_id == OWNER_ID or user_id in SUDOERS:
        return True
    return getattr(member, "status", None) in (
        enums.ChatMemberStatus.OWNER,
        enums.ChatMemberStatus.ADMINISTRATOR,
    )


async def _require_admin(
    client,
    message: Message,
    bot_perm: str | None = None,
    user_perm: str | None = None,
) -> bool:
    if message.chat.type not in (enums.ChatType.GROUP, enums.ChatType.SUPERGROUP):
        await message.reply_text("❖ ᴛʜɪs ᴄᴏᴍᴍᴀɴᴅ ᴏɴʟʏ ᴡᴏʀᴋs ɪɴ ɢʀᴏᴜᴘs.")
        return False

    if not message.from_user:
        await message.reply_text("❖ ᴄᴀɴɴᴏᴛ ᴠᴇʀɪғʏ ᴀɴᴏɴʏᴍᴏᴜs ᴀᴅᴍɪɴ ᴘᴇʀᴍɪssɪᴏɴs.")
        return False

    uid = message.from_user.id
    if uid != OWNER_ID and uid not in SUDOERS:
        try:
            member = await client.get_chat_member(message.chat.id, uid)
        except RPCError:
            await message.reply_text("❖ ғᴀɪʟᴇᴅ ᴛᴏ ᴠᴇʀɪғʏ ʏᴏᴜʀ ᴀᴅᴍɪɴ sᴛᴀᴛᴜs.")
            return False

        if not _is_privileged(uid, member):
            await message.reply_text("❖ ʏᴏᴜ ᴍᴜsᴛ ʙᴇ ᴀ ɢʀᴏᴜᴘ ᴀᴅᴍɪɴ ᴛᴏ ᴜsᴇ ᴛʜɪs.")
            return False

        if (
            user_perm
            and member.status != enums.ChatMemberStatus.OWNER
            and not getattr(member.privileges, user_perm, False)
        ):
            await message.reply_text(f"❖ ʏᴏᴜ ʟᴀᴄᴋ ᴛʜᴇ <code>{user_perm}</code> ʀɪɢʜᴛ.")
            return False

    if bot_perm:
        try:
            bot_member = await client.get_chat_member(message.chat.id, app.id)
        except RPCError:
            await message.reply_text("❖ ᴄᴏᴜʟᴅ ɴᴏᴛ ᴄʜᴇᴄᴋ ᴍʏ ᴀᴅᴍɪɴ ʀɪɢʜᴛs.")
            return False

        if bot_member.status != enums.ChatMemberStatus.ADMINISTRATOR or not getattr(
            bot_member.privileges, bot_perm, False
        ):
            await message.reply_text(f"❖ ɪ ɴᴇᴇᴅ ᴛʜᴇ <code>{bot_perm}</code> ᴀᴅᴍɪɴ ᴘᴇʀᴍɪssɪᴏɴ.")
            return False

    return True


async def _extract_target(client, message: Message):
    """Return (target_user, remaining_args_list) from reply or command arguments."""
    args = message.command[1:] if message.command and len(message.command) > 1 else []

    if message.reply_to_message and message.reply_to_message.from_user:
        return message.reply_to_message.from_user, args

    if not args:
        return None, []

    raw_target = args[0]
    try:
        ident = int(raw_target) if raw_target.lstrip("-").isdigit() else raw_target
        user = await client.get_users(ident)
        return user, args[1:]
    except Exception:
        return None, args


async def _guard_target(client, message: Message, target) -> bool:
    if not target:
        await message.reply_text("❖ ʀᴇᴘʟʏ ᴛᴏ ᴀ ᴜsᴇʀ ᴏʀ ᴘʀᴏᴠɪᴅᴇ ᴀ <code>@username</code> / <code>user_id</code>.")
        return False
    if target.id == app.id:
        await message.reply_text("❖ ɪ ᴄᴀɴɴᴏᴛ ᴘᴇʀғᴏʀᴍ ᴛʜɪs ᴀᴄᴛɪᴏɴ ᴏɴ ᴍʏsᴇʟғ.")
        return False
    if target.id == OWNER_ID or target.id in SUDOERS:
        await message.reply_text("❖ ᴛʜɪs ᴜsᴇʀ ɪs ᴘʀᴏᴛᴇᴄᴛᴇᴅ (sᴜᴅᴏ / ᴏᴡɴᴇʀ).")
        return False

    try:
        target_member = await client.get_chat_member(message.chat.id, target.id)
        if _is_privileged(target.id, target_member):
            await message.reply_text("❖ ɪ ᴄᴀɴɴᴏᴛ ᴍᴏᴅᴇʀᴀᴛᴇ ᴀɴᴏᴛʜᴇʀ ᴀᴅᴍɪɴ.")
            return False
    except RPCError:
        pass
    return True


def _parse_duration(token: str) -> tuple[datetime | None, str]:
    match = _DURATION_RE.match(token or "")
    if not match:
        return None, ""
    amount, unit = int(match.group(1)), match.group(2).lower()
    if amount <= 0:
        return None, ""
    delta = timedelta(seconds=amount * _UNIT_SECONDS[unit])
    return datetime.now(timezone.utc) + delta, f"{amount}{unit}"


async def _safe_delete(message: Message):
    try:
        await message.delete()
    except RPCError:
        pass


# ---------------------------------------------------------------------------
# Ban / Unban / Kick
# ---------------------------------------------------------------------------
@app.on_message(filters.command(["ban", "dban", "tban"], prefixes=["/", "!"]) & filters.group & ~BANNED_USERS)
async def ban_user_cmd(client, message: Message):
    if not await _require_admin(client, message, bot_perm="can_restrict_members", user_perm="can_restrict_members"):
        return

    cmd = message.command[0].lower()
    target, args = await _extract_target(client, message)
    if not await _guard_target(client, message, target):
        return

    until_date = None
    dur_label = "Permanent"
    if cmd == "tban":
        if not args:
            return await message.reply_text("❖ ᴜsᴀɢᴇ: <code>/tban &lt;10m|2h|1d&gt; [reason]</code>")
        until_date, dur_label = _parse_duration(args[0])
        if not until_date:
            return await message.reply_text("❖ ɪɴᴠᴀʟɪᴅ ᴅᴜʀᴀᴛɪᴏɴ. ᴜsᴇ <code>30s</code>, <code>10m</code>, <code>2h</code>, <code>1d</code>, <code>1w</code>.")
        args = args[1:]

    reason = " ".join(args) if args else "No reason provided"
    try:
        if until_date:
            await client.ban_chat_member(message.chat.id, target.id, until_date=until_date)
        else:
            await client.ban_chat_member(message.chat.id, target.id)
    except (ChatAdminRequired, UserAdminInvalid, RPCError) as exc:
        return await message.reply_text(f"❖ ғᴀɪʟᴇᴅ ᴛᴏ ʙᴀɴ: <code>{html.escape(str(exc))}</code>")

    if cmd == "dban" and message.reply_to_message:
        await _safe_delete(message.reply_to_message)

    kb = InlineKeyboardMarkup(
        [[InlineKeyboardButton("🔓 ᴜɴʙᴀɴ", callback_data=f"gm_unban:{target.id}")]]
    )
    await message.reply_text(
        f"🔨 <b>ʙᴀɴɴᴇᴅ</b>\n\n"
        f"• <b>ᴜsᴇʀ:</b> {_mention(target)} (<code>{target.id}</code>)\n"
        f"• <b>ᴅᴜʀᴀᴛɪᴏɴ:</b> <code>{dur_label}</code>\n"
        f"• <b>ʀᴇᴀsᴏɴ:</b> {html.escape(reason)}",
        reply_markup=kb,
    )


@app.on_message(filters.command(["unban"], prefixes=["/", "!"]) & filters.group & ~BANNED_USERS)
async def unban_user_cmd(client, message: Message):
    if not await _require_admin(client, message, bot_perm="can_restrict_members", user_perm="can_restrict_members"):
        return

    target, _ = await _extract_target(client, message)
    if not target:
        return await message.reply_text("❖ ʀᴇᴘʟʏ ᴛᴏ ᴀ ᴜsᴇʀ ᴏʀ ᴘʀᴏᴠɪᴅᴇ <code>@username</code> / <code>user_id</code>.")

    try:
        await client.unban_chat_member(message.chat.id, target.id)
    except RPCError as exc:
        return await message.reply_text(f"❖ ғᴀɪʟᴇᴅ ᴛᴏ ᴜɴʙᴀɴ: <code>{html.escape(str(exc))}</code>")

    await message.reply_text(f"🔓 <b>ᴜɴʙᴀɴɴᴇᴅ</b> {_mention(target)} (<code>{target.id}</code>).")


@app.on_message(filters.command(["kick", "dkick"], prefixes=["/", "!"]) & filters.group & ~BANNED_USERS)
async def kick_user_cmd(client, message: Message):
    if not await _require_admin(client, message, bot_perm="can_restrict_members", user_perm="can_restrict_members"):
        return

    cmd = message.command[0].lower()
    target, args = await _extract_target(client, message)
    if not await _guard_target(client, message, target):
        return

    reason = " ".join(args) if args else "No reason provided"
    try:
        await client.ban_chat_member(message.chat.id, target.id)
        await client.unban_chat_member(message.chat.id, target.id)
    except RPCError as exc:
        return await message.reply_text(f"❖ ғᴀɪʟᴇᴅ ᴛᴏ ᴋɪᴄᴋ: <code>{html.escape(str(exc))}</code>")

    if cmd == "dkick" and message.reply_to_message:
        await _safe_delete(message.reply_to_message)

    await message.reply_text(
        f"👢 <b>ᴋɪᴄᴋᴇᴅ</b> {_mention(target)} (<code>{target.id}</code>)\n"
        f"• <b>ʀᴇᴀsᴏɴ:</b> {html.escape(reason)}"
    )


@app.on_message(filters.command(["kickme"], prefixes=["/", "!"]) & filters.group & ~BANNED_USERS)
async def kickme_cmd(client, message: Message):
    if not message.from_user:
        return
    try:
        member = await client.get_chat_member(message.chat.id, message.from_user.id)
        if _is_privileged(message.from_user.id, member):
            return await message.reply_text("❖ ᴀᴅᴍɪɴs ᴄᴀɴɴᴏᴛ ᴋɪᴄᴋ ᴛʜᴇᴍsᴇʟᴠᴇs.")
        await client.ban_chat_member(message.chat.id, message.from_user.id)
        await client.unban_chat_member(message.chat.id, message.from_user.id)
        await message.reply_text(f"👋 {_mention(message.from_user)} ᴋɪᴄᴋᴇᴅ ᴛʜᴇᴍsᴇʟᴠᴇs ᴏᴜᴛ.")
    except RPCError as exc:
        await message.reply_text(f"❖ ᴄᴏᴜʟᴅ ɴᴏᴛ ᴋɪᴄᴋ: <code>{html.escape(str(exc))}</code>")


# ---------------------------------------------------------------------------
# Mute / Unmute
# ---------------------------------------------------------------------------
@app.on_message(filters.command(["mute", "tmute"], prefixes=["/", "!"]) & filters.group & ~BANNED_USERS)
async def mute_user_cmd(client, message: Message):
    if not await _require_admin(client, message, bot_perm="can_restrict_members", user_perm="can_restrict_members"):
        return

    cmd = message.command[0].lower()
    target, args = await _extract_target(client, message)
    if not await _guard_target(client, message, target):
        return

    until_date = None
    dur_label = "Indefinite"
    if cmd == "tmute":
        if not args:
            return await message.reply_text("❖ ᴜsᴀɢᴇ: <code>/tmute &lt;10m|2h|1d&gt; [reason]</code>")
        until_date, dur_label = _parse_duration(args[0])
        if not until_date:
            return await message.reply_text("❖ ɪɴᴠᴀʟɪᴅ ᴅᴜʀᴀᴛɪᴏɴ. ᴜsᴇ <code>30s</code>, <code>10m</code>, <code>2h</code>, <code>1d</code>, <code>1w</code>.")
        args = args[1:]

    reason = " ".join(args) if args else "No reason provided"
    perms = ChatPermissions(can_send_messages=False)
    try:
        if until_date:
            await client.restrict_chat_member(message.chat.id, target.id, perms, until_date=until_date)
        else:
            await client.restrict_chat_member(message.chat.id, target.id, perms)
    except RPCError as exc:
        return await message.reply_text(f"❖ ғᴀɪʟᴇᴅ ᴛᴏ ᴍᴜᴛᴇ: <code>{html.escape(str(exc))}</code>")

    kb = InlineKeyboardMarkup(
        [[InlineKeyboardButton("🔊 ᴜɴᴍᴜᴛᴇ", callback_data=f"gm_unmute:{target.id}")]]
    )
    await message.reply_text(
        f"🔇 <b>ᴍᴜᴛᴇᴅ</b>\n\n"
        f"• <b>ᴜsᴇʀ:</b> {_mention(target)} (<code>{target.id}</code>)\n"
        f"• <b>ᴅᴜʀᴀᴛɪᴏɴ:</b> <code>{dur_label}</code>\n"
        f"• <b>ʀᴇᴀsᴏɴ:</b> {html.escape(reason)}",
        reply_markup=kb,
    )


@app.on_message(filters.command(["unmute"], prefixes=["/", "!"]) & filters.group & ~BANNED_USERS)
async def unmute_user_cmd(client, message: Message):
    if not await _require_admin(client, message, bot_perm="can_restrict_members", user_perm="can_restrict_members"):
        return

    target, _ = await _extract_target(client, message)
    if not target:
        return await message.reply_text("❖ ʀᴇᴘʟʏ ᴛᴏ ᴀ ᴜsᴇʀ ᴏʀ ᴘʀᴏᴠɪᴅᴇ <code>@username</code> / <code>user_id</code>.")

    try:
        chat = await client.get_chat(message.chat.id)
        default_perms = chat.permissions or ChatPermissions(
            can_send_messages=True,
            can_send_media_messages=True,
            can_send_other_messages=True,
            can_add_web_page_previews=True,
            can_send_polls=True,
            can_invite_users=True,
        )
        await client.restrict_chat_member(message.chat.id, target.id, default_perms)
    except RPCError as exc:
        return await message.reply_text(f"❖ ғᴀɪʟᴇᴅ ᴛᴏ ᴜɴᴍᴜᴛᴇ: <code>{html.escape(str(exc))}</code>")

    await message.reply_text(f"🔊 <b>ᴜɴᴍᴜᴛᴇᴅ</b> {_mention(target)} (<code>{target.id}</code>).")


# ---------------------------------------------------------------------------
# Warnings (MongoDB persisted)
# ---------------------------------------------------------------------------
@app.on_message(filters.command(["warn"], prefixes=["/", "!"]) & filters.group & ~BANNED_USERS)
async def warn_user_cmd(client, message: Message):
    if not await _require_admin(client, message, bot_perm="can_restrict_members", user_perm="can_restrict_members"):
        return

    target, args = await _extract_target(client, message)
    if not await _guard_target(client, message, target):
        return

    reason = " ".join(args) if args else "No reason provided"
    cfg = await mongodb.group_settings.find_one({"chat_id": message.chat.id}) or {}
    limit = int(cfg.get("max_warns", MAX_WARNS) or MAX_WARNS)
    warn_mode = cfg.get("warn_mode", "ban")

    key = {"chat_id": message.chat.id, "user_id": target.id}
    doc = await warns_db.find_one(key) or {"reasons": []}
    reasons = list(doc.get("reasons", []))
    reasons.append(reason)
    count = len(reasons)

    if count >= limit:
        await warns_db.delete_one(key)
        try:
            if warn_mode == "mute":
                await client.restrict_chat_member(message.chat.id, target.id, ChatPermissions(can_send_messages=False))
            elif warn_mode == "kick":
                await client.ban_chat_member(message.chat.id, target.id)
                await client.unban_chat_member(message.chat.id, target.id)
            else:
                await client.ban_chat_member(message.chat.id, target.id)
        except RPCError as exc:
            return await message.reply_text(f"❖ ᴍᴀx ᴡᴀʀɴs ʀᴇᴀᴄʜᴇᴅ, ʙᴜᴛ {warn_mode} ғᴀɪʟᴇᴅ: <code>{html.escape(str(exc))}</code>")
        return await message.reply_text(
            f"🚫 <b>ᴍᴀx ᴡᴀʀɴs ({limit}/{limit}) — {warn_mode.upper()}!</b>\n\n"
            f"• <b>ᴜsᴇʀ:</b> {_mention(target)} (<code>{target.id}</code>)\n"
            f"• <b>ʟᴀsᴛ ʀᴇᴀsᴏɴ:</b> {html.escape(reason)}"
        )

    await warns_db.update_one(key, {"$set": {"reasons": reasons}}, upsert=True)
    kb = InlineKeyboardMarkup(
        [[InlineKeyboardButton("♻️ ʀᴇsᴇᴛ ᴡᴀʀɴs", callback_data=f"gm_resetwarn:{target.id}")]]
    )
    await message.reply_text(
        f"⚠️ <b>ᴡᴀʀɴᴇᴅ ({count}/{limit})</b>\n\n"
        f"• <b>ᴜsᴇʀ:</b> {_mention(target)} (<code>{target.id}</code>)\n"
        f"• <b>ʀᴇᴀsᴏɴ:</b> {html.escape(reason)}",
        reply_markup=kb,
    )


@app.on_message(filters.command(["unwarn", "resetwarns"], prefixes=["/", "!"]) & filters.group & ~BANNED_USERS)
async def reset_warns_cmd(client, message: Message):
    if not await _require_admin(client, message, user_perm="can_restrict_members"):
        return

    target, _ = await _extract_target(client, message)
    if not target:
        return await message.reply_text("❖ ʀᴇᴘʟʏ ᴛᴏ ᴀ ᴜsᴇʀ ᴏʀ ᴘʀᴏᴠɪᴅᴇ <code>@username</code> / <code>user_id</code>.")

    cmd = message.command[0].lower()
    key = {"chat_id": message.chat.id, "user_id": target.id}
    doc = await warns_db.find_one(key)
    reasons = list((doc or {}).get("reasons", []))
    if not reasons:
        return await message.reply_text(f"❖ {_mention(target)} ʜᴀs ɴᴏ ᴡᴀʀɴɪɴɢs.")

    if cmd == "unwarn" and len(reasons) > 1:
        reasons.pop()
        await warns_db.update_one(key, {"$set": {"reasons": reasons}})
        return await message.reply_text(
            f"✅ ʀᴇᴍᴏᴠᴇᴅ ʟᴀsᴛ ᴡᴀʀɴ ғʀᴏᴍ {_mention(target)} (<code>{len(reasons)}/{MAX_WARNS}</code>)."
        )

    await warns_db.delete_one(key)
    await message.reply_text(f"♻️ ʀᴇsᴇᴛ ᴀʟʟ ᴡᴀʀɴs ғᴏʀ {_mention(target)}.")


@app.on_message(filters.command(["warns"], prefixes=["/", "!"]) & filters.group & ~BANNED_USERS)
async def list_warns_cmd(client, message: Message):
    target, _ = await _extract_target(client, message)
    target = target or message.from_user
    if not target:
        return

    doc = await warns_db.find_one({"chat_id": message.chat.id, "user_id": target.id})
    reasons = (doc or {}).get("reasons", [])
    if not reasons:
        return await message.reply_text(f"✅ {_mention(target)} ʜᴀs <code>0/{MAX_WARNS}</code> ᴡᴀʀɴs.")

    lines = "\n".join(f"  {i}. {html.escape(r)}" for i, r in enumerate(reasons, 1))
    await message.reply_text(
        f"⚠️ <b>ᴡᴀʀɴs ғᴏʀ {_mention(target)} ({len(reasons)}/{MAX_WARNS}):</b>\n{lines}"
    )


# ---------------------------------------------------------------------------
# Messages: /del, /purge, /pin, /unpin, /unpinall
# ---------------------------------------------------------------------------
@app.on_message(filters.command(["del"], prefixes=["/", "!"]) & filters.group & ~BANNED_USERS)
async def delete_msg_cmd(client, message: Message):
    if not await _require_admin(client, message, bot_perm="can_delete_messages", user_perm="can_delete_messages"):
        return
    if not message.reply_to_message:
        return await message.reply_text("❖ ʀᴇᴘʟʏ ᴛᴏ ᴛʜᴇ ᴍᴇssᴀɢᴇ ʏᴏᴜ ᴡᴀɴᴛ ᴛᴏ ᴅᴇʟᴇᴛᴇ.")
    await _safe_delete(message.reply_to_message)
    await _safe_delete(message)


@app.on_message(filters.command(["purge"], prefixes=["/", "!"]) & filters.group & ~BANNED_USERS)
async def purge_msgs_cmd(client, message: Message):
    if not await _require_admin(client, message, bot_perm="can_delete_messages", user_perm="can_delete_messages"):
        return
    if not message.reply_to_message:
        return await message.reply_text("❖ ʀᴇᴘʟʏ ᴛᴏ ᴛʜᴇ sᴛᴀʀᴛɪɴɢ ᴍᴇssᴀɢᴇ ᴛᴏ ᴘᴜʀɢᴇ.")

    start_id = message.reply_to_message.id
    end_id = message.id
    msg_ids = list(range(start_id, end_id + 1))
    deleted = 0
    for i in range(0, len(msg_ids), 100):
        chunk = msg_ids[i : i + 100]
        try:
            res = await client.delete_messages(message.chat.id, chunk)
            deleted += res if isinstance(res, int) else len(chunk)
        except RPCError:
            pass

    note = await client.send_message(message.chat.id, f"🧹 <b>ᴘᴜʀɢᴇᴅ</b> <code>{deleted}</code> ᴍᴇssᴀɢᴇs.")
    await _auto_delete(note, 5)


async def _auto_delete(msg: Message, delay: int):
    import asyncio
    await asyncio.sleep(delay)
    await _safe_delete(msg)


@app.on_message(filters.command(["pin"], prefixes=["/", "!"]) & filters.group & ~BANNED_USERS)
async def pin_msg_cmd(client, message: Message):
    if not await _require_admin(client, message, bot_perm="can_pin_messages", user_perm="can_pin_messages"):
        return
    if not message.reply_to_message:
        return await message.reply_text("❖ ʀᴇᴘʟʏ ᴛᴏ ᴀ ᴍᴇssᴀɢᴇ ᴛᴏ ᴘɪɴ ɪᴛ.")

    loud = len(message.command) > 1 and message.command[1].lower() in ("loud", "notify", "all")
    try:
        await message.reply_to_message.pin(disable_notification=not loud)
        await message.reply_text(f"📌 <b>ᴘɪɴɴᴇᴅ</b> ({'loud' if loud else 'silent'}).")
    except RPCError as exc:
        await message.reply_text(f"❖ ғᴀɪʟᴇᴅ ᴛᴏ ᴘɪɴ: <code>{html.escape(str(exc))}</code>")


@app.on_message(filters.command(["unpin", "unpinall"], prefixes=["/", "!"]) & filters.group & ~BANNED_USERS)
async def unpin_msg_cmd(client, message: Message):
    if not await _require_admin(client, message, bot_perm="can_pin_messages", user_perm="can_pin_messages"):
        return

    cmd = message.command[0].lower()
    try:
        if cmd == "unpinall":
            await client.unpin_all_chat_messages(message.chat.id)
            return await message.reply_text("📌 ᴜɴᴘɪɴɴᴇᴅ ᴀʟʟ ᴍᴇssᴀɢᴇs.")
        if message.reply_to_message:
            await message.reply_to_message.unpin()
        else:
            await client.unpin_chat_message(message.chat.id)
        await message.reply_text("📌 ᴜɴᴘɪɴɴᴇᴅ.")
    except RPCError as exc:
        await message.reply_text(f"❖ ғᴀɪʟᴇᴅ ᴛᴏ ᴜɴᴘɪɴ: <code>{html.escape(str(exc))}</code>")


# ---------------------------------------------------------------------------
# Promote / Demote / Admins / Locks / Group Info
# ---------------------------------------------------------------------------
@app.on_message(filters.command(["promote", "demote"], prefixes=["/", "!"]) & filters.group & ~BANNED_USERS)
async def promote_demote_cmd(client, message: Message):
    if not await _require_admin(client, message, bot_perm="can_promote_members", user_perm="can_promote_members"):
        return

    cmd = message.command[0].lower()
    target, args = await _extract_target(client, message)
    if not target:
        return await message.reply_text("❖ ʀᴇᴘʟʏ ᴛᴏ ᴀ ᴜsᴇʀ ᴏʀ ᴘʀᴏᴠɪᴅᴇ <code>@username</code> / <code>user_id</code>.")
    if target.id == app.id:
        return await message.reply_text("❖ ɪ ᴄᴀɴɴᴏᴛ ᴄʜᴀɴɢᴇ ᴍʏ ᴏᴡɴ ᴀᴅᴍɪɴ sᴛᴀᴛᴜs.")

    try:
        if cmd == "demote":
            await client.promote_chat_member(
                message.chat.id,
                target.id,
                privileges=ChatPrivileges(
                    can_manage_chat=False,
                    can_delete_messages=False,
                    can_manage_video_chats=False,
                    can_restrict_members=False,
                    can_promote_members=False,
                    can_change_info=False,
                    can_invite_users=False,
                    can_pin_messages=False,
                ),
            )
            return await message.reply_text(f"⬇️ <b>ᴅᴇᴍᴏᴛᴇᴅ</b> {_mention(target)}.")

        await client.promote_chat_member(
            message.chat.id,
            target.id,
            privileges=ChatPrivileges(
                can_manage_chat=True,
                can_delete_messages=True,
                can_manage_video_chats=True,
                can_restrict_members=True,
                can_invite_users=True,
                can_pin_messages=True,
            ),
        )
        title = " ".join(args)[:16].strip()
        if title:
            try:
                await client.set_administrator_title(message.chat.id, target.id, title)
            except RPCError:
                pass
        title_note = f" (<code>{html.escape(title)}</code>)" if title else ""
        await message.reply_text(f"⬆️ <b>ᴘʀᴏᴍᴏᴛᴇᴅ</b> {_mention(target)}{title_note}.")
    except RPCError as exc:
        await message.reply_text(f"❖ ᴏᴘᴇʀᴀᴛɪᴏɴ ғᴀɪʟᴇᴅ: <code>{html.escape(str(exc))}</code>")


@app.on_message(filters.command(["admins", "staff"], prefixes=["/", "!"]) & filters.group & ~BANNED_USERS)
async def list_admins_cmd(client, message: Message):
    owners, admins = [], []
    try:
        async for m in client.get_chat_members(message.chat.id, filter=enums.ChatMembersFilter.ADMINISTRATORS):
            if m.user.is_bot:
                continue
            if m.status == enums.ChatMemberStatus.OWNER:
                owners.append(f"👑 {_mention(m.user)}")
            else:
                tag = f" — <i>{html.escape(m.custom_title)}</i>" if getattr(m, "custom_title", None) else ""
                admins.append(f"• {_mention(m.user)}{tag}")
    except RPCError as exc:
        return await message.reply_text(f"❖ ғᴀɪʟᴇᴅ ᴛᴏ ʟɪsᴛ ᴀᴅᴍɪɴs: <code>{html.escape(str(exc))}</code>")

    lines = owners + admins
    body = "\n".join(lines) if lines else "No human admins found."
    await message.reply_text(f"👮‍♂️ <b>ɢʀᴏᴜᴘ sᴛᴀғғ</b>\n\n{body}")


@app.on_message(filters.command(["lock", "unlock"], prefixes=["/", "!"]) & filters.group & ~BANNED_USERS)
async def lock_unlock_cmd(client, message: Message):
    if not await _require_admin(client, message, bot_perm="can_restrict_members", user_perm="can_change_info"):
        return

    cmd = message.command[0].lower()
    if len(message.command) < 2:
        opts = ", ".join(sorted(_LOCK_FIELDS))
        return await message.reply_text(f"❖ ᴜsᴀɢᴇ: <code>/{cmd} &lt;{opts}&gt;</code>")

    target_lock = message.command[1].lower()
    if target_lock not in _LOCK_FIELDS:
        opts = ", ".join(sorted(_LOCK_FIELDS))
        return await message.reply_text(f"❖ ᴜɴᴋɴᴏᴡɴ ʟᴏᴄᴋ ᴛʏᴘᴇ. ᴀᴠᴀɪʟᴀʙʟᴇ: <code>{opts}</code>")

    allow = cmd == "unlock"
    try:
        chat = await client.get_chat(message.chat.id)
        cur = chat.permissions or ChatPermissions()
        perm_kwargs = {
            "can_send_messages": bool(cur.can_send_messages),
            "can_send_media_messages": bool(cur.can_send_media_messages),
            "can_send_other_messages": bool(cur.can_send_other_messages),
            "can_add_web_page_previews": bool(cur.can_add_web_page_previews),
            "can_send_polls": bool(cur.can_send_polls),
            "can_change_info": bool(cur.can_change_info),
            "can_invite_users": bool(cur.can_invite_users),
            "can_pin_messages": bool(cur.can_pin_messages),
        }
        for field in _LOCK_FIELDS[target_lock]:
            perm_kwargs[field] = allow
        await client.set_chat_permissions(message.chat.id, ChatPermissions(**perm_kwargs))
        icon = "🔓 ᴜɴʟᴏᴄᴋᴇᴅ" if allow else "🔒 ʟᴏᴄᴋᴇᴅ"
        await message.reply_text(f"{icon} <code>{target_lock}</code> ғᴏʀ ᴍᴇᴍʙᴇʀs.")
    except RPCError as exc:
        await message.reply_text(f"❖ ғᴀɪʟᴇᴅ: <code>{html.escape(str(exc))}</code>")


@app.on_message(filters.command(["settitle", "setdesc"], prefixes=["/", "!"]) & filters.group & ~BANNED_USERS)
async def set_group_info_cmd(client, message: Message):
    if not await _require_admin(client, message, bot_perm="can_change_info", user_perm="can_change_info"):
        return

    cmd = message.command[0].lower()
    value = message.text.split(None, 1)[1].strip() if len(message.text.split(None, 1)) > 1 else ""
    if not value:
        return await message.reply_text(f"❖ ᴜsᴀɢᴇ: <code>/{cmd} &lt;text&gt;</code>")

    try:
        if cmd == "settitle":
            await client.set_chat_title(message.chat.id, value[:128])
            await message.reply_text(f"✏️ ɢʀᴏᴜᴘ ᴛɪᴛʟᴇ ᴜᴘᴅᴀᴛᴇᴅ ᴛᴏ: <b>{html.escape(value[:128])}</b>")
        else:
            await client.set_chat_description(message.chat.id, value[:255])
            await message.reply_text("📝 ɢʀᴏᴜᴘ ᴅᴇsᴄʀɪᴘᴛɪᴏɴ ᴜᴘᴅᴀᴛᴇᴅ.")
    except RPCError as exc:
        await message.reply_text(f"❖ ғᴀɪʟᴇᴅ: <code>{html.escape(str(exc))}</code>")


# ---------------------------------------------------------------------------
# Inline quick-action callbacks (unban / unmute / resetwarn)
# ---------------------------------------------------------------------------
@app.on_callback_query(filters.regex(r"^gm_(unban|unmute|resetwarn):(-?\d+)$") & ~BANNED_USERS)
async def gm_quick_cb(client, query: CallbackQuery):
    if not query.message or not query.from_user:
        return
    chat_id = query.message.chat.id
    uid = query.from_user.id

    if uid != OWNER_ID and uid not in SUDOERS:
        try:
            member = await client.get_chat_member(chat_id, uid)
            if not _is_privileged(uid, member):
                return await query.answer("Only group admins can use this.", show_alert=True)
        except RPCError:
            return await query.answer("Could not verify admin status.", show_alert=True)

    action, target_str = query.data.split(":", 1)
    action = action.replace("gm_", "")
    target_id = int(target_str)

    try:
        if action == "unban":
            await client.unban_chat_member(chat_id, target_id)
            await query.message.edit_text(f"🔓 ᴜɴʙᴀɴɴᴇᴅ <code>{target_id}</code> by {_mention(query.from_user)}.")
        elif action == "unmute":
            chat = await client.get_chat(chat_id)
            perms = chat.permissions or ChatPermissions(can_send_messages=True, can_send_media_messages=True)
            await client.restrict_chat_member(chat_id, target_id, perms)
            await query.message.edit_text(f"🔊 ᴜɴᴍᴜᴛᴇᴅ <code>{target_id}</code> by {_mention(query.from_user)}.")
        elif action == "resetwarn":
            await warns_db.delete_one({"chat_id": chat_id, "user_id": target_id})
            await query.message.edit_text(f"♻️ ᴡᴀʀɴs ʀᴇsᴇᴛ ғᴏʀ <code>{target_id}</code> by {_mention(query.from_user)}.")
        await query.answer("Done!")
    except RPCError as exc:
        await query.answer(f"Failed: {exc}", show_alert=True)
