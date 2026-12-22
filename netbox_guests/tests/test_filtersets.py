# SPDX-License-Identifier: AGPL-3.0-or-later
"""GuestMount filterset tests against a real DB: FK-by-id, FK-by-name, boolean, exact, search."""

from __future__ import annotations

from typing import Any

from dcim.models import Device
from django.db.models import QuerySet
from django.test import TestCase
from ipam.models import IPAddress
from virtualization.models import VirtualMachine, VMInterface

from netbox_guests.filtersets import (
    BackupJobFilterSet,
    GuestDeviceFilterSet,
    GuestInterfaceConfigFilterSet,
    GuestMountFilterSet,
    GuestProfileFilterSet,
    PveStorageFilterSet,
)
from netbox_guests.models import (
    BackupJob,
    GuestDevice,
    GuestInterfaceConfig,
    GuestMount,
    GuestProfile,
    PveStorage,
)

from .utils import make_vm


class GuestMountFilterSetTest(TestCase):
    vm2: VirtualMachine
    vm1: VirtualMachine
    queryset: QuerySet[GuestMount] = GuestMount.objects.all()

    @classmethod
    def setUpTestData(cls) -> None:
        cls.vm1 = make_vm("fvm1")
        cls.vm2 = make_vm("fvm2", cluster_name="backup")
        GuestMount.objects.create(virtual_machine=cls.vm1, mp=0, volume="local:0", path="/data")
        GuestMount.objects.create(virtual_machine=cls.vm1, mp=1, volume="nfs:share", path="/srv", read_only=True)
        GuestMount.objects.create(virtual_machine=cls.vm2, mp=0, volume="local:0", path="/var")

    def _f(self, params: dict[str, Any]) -> QuerySet[Any]:
        return GuestMountFilterSet(params, self.queryset).qs

    def test_virtual_machine_id(self) -> None:
        self.assertEqual(self._f({"virtual_machine_id": [self.vm1.pk]}).count(), 2)

    def test_virtual_machine_name(self) -> None:
        self.assertEqual(self._f({"virtual_machine": ["fvm2"]}).count(), 1)

    def test_read_only(self) -> None:
        self.assertEqual(self._f({"read_only": True}).count(), 1)

    def test_mp(self) -> None:
        # query-param values arrive as strings; int 0 is falsy and skips the filter
        self.assertEqual(self._f({"mp": "0"}).count(), 2)

    def test_search_volume(self) -> None:
        self.assertEqual(self._f({"q": "nfs"}).count(), 1)


class GuestDeviceFilterSetTest(TestCase):
    vm2: VirtualMachine
    vm1: VirtualMachine
    queryset: QuerySet[GuestDevice] = GuestDevice.objects.all()

    @classmethod
    def setUpTestData(cls) -> None:
        cls.vm1 = make_vm("dfvm1")
        cls.vm2 = make_vm("dfvm2", cluster_name="backup")
        GuestDevice.objects.create(
            virtual_machine=cls.vm1,
            kind="gpu",
            selector="/dev/nvidia0",
            index=0,
            cgroup_allow="c 195:* rwm",
        )
        GuestDevice.objects.create(
            virtual_machine=cls.vm1,
            kind="gpu",
            selector="/dev/nvidia1",
            index=1,
            description="second gpu",
        )
        GuestDevice.objects.create(virtual_machine=cls.vm2, kind="usb", selector="2341:0043", index=0)

    def _f(self, params: dict[str, Any]) -> QuerySet[Any]:
        return GuestDeviceFilterSet(params, self.queryset).qs

    def test_virtual_machine_id(self) -> None:
        self.assertEqual(self._f({"virtual_machine_id": [self.vm1.pk]}).count(), 2)

    def test_virtual_machine_name(self) -> None:
        self.assertEqual(self._f({"virtual_machine": ["dfvm2"]}).count(), 1)

    def test_kind(self) -> None:
        self.assertEqual(self._f({"kind": ["gpu"]}).count(), 2)

    def test_selector(self) -> None:
        self.assertEqual(self._f({"selector": ["2341:0043"]}).count(), 1)

    def test_search_selector(self) -> None:
        self.assertEqual(self._f({"q": "nvidia1"}).count(), 1)

    def test_search_description(self) -> None:
        self.assertEqual(self._f({"q": "second gpu"}).count(), 1)


class GuestProfileFilterSetTest(TestCase):
    """Filters the pipeline and the UI actually use: by guest, by node, by kind, by VMID."""

    kvm: GuestProfile
    ct: GuestProfile
    job: BackupJob
    node: Device

    @classmethod
    def setUpTestData(cls) -> None:
        from .test_profile import make_device

        cls.node = make_device("filter-node")
        cls.job = BackupJob.objects.create(
            node=cls.node,
            job_id="backup-f",
            storage="pbs",
            schedule="21:00",
        )
        cls.ct = GuestProfile.objects.create(
            virtual_machine=make_vm("f-ct"),
            guest_type="container",
            vmid=7001,
            node=cls.node,
            storage="local-zfs",
            onboot=True,
            protection=True,
        )
        cls.ct.backup_jobs.add(cls.job)
        cls.kvm = GuestProfile.objects.create(
            virtual_machine=make_vm("f-kvm"),
            guest_type="vm",
            vmid=7002,
            cpu_type="host",
            unprivileged=False,
            cpu_units=1,
            balloon=2048,
            memory_shares=0,
        )

    def _f(self, params: dict[str, Any]) -> QuerySet[Any]:
        return GuestProfileFilterSet(params, queryset=GuestProfile.objects.all()).qs

    def test_by_guest_type(self) -> None:
        self.assertEqual(list(self._f({"guest_type": ["container"]})), [self.ct])
        self.assertEqual(list(self._f({"guest_type": ["vm"]})), [self.kvm])

    def test_by_vmid(self) -> None:
        self.assertEqual(list(self._f({"vmid": [7002]})), [self.kvm])

    def test_by_node_id_and_name(self) -> None:
        self.assertEqual(list(self._f({"node_id": [self.node.pk]})), [self.ct])
        self.assertEqual(list(self._f({"node": [self.node.name]})), [self.ct])

    def test_by_virtual_machine_name(self) -> None:
        self.assertEqual(list(self._f({"virtual_machine": ["f-kvm"]})), [self.kvm])

    def test_by_onboot(self) -> None:
        self.assertEqual(list(self._f({"onboot": True})), [self.ct])

    def test_by_priority(self) -> None:
        # Query-string values, as the API receives them: a bare int 0 is dropped as empty by the
        # multi-value number field, the string "0" is not.
        self.assertEqual(list(self._f({"cpu_units": ["1"]})), [self.kvm])
        self.assertEqual(list(self._f({"memory_shares": ["0"]})), [self.kvm])
        self.assertEqual(list(self._f({"balloon": ["2048"]})), [self.kvm])

    def test_by_manage_journald(self) -> None:
        GuestProfile.objects.filter(pk=self.kvm.pk).update(manage_journald=True)
        self.assertEqual(list(self._f({"manage_journald": True})), [self.kvm])
        self.assertEqual(list(self._f({"manage_journald": False})), [self.ct])

    def test_by_protection(self) -> None:
        self.assertEqual(list(self._f({"protection": True})), [self.ct])
        self.assertEqual(list(self._f({"protection": False})), [self.kvm])

    def test_search_matches_guest_name_and_storage(self) -> None:
        self.assertIn(self.ct, self._f({"q": "local-zfs"}))
        self.assertIn(self.kvm, self._f({"q": "f-kvm"}))

    def test_by_backup_job_id(self) -> None:
        self.assertEqual(list(self._f({"backup_job_id": [self.job.pk]})), [self.ct])


class BackupJobFilterSetTest(TestCase):
    """Filters the hv/pve module uses to read one node's jobs, plus mode/enabled/search."""

    b: BackupJob
    a: BackupJob
    backup: Device
    core: Device

    @classmethod
    def setUpTestData(cls) -> None:
        from .test_profile import make_device

        cls.core = make_device("bj-core")
        cls.backup = make_device("bj-backup")
        cls.a = BackupJob.objects.create(
            node=cls.core,
            job_id="backup-aaa",
            storage="pbs",
            schedule="21:00",
            mode="suspend",
        )
        cls.b = BackupJob.objects.create(
            node=cls.backup,
            job_id="backup-bbb",
            storage="local",
            schedule="21:15",
            enabled=False,
            description="weekly",
        )

    def _f(self, params: dict[str, Any]) -> QuerySet[Any]:
        return BackupJobFilterSet(params, queryset=BackupJob.objects.all()).qs

    def test_by_node_id_and_name(self) -> None:
        self.assertEqual(list(self._f({"node_id": [self.core.pk]})), [self.a])
        self.assertEqual(list(self._f({"node": ["bj-backup"]})), [self.b])

    def test_by_job_id(self) -> None:
        self.assertEqual(list(self._f({"job_id": ["backup-bbb"]})), [self.b])

    def test_by_mode(self) -> None:
        self.assertEqual(list(self._f({"mode": ["suspend"]})), [self.a])

    def test_by_enabled(self) -> None:
        self.assertEqual(list(self._f({"enabled": False})), [self.b])

    def test_search(self) -> None:
        self.assertEqual(list(self._f({"q": "aaa"})), [self.a])
        self.assertEqual(list(self._f({"q": "weekly"})), [self.b])

    def test_by_selection_compress_and_excluded_guest(self) -> None:
        BackupJob.objects.filter(pk=self.b.pk).update(selection="all", compress="zstd", comment="offsite")
        self.b.refresh_from_db()  # the exclusion backstop reads the job's selection from this instance
        guest = GuestProfile.objects.create(
            virtual_machine=make_vm("bj-excluded"), guest_type="container", vmid=8801, node=self.backup
        )
        self.b.excluded_guests.add(guest)
        self.assertEqual(list(self._f({"selection": ["all"]})), [self.b])
        self.assertEqual(list(self._f({"compress": ["zstd"]})), [self.b])
        self.assertEqual(list(self._f({"excluded_guest_id": [guest.pk]})), [self.b])
        self.assertEqual(list(self._f({"q": "offsite"})), [self.b])


class PveStorageFilterSetTest(TestCase):
    """Filters the hv/pve module uses to read one node's storages, plus server/enabled/search."""

    b: PveStorage
    a: PveStorage
    ip2: IPAddress
    ip1: IPAddress
    core: Device
    sandbox: Device

    @classmethod
    def setUpTestData(cls) -> None:
        from .test_profile import make_device

        cls.sandbox = make_device("st-sandbox")
        cls.core = make_device("st-core")
        cls.ip1 = IPAddress.objects.create(address="172.23.0.250/24")
        cls.ip2 = IPAddress.objects.create(address="192.0.2.2/24")
        cls.a = PveStorage.objects.create(
            node=cls.sandbox,
            storage_id="pbs",
            server=cls.ip1,
            datastore="pbs",
            username="pve@pbs",
            bao_secret_path="p",
        )
        cls.b = PveStorage.objects.create(
            node=cls.core,
            storage_id="pbs-core",
            server=cls.ip2,
            datastore="tank",
            username="pve@pbs",
            bao_secret_path="p",
            enabled=False,
            description="offsite",
        )

    def _f(self, params: dict[str, Any]) -> QuerySet[Any]:
        return PveStorageFilterSet(params, queryset=PveStorage.objects.all()).qs

    def test_by_node_id_and_name(self) -> None:
        self.assertEqual(list(self._f({"node_id": [self.sandbox.pk]})), [self.a])
        self.assertEqual(list(self._f({"node": ["st-core"]})), [self.b])

    def test_by_server_id(self) -> None:
        self.assertEqual(list(self._f({"server_id": [self.ip2.pk]})), [self.b])

    def test_by_type_and_enabled(self) -> None:
        self.assertEqual(len(self._f({"type": ["pbs"]})), 2)
        self.assertEqual(list(self._f({"enabled": False})), [self.b])

    def test_search(self) -> None:
        self.assertEqual(list(self._f({"q": "tank"})), [self.b])
        self.assertEqual(list(self._f({"q": "offsite"})), [self.b])


class GuestInterfaceConfigFilterSetTest(TestCase):
    c1: GuestInterfaceConfig
    c0: GuestInterfaceConfig
    if1: VMInterface
    if0: VMInterface
    vm: VirtualMachine

    @classmethod
    def setUpTestData(cls) -> None:
        cls.vm = make_vm("f-iface-vm")
        cls.if0 = VMInterface.objects.create(virtual_machine=cls.vm, name="eth0")
        cls.if1 = VMInterface.objects.create(virtual_machine=make_vm("f-iface-vm2"), name="eth0")
        cls.c0 = GuestInterfaceConfig.objects.create(interface=cls.if0, bridge="vmbr0", gateway="192.0.2.1")
        cls.c1 = GuestInterfaceConfig.objects.create(interface=cls.if1, bridge="vmbr77")

    def _f(self, params: dict[str, Any]) -> QuerySet[Any]:
        return GuestInterfaceConfigFilterSet(params, queryset=GuestInterfaceConfig.objects.all()).qs

    def test_by_interface_id(self) -> None:
        self.assertEqual(list(self._f({"interface_id": [self.if1.pk]})), [self.c1])

    def test_by_virtual_machine_id(self) -> None:
        self.assertEqual(list(self._f({"virtual_machine_id": [self.vm.pk]})), [self.c0])

    def test_by_bridge(self) -> None:
        self.assertEqual(list(self._f({"bridge": ["vmbr77"]})), [self.c1])

    def test_search_matches_bridge(self) -> None:
        self.assertEqual(list(self._f({"q": "vmbr77"})), [self.c1])
