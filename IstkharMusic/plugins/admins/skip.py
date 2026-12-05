from ftmgram import filters
from ftmgram.types import Message

from IstkharMusic import app
from IstkharMusic.core.call import FTMMUSIC
from IstkharMusic.misc import db
from IstkharMusic.utils.database import set_loop
from IstkharMusic.utils.decorators import AdminRightsCheck
from IstkharMusic.utils.inline import close_markup
from IstkharMusic.utils.stream.autoclear import auto_clean
from config import BANNED_USERS


@app.on_message(
    filters.command(["skip", "cskip", "next", "cnext"], prefixes=["/", "!"])
    & filters.group
    & ~BANNED_USERS
)
@AdminRightsCheck
async def skip(cli, message: Message, _, chat_id):
    check = db.get(chat_id)
    if not check:
        return await message.reply_text(_["queue_2"])

    # A user-requested skip always overrides track-loop mode, including radio.
    if len(message.command) > 1:
        raw_count = message.text.split(None, 1)[1].strip()
        if not raw_count.isnumeric():
            return await message.reply_text(_["admin_11"].format(max(0, len(check) - 1)))
        requested = int(raw_count)
        available = max(0, len(check) - 1)
        if requested < 1 or requested > available:
            if available:
                return await message.reply_text(_["admin_11"].format(available))
            return await message.reply_text(_["admin_10"])
        for _index in range(requested - 1):
            skipped = check.pop(1)
            if skipped:
                await auto_clean(skipped)

    await set_loop(chat_id, 0)
    try:
        clients = await FTMMUSIC.get_active_clients(chat_id)
        await FTMMUSIC.change_stream(clients[0] if clients else FTMMUSIC.one, chat_id)
    except Exception:
        try:
            await message.reply_text(
                text=_["admin_6"].format(message.from_user.mention, message.chat.title),
                reply_markup=close_markup(_),
            )
            await FTMMUSIC.stop_stream(chat_id)
        except Exception:
            pass
