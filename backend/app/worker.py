import asyncio
import signal

from app.db.session import engine
from app.services.worker_runner import run_worker


async def main() -> None:
    stop_event = asyncio.Event()
    loop = asyncio.get_running_loop()
    for signal_name in (signal.SIGINT, signal.SIGTERM):
        try:
            loop.add_signal_handler(signal_name, stop_event.set)
        except NotImplementedError:
            pass
    try:
        await run_worker(stop_event)
    finally:
        await engine.dispose()


if __name__ == "__main__":
    asyncio.run(main())

