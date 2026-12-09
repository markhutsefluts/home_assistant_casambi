"""Keep credentials out of the log.

The debug log of this integration and of aiocasambi is what people attach to
an issue. aiocasambi writes the request headers and the login data to it,
so the API key, the passwords and the session ids are replaced before a
record is written.
"""

import logging
import re
from collections.abc import Iterator
from pathlib import Path
from types import ModuleType

REDACTED = "**REDACTED**"

# 'X-Casambi-Key': 'abc', "password": "a b, c", sessionId=abc, 'session': 'abc'
# A quoted value goes up to its closing quote, so also with spaces and commas.
_KEY_VALUE = re.compile(
    r"""((?<![A-Za-z])['"]?(?:X-Casambi-Key|X-Casambi-Session|api_key|password|"""
    r"""user_password|network_password|sessionId|session_id|session|email)['"]?"""
    r"""\s*[:=]\s*)('[^']*'|"[^"]*"|[^'",}\s]+)""",
    re.IGNORECASE,
)

# session_ids: {'network id': 'session id'}, as aiocasambi logs after a login
_SESSION_IDS = re.compile(r"""(session_ids['"]?\s*[:=]\s*)\{[^}]*\}""", re.IGNORECASE)

_FORMATTER = logging.Formatter()


class RedactFilter(logging.Filter):
    """Replace credentials in log records."""

    def __init__(self) -> None:
        super().__init__()
        self._secrets: list[str] = []

    def add_secrets(self, *secrets: str | None) -> None:
        """Also replace these values wherever they turn up."""
        known = set(self._secrets) | {s for s in secrets if s}
        # Longest first, so a secret that contains another one goes as a whole
        self._secrets = sorted(known, key=len, reverse=True)

    def redact(self, text: str) -> str:
        """Return the text without credentials."""
        for secret in self._secrets:
            text = text.replace(secret, REDACTED)
        text = _SESSION_IDS.sub(rf"\g<1>{REDACTED}", text)
        return _KEY_VALUE.sub(rf"\g<1>{REDACTED}", text)

    def filter(self, record: logging.LogRecord) -> bool:
        try:
            message = record.getMessage()
        except (TypeError, ValueError):
            return True
        redacted = self.redact(message)
        if redacted != message:
            record.msg = redacted
            record.args = None
        self._redact_traceback(record)
        return True

    def _redact_traceback(self, record: logging.LogRecord) -> None:
        """Replace credentials in the traceback, which a handler formats later.

        The last line of a traceback repeats the text of the exception. When
        that holds a credential, the record keeps the redacted text only.
        """
        text = record.exc_text
        if not text and record.exc_info and record.exc_info[0] is not None:
            text = _FORMATTER.formatException(record.exc_info)
        if not text:
            return
        redacted = self.redact(text)
        if redacted != text:
            record.exc_text = redacted
            record.exc_info = None


REDACT_FILTER = RedactFilter()


def _logger_names(package: ModuleType) -> Iterator[str]:
    """Yield the logger name of the package and of each module in it."""
    yield package.__name__
    root = Path(package.__file__).parent
    for path in root.rglob("*.py"):
        parts = path.relative_to(root).with_suffix("").parts
        if parts[-1] == "__init__":
            parts = parts[:-1]
        if parts:
            yield ".".join((package.__name__, *parts))


def install(*packages: ModuleType) -> None:
    """Add the filter to the logger of every module in the packages.

    A filter only sees the records of the logger it is on, not those of
    its children, so each module's logger gets it. The names come from the
    files, because modules such as the config flow are imported later.
    """
    for package in packages:
        for name in _logger_names(package):
            logger = logging.getLogger(name)
            if REDACT_FILTER not in logger.filters:
                logger.addFilter(REDACT_FILTER)
