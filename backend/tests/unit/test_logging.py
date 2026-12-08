import json
import logging
import sys

from sensorvigil.logging_config import JsonFormatter, configure_logging


def test_json_formatter_includes_extra_fields() -> None:
    record = logging.makeLogRecord({"name": "x", "levelname": "WARNING", "msg": "dropped %s", "args": ("m",)})
    record.device_id = "s1"
    out = json.loads(JsonFormatter().format(record))
    assert out["msg"] == "dropped m"
    assert out["level"] == "warning"
    assert out["device_id"] == "s1"


def test_json_formatter_includes_exceptions() -> None:
    try:
        raise ValueError("boom")
    except ValueError:
        record = logging.LogRecord("x", logging.ERROR, __file__, 1, "failed", None, exc_info=sys.exc_info())
    assert "ValueError: boom" in json.loads(JsonFormatter().format(record))["exc"]


def test_configure_logging_replaces_handlers() -> None:
    configure_logging("debug", json_output=False)
    root = logging.getLogger()
    assert root.level == logging.DEBUG
    assert len(root.handlers) == 1
    configure_logging("info")
    assert isinstance(logging.getLogger().handlers[0].formatter, JsonFormatter)


def test_uvicorn_logs_go_through_the_json_handler() -> None:
    logging.getLogger("uvicorn.access").addHandler(logging.NullHandler())
    configure_logging("info")
    access = logging.getLogger("uvicorn.access")
    assert access.handlers == []
    assert access.propagate
