"""Download the FastEmbed ONNX model during the Vercel build.

The model is stored in ``./models`` so it becomes part of the deployment
bundle. At runtime the read-only bundle is copied to a writable temp
directory before FastEmbed loads it.
"""

from __future__ import annotations

import logging

from backend.config import PROJECT_ROOT, configure_logging, settings
from backend.ingestion.embedder import Embedder


def main() -> int:
    configure_logging(settings.log_level)
    logger = logging.getLogger(__name__)

    cache_dir = PROJECT_ROOT / settings.embedding_cache_dir
    logger.info("Prefetching embedding model into %s", cache_dir)
    try:
        embedder = Embedder(cache_dir=cache_dir)
        dimension = embedder.dimension
    except Exception as exc:  # pragma: no cover - network/build environment guard
        # Do not fail the deployment if the model cannot be downloaded during
        # the build. At runtime FastEmbed can retry into the writable /tmp
        # cache, at the cost of a slower first request.
        logger.warning("Model prefetch skipped: %s", type(exc).__name__)
        return 0

    logger.info("Embedding model ready: %s (dimension=%s)", embedder.model_name, dimension)
    print(f"Embedding model ready: {embedder.model_name} (dimension={dimension})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
