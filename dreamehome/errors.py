"""Exception hierarchy for the dreamehome client lib.

Kept tiny and dependency-free so callers can `except dreamehome.AuthError`
without importing anything heavy. Python 3.6+ compatible.
"""


class DreameError(Exception):
    """Base class for every error this library raises."""


class AuthError(DreameError):
    """Login failed -- wrong credentials, wrong region, or refused by the cloud."""


class RateLimitError(AuthError):
    """Too many password login attempts (the cloud throttles to ~5). Back off
    and reuse a refresh token instead of password-logging-in again."""


class SessionExpired(DreameError):
    """A cached refresh token (secondary_key) no longer works; a password
    login is required to mint a fresh one."""


class NotAuthenticated(DreameError):
    """An operation needed a live session but none was established yet."""
