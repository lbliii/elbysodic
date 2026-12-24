"""Tenant-aware SQLite repository for forum-domain operations."""

from __future__ import annotations

from elbysodic.db.repositories.oauth import OAuthRepositoryMixin


class ForumRepository(
    OAuthRepositoryMixin,
):
    """Small repository layer that keeps community scope explicit."""
