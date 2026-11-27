"""Domain errors raised by the service layer.

Services know nothing about HTTP. main.py maps each error to a status code,
so business rules stay testable without a web server.
"""


class DomainError(Exception):
    status_code = 400
    code = "bad_request"

    def __init__(self, message: str):
        super().__init__(message)
        self.message = message


class NotFoundError(DomainError):
    status_code = 404
    code = "not_found"


class ConflictError(DomainError):
    status_code = 409
    code = "conflict"


class InsufficientFundsError(DomainError):
    status_code = 422
    code = "insufficient_funds"


class AuthenticationError(DomainError):
    status_code = 401
    code = "not_authenticated"
