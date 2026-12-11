class ServiceError(Exception):
    """Base exception for business-logic and validation errors."""


class ValidationError(ServiceError):
    """Raised when user input or state violates business rules."""


class ConflictError(ServiceError):
    """Raised on duplicate records, capacity limits, or illegal transitions."""


class DuplicateRegistrationError(ConflictError):
    """Raised when an email already has an active seat in the same session."""


class PermissionDeniedError(ServiceError):
    """Raised when an actor lacks permission for a resource or action."""


class NotFoundError(ServiceError):
    """Raised when a requested entity does not exist."""
