"""Base exceptions shared by DEVORA components."""


class DevoraError(Exception):
    """Base class for all DEVORA errors, with structured details for logging."""

    code = "DEVORA_ERROR"

    def __init__(self, message: str, *, details: dict[str, str] | None = None) -> None:
        super().__init__(message)
        self.message = message
        self.details = dict(details or {})


class ConfigurationError(DevoraError):
    """Configuration is missing or invalid."""

    code = "CONFIGURATION_ERROR"


class SerializationError(DevoraError):
    """Data could not be serialized or deserialized."""

    code = "SERIALIZATION_ERROR"


class UnsupportedVersionError(SerializationError):
    """A message declares a protocol version that is not supported."""

    code = "UNSUPPORTED_VERSION"


class PayloadTooLargeError(SerializationError):
    """Serialized data exceeds the configured size limit."""

    code = "PAYLOAD_TOO_LARGE"


class NotFoundError(DevoraError):
    """A requested record does not exist."""

    code = "NOT_FOUND"


class DuplicateRecordError(DevoraError):
    """A record with the same identifier already exists."""

    code = "DUPLICATE_RECORD"


class ConcurrencyConflictError(DevoraError):
    """A record changed since it was read."""

    code = "CONCURRENCY_CONFLICT"
