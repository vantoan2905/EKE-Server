from .erp_error import ErpError


class ErpValidationError(ErpError):
    """The input breaks a business rule, such as an unbalanced entry or negative stock."""
