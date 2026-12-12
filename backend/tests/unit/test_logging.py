import json
import logging
import sys

from app.core.logging import JsonFormatter, request_id_var


def test_log_line_is_json_with_request_id_and_extra_fields() -> None:
    record = logging.makeLogRecord({"name": "app", "levelname": "INFO", "msg": "hi", "run": 7})
    token = request_id_var.set("req-12345")
    try:
        line = json.loads(JsonFormatter().format(record))
    finally:
        request_id_var.reset(token)

    assert line["message"] == "hi"
    assert line["request_id"] == "req-12345"
    assert line["run"] == 7


def test_exception_traceback_is_logged() -> None:
    try:
        raise ValueError("boom")
    except ValueError:
        record = logging.makeLogRecord({"msg": "failed", "exc_info": sys.exc_info()})
    assert "ValueError: boom" in json.loads(JsonFormatter().format(record))["exception"]
