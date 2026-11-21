"""
rover_search_bot — standalone runner.

The bot normally starts by itself inside the API (see lib/search_bot.py).
Run this only if you want it in its own process, e.g. with SEARCH_BOT=off
for the API:

    python tools/daemon/rover_search_bot.py
"""
import asyncio
import os
import sys

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, PROJECT_ROOT)
os.chdir(PROJECT_ROOT)

from dotenv import load_dotenv  # noqa: E402

load_dotenv(os.path.join(PROJECT_ROOT, ".env"))
os.environ["SEARCH_BOT"] = "on"

from lib import search_bot  # noqa: E402


async def main():
    from lib.db import Database
    try:
        await search_bot.run_forever()
        print("Another rover_search_bot is already running (lock held). Exiting.")
    finally:
        await Database.close_pool()


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        pass
