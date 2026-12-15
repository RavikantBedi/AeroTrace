"""configuration fk restrict

Prevent deleting a vehicle from cascading away its immutable configuration history.
The vehicle service also blocks this at the API with a 409; this FK change is the
database-level guarantee.

Revision ID: 9f2c1a7b6d10
Revises: 87c0894d8fe4
Create Date: 2026-12-14
"""

from __future__ import annotations

from collections.abc import Sequence

from alembic import op

revision: str = "9f2c1a7b6d10"
down_revision: str | None = "87c0894d8fe4"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.drop_constraint(
        "fk_configuration_revisions_vehicle_id_vehicles",
        "configuration_revisions",
        type_="foreignkey",
    )
    op.create_foreign_key(
        "fk_configuration_revisions_vehicle_id_vehicles",
        "configuration_revisions",
        "vehicles",
        ["vehicle_id"],
        ["id"],
        ondelete="RESTRICT",
    )
    op.drop_constraint(
        "fk_configuration_snapshots_vehicle_id_vehicles",
        "configuration_snapshots",
        type_="foreignkey",
    )
    op.create_foreign_key(
        "fk_configuration_snapshots_vehicle_id_vehicles",
        "configuration_snapshots",
        "vehicles",
        ["vehicle_id"],
        ["id"],
        ondelete="RESTRICT",
    )


def downgrade() -> None:
    op.drop_constraint(
        "fk_configuration_snapshots_vehicle_id_vehicles",
        "configuration_snapshots",
        type_="foreignkey",
    )
    op.create_foreign_key(
        "fk_configuration_snapshots_vehicle_id_vehicles",
        "configuration_snapshots",
        "vehicles",
        ["vehicle_id"],
        ["id"],
        ondelete="CASCADE",
    )
    op.drop_constraint(
        "fk_configuration_revisions_vehicle_id_vehicles",
        "configuration_revisions",
        type_="foreignkey",
    )
    op.create_foreign_key(
        "fk_configuration_revisions_vehicle_id_vehicles",
        "configuration_revisions",
        "vehicles",
        ["vehicle_id"],
        ["id"],
        ondelete="CASCADE",
    )