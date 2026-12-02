import logging
import sys
from logging.handlers import TimedRotatingFileHandler
from pathlib import Path

from config import get_settings

LOG_FOLDER = Path(__file__).resolve().parent / "logs"

logger = logging.getLogger("app")

if not logger.handlers:
    formatter = logging.Formatter("%(asctime)s : %(name)s(%(levelname)s):%(lineno)d - %(message)s")

    # stdout is what the container platform collects.
    console = logging.StreamHandler(sys.stdout)
    console.setFormatter(formatter)
    logger.addHandler(console)

    if get_settings().DEBUG:
        LOG_FOLDER.mkdir(exist_ok=True)
        file_handler = TimedRotatingFileHandler(LOG_FOLDER / "app.log", when="midnight", backupCount=10)
        file_handler.setFormatter(formatter)
        logger.addHandler(file_handler)

    logger.setLevel(logging.DEBUG if get_settings().DEBUG else logging.INFO)
    logger.propagate = False
