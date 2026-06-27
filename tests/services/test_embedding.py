"""Tests for EmbeddingService."""

from unittest.mock import AsyncMock, MagicMock, patch

import httpx
import pytest

from app.core.exceptions import EmbeddingServiceError
from app.services.embedding_service import EmbeddingService


@pytest.fixture
def mock_settings():
    """Mock settings for testing."""
    with patch("app.services.embedding_service.settings") as mock:
        mock.openrouter_api_key = "test-api-key"
        mock.embedding_model = "openai/text-embedding-3-small"
        # Must match the length of the mock embeddings used below, otherwise
        # generate_embeddings_batch's dimension check rejects them.
        mock.embedding_dimension = 3
        yield mock


@pytest.fixture
def embedding_service(mock_settings):
    """Create an EmbeddingService instance for testing."""
    return EmbeddingService(max_retries=0, timeout=1)


def _mock_response(json_data, status_code=200, raise_exc=None):
    """Build a stand-in for httpx.Response."""
    response = MagicMock(spec=httpx.Response)
    response.status_code = status_code
    response.json.return_value = json_data
    if raise_exc is not None:
        response.raise_for_status.side_effect = raise_exc
    else:
        response.raise_for_status.return_value = None
    return response


def _patch_post(service, **kwargs):
    """Patch the service's async HTTP client `post` with an AsyncMock."""
    return patch.object(service._client, "post", AsyncMock(**kwargs))


class TestEmbeddingServiceInit:
    """Tests for EmbeddingService initialization."""

    def test_init_success(self, mock_settings):
        """Should initialize successfully with valid settings."""
        service = EmbeddingService()
        assert service.model == "openai/text-embedding-3-small"
        assert service.api_key == "test-api-key"

    def test_init_missing_api_key(self):
        """Should raise error when API key is missing."""
        with patch("app.services.embedding_service.settings") as mock:
            mock.openrouter_api_key = None
            mock.embedding_model = "openai/text-embedding-3-small"
            with pytest.raises(EmbeddingServiceError, match="API key required"):
                EmbeddingService()

    def test_init_missing_model(self):
        """Should raise error when model is not specified."""
        with patch("app.services.embedding_service.settings") as mock:
            mock.openrouter_api_key = "test-key"
            mock.embedding_model = None
            with pytest.raises(EmbeddingServiceError, match="model not specified"):
                EmbeddingService()


class TestGenerateEmbeddingsBatch:
    """Tests for generate_embeddings_batch method."""

    async def test_empty_input_returns_empty_list(self, embedding_service):
        """Should return empty list for empty input."""
        result = await embedding_service.generate_embeddings_batch([])
        assert result == []

    async def test_success(self, embedding_service):
        """Should return embeddings on successful API call."""
        response = _mock_response(
            {
                "data": [
                    {"index": 0, "embedding": [0.1, 0.2, 0.3]},
                    {"index": 1, "embedding": [0.4, 0.5, 0.6]},
                ]
            }
        )

        with _patch_post(embedding_service, return_value=response) as mock_post:
            texts = ["text1", "text2"]
            embeddings = await embedding_service.generate_embeddings_batch(texts)

            assert embeddings == [[0.1, 0.2, 0.3], [0.4, 0.5, 0.6]]
            mock_post.assert_awaited_once()

            call_kwargs = mock_post.call_args.kwargs
            assert call_kwargs["json"]["model"] == "openai/text-embedding-3-small"
            assert call_kwargs["json"]["input"] == texts

    async def test_correct_ordering(self, embedding_service):
        """Should return embeddings in correct order even if API returns unordered."""
        response = _mock_response(
            {
                "data": [
                    {"index": 2, "embedding": [0.7, 0.8, 0.9]},
                    {"index": 0, "embedding": [0.1, 0.2, 0.3]},
                    {"index": 1, "embedding": [0.4, 0.5, 0.6]},
                ]
            }
        )

        with _patch_post(embedding_service, return_value=response):
            embeddings = await embedding_service.generate_embeddings_batch(["a", "b", "c"])
            assert embeddings == [[0.1, 0.2, 0.3], [0.4, 0.5, 0.6], [0.7, 0.8, 0.9]]

    async def test_api_network_error(self, embedding_service):
        """Should raise EmbeddingServiceError on network failure."""
        with _patch_post(embedding_service, side_effect=httpx.RequestError("Network error")):
            with pytest.raises(EmbeddingServiceError, match="API request failed"):
                await embedding_service.generate_embeddings_batch(["text"])

    async def test_api_http_error(self, embedding_service):
        """Should raise EmbeddingServiceError on HTTP error status."""
        http_error = httpx.HTTPStatusError(
            "429 Too Many Requests", request=MagicMock(), response=MagicMock()
        )
        response = _mock_response({}, status_code=429, raise_exc=http_error)

        with _patch_post(embedding_service, return_value=response):
            with pytest.raises(EmbeddingServiceError):
                await embedding_service.generate_embeddings_batch(["text"])

    async def test_invalid_response_missing_data(self, embedding_service):
        """Should raise EmbeddingServiceError when response missing 'data' key."""
        response = _mock_response({"invalid": "response"})

        with _patch_post(embedding_service, return_value=response):
            with pytest.raises(EmbeddingServiceError, match="Unexpected API response"):
                await embedding_service.generate_embeddings_batch(["text"])

    async def test_invalid_response_missing_embedding(self, embedding_service):
        """Should raise EmbeddingServiceError when embedding field missing."""
        response = _mock_response({"data": [{"index": 0}]})

        with _patch_post(embedding_service, return_value=response):
            with pytest.raises(EmbeddingServiceError, match="Unexpected API response"):
                await embedding_service.generate_embeddings_batch(["text"])


class TestTestConnection:
    """Tests for test_connection method."""

    async def test_connection_success(self, embedding_service):
        """Should return True on successful connection."""
        response = _mock_response({})

        with _patch_post(embedding_service, return_value=response):
            assert await embedding_service.test_connection() is True

    async def test_connection_failure(self, embedding_service):
        """Should return False on connection failure."""
        with _patch_post(embedding_service, side_effect=httpx.RequestError("Failed")):
            assert await embedding_service.test_connection() is False
