"""Vercel entrypoint.

Vercel detects a FastAPI instance named ``app`` in a root-level ``app.py``.
The actual application lives in :mod:`backend.app`.
"""

from backend.app import app

__all__ = ["app"]
