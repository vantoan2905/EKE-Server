from .erp_error import ErpError


class ErpStateError(ErpError):
    """The document's state does not allow the operation, such as editing a submitted one."""
