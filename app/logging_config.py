import logging
from pprint import pformat


class PrettyColorFormatter(logging.Formatter):
    """
    Log formatter with colors for levels and pretty output for dicts and lists.
    """

    GRAY = "\033[90m"
    GREEN = "\033[92m"
    YELLOW = "\033[93m"
    RED = "\033[91m"
    CYAN = "\033[96m"
    RESET = "\033[0m"

    COLORS = {
        logging.DEBUG: GRAY,
        logging.INFO: GREEN,
        logging.WARNING: YELLOW,
        logging.ERROR: RED,
        logging.CRITICAL: RED,
    }

    def format(self, record: logging.LogRecord) -> str:
        """
        Format one log record with color and pretty data if given.
        :param record: log record to format
        :return: formatted log text
        """
        color = self.COLORS.get(record.levelno, self.RESET)

        orig_levelname = record.levelname
        orig_args = record.args
        extra_data = None

        if isinstance(record.msg, str) and "%" not in record.msg:
            if isinstance(record.args, dict):
                extra_data = record.args
                record.args = ()
            elif (
                isinstance(record.args, tuple)
                and len(record.args) == 1
                and isinstance(record.args[0], (dict, list))
            ):
                extra_data = record.args[0]
                record.args = ()

        record.levelname = f"{color}{orig_levelname}{self.RESET}"
        try:
            msg = super().format(record)
        finally:
            record.levelname = orig_levelname
            record.args = orig_args

        if extra_data is not None:
            pretty_data = pformat(extra_data, indent=2, sort_dicts=False)
            msg = f"{msg}\n{self.CYAN}{pretty_data}{self.RESET}"

        return msg


def setup_logging(level: int = logging.INFO, force: bool = False) -> None:
    """
    Set up root logging with color formatting.
    :param level: min log level to show
    :param force: replace old log handlers if True
    """
    handler = logging.StreamHandler()
    handler.setFormatter(
        PrettyColorFormatter(
            fmt=f"{PrettyColorFormatter.GRAY}%(asctime)s{PrettyColorFormatter.RESET} [%(levelname)s] %(message)s",
            datefmt="%H:%M:%S",
        )
    )
    logging.basicConfig(level=level, handlers=[handler], force=force)
