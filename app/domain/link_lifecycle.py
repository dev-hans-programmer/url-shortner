from app.domain.errors import ResourceNotFoundError


class LinkUnavailableError(ResourceNotFoundError):
    """Do not distinguish an unavailable link from one that never existed."""
