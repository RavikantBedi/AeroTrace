"""AeroTrace Inventory / Part Genealogy Service.

Owns parts, part numbers, serials, lots, suppliers, BOM revisions/lines, and the
install/remove history that constitutes part genealogy. Owns ``inventory_db`` and
publishes ``aerotrace.inventory.events.v1``.
"""

from __future__ import annotations

__version__ = "0.1.0"

__all__ = ["__version__"]