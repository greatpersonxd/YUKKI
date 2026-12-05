from ftmgram.enums import ParseMode
from ftmgram.types import (
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    InlineQueryResultPhoto,
    Message,
)

from IstkharMusic import app


# ==========================================================
# GUEST MESSAGE
# ==========================================================

ADD_ME_PROMO_TEXT = (
    "❖ <a href=\"https://t.me/{username}\">˹{name}˼ ♪</a> — <b>Your Premium Music Streamer Bot 🍂</b>\n\n"
    
    "<blockquote><b>▸ Fast • Lag Free • No Ads 🍂</b>\n"
    "<b>▸ Auto-Play • Audio • Video 🎥</b></blockquote>\n\n"
    
    "<b>◼️ Add</b> <a href=\"https://t.me/{username}\">˹{name}˼ ♪</a> <b>To Your Group & Enjoy High Quality Songs ❄️</b>"
)


# ==========================================================
# BUTTONS
# ==========================================================

def _add_me_markup(username: str):

    return InlineKeyboardMarkup(
        [
            [
                InlineKeyboardButton(
                    text="✙ Add Me In Your Group ✙",
                    url=f"https://t.me/{username}?startgroup=true",
                )
            ]
        ]
    )


# ==========================================================
# GUEST MODE
# ==========================================================

@app.on_guest_message()
async def guest_username_mention(_, message: Message):

    guest_query_id = getattr(
        message,
        "guest_query_id",
        None,
    )

    if not guest_query_id:
        return

    try:

        # --------------------------------------------------
        # GET BOT INFORMATION 
        # --------------------------------------------------

        me = await app.get_me()

        # Full bot name 
        name = me.first_name or "Music Bot"

        if me.last_name:
            name = f"{name} {me.last_name}"

        # Bot username
        username = me.username

        if not username:
            return

        # --------------------------------------------------
        # CREATE MESSAGE
        # --------------------------------------------------

        promo_text = ADD_ME_PROMO_TEXT.format(
            name=name,
            username=username,
        )

        # --------------------------------------------------
        # KEYBOARD
        # --------------------------------------------------

        keyboard = _add_me_markup(username)

        # --------------------------------------------------
        # INLINE RESULT (WITH PHOTO)
        # --------------------------------------------------

        result = InlineQueryResultPhoto(
            photo_url="https://scontent.xx.fbcdn.net/v/t39.105495-1/933950060_1128871749922200_8379040841088606430_n.webp?_nc_ht=scontent.xx.fbcdn.net&_nc_cat=100&_nc_ohc=GJB7yqOPkBMQ7kNvwFARMXJ&sdl=0&ccb=14-4&oh=00_AQUMGXIR5GbIoiENJ-SSBy3fOwrbLaD9mfXGdw6A8lX-2w&oe=6B1707E1&_nc_sid=a21977",
            thumb_url="https://scontent.xx.fbcdn.net/v/t39.105495-1/933950060_1128871749922200_8379040841088606430_n.webp?_nc_ht=scontent.xx.fbcdn.net&_nc_cat=100&_nc_ohc=GJB7yqOPkBMQ7kNvwFARMXJ&sdl=0&ccb=14-4&oh=00_AQUMGXIR5GbIoiENJ-SSBy3fOwrbLaD9mfXGdw6A8lX-2w&oe=6B1707E1&_nc_sid=a21977",
            title=f"❖ {name} ♪",
            description=f"@{username} • Add Me In Your Group 🎶",
            caption=promo_text,
            parse_mode=ParseMode.HTML,
            reply_markup=keyboard,
        )

        # --------------------------------------------------
        # ANSWER GUEST QUERY
        # --------------------------------------------------

        await app.answer_guest_query(
            guest_query_id,
            result=result,
        )

    except Exception as e:

        print(
            f"Guest Mode Error: {type(e).__name__}: {e}"
        )
