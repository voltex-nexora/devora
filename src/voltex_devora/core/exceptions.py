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
