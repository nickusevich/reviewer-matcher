# app/services/embedding_service.py
"""Service for generating semantic embeddings using OpenRouter API."""

import asyncio

import httpx

from app.core.config import settings
from app.core.exceptions import EmbeddingServiceError
from app.core.logging import logger

# Status codes worth retrying (rate limiting + temporary upstream failures).
RETRYABLE_STATUS = frozenset({429, 500, 502, 503, 504})


class EmbeddingService:
    """Generates semantic embeddings using OpenRouter API."""

    def __init__(
        self,
        model: str | None = None,
        max_retries: int = 3,
        timeout: int = 30,
        backoff_factor: float = 1.0,
    ):
        self.api_key = settings.openrouter_api_key
        if not self.api_key:
            raise EmbeddingServiceError(
                "OpenRouter API key required. Set OPENROUTER_API_KEY in .env"
            )

        self.model = model or settings.embedding_model
        if not self.model:
            raise EmbeddingServiceError(
                "Embedding model not specified. Set EMBEDDING_MODEL in .env"
            )

        self.timeout = timeout
        self.max_retries = max_retries
        self.backoff_factor = backoff_factor
        self.base_url = "https://openrouter.ai/api/v1/embeddings"
        self._client = httpx.AsyncClient(timeout=timeout)

        logger.info(f"EmbeddingService initialized with model: {self.model}")

    async def aclose(self) -> None:
        """Close the underlying HTTP client. Call once on application shutdown."""
        await self._client.aclose()

    def _headers(self) -> dict[str, str]:
        return {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
        }

    async def generate_embeddings_batch(self, texts: list[str]) -> list[list[float]]:
        """Generate embeddings for a batch of texts, retrying temporary failures."""
        if not texts:
            return []

        payload = {"model": self.model, "input": texts}

        for attempt in range(self.max_retries + 1):
            try:
                response = await self._client.post(
                    self.base_url, headers=self._headers(), json=payload
                )
            except httpx.RequestError as e:
                if attempt < self.max_retries:
                    await asyncio.sleep(self.backoff_factor * 2**attempt)
                    continue
                logger.error(f"OpenRouter API request failed: {e}")
                raise EmbeddingServiceError(f"API request failed: {e}") from e

            if response.status_code in RETRYABLE_STATUS and attempt < self.max_retries:
                await asyncio.sleep(self.backoff_factor * 2**attempt)
                continue

            return self._parse_response(response)

        # All attempts returned a retryable status code without ever succeeding.
        raise EmbeddingServiceError("API request failed after exhausting retries")

    def _parse_response(self, response: httpx.Response) -> list[list[float]]:
        """Validate the HTTP response and extract embeddings in input order."""
        try:
            response.raise_for_status()
        except httpx.HTTPStatusError as e:
            logger.error(f"OpenRouter API request failed: {e}")
            raise EmbeddingServiceError(f"API request failed: {e}") from e

        data = response.json()

        if "error" in data:
            raise EmbeddingServiceError(data["error"].get("message", "Unknown error"))

        if "data" not in data:
            raise EmbeddingServiceError(f"Unexpected API response format: {data}")

        try:
            embeddings = [
                item["embedding"] for item in sorted(data["data"], key=lambda x: x["index"])
            ]
        except KeyError as e:
            logger.error(f"Missing key in API response: {e}")
            raise EmbeddingServiceError(f"Unexpected API response format: missing {e}") from e

        expected_dim = settings.embedding_dimension
        for i, emb in enumerate(embeddings):
            if len(emb) != expected_dim:
                raise EmbeddingServiceError(
                    f"Embedding {i} has dimension {len(emb)}, expected {expected_dim}"
                )

        logger.debug(f"Generated {len(embeddings)} embeddings")
        return embeddings

    async def test_connection(self) -> bool:
        """Test connection to OpenRouter API."""
        try:
            response = await self._client.post(
                self.base_url,
                headers=self._headers(),
                json={"model": self.model, "input": ["Test connection"]},
            )
            response.raise_for_status()
            logger.info("Successfully connected to OpenRouter API")
            return True
        except httpx.HTTPError as e:
            logger.error(f"Failed to connect to OpenRouter API: {e}")
            return False
