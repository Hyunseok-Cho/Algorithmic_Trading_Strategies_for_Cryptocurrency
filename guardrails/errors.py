"""Stable application exceptions independent of database and exchange libraries."""


class ASFCError(Exception):
    """Base error for expected application failures."""


class ConfigurationError(ASFCError):
    """Configuration cannot be read, merged, or validated."""


class DataValidationError(ASFCError):
    """Required market data is invalid or incomplete."""
