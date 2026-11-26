from collections.abc import Mapping


class AppError(Exception):
    code = "APPLICATION_ERROR"
    message = "The operation failed"
    retryable = False

    def __init__(self, *, metadata: Mapping[str, object] | None = None) -> None:
        super().__init__(self.message)
        self.metadata = dict(metadata or {})


class ResourceNotFoundError(AppError):
    code = "RESOURCE_NOT_FOUND"
    message = "The resource was not found"


class ValidationError(AppError):
    code = "INVALID_INPUT"
    message = "The input is invalid"


class AuthenticationError(AppError):
    code = "AUTHENTICATION_REQUIRED"
    message = "Authentication is required"


class AuthorizationError(AppError):
    code = "ACCESS_DENIED"
    message = "Access is denied"


class ConflictError(AppError):
    code = "CONFLICT"
    message = "The operation conflicts with existing state"


class InfrastructureError(AppError):
    code = "INFRASTRUCTURE_ERROR"
    message = "An internal dependency failed"


class DatabaseError(InfrastructureError):
    code = "DATABASE_ERROR"
    message = "The database operation failed"
