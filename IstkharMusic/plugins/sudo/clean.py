from ftmgram import filters

from IstkharMusic import app
from IstkharMusic.misc import SUDOERS
from IstkharMusic.utils.cleaner import run_cleanup, _mb
from roohifont import fancy, quote


@app.on_message(filters.command(["clean", "cleancache"]) & SUDOERS)
async def clean_now(client, message):
    """Run the auto cleaner right now (also posts the report in the logger group)."""
    msg = await message.reply_text(quote(f"<b>🧹 {fancy('Cleaning...')}</b>"))
    files, size = await run_cleanup(notify=True)
    await msg.edit_text(quote(f"<b>✅ {fancy('Cleaned')} : {files} {fancy('files')} · {_mb(size)}</b>"))
