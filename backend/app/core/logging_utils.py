import json
import logging


class ExtraFieldsFormatter(logging.Formatter):
    _base_keys = {
        "name",
        "msg",
        "args",
        "levelname",
        "levelno",
        "pathname",
        "filename",
        "module",
        "exc_info",
        "exc_text",
        "stack_info",
        "lineno",
        "funcName",
        "created",
        "msecs",
        "relativeCreated",
        "thread",
        "threadName",
        "processName",
        "process",
        "message",
        "asctime",
    }

    def format(self, record: logging.LogRecord) -> str:
        extras = {k: v for k, v in record.__dict__.items() if k not in self._base_keys}
        if extras:
            try:
                record.extra_fields = json.dumps(extras, ensure_ascii=False, default=str)
            except Exception:  # noqa: BLE001
                record.extra_fields = str(extras)
        else:
            record.extra_fields = ""
        return super().format(record)


def setup_logging(log_level: str = "DEBUG") -> None:
    level_name = (log_level or "DEBUG").upper()
    level = getattr(logging, level_name, logging.DEBUG)

    handler = logging.StreamHandler()
    handler.setFormatter(
        ExtraFieldsFormatter("%(asctime)s %(levelname)s [%(name)s] %(message)s %(extra_fields)s")
    )

    logging.basicConfig(level=level, handlers=[handler], force=True)
