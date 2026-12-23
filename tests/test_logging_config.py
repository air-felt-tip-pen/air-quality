import logging

from app.logging_config import PrettyColorFormatter, setup_logging


def test_pretty_color_formatter_formats_dict_payload():
    formatter = PrettyColorFormatter(fmt="[%(levelname)s] %(message)s")
    record = logging.LogRecord(
        name="test",
        level=logging.INFO,
        pathname=__file__,
        lineno=1,
        msg="Payload:",
        args=({"pm10": 12.5},),
        exc_info=None,
    )
    output = formatter.format(record)
    assert "INFO" in output
    assert "Payload:" in output
    assert "'pm10': 12.5" in output
    # Original record attributes are restored after formatting.
    assert record.levelname == "INFO"
    assert record.args == {"pm10": 12.5}


def test_pretty_color_formatter_formats_percent_messages_normally():
    formatter = PrettyColorFormatter(fmt="[%(levelname)s] %(message)s")
    record = logging.LogRecord(
        name="test",
        level=logging.WARNING,
        pathname=__file__,
        lineno=1,
        msg="Stations: %d",
        args=(42,),
        exc_info=None,
    )
    output = formatter.format(record)
    assert "WARNING" in output
    assert "Stations: 42" in output


def test_setup_logging_configures_pretty_formatter():
    setup_logging(level=logging.DEBUG, force=True)
    root = logging.getLogger()
    assert root.level == logging.DEBUG
    assert any(isinstance(h.formatter, PrettyColorFormatter) for h in root.handlers)
