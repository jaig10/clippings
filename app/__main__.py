import os

import uvicorn

from .intake import Storage
from .main import create_app
from .operations import stop_monitor
from .settings import load_settings


def main():
    settings = load_settings()
    storage = Storage(settings)
    os.environ["TEMP"] = os.environ["TMP"] = str(storage.tmp)
    server = uvicorn.Server(uvicorn.Config(create_app(settings), host=settings.app.host,
                                          port=settings.app.port, access_log=False,
                                          timeout_graceful_shutdown=settings.runtime.graceful_shutdown_seconds))
    monitor, done = stop_monitor(lambda: setattr(server, "should_exit", True))
    try:
        server.run()
        if not server.started:
            raise SystemExit(3)
    finally:
        done.set()
        if monitor is not None:
            monitor.join()


if __name__ == "__main__":
    main()
