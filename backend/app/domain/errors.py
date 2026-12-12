from app.domain.models import Flag


class DomainError(Exception):
    """Base class for business errors. `code` is stable and exposed to API clients."""

    code: str = "domain_error"


class FlagNotFound(DomainError):
    code = "flag_not_found"

    def __init__(self, key: str) -> None:
        super().__init__(f"Flag '{key}' does not exist.")
        self.key = key


class EnvironmentNotFound(DomainError):
    code = "environment_not_found"

    def __init__(self, key: str) -> None:
        super().__init__(f"Environment '{key}' does not exist.")
        self.key = key


class FlagAlreadyExists(DomainError):
    code = "flag_already_exists"

    def __init__(self, key: str) -> None:
        super().__init__(f"A flag with key '{key}' already exists.")
        self.key = key


class VersionConflict(DomainError):
    code = "version_conflict"

    def __init__(self, current: Flag, environment_key: str) -> None:
        super().__init__(
            f"Flag '{current.key}' was modified in '{environment_key}' since you last read it."
        )
        self.current = current
        self.environment_key = environment_key
