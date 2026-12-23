from .erp_error import ErpError


class ErpNotFound(ErpError):
    """The record does not exist in the caller's organization."""
