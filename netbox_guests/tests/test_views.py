# SPDX-License-Identifier: AGPL-3.0-or-later
"""UI view tests (list, add, detail, edit, delete) against real DB rows (no mocks)."""

from __future__ import annotations

from importlib import import_module
from typing import Any

from django.test import TestCase as _TestCase
from django.urls import reverse

from netbox_guests.models import (
    BackupJob,
    GuestDevice,
    GuestInterfaceConfig,
    GuestMount,
    GuestNodeMove,
    GuestProfile,
    GuestRollbackBackup,
    GuestVolumeMove,
    PveStorage,
)

_OBJECTS = "objects"


def _mgr(model: type) -> Any:
    return getattr(model, _OBJECTS)


class GuestsViewsTest(_TestCase):
    user: Any
    objects: dict[str, Any]

    @classmethod
    def setUpTestData(cls) -> None:
        users_mod: Any = import_module("users.models")
        testing: Any = import_module("utilities.testing")
        ipam_mod: Any = import_module("ipam.models")
        virt_mod: Any = import_module("virtualization.models")

        cls.user = users_mod.User.objects.create_superuser("guests-viewer", "gv@example.com", "pass")
        node = testing.create_test_device("pve-view-node")
        ctype = _mgr(virt_mod.ClusterType).create(name="PVE-View", slug="pve-view")
        cluster = _mgr(virt_mod.Cluster).create(name="pve-view-cluster", type=ctype)
        vm = _mgr(virt_mod.VirtualMachine).create(name="ct-view", cluster=cluster)
        iface = _mgr(virt_mod.VMInterface).create(virtual_machine=vm, name="eth0")
        ip = _mgr(ipam_mod.IPAddress).create(address="192.0.2.50/24")

        profile = _mgr(GuestProfile).create(virtual_machine=vm, guest_type="container", vmid=101, node=node)
        mount = _mgr(GuestMount).create(virtual_machine=vm, mp=0, path="/mnt/data", volume="/tank/data")
        dev = _mgr(GuestDevice).create(virtual_machine=vm, kind="usb", selector="0bda:0129")
        icfg = _mgr(GuestInterfaceConfig).create(interface=iface, bridge="vmbr0")
        storage = _mgr(PveStorage).create(
            node=node,
            storage_id="pbs-main",
            server=ip,
            datastore="backups",
            username="pve@pbs",
            bao_secret_path="svc/pbs/pve",
        )
        job = _mgr(BackupJob).create(node=node, job_id="nightly", storage="pbs-main", schedule="02:00")
        old = testing.create_test_device("pve-view-old")
        move = _mgr(GuestNodeMove).create(virtual_machine=vm, source_node=old, pbs_storage="pbs-main")
        rollback = _mgr(GuestRollbackBackup).create(label="before", virtual_machine=vm, storage="pbs-main")
        volume = _mgr(GuestVolumeMove).create(virtual_machine=vm, volume="rootfs", target_storage="local")

        cls.objects = {
            "guestprofile": profile,
            "guestmount": mount,
            "guestdevice": dev,
            "guestinterfaceconfig": icfg,
            "pvestorage": storage,
            "backupjob": job,
            "guestnodemove": move,
            "guestrollbackbackup": rollback,
            "guestvolumemove": volume,
        }

    def setUp(self) -> None:
        self.client.force_login(self.user)

    def test_all_crud_views_render(self) -> None:
        for name, obj in self.objects.items():
            for route, kwargs in (
                (f"plugins:netbox_guests:{name}_list", {}),
                (f"plugins:netbox_guests:{name}_add", {}),
                (f"plugins:netbox_guests:{name}", {"pk": obj.pk}),
                (f"plugins:netbox_guests:{name}_edit", {"pk": obj.pk}),
                (f"plugins:netbox_guests:{name}_delete", {"pk": obj.pk}),
            ):
                with self.subTest(route=route):
                    resp = self.client.get(reverse(route, kwargs=kwargs))
                    expected = (200, 302) if route.endswith("_delete") else (200,)
                    self.assertIn(resp.status_code, expected)
