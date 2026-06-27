# app/core/exceptions.py
"""Custom exceptions for the application."""


class ReviewerMatchingError(Exception):
    """Base exception for all application errors."""

    pass


class PublicationNotFoundError(ReviewerMatchingError):
    """Raised when a publication ID does not exist in the database."""

    def __init__(self, publication_id: int):
        self.publication_id = publication_id
        super().__init__(f"Publication with ID {publication_id} not found")


class EmbeddingServiceError(ReviewerMatchingError):
    """Raised when embedding generation fails."""

    pass


class ConflictDetectionError(ReviewerMatchingError):
    """Raised when conflict detection fails."""

    pass


class AuthorHistoryLoadError(ReviewerMatchingError):
    """Raised when author history file cannot be loaded."""

    def __init__(self, path: str, reason: str):
        self.path = path
        self.reason = reason
        super().__init__(f"Failed to load author history from {path}: {reason}")
