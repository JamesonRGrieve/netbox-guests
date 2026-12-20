# SPDX-License-Identifier: AGPL-3.0-or-later
"""REST API CRUD tests (real DB + real API client, no mocks). Composes the explicit CRUD mixins
(no GraphQL type shipped). The (vm, mp) unique constraint means each row needs a distinct mp."""

from __future__ import annotations

from typing import Any, ClassVar

from django.db.models import Model
from ipam.models import IPAddress
from utilities.testing import APIViewTestCases
from virtualization.models import VMInterface

from netbox_guests.models import (
    BackupJob,
    GuestDevice,
    GuestInterfaceConfig,
    GuestMount,
    GuestProfile,
    PveStorage,
)

from .test_profile import make_device
from .utils import make_vm


class _PluginAPI:
    """Plugin API views live under the `plugins-api:` namespace. A plain mixin, not a TestCase,
    so the runner never collects it as a model-less test class."""

    view_namespace: ClassVar[str] = "plugins-api:netbox_guests"


class GuestMountAPITest(
    _PluginAPI,
    APIViewTestCases.GetObjectViewTestCase,
    APIViewTestCases.ListObjectsViewTestCase,
    APIViewTestCases.CreateObjectViewTestCase,
    APIViewTestCases.UpdateObjectViewTestCase,
    APIViewTestCases.DeleteObjectViewTestCase,
):
    model: type[Model] = GuestMount
    create_data: ClassVar[list[dict[str, Any]]]
    brief_fields: ClassVar[Any] = ["display", "id", "mp", "path", "url", "virtual_machine"]
    bulk_update_data: ClassVar[Any] = {"read_only": True}

    @classmethod
    def setUpTestData(cls) -> None:
        vm = make_vm("api-vm")
        GuestMount.objects.bulk_create(
            [
                GuestMount(virtual_machine=vm, mp=0, volume="local:0", path="/a"),
                GuestMount(virtual_machine=vm, mp=1, volume="local:1", path="/b"),
                GuestMount(virtual_machine=vm, mp=2, volume="local:2", path="/c"),
            ]
        )
        cls.create_data = [
            {"virtual_machine": vm.pk, "mp": 10, "volume": "local:10", "path": "/x"},
            {
                "virtual_machine": vm.pk,
                "mp": 11,
                "volume": "local:11",
                "path": "/y",
                "read_only": True,
            },
            {"virtual_machine": vm.pk, "mp": 12, "volume": "local:12", "path": "/z"},
            {
                "virtual_machine": vm.pk,
                "mp": 13,
                "volume": "db-mariadb:subvol-122-disk-1",
                "path": "/var/lib/mysql",
                "backup": True,
                "size_gib": 16,
                "moved_from_path": "/var/lib/mysql-front",
            },
        ]


class GuestDeviceAPITest(
    _PluginAPI,
    APIViewTestCases.GetObjectViewTestCase,
    APIViewTestCases.ListObjectsViewTestCase,
    APIViewTestCases.CreateObjectViewTestCase,
    APIViewTestCases.UpdateObjectViewTestCase,
    APIViewTestCases.DeleteObjectViewTestCase,
):
    model: type[Model] = GuestDevice
    create_data: ClassVar[list[dict[str, Any]]]
    brief_fields: ClassVar[Any] = ["display", "id", "index", "kind", "selector", "url", "virtual_machine"]
    bulk_update_data: ClassVar[Any] = {"mode": "0660"}

    @classmethod
    def setUpTestData(cls) -> None:
        vm = make_vm("api-dev-vm")
        GuestDevice.objects.bulk_create(
            [
                GuestDevice(
                    virtual_machine=vm,
                    kind="gpu",
                    selector="/dev/nvidia0",
                    index=0,
                    cgroup_allow="c 195:* rwm",
                ),
                GuestDevice(
                    virtual_machine=vm,
                    kind="gpu",
                    selector="/dev/nvidia1",
                    index=1,
                    cgroup_allow="c 195:* rwm",
                ),
                GuestDevice(virtual_machine=vm, kind="usb", selector="2341:0043", index=0),
            ]
        )
        cls.create_data = [
            {"virtual_machine": vm.pk, "kind": "gpu", "selector": "/dev/nvidiactl", "index": 0},
            {"virtual_machine": vm.pk, "kind": "pci", "selector": "0000:07:00.0", "index": 0},
            {
                "virtual_machine": vm.pk,
                "kind": "tty",
                "selector": "/dev/ttyUSB0",
                "index": 0,
                "cgroup_allow": "c 188:* rwm",
            },
        ]


class GuestProfileAPITest(
    _PluginAPI,
    APIViewTestCases.GetObjectViewTestCase,
    APIViewTestCases.ListObjectsViewTestCase,
    APIViewTestCases.CreateObjectViewTestCase,
    APIViewTestCases.UpdateObjectViewTestCase,
    APIViewTestCases.DeleteObjectViewTestCase,
):
    model: type[Model] = GuestProfile
    create_data: ClassVar[list[dict[str, Any]]]
    brief_fields: ClassVar[Any] = ["display", "guest_type", "id", "url", "virtual_machine", "vmid"]
    bulk_update_data: ClassVar[Any] = {"onboot": True}

    @classmethod
    def setUpTestData(cls) -> None:
        node = make_device("api-node")
        for i, name in enumerate(("api-p1", "api-p2", "api-p3")):
            GuestProfile.objects.create(
                virtual_machine=make_vm(name),
                guest_type="container",
                vmid=9000 + i,
                node=node,
                storage="local-zfs",
            )
        cls.create_data = [
            {"virtual_machine": make_vm("api-p4").pk, "guest_type": "container", "vmid": 9100, "manage_journald": True},
            {
                "virtual_machine": make_vm("api-p5").pk,
                "guest_type": "vm",
                "vmid": 9101,
                "bios": "ovmf",
                "cpu_type": "host",
                "unprivileged": False,
            },
            {
                "virtual_machine": make_vm("api-p6").pk,
                "guest_type": "container",
                "storage": "local-lvm",
                "cpu_units": 1,
            },
            {
                "virtual_machine": make_vm("api-p7").pk,
                "guest_type": "vm",
                "vmid": 9102,
                "cpu_units": 1,
                "balloon": 2048,
                "memory_shares": 0,
            },
        ]

    def test_patch_only_manage_journald(self) -> None:
        # The pipeline's writes (card 393) PATCH this one key; nothing else on the row may move.
        self.add_permissions("netbox_guests.view_guestprofile", "netbox_guests.change_guestprofile")
        profile = GuestProfile.objects.get(vmid=9000)
        url = self._get_detail_url(profile)
        before = self.client.get(url, **self.header).data
        self.assertIs(before["manage_journald"], False)
        response = self.client.patch(url, {"manage_journald": True}, format="json", **self.header)
        self.assertEqual(response.status_code, 200, response.data)
        after = self.client.get(url, **self.header).data
        self.assertIs(after["manage_journald"], True)
        moved = {k for k in before if before[k] != after[k]} - {"manage_journald", "last_updated"}
        self.assertEqual(moved, set())

    def test_filter_by_manage_journald(self) -> None:
        self.add_permissions("netbox_guests.view_guestprofile")
        GuestProfile.objects.filter(vmid=9001).update(manage_journald=True)
        response = self.client.get(f"{self._get_list_url()}?manage_journald=true", **self.header)
        self.assertEqual([r["vmid"] for r in response.data["results"]], [9001])


class BackupJobAPITest(
    _PluginAPI,
    APIViewTestCases.GetObjectViewTestCase,
    APIViewTestCases.ListObjectsViewTestCase,
    APIViewTestCases.CreateObjectViewTestCase,
    APIViewTestCases.UpdateObjectViewTestCase,
    APIViewTestCases.DeleteObjectViewTestCase,
):
    model: type[Model] = BackupJob
    create_data: ClassVar[list[dict[str, Any]]]
    brief_fields: ClassVar[list[str]] = ["display", "id", "job_id", "node", "url"]
    bulk_update_data: ClassVar[dict[str, bool]] = {"enabled": False}

    @classmethod
    def setUpTestData(cls) -> None:
        node = make_device("api-backup-node")
        for i in range(3):
            BackupJob.objects.create(
                node=node,
                job_id=f"backup-api-{i}",
                storage="pbs",
                schedule="21:00",
            )
        cls.create_data = [
            {"node": node.pk, "job_id": "backup-new-1", "storage": "pbs", "schedule": "21:00"},
            {
                "node": node.pk,
                "job_id": "backup-new-2",
                "storage": "pbs",
                "schedule": "21:15",
                "mode": "suspend",
                "notes_template": "{{guestname}}",
                "notification_mode": "notification-system",
                "pbs_change_detection_mode": "metadata",
            },
            {"node": node.pk, "job_id": "backup-new-3", "storage": "local", "schedule": "sun 02:00", "enabled": False},
        ]

    def test_vmids_is_derived_and_read_only(self) -> None:
        self.add_permissions("netbox_guests.view_backupjob", "netbox_guests.change_backupjob")
        job = BackupJob.objects.first()
        assert job is not None
        GuestProfile.objects.create(
            virtual_machine=make_vm("api-bj-ct"),
            guest_type="container",
            vmid=4242,
            node=job.node,
            backup_job=job,
        )
        url = self._get_detail_url(job)
        self.assertEqual(self.client.get(url, **self.header).data["vmids"], [4242])
        self.client.patch(url, {"vmids": [1, 2]}, format="json", **self.header)
        self.assertEqual(self.client.get(url, **self.header).data["vmids"], [4242])


class PveStorageAPITest(
    _PluginAPI,
    APIViewTestCases.GetObjectViewTestCase,
    APIViewTestCases.ListObjectsViewTestCase,
    APIViewTestCases.CreateObjectViewTestCase,
    APIViewTestCases.UpdateObjectViewTestCase,
    APIViewTestCases.DeleteObjectViewTestCase,
):
    model: type[Model] = PveStorage
    create_data: ClassVar[list[dict[str, Any]]]
    brief_fields: ClassVar[list[str]] = ["display", "id", "node", "storage_id", "url"]
    bulk_update_data: ClassVar[dict[str, bool]] = {"enabled": False}

    @classmethod
    def setUpTestData(cls) -> None:
        node = make_device("api-storage-node")
        ip = IPAddress.objects.create(address="10.23.0.250/24")
        for i in range(3):
            PveStorage.objects.create(
                node=node,
                storage_id=f"pbs-api-{i}",
                server=ip,
                datastore="pbs",
                username="pve@pbs",
                bao_secret_path="prod/example/infra/site-a/pbs/pve",
            )
        fp = ":".join(["0f"] * 32)
        cls.create_data = [
            {
                "node": node.pk,
                "storage_id": "pbs-new-1",
                "server": ip.pk,
                "datastore": "pbs",
                "username": "pve@pbs",
                "bao_secret_path": "prod/example/infra/site-a/pbs/pve",
            },
            {
                "node": node.pk,
                "storage_id": "pbs-new-2",
                "server": ip.pk,
                "datastore": "pbs",
                "username": "pve@pbs",
                "bao_secret_path": "prod/example/infra/site-a/pbs/pve",
                "fingerprint": fp,
                "port": 8008,
            },
            {
                "node": node.pk,
                "storage_id": "pbs-new-3",
                "server": ip.pk,
                "datastore": "tank",
                "username": "pve@pbs",
                "bao_secret_path": "prod/example/infra/site-a/pbs/pve",
                "enabled": False,
                "content": "backup",
            },
        ]

    def test_bad_fingerprint_is_rejected(self) -> None:
        self.add_permissions("netbox_guests.add_pvestorage")
        data = dict(self.create_data[0], storage_id="pbs-bad", fingerprint="ab:cd")
        r = self.client.post(self._get_list_url(), data, format="json", **self.header)
        self.assertEqual(r.status_code, 400)
        self.assertIn("fingerprint", r.data)


class GuestInterfaceConfigAPITest(
    _PluginAPI,
    APIViewTestCases.GetObjectViewTestCase,
    APIViewTestCases.ListObjectsViewTestCase,
    APIViewTestCases.CreateObjectViewTestCase,
    APIViewTestCases.UpdateObjectViewTestCase,
    APIViewTestCases.DeleteObjectViewTestCase,
):
    model: type[Model] = GuestInterfaceConfig
    create_data: ClassVar[list[dict[str, Any]]]
    brief_fields: ClassVar[Any] = ["bridge", "display", "gateway", "id", "interface", "url"]
    bulk_update_data: ClassVar[Any] = {"bridge": "vmbr9"}

    @classmethod
    def setUpTestData(cls) -> None:
        vm = make_vm("api-iface-vm")
        for n in range(3):
            GuestInterfaceConfig.objects.create(
                interface=VMInterface.objects.create(virtual_machine=vm, name=f"eth{n}"),
                bridge=f"vmbr{n}",
            )
        cls.create_data = [
            {
                "interface": VMInterface.objects.create(virtual_machine=vm, name="eth10").pk,
                "bridge": "vmbr0",
                "gateway": "192.0.2.1",
            },
            {"interface": VMInterface.objects.create(virtual_machine=vm, name="eth11").pk, "bridge": "vmbr1"},
            {"interface": VMInterface.objects.create(virtual_machine=vm, name="eth12").pk, "gateway": "198.51.100.1"},
        ]
