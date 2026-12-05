from ftmgram.types import InlineQueryResultArticle, InputTextMessageContent

answer = []

answer.extend(
    [
        InlineQueryResultArticle(
            title="Pᴀᴜsᴇ",
            description=f"ᴩᴀᴜsᴇ ᴛʜᴇ ᴄᴜʀʀᴇɴᴛ ᴩʟᴀʏɪɴɢ sᴛʀᴇᴀᴍ ᴏɴ ᴠɪᴅᴇᴏᴄʜᴀᴛ.",
            thumb_url="https://scontent.xx.fbcdn.net/v/t39.105495-1/933950060_1128871749922200_8379040841088606430_n.webp?_nc_ht=scontent.xx.fbcdn.net&_nc_cat=100&_nc_ohc=GJB7yqOPkBMQ7kNvwFARMXJ&sdl=0&ccb=14-4&oh=00_AQUMGXIR5GbIoiENJ-SSBy3fOwrbLaD9mfXGdw6A8lX-2w&oe=6B1707E1&_nc_sid=a21977",
            input_message_content=InputTextMessageContent("/pause"),
        ),
        InlineQueryResultArticle(
            title="Rᴇsᴜᴍᴇ",
            description=f"ʀᴇsᴜᴍᴇ ᴛʜᴇ ᴩᴀᴜsᴇᴅ sᴛʀᴇᴀᴍ ᴏɴ ᴠɪᴅᴇᴏᴄʜᴀᴛ.",
            thumb_url="https://scontent.xx.fbcdn.net/v/t39.105495-1/933950060_1128871749922200_8379040841088606430_n.webp?_nc_ht=scontent.xx.fbcdn.net&_nc_cat=100&_nc_ohc=GJB7yqOPkBMQ7kNvwFARMXJ&sdl=0&ccb=14-4&oh=00_AQUMGXIR5GbIoiENJ-SSBy3fOwrbLaD9mfXGdw6A8lX-2w&oe=6B1707E1&_nc_sid=a21977",
            input_message_content=InputTextMessageContent("/resume"),
        ),
        InlineQueryResultArticle(
            title="Sᴋɪᴩ",
            description=f"sᴋɪᴩ ᴛʜᴇ ᴄᴜʀʀᴇɴᴛ ᴩʟᴀʏɪɴɢ sᴛʀᴇᴀᴍ ᴏɴ ᴠɪᴅᴇᴏᴄʜᴀᴛ ᴀɴᴅ ᴍᴏᴠᴇs ᴛᴏ ᴛʜᴇ ɴᴇxᴛ sᴛʀᴇᴀᴍ.",
            thumb_url="https://scontent.xx.fbcdn.net/v/t39.105495-1/933950060_1128871749922200_8379040841088606430_n.webp?_nc_ht=scontent.xx.fbcdn.net&_nc_cat=100&_nc_ohc=GJB7yqOPkBMQ7kNvwFARMXJ&sdl=0&ccb=14-4&oh=00_AQUMGXIR5GbIoiENJ-SSBy3fOwrbLaD9mfXGdw6A8lX-2w&oe=6B1707E1&_nc_sid=a21977",
            input_message_content=InputTextMessageContent("/skip"),
        ),
        InlineQueryResultArticle(
            title="Eɴᴅ",
            description="ᴇɴᴅ ᴛʜᴇ ᴄᴜʀʀᴇɴᴛ ᴩʟᴀʏɪɴɢ sᴛʀᴇᴀᴍ ᴏɴ ᴠɪᴅᴇᴏᴄʜᴀᴛ.",
            thumb_url="https://scontent.xx.fbcdn.net/v/t39.105495-1/933950060_1128871749922200_8379040841088606430_n.webp?_nc_ht=scontent.xx.fbcdn.net&_nc_cat=100&_nc_ohc=GJB7yqOPkBMQ7kNvwFARMXJ&sdl=0&ccb=14-4&oh=00_AQUMGXIR5GbIoiENJ-SSBy3fOwrbLaD9mfXGdw6A8lX-2w&oe=6B1707E1&_nc_sid=a21977",
            input_message_content=InputTextMessageContent("/end"),
        ),
        InlineQueryResultArticle(
            title="Sʜᴜғғʟᴇ",
            description="sʜᴜғғʟᴇ ᴛʜᴇ ǫᴜᴇᴜᴇᴅ sᴏɴɢs ɪɴ ᴩʟᴀʏʟɪsᴛ.",
            thumb_url="https://scontent.xx.fbcdn.net/v/t39.105495-1/933950060_1128871749922200_8379040841088606430_n.webp?_nc_ht=scontent.xx.fbcdn.net&_nc_cat=100&_nc_ohc=GJB7yqOPkBMQ7kNvwFARMXJ&sdl=0&ccb=14-4&oh=00_AQUMGXIR5GbIoiENJ-SSBy3fOwrbLaD9mfXGdw6A8lX-2w&oe=6B1707E1&_nc_sid=a21977",
            input_message_content=InputTextMessageContent("/shuffle"),
        ),
        InlineQueryResultArticle(
            title="Lᴏᴏᴩ",
            description="ʟᴏᴏᴩ ᴛʜᴇ ᴄᴜʀʀᴇɴᴛ ᴩʟᴀʏɪɴɢ ᴛʀᴀᴄᴋ ᴏɴ ᴠɪᴅᴇᴏᴄʜᴀᴛ.",
            thumb_url="https://scontent.xx.fbcdn.net/v/t39.105495-1/933950060_1128871749922200_8379040841088606430_n.webp?_nc_ht=scontent.xx.fbcdn.net&_nc_cat=100&_nc_ohc=GJB7yqOPkBMQ7kNvwFARMXJ&sdl=0&ccb=14-4&oh=00_AQUMGXIR5GbIoiENJ-SSBy3fOwrbLaD9mfXGdw6A8lX-2w&oe=6B1707E1&_nc_sid=a21977",
            input_message_content=InputTextMessageContent("/loop 3"),
        ),
    ]
)
