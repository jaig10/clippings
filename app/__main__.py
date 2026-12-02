import os

import uvicorn

from .intake import Storage
from .main import create_app
from .settings import load_settings


def main():
    settings = load_settings()
    storage = Storage(settings)
    os.environ["TEMP"] = os.environ["TMP"] = str(storage.tmp)
    uvicorn.run(create_app(settings), host=settings.app.host, port=settings.app.port, access_log=False)


if __name__ == "__main__":
    main()
