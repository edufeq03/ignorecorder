"""Domain-specific exception hierarchy for IgnoRecorder."""


class IgnoRecorderError(Exception):
    """Base exception for all IgnoRecorder errors."""


class DependencyError(IgnoRecorderError):
    """Raised when a required system tool or library is missing."""


class AudioBackendError(IgnoRecorderError):
    """Raised when PulseAudio/PipeWire cannot be queried or has no audio devices."""


class ValidationError(IgnoRecorderError):
    """Raised when user-provided configuration, paths, or arguments are invalid."""


class RecordingError(IgnoRecorderError):
    """Raised when starting, running, stopping, or validating a recording fails."""
