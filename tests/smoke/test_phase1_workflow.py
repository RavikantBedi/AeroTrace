"""Phase 1 critical workflow, end to end through the running gateway.

Vehicle -> configuration revision -> BOM revision -> parts -> install -> snapshot
-> vehicle->parts -> part->vehicles -> configuration->BOM, plus audit events.
Skipped (not failed) when the gateway is not running.
"""

from __future__ import annotations

import os
import time
import uuid

import httpx
import pytest

BASE_URL = os.environ.get("AEROTRACE_SMOKE_BASE_URL", "http://localhost:8000")
ADMIN_EMAIL = os.environ.get("BOOTSTRAP_ADMIN_EMAIL", "admin@aerotrace.local")
ADMIN_PASSWORD = os.environ.get("BOOTSTRAP_ADMIN_PASSWORD", "ChangeMe-Admin-123!")


def _gateway_up() -> bool:
    try:
        return httpx.get(f"{BASE_URL}/healthz", timeout=2.0).status_code == 200
    except httpx.HTTPError:
        return False


pytestmark = [
    pytest.mark.smoke,
    pytest.mark.skipif(not _gateway_up(), reason="gateway is not running"),
]


def _login(client: httpx.Client) -> dict[str, str]:
    response = client.post(
        f"{BASE_URL}/oauth2/token",
        data={
            "grant_type": "password",
            "username": ADMIN_EMAIL,
            "password": ADMIN_PASSWORD,
        },
    )
    response.raise_for_status()
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


def _assert_ok(response: httpx.Response) -> dict:
    assert response.status_code in (200, 201), response.text
    return response.json()


def test_critical_workflow() -> None:
    suffix = uuid.uuid4().hex[:8]
    with httpx.Client(timeout=15.0) as client:
        headers = _login(client)

        # 1. Vehicle
        vehicle = _assert_ok(
            client.post(
                f"{BASE_URL}/api/v1/vehicles",
                headers=headers,
                json={"serial_number": f"UAV-{suffix}", "model": "AT-1", "status": "ACTIVE"},
            )
        )
        vehicle_id = vehicle["id"]

        # 2. Create a draft before the BOM exists.
        config = _assert_ok(
            client.post(
                f"{BASE_URL}/api/v1/vehicles/{vehicle_id}/configurations",
                headers=headers,
                json={
                    "firmware_version": "FW-1.4.2",
                    "autopilot_config": {"loop": "pid"},
                    "payload_config": {"camera": True},
                },
            )
        )
        # Create catalog entries.
        assembly = _assert_ok(
            client.post(
                f"{BASE_URL}/api/v1/part-numbers",
                headers=headers,
                json={"part_number": f"ASM-{suffix}", "name": "Frame Assembly", "category": "structure"},
            )
        )
        battery = _assert_ok(
            client.post(
                f"{BASE_URL}/api/v1/part-numbers",
                headers=headers,
                json={"part_number": f"BATT-{suffix}", "name": "Battery Pack", "category": "power"},
            )
        )
        # 3. BOM revision: create, add line, validate, release.
        bom = _assert_ok(
            client.post(
                f"{BASE_URL}/api/v1/boms",
                headers=headers,
                json={"assembly_part_number_id": assembly["id"], "revision_code": "A"},
            )
        )
        bom_id = bom["id"]
        _assert_ok(
            client.post(
                f"{BASE_URL}/api/v1/boms/{bom_id}/lines",
                headers=headers,
                json={"part_number_id": battery["id"], "position": "B1", "quantity": 1},
            )
        )
        validation = _assert_ok(
            client.post(f"{BASE_URL}/api/v1/boms/{bom_id}/validate", headers=headers)
        )
        assert validation["valid"] is True
        released = _assert_ok(
            client.post(f"{BASE_URL}/api/v1/boms/{bom_id}/release", headers=headers)
        )
        assert released["status"] == "RELEASED"

        config_url = f"{BASE_URL}/api/v1/configurations/{config['id']}"
        updated = _assert_ok(client.patch(config_url, headers=headers, json={"bom_revision_id": bom_id}))
        assert updated["bom_revision_id"] == bom_id

        # 4. Supplier, lot and serialized component.
        supplier = _assert_ok(client.post(
            f"{BASE_URL}/api/v1/suppliers", headers=headers,
            json={"code": f"SUP-{suffix}", "name": "Synthetic supplier"},
        ))
        lot_body = {"part_number_id": battery["id"], "supplier_id": supplier["id"], "lot_number": suffix}
        lot = _assert_ok(client.post(f"{BASE_URL}/api/v1/lots", headers=headers, json=lot_body))
        assert client.post(f"{BASE_URL}/api/v1/lots", headers=headers, json=lot_body).status_code == 409
        part = _assert_ok(
            client.post(
                f"{BASE_URL}/api/v1/parts",
                headers=headers,
                json={"part_number_id": battery["id"], "serial_number": f"SER-{suffix}", "lot_id": lot["id"]},
            )
        )
        part_id = part["id"]

        # 5. Install the part on the vehicle.
        _assert_ok(
            client.post(
                f"{BASE_URL}/api/v1/inventory/install",
                headers=headers,
                json={"part_id": part_id, "vehicle_id": vehicle_id},
            )
        )

        snapshot = _assert_ok(
            client.post(
                f"{BASE_URL}/api/v1/configurations/{config['id']}/snapshot", headers=headers
            )
        )
        assert len(snapshot["snapshot_hash"]) == 64
        assert snapshot["bom_revision_id"] == bom_id

        assert client.patch(config_url, headers=headers, json={"notes": "late"}).status_code == 409

        # 6. Vehicle -> parts traceability.
        vehicle_parts = _assert_ok(
            client.get(f"{BASE_URL}/api/v1/inventory/vehicles/{vehicle_id}/parts", headers=headers)
        )
        assert any(row["part_id"] == part_id for row in vehicle_parts)

        # 7. Part -> vehicles traceability.
        part_vehicles = _assert_ok(
            client.get(f"{BASE_URL}/api/v1/parts/{part_id}/vehicles", headers=headers)
        )
        assert any(row["vehicle_id"] == vehicle_id for row in part_vehicles)

        # 8. Configuration -> BOM traceability.
        bom_detail = _assert_ok(client.get(f"{BASE_URL}/api/v1/boms/{bom_id}", headers=headers))
        assert len(bom_detail["lines"]) == 1
        snapshot_read = _assert_ok(
            client.get(f"{BASE_URL}/api/v1/configuration-snapshots/{snapshot['id']}", headers=headers)
        )
        assert snapshot_read["bom_revision_id"] == bom_id

        _assert_ok(client.post(
            f"{BASE_URL}/api/v1/inventory/remove", headers=headers, json={"part_id": part_id}
        ))
        history = _assert_ok(client.get(f"{BASE_URL}/api/v1/inventory/parts/{part_id}/genealogy", headers=headers))
        assert history[0]["removed_at"]
        assert _assert_ok(client.get(
            f"{BASE_URL}/api/v1/configuration-snapshots/{snapshot['id']}", headers=headers
        )) == snapshot_read

        # 9. Audit trail catches up (eventual consistency): expect the Phase 1 events.
        wanted = {
            ("vehicle.created", vehicle_id),
            ("configuration.revision.created", config["id"]),
            ("configuration.revision.updated", config["id"]),
            ("configuration.snapshot.created", snapshot["id"]),
            ("part_number.created", battery["id"]),
            ("supplier.created", supplier["id"]),
            ("lot.created", lot["id"]),
            ("bom.revision.created", bom_id),
            ("bom.line.added", bom_id),
            ("bom.revision.released", bom_id),
            ("part.created", part_id),
            ("part.installed", part_id),
            ("part.removed", part_id),
        }
        seen: set[tuple[str, str]] = set()
        for _ in range(15):
            events = _assert_ok(
                client.get(f"{BASE_URL}/api/v1/audit/events?limit=100", headers=headers)
            )
            seen = {(item["source_event_type"], item["resource_id"]) for item in events["items"]}
            if wanted <= seen:
                break
            time.sleep(1.0)
        assert wanted <= seen, f"missing audit events: {wanted - seen}"