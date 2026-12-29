"""The monthly restore check with pg_dump 17 against a PostgreSQL 16 server."""

from spa.backup import _only_newer_setting

KNOWN = ('pg_restore: error: could not execute query: ERROR:  unrecognized configuration parameter "transaction_timeout"\n'
         "Command was: SET transaction_timeout = 0;\npg_restore: warning: errors ignored on restore: 1\n")


def test_only_the_known_harmless_error_is_accepted():
    assert _only_newer_setting(KNOWN)
    assert not _only_newer_setting("")
    assert not _only_newer_setting('pg_restore: error: ERROR:  relation "users" already exists')
    assert not _only_newer_setting(KNOWN + 'pg_restore: error: ERROR:  relation "users" already exists')
