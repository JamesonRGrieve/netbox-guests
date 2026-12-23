# SPDX-License-Identifier: AGPL-3.0-or-later
"""One-shot guest operations (GuestNodeMove, GuestRollbackBackup, GuestVolumeMove) against a real DB, no mocks.

Covers each model's checks (a guest needs a profile with a VMID; a move's source isn't its destination; a volume
fits the guest kind), the one open move per guest, the REST API with the guest's VMID, and the tenant filters the
pipeline reads by."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any, ClassVar

from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.db.models import Model, ProtectedError
from django.test import TestCase
from tenancy.models import Tenant
from utilities.testing import APIViewTestCases

from netbox_guests.choices import GuestTypeChoices
from netbox_guests.filtersets import GuestNodeMoveFilterSet, GuestRollbackBackupFilterSet, GuestVolumeMoveFilterSet
from netbox_guests.models import GuestNodeMove, GuestProfile, GuestRollbackBackup, GuestVolumeMove

from .test_profile import make_device
from .utils import make_vm

if TYPE_CHECKING:
    from dcim.models import Device
    from virtualization.models import VirtualMachine


def make_guest(name: str, node: Device, vmid: int | None, kind: str = GuestTypeChoices.CONTAINER) -> VirtualMachine:
    vm = make_vm(name)
    GuestProfile.objects.create(virtual_machine=vm, guest_type=kind, vmid=vmid, node=node)
    return vm


class GuestNodeMoveModelTest(TestCase):
    old: Device
    new: Device
    guest: VirtualMachine

    @classmethod
    def setUpTestData(cls) -> None:
        cls.old = make_device("old-node")
        cls.new = make_device("new-node")
        cls.guest = make_guest("moving", cls.new, 301)

    def move(self, **kwargs: Any) -> GuestNodeMove:
        kwargs.setdefault("virtual_machine", self.guest)
        kwargs.setdefault("source_node", self.old)
        kwargs.setdefault("pbs_storage", "pbs")
        return GuestNodeMove(**kwargs)

    def test_valid_move_str_and_url(self) -> None:
        m = self.move()
        m.full_clean()
        m.save()
        self.assertEqual(str(m), "moving: from old-node")
        self.assertIn("/plugins/guests/node-moves/", m.get_absolute_url())
        self.assertFalse(m.allow_isolated_bridge)
        self.assertFalse(m.landed)

    def test_guest_needs_a_profile_with_a_vmid(self) -> None:
        for vm in (make_vm("bare"), make_guest("no-vmid", self.new, None)):
            with self.subTest(vm=vm.name), self.assertRaises(ValidationError) as e:
                self.move(virtual_machine=vm).full_clean()
            self.assertIn("virtual_machine", e.exception.message_dict)

    def test_source_must_not_be_the_destination(self) -> None:
        with self.assertRaises(ValidationError) as e:
            self.move(source_node=self.new).full_clean()
        self.assertIn("source_node", e.exception.message_dict)

    def test_one_open_move_per_guest_and_landed_rows_are_history(self) -> None:
        first = self.move()
        first.save()
        with self.assertRaises(ValidationError):
            self.move().full_clean()
        with self.assertRaises(IntegrityError), transaction.atomic():
            self.move().save()
        first.landed = True
        first.save()
        self.move().full_clean()

    def test_storage_id_is_checked(self) -> None:
        with self.assertRaises(ValidationError) as e:
            self.move(pbs_storage="-bad id").full_clean()
        self.assertIn("pbs_storage", e.exception.message_dict)

    def test_removing_a_row_keeps_the_guest_and_the_node_is_protected(self) -> None:
        m = self.move()
        m.save()
        m.delete()
        self.assertTrue(GuestProfile.objects.filter(virtual_machine=self.guest).exists())
        self.move().save()
        with self.assertRaises(ProtectedError):
            self.old.delete()


class GuestRollbackBackupModelTest(TestCase):
    node: Device
    guest: VirtualMachine

    @classmethod
    def setUpTestData(cls) -> None:
        cls.node = make_device("backup-node")
        cls.guest = make_guest("backed-up", cls.node, 302)

    def test_valid_backup_str_and_url(self) -> None:
        b = GuestRollbackBackup(label="before-upgrade", virtual_machine=self.guest, storage="pbs", notes="pre 9.2")
        b.full_clean()
        b.save()
        self.assertEqual(str(b), "before-upgrade")
        self.assertIn("/plugins/guests/rollback-backups/", b.get_absolute_url())
        self.assertIsNone(b.node)

    def test_guest_needs_a_profile_with_a_vmid(self) -> None:
        with self.assertRaises(ValidationError) as e:
            GuestRollbackBackup(label="x", virtual_machine=make_vm("bare-b"), storage="pbs").full_clean()
        self.assertIn("virtual_machine", e.exception.message_dict)

    def test_label_is_unique(self) -> None:
        GuestRollbackBackup.objects.create(label="once", virtual_machine=self.guest, storage="pbs")
        with self.assertRaises(ValidationError) as e:
            GuestRollbackBackup(label="once", virtual_machine=self.guest, storage="pbs").full_clean()
        self.assertIn("label", e.exception.message_dict)


class GuestVolumeMoveModelTest(TestCase):
    node: Device
    ct: VirtualMachine
    vm: VirtualMachine

    @classmethod
    def setUpTestData(cls) -> None:
        cls.node = make_device("volume-node")
        cls.ct = make_guest("vol-ct", cls.node, 303)
        cls.vm = make_guest("vol-vm", cls.node, 304, GuestTypeChoices.VM)

    def test_volumes_fit_the_guest_kind(self) -> None:
        for guest, ok, wrong in ((self.ct, ("rootfs", "mp3"), "scsi0"), (self.vm, ("scsi0", "efidisk0"), "mp0")):
            for volume in ok:
                GuestVolumeMove(virtual_machine=guest, volume=volume, target_storage="local-zfs").full_clean()
            with self.subTest(guest=guest.name), self.assertRaises(ValidationError) as e:
                GuestVolumeMove(virtual_machine=guest, volume=wrong, target_storage="local-zfs").full_clean()
            self.assertIn("volume", e.exception.message_dict)

    def test_volume_and_storage_names_are_checked(self) -> None:
        with self.assertRaises(ValidationError) as e:
            GuestVolumeMove(virtual_machine=self.ct, volume="disk0", target_storage="no space").full_clean()
        self.assertEqual(set(e.exception.message_dict) & {"volume", "target_storage"}, {"volume", "target_storage"})

    def test_guest_needs_a_profile_with_a_vmid(self) -> None:
        with self.assertRaises(ValidationError) as e:
            GuestVolumeMove(virtual_machine=make_vm("bare-v"), volume="rootfs", target_storage="local").full_clean()
        self.assertIn("virtual_machine", e.exception.message_dict)

    def test_one_row_per_guest_volume_str_and_url(self) -> None:
        v = GuestVolumeMove.objects.create(virtual_machine=self.ct, volume="rootfs", target_storage="local-zfs")
        self.assertEqual(str(v), "vol-ct: rootfs to local-zfs")
        self.assertIn("/plugins/guests/volume-moves/", v.get_absolute_url())
        with self.assertRaises(IntegrityError), transaction.atomic():
            GuestVolumeMove.objects.create(virtual_machine=self.ct, volume="rootfs", target_storage="other")


class GuestOperationFilterTest(TestCase):
    """The pipeline reads each operation once per root, by the guest's tenant."""

    acme: Tenant
    other: Tenant
    node: Device

    @classmethod
    def setUpTestData(cls) -> None:
        cls.acme = Tenant.objects.create(name="Acme", slug="acme")
        cls.other = Tenant.objects.create(name="Other", slug="other")
        cls.node = make_device("filter-node")
        old = make_device("filter-old")
        for i, tenant in enumerate((cls.acme, cls.other)):
            guest = make_guest(f"f-{tenant.slug}", cls.node, 310 + i)
            guest.tenant = tenant
            guest.save()
            GuestNodeMove.objects.create(virtual_machine=guest, source_node=old, pbs_storage="pbs", landed=bool(i))
            GuestRollbackBackup.objects.create(label=f"rb-{tenant.slug}", virtual_machine=guest, storage="pbs")
            GuestVolumeMove.objects.create(virtual_machine=guest, volume="rootfs", target_storage=f"store-{i}")

    def test_tenant_and_guest_filters(self) -> None:
        for filterset, model in (
            (GuestNodeMoveFilterSet, GuestNodeMove),
            (GuestRollbackBackupFilterSet, GuestRollbackBackup),
            (GuestVolumeMoveFilterSet, GuestVolumeMove),
        ):
            qs = model.objects.all()
            with self.subTest(model=model.__name__):
                self.assertEqual(filterset({"tenant_id": [self.acme.pk]}, queryset=qs).qs.count(), 1)
                self.assertEqual(filterset({"tenant": ["other"]}, queryset=qs).qs.count(), 1)
                self.assertEqual(filterset({"virtual_machine": ["f-acme"]}, queryset=qs).qs.count(), 1)
                self.assertEqual(filterset({}, queryset=qs).qs.count(), 2)

    def test_own_filters_and_search(self) -> None:
        qs: Any = GuestNodeMove.objects.all()
        self.assertEqual(GuestNodeMoveFilterSet({"landed": False}, queryset=qs).qs.count(), 1)
        self.assertEqual(GuestNodeMoveFilterSet({"q": "f-oth"}, queryset=qs).qs.count(), 1)
        self.assertEqual(GuestNodeMoveFilterSet({"source_node": ["filter-old"]}, queryset=qs).qs.count(), 2)
        qs = GuestRollbackBackup.objects.all()
        self.assertEqual(GuestRollbackBackupFilterSet({"q": "rb-acme"}, queryset=qs).qs.count(), 1)
        qs = GuestVolumeMove.objects.all()
        self.assertEqual(GuestVolumeMoveFilterSet({"q": "store-1"}, queryset=qs).qs.count(), 1)
        self.assertEqual(GuestVolumeMoveFilterSet({"volume": ["rootfs"]}, queryset=qs).qs.count(), 2)


class _PluginAPI:
    view_namespace: ClassVar[str] = "plugins-api:netbox_guests"


class GuestNodeMoveAPITest(
    _PluginAPI,
    APIViewTestCases.GetObjectViewTestCase,
    APIViewTestCases.ListObjectsViewTestCase,
    APIViewTestCases.CreateObjectViewTestCase,
    APIViewTestCases.UpdateObjectViewTestCase,
    APIViewTestCases.DeleteObjectViewTestCase,
):
    model: type[Model] = GuestNodeMove
    create_data: ClassVar[list[dict[str, Any]]]
    brief_fields: ClassVar[list[str]] = ["display", "id", "landed", "url", "virtual_machine", "vmid"]
    bulk_update_data: ClassVar[dict[str, bool]] = {"allow_isolated_bridge": True}

    @classmethod
    def setUpTestData(cls) -> None:
        node = make_device("api-move-dest")
        old = make_device("api-move-src")
        for i in range(3):
            GuestNodeMove.objects.create(
                virtual_machine=make_guest(f"api-move-{i}", node, 320 + i), source_node=old, pbs_storage="pbs"
            )
        cls.create_data = [
            {
                "virtual_machine": make_guest(f"api-new-{i}", node, 330 + i).pk,
                "source_node": old.pk,
                "pbs_storage": "pbs",
            }
            for i in range(3)
        ]

    def test_vmid_comes_from_the_profile(self) -> None:
        self.add_permissions("netbox_guests.view_guestnodemove")
        move = GuestNodeMove.objects.get(virtual_machine__name="api-move-0")
        r = self.client.get(self._get_detail_url(move), **self.header)
        self.assertEqual(r.data["vmid"], GuestProfile.objects.get(virtual_machine=move.virtual_machine).vmid)
        self.assertEqual(r.data["virtual_machine"]["name"], str(move.virtual_machine))


class GuestRollbackBackupAPITest(
    _PluginAPI,
    APIViewTestCases.GetObjectViewTestCase,
    APIViewTestCases.ListObjectsViewTestCase,
    APIViewTestCases.CreateObjectViewTestCase,
    APIViewTestCases.UpdateObjectViewTestCase,
    APIViewTestCases.DeleteObjectViewTestCase,
):
    model: type[Model] = GuestRollbackBackup
    create_data: ClassVar[list[dict[str, Any]]]
    brief_fields: ClassVar[list[str]] = ["display", "id", "label", "url", "virtual_machine", "vmid"]
    bulk_update_data: ClassVar[dict[str, str]] = {"notes": "taken by hand"}

    @classmethod
    def setUpTestData(cls) -> None:
        node = make_device("api-backup-node")
        guest = make_guest("api-backup", node, 340)
        for i in range(3):
            GuestRollbackBackup.objects.create(label=f"api-rb-{i}", virtual_machine=guest, storage="pbs")
        cls.create_data = [
            {"label": f"api-rb-new-{i}", "virtual_machine": guest.pk, "storage": "pbs", "node": node.pk}
            for i in range(3)
        ]


class GuestVolumeMoveAPITest(
    _PluginAPI,
    APIViewTestCases.GetObjectViewTestCase,
    APIViewTestCases.ListObjectsViewTestCase,
    APIViewTestCases.CreateObjectViewTestCase,
    APIViewTestCases.UpdateObjectViewTestCase,
    APIViewTestCases.DeleteObjectViewTestCase,
):
    model: type[Model] = GuestVolumeMove
    create_data: ClassVar[list[dict[str, Any]]]
    brief_fields: ClassVar[list[str]] = ["display", "id", "url", "virtual_machine", "vmid", "volume"]
    bulk_update_data: ClassVar[dict[str, str]] = {"target_storage": "tank"}

    @classmethod
    def setUpTestData(cls) -> None:
        node = make_device("api-volume-node")
        guest = make_guest("api-volume", node, 350)
        for i in range(3):
            GuestVolumeMove.objects.create(virtual_machine=guest, volume=f"mp{i}", target_storage="local-zfs")
        cls.create_data = [
            {"virtual_machine": guest.pk, "volume": f"mp{i + 10}", "target_storage": "local-zfs"} for i in range(3)
        ]

    def test_guest_type_comes_from_the_profile(self) -> None:
        self.add_permissions("netbox_guests.view_guestvolumemove")
        move = GuestVolumeMove.objects.get(volume="mp0")
        r = self.client.get(self._get_detail_url(move), **self.header)
        self.assertEqual((r.data["guest_type"], r.data["vmid"]), (GuestTypeChoices.CONTAINER, 350))
