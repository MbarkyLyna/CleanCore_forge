class ProviderConfigError(RuntimeError):
    """The provider is not configured (missing key, model, ...). Retrying cannot help."""


class GenerationError(RuntimeError):
    """The provider failed or returned something unusable. The pipeline records it and retries."""


class UnsafeFiles(ValueError):
    """The model returned files that the file policy refuses to write."""
