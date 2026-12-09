"""Credentials stay out of the log."""

import logging
import sys

import aiocasambi
import pytest
from aiocasambi.helper import Helper

import custom_components.casambi as integration
from custom_components.casambi import redact

from .conftest import API_KEY, EMAIL, SECRETS, USER_PASSWORD


def test_key_value_pairs_are_redacted():
    """Values of known keys go, whatever they are; the rest stays."""
    filt = redact.RedactFilter()
    text = (
        "headers: {'X-Casambi-Key': 'abc', 'X-Casambi-Session': 'def.ghi'} "
        "auth: {'email': 'a@b.example', 'password': 'p w'} "
        "data: {'sessionId': 'xyz', 'name': 'Home'} value=0.5"
    )
    out = filt.redact(text)
    for secret in ("abc", "def.ghi", "a@b.example", "xyz"):
        assert secret not in out
    assert "'name': 'Home'" in out
    assert "value=0.5" in out


def test_quoted_value_goes_as_a_whole():
    """A quoted value with spaces, commas or braces is replaced up to its quote."""
    filt = redact.RedactFilter()
    out = filt.redact("auth: {'email': 'a@b.example', 'password': 'one two, fo}ur'}")
    for part in ("one", "two", "fo", "ur"):
        assert part not in out


def test_session_ids_are_redacted():
    """The session ids aiocasambi logs after a login and when a websocket opens."""
    filt = redact.RedactFilter()
    text = (
        "network_ids: {'net1'} session_ids: {'net1': 'sid-one',\n 'net2': 'sid-two'} "
        "ws_open message: {'method': 'open', 'id': 'net1', 'session': 'sid-one', "
        "'ref': 'r1', 'wire': 3} websession=<x>"
    )
    out = filt.redact(text)
    assert "sid-one" not in out
    assert "sid-two" not in out
    assert "'method': 'open'" in out
    assert "'wire': 3" in out
    assert "websession=<x>" in out


def test_known_secrets_are_redacted_anywhere():
    """A configured secret goes wherever it turns up."""
    filt = redact.RedactFilter()
    filt.add_secrets("s3cret", None, "")
    assert filt.redact("wss://host/?token=s3cret&x=1") == (
        f"wss://host/?token={redact.REDACTED}&x=1"
    )


def test_record_with_arguments():
    """A record with %-style arguments is redacted after formatting."""
    filt = redact.RedactFilter()
    filt.add_secrets("s3cret")
    record = logging.LogRecord("x", logging.DEBUG, "", 0, "got %s", ("s3cret",), None)
    assert filt.filter(record) is True
    assert record.getMessage() == f"got {redact.REDACTED}"


def test_traceback_is_redacted():
    """The exception text at the end of a traceback is redacted too."""
    filt = redact.RedactFilter()
    filt.add_secrets("s3cret")
    try:
        raise ValueError("refused: sessionId=abc123 key s3cret")
    except ValueError:
        exc_info = sys.exc_info()
    record = logging.LogRecord("x", logging.ERROR, "", 0, "failed", None, exc_info)
    filt.filter(record)

    output = logging.Formatter().format(record)
    assert "s3cret" not in output
    assert "abc123" not in output
    assert "ValueError" in output


def test_traceback_without_credentials_is_kept():
    """A traceback with nothing to hide stays as it is, for other handlers."""
    filt = redact.RedactFilter()
    try:
        raise ValueError("nothing here")
    except ValueError:
        exc_info = sys.exc_info()
    record = logging.LogRecord("x", logging.ERROR, "", 0, "failed", None, exc_info)
    filt.filter(record)

    assert record.exc_info is exc_info


def test_every_module_logger_has_the_filter():
    """Also modules that are imported later, such as the config flow."""
    names = [
        *redact._logger_names(aiocasambi),
        *redact._logger_names(integration),
    ]
    assert "aiocasambi.helper" in names
    assert "custom_components.casambi.config_flow" in names
    assert "custom_components.casambi.casambi.CasambiController" in names
    for name in names:
        assert redact.REDACT_FILTER in logging.getLogger(name).filters, name


async def test_aiocasambi_login_is_redacted(caplog):
    """What aiocasambi logs when it checks a password has no credentials in it."""

    class NoNetwork:
        def request(self, *args, **kwargs):
            raise RuntimeError("no network in tests")

    caplog.set_level(logging.DEBUG, logger="aiocasambi")
    helper = Helper(email=EMAIL, api_key=API_KEY, websession=NoNetwork())
    with pytest.raises(RuntimeError):
        await helper.test_user_password(password=USER_PASSWORD)

    assert "headers" in caplog.text
    for secret in SECRETS[:3]:
        assert secret not in caplog.text
