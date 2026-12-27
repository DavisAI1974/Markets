"""The one error of the real-time ROOT."""


class RealTimeRootError(Exception):
    """A row the real-time ROOT cannot take (out of tape order, not a whole price step, a column missing), or a walked
    book that does not stand as a row says it does, or a hump's number past the key's room."""
