"""AeroTrace Audit Service.

Append-only audit trail. Consumes domain events and records one audit row per event,
using a processed-event table for idempotency. Provides an authenticated read API.
"""

from __future__ import annotations

__version__ = "0.1.0"

__all__ = ["__version__"]
