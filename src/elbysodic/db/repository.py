"""Tenant-aware SQLite repository for forum-domain operations."""

from __future__ import annotations

from elbysodic.db.repositories.agents import AgentRepositoryMixin


class ForumRepository(
    AgentRepositoryMixin,
):
    """Small repository layer that keeps community scope explicit."""
