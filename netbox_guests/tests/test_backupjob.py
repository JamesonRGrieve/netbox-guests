# SPDX-License-Identifier: AGPL-3.0-or-later
"""BackupJob tests against a real DB (no mocks).

Covers what makes the model worth having: the guest lists (listed and excluded) are DERIVED from
profiles (never typed), a guest can be in several jobs, a job id is unique per node, a job cannot be
deleted while a guest is linked to it, a profile cannot be linked to a job on another node, without
a VMID or of the wrong selection, and the PVE rules between the vzdump keys hold.
"""

from __future__ import annotations

from importlib import import_module
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from dcim.models import Device

from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import ProtectedError
from django.db.utils import IntegrityError
from django.test import TestCase
from django.urls import reverse
from utilities.testing import APITestCase

from netbox_guests.choices import (
    BackupChangeDetectionModeChoices,
    BackupModeChoices,
    BackupNotificationModeChoices,
    BackupSelectionChoices,
    GuestTypeChoices,
)
from netbox_guests.forms import BackupJobForm, GuestProfileForm
from netbox_guests.models import BackupJob, GuestProfile, guest_backup_errors, job_exclusion_error

from .test_profile import make_device
from .utils import make_vm

_tables: Any = import_module("netbox_guests.tables")

ALL = BackupSelectionChoices.ALL
POOL = BackupSelectionChoices.POOL


def make_job(node: Device, job_id: str = "backup-test", **kwargs: Any) -> BackupJob:
    kwargs.setdefault("storage", "pbs")
    return BackupJob.objects.create(node=node, job_id=job_id, schedule="21:00", **kwargs)


def make_profile(name: str, node: Device | None, vmid: int | None, *jobs: BackupJob) -> GuestProfile:
    profile = GuestProfile.objects.create(
        virtual_machine=make_vm(name), guest_type=GuestTypeChoices.CONTAINER, vmid=vmid, node=node
    )
    profile.backup_jobs.add(*jobs)
    return profile


def _job(node: Device, **kwargs: Any) -> BackupJob:
    kwargs.setdefault("storage", "pbs")
    return BackupJob(node=node, job_id="b", schedule="21:00", **kwargs)


class BackupJobModelTest(TestCase):
    backup: Device
    core: Device

    @classmethod
    def setUpTestData(cls) -> None:
        cls.core = make_device("core")
        cls.backup = make_device("backup")

    def test_create_defaults_str_and_url(self) -> None:
        job = make_job(self.core)
        self.assertEqual(str(job), "core: backup-test")
        self.assertIn("/plugins/guests/backup-jobs/", job.get_absolute_url())
        self.assertEqual(job.mode, BackupModeChoices.SNAPSHOT)
        self.assertEqual(job.notification_mode, BackupNotificationModeChoices.AUTO)
        self.assertEqual(job.pbs_change_detection_mode, "")
        self.assertEqual(job.selection, BackupSelectionChoices.VMID)
        self.assertTrue(job.enabled)
        self.assertFalse(job.repeat_missed)
        self.assertFalse(job.run_on_node_only)
        self.assertIsNone(job.fleecing_enabled)
        self.assertEqual(job.exclude_paths, [])
        self.assertEqual(job.vmids, [])
        self.assertEqual(job.exclude, [])

    def test_vmids_are_derived_sorted_and_scoped_to_the_job(self) -> None:
        job = make_job(self.core)
        other = make_job(self.core, job_id="backup-other")
        make_profile("ct-b", self.core, 79255, job)
        make_profile("ct-a", self.core, 69250, job, other)
        make_profile("ct-c", self.core, 74234, other)
        make_profile("ct-none", self.core, 51100158)
        self.assertEqual(job.vmids, [69250, 79255])
        self.assertEqual(other.vmids, [69250, 74234], "a guest can be in two jobs")

    def test_vmids_are_empty_unless_the_job_lists_guests(self) -> None:
        job = make_job(self.core)
        make_profile("ct-l", self.core, 300, job)
        job.selection = ALL
        self.assertEqual(job.vmids, [], "a stale link is inert once the job backs up all guests")

    def test_exclude_is_derived_and_only_for_an_all_job(self) -> None:
        job = make_job(self.core, selection=ALL)
        job.excluded_guests.add(make_profile("ct-x2", self.core, 102), make_profile("ct-x1", self.core, 101))
        self.assertEqual(job.exclude, [101, 102])
        job.selection = BackupSelectionChoices.VMID
        self.assertEqual(job.exclude, [])

    def test_typed_vmids_join_the_derived_exclude(self) -> None:
        """A VMID with no NetBox guest (a build runner) is typed; exclude is the union, unique and sorted."""
        job = make_job(self.core, selection=ALL, excluded_vmids=[58133, 102])
        job.excluded_guests.add(make_profile("ct-y2", self.core, 102), make_profile("ct-y1", self.core, 101))
        self.assertEqual(job.exclude, [101, 102, 58133])
        job.selection = BackupSelectionChoices.VMID
        self.assertEqual(job.exclude, [])

    def test_typed_vmids_are_checked(self) -> None:
        make_profile("ct-known", self.core, 120)
        make_profile("ct-other-node", self.backup, 121)
        cases: list[tuple[str, list[int], str | None]] = [
            (ALL, [58133], None),
            (ALL, [121], None),
            (ALL, [], None),
            (BackupSelectionChoices.VMID, [], None),
            (BackupSelectionChoices.VMID, [58133], "only a job that backs up all"),
            (ALL, [58133, 58133], "List each VMID once."),
            (ALL, [120], "120 is the NetBox guest"),
            (ALL, [99], "greater than or equal to 100"),
            (ALL, [1_000_000_000], "less than or equal to 999999999"),
        ]
        for selection, vmids, message in cases:
            with self.subTest(selection=selection, vmids=vmids):
                job = BackupJob(
                    node=self.core,
                    job_id="typed",
                    storage="pbs",
                    schedule="05:00",
                    selection=selection,
                    excluded_vmids=vmids,
                )
                if message is None:
                    job.full_clean()
                    continue
                with self.assertRaises(ValidationError) as caught:
                    job.full_clean()
                self.assertIn(message, str(caught.exception.message_dict["excluded_vmids"]))

    def test_the_list_shows_listed_and_excluded_vmids_by_default(self) -> None:
        """An all-guests job is told apart by what it leaves out, so both guest lists are default
        columns, with a dash when empty."""
        everything = make_job(self.core, job_id="everything", selection=ALL)
        everything.excluded_guests.add(make_profile("ct-t2", self.core, 102), make_profile("ct-t1", self.core, 101))
        listing = make_job(self.core, job_id="listing")
        make_profile("ct-t3", self.core, 103, listing)
        table: Any = _tables.BackupJobTable(
            BackupJob.objects.filter(pk__in=(everything.pk, listing.pk)).order_by("job_id")
        )
        self.assertIn("exclude", table.Meta.default_columns)
        cells = [(str(row.get_cell("vmids")), str(row.get_cell("exclude"))) for row in table.rows]
        self.assertEqual(cells, [("—", "101, 102"), ("103", "—")])

    def test_the_list_joins_typed_and_guest_exclusions(self) -> None:
        job = make_job(self.core, job_id="runners", selection=ALL, excluded_vmids=[58133])
        job.excluded_guests.add(make_profile("ct-t4", self.core, 104))
        table: Any = _tables.BackupJobTable(BackupJob.objects.filter(pk=job.pk))
        row = table.rows[0]
        self.assertEqual(str(row.get_cell("exclude")), "104, 58133")
        self.assertIn("58133", str(row.get_cell("excluded_vmids")))

    def test_job_id_unique_per_node_not_fleet_wide(self) -> None:
        make_job(self.core, job_id="backup-1")
        make_job(self.backup, job_id="backup-1")
        with self.assertRaises(IntegrityError), transaction.atomic():
            make_job(self.core, job_id="backup-1")

    def test_job_cannot_be_deleted_while_a_guest_is_linked(self) -> None:
        job = make_job(self.core)
        make_profile("ct-p", self.core, 101, job)
        with self.assertRaises(ProtectedError):
            job.delete()

    def test_job_without_linked_guests_can_be_deleted(self) -> None:
        job = make_job(self.core, selection=ALL)
        job.excluded_guests.add(make_profile("ct-e", self.core, 103))
        job.delete()
        self.assertFalse(BackupJob.objects.filter(job_id="backup-test").exists())

    def test_node_cannot_be_deleted_under_its_jobs(self) -> None:
        node = make_device("doomed")
        make_job(node)
        with self.assertRaises(ProtectedError):
            node.delete()

    def test_mode_and_notification_mode_choices_are_validated(self) -> None:
        with self.assertRaises(ValidationError):
            _job(self.core, mode="bogus").full_clean()
        _job(
            self.core,
            mode=BackupModeChoices.SUSPEND,
            notification_mode=BackupNotificationModeChoices.NOTIFICATION_SYSTEM,
        ).full_clean()

    def test_pbs_change_detection_mode_is_optional_and_validated(self) -> None:
        for value in ("", *BackupChangeDetectionModeChoices.values()):
            _job(self.core, pbs_change_detection_mode=value).full_clean()
        with self.assertRaises(ValidationError):
            _job(self.core, pbs_change_detection_mode="bogus").full_clean()
        saved = make_job(self.backup, job_id="c", pbs_change_detection_mode=BackupChangeDetectionModeChoices.METADATA)
        saved.refresh_from_db()
        self.assertEqual(saved.pbs_change_detection_mode, "metadata")

    def test_storage_or_dump_directory_exactly_one(self) -> None:
        _job(self.core, storage="", dumpdir="/mnt/dump").full_clean()
        for storage, dumpdir in (("", ""), ("pbs", "/mnt/dump")):
            with (
                self.subTest(storage=storage, dumpdir=dumpdir),
                self.assertRaisesMessage(ValidationError, "exactly one"),
            ):
                _job(self.core, storage=storage, dumpdir=dumpdir).full_clean()

    def test_pool_exactly_when_the_selection_is_a_pool(self) -> None:
        _job(self.core, selection=POOL, pool="prod").full_clean()
        for selection, pool in ((POOL, ""), (ALL, "prod")):
            with self.subTest(selection=selection, pool=pool), self.assertRaisesMessage(ValidationError, "pool"):
                _job(self.core, selection=selection, pool=pool).full_clean()

    def test_fleecing_needs_a_storage(self) -> None:
        _job(self.core, fleecing_enabled=False).full_clean()
        _job(self.core, fleecing_enabled=True, fleecing_storage="local-lvm").full_clean()
        with self.assertRaisesMessage(ValidationError, "Fleecing needs a storage"):
            _job(self.core, fleecing_enabled=True).full_clean()

    def test_keep_all_excludes_the_keep_counts(self) -> None:
        _job(self.core, prune_keep_all=True).full_clean()
        _job(self.core, prune_keep_all=False, prune_keep_daily=7).full_clean()
        with self.assertRaisesMessage(ValidationError, "Keep all"):
            _job(self.core, prune_keep_all=True, prune_keep_weekly=4).full_clean()

    def test_numeric_ranges_follow_pve(self) -> None:
        _job(self.core, ionice=8, performance_max_workers=256, performance_pbs_entries_max=1).full_clean()
        for field, value in (("ionice", 9), ("performance_max_workers", 0), ("performance_pbs_entries_max", 0)):
            with self.subTest(field=field), self.assertRaises(ValidationError):
                _job(self.core, **{field: value}).full_clean()

    def test_the_hub_jobs_as_read_on_2026_12_22_are_valid(self) -> None:
        """The three live jobs Hub Infrastructure has to adopt with no difference."""
        _job(
            self.core,
            storage="backup-zephyrex",
            selection=ALL,
            notes_template="{{guestname}}",
            notification_mode=BackupNotificationModeChoices.NOTIFICATION_SYSTEM,
            fleecing_enabled=False,
        ).full_clean()
        _job(self.core, storage="backup-vm", selection=ALL, enabled=False).full_clean()


class BackupLinkRulesTest(TestCase):
    """The shared rules behind the forms, the API and the ORM backstops."""

    listing: BackupJob
    everything: BackupJob
    backup: Device
    core: Device

    @classmethod
    def setUpTestData(cls) -> None:
        cls.core = make_device("core")
        cls.backup = make_device("backup")
        cls.listing = make_job(cls.core, job_id="listing")
        cls.everything = make_job(cls.core, job_id="everything", selection=ALL)

    def test_a_guest_on_the_node_with_a_vmid_is_fine_in_both_roles(self) -> None:
        self.assertEqual(guest_backup_errors(self.core.pk, 200, [self.listing], [self.everything]), {})

    def test_listed_guest_errors(self) -> None:
        cases = (
            (self.core.pk, 200, self.everything, "only a job with listed guests"),
            (self.core.pk, None, self.listing, "Set vmid"),
            (self.backup.pk, 200, self.listing, "must run on this guest's node"),
            (None, 200, self.listing, "must run on this guest's node"),
        )
        for node_id, vmid, job, message in cases:
            with self.subTest(message=message):
                self.assertIn(message, guest_backup_errors(node_id, vmid, [job], ())["backup_jobs"])

    def test_excluded_guest_errors_are_keyed_on_vmid(self) -> None:
        errors = guest_backup_errors(self.core.pk, 200, (), [self.listing])
        self.assertEqual(list(errors), ["vmid"])
        self.assertIn("only a job that backs up all guests", errors["vmid"])

    def test_job_exclusion_error(self) -> None:
        here = make_profile("ct-here", self.core, 201)
        away = make_profile("ct-away", self.backup, 202)
        self.assertIsNone(job_exclusion_error(self.core.pk, ALL, [here]))
        self.assertIsNone(job_exclusion_error(self.core.pk, ALL, []))
        self.assertIn("must run on this guest's node", job_exclusion_error(self.core.pk, ALL, [here, away]) or "")
        self.assertIn("only a job that backs up all", job_exclusion_error(self.core.pk, POOL, [here]) or "")


class BackupBackstopTest(TestCase):
    """Links written straight through the ORM are checked too."""

    listing: BackupJob
    everything: BackupJob
    core: Device
    backup: Device

    @classmethod
    def setUpTestData(cls) -> None:
        cls.core = make_device("core")
        cls.backup = make_device("backup")
        cls.listing = make_job(cls.core, job_id="listing")
        cls.everything = make_job(cls.core, job_id="everything", selection=ALL)

    def test_forward_and_reverse_listing(self) -> None:
        good = make_profile("ct-good", self.core, 300)
        good.backup_jobs.add(self.listing)
        self.listing.guests.add(make_profile("ct-good2", self.core, 301))
        self.assertEqual(self.listing.vmids, [300, 301])
        good.backup_jobs.remove(self.listing)
        self.assertEqual(self.listing.vmids, [301])

    def test_bad_listing_is_refused_both_ways(self) -> None:
        stray = make_profile("ct-stray", self.backup, 302)
        with self.assertRaisesMessage(ValidationError, "must run on this guest's node"), transaction.atomic():
            stray.backup_jobs.add(self.listing)
        with self.assertRaisesMessage(ValidationError, "only a job with listed guests"), transaction.atomic():
            self.everything.guests.add(make_profile("ct-all", self.core, 303))

    def test_exclusions_both_ways(self) -> None:
        self.everything.excluded_guests.add(make_profile("ct-ex", self.core, 304))
        make_profile("ct-ex2", self.core, 305).backup_exclusions.add(self.everything)
        self.assertEqual(self.everything.exclude, [304, 305])
        self.everything.excluded_guests.clear()
        self.assertEqual(self.everything.exclude, [])

    def test_bad_exclusions_are_refused_both_ways(self) -> None:
        with self.assertRaisesMessage(ValidationError, "only a job that backs up all"), transaction.atomic():
            self.listing.excluded_guests.add(make_profile("ct-bx", self.core, 306))
        with self.assertRaisesMessage(ValidationError, "Set vmid"), transaction.atomic():
            make_profile("ct-bx2", self.core, None).backup_exclusions.add(self.everything)


class BackupFormTest(TestCase):
    listing: BackupJob
    everything: BackupJob
    core: Device
    backup: Device

    @classmethod
    def setUpTestData(cls) -> None:
        cls.core = make_device("core")
        cls.backup = make_device("backup")
        cls.listing = make_job(cls.core, job_id="listing")
        cls.everything = make_job(cls.core, job_id="everything", selection=ALL)

    def _profile_form(self, instance: GuestProfile | None = None, **data: Any) -> GuestProfileForm:
        vm = instance.virtual_machine if instance is not None else make_vm("ct-form")
        base: dict[str, Any] = {"virtual_machine": vm.pk, "guest_type": "container", "node": self.core.pk}
        return GuestProfileForm(data={**base, **data}, instance=instance)

    def test_profile_form_accepts_two_listing_jobs(self) -> None:
        second = make_job(self.core, job_id="second")
        form = self._profile_form(vmid=400, backup_jobs=[self.listing.pk, second.pk])
        self.assertTrue(form.is_valid(), form.errors)
        profile = form.save()
        self.assertEqual(sorted(profile.backup_jobs.values_list("job_id", flat=True)), ["listing", "second"])

    def test_profile_form_refuses_a_listing_without_vmid(self) -> None:
        form = self._profile_form(backup_jobs=[self.listing.pk])
        self.assertFalse(form.is_valid())
        self.assertIn("Set vmid", str(form.errors["backup_jobs"]))

    def test_profile_form_without_a_node(self) -> None:
        form = self._profile_form(vmid=401, node="", backup_jobs=[self.listing.pk])
        self.assertFalse(form.is_valid())
        self.assertIn("must run on this guest's node", form.errors["backup_jobs"][0])

    def test_profile_form_checks_existing_exclusions(self) -> None:
        profile = make_profile("ct-excl", self.core, 402)
        self.everything.excluded_guests.add(profile)
        form = self._profile_form(profile, vmid="")
        self.assertFalse(form.is_valid())
        self.assertIn("Set vmid", str(form.errors["vmid"]))

    def _job_form(self, **data: Any) -> BackupJobForm:
        base: dict[str, Any] = {
            "node": self.core.pk,
            "job_id": "form-job",
            "storage": "pbs",
            "schedule": "05:00",
            "mode": "snapshot",
            "notification_mode": "auto",
        }
        return BackupJobForm(data={**base, **data})

    def test_job_form_with_exclusions(self) -> None:
        guest = make_profile("ct-jf", self.core, 410)
        form = self._job_form(selection=ALL, excluded_guests=[guest.pk], exclude_paths="/tmp/*,/var/cache")
        self.assertTrue(form.is_valid(), form.errors)
        job = form.save()
        self.assertEqual(job.exclude, [410])
        self.assertEqual(job.exclude_paths, ["/tmp/*", "/var/cache"])

    def test_job_form_with_typed_vmids(self) -> None:
        form = self._job_form(selection=ALL, excluded_vmids="58133,58134")
        self.assertTrue(form.is_valid(), form.errors)
        self.assertEqual(form.save().exclude, [58133, 58134])
        form = self._job_form(job_id="form-job2", selection="vmid", excluded_vmids="58133")
        self.assertFalse(form.is_valid())
        self.assertIn("only a job that backs up all", str(form.errors["excluded_vmids"]))

    def test_job_form_refuses_exclusions_on_a_listing_job(self) -> None:
        guest = make_profile("ct-jf2", self.core, 411)
        form = self._job_form(selection="vmid", excluded_guests=[guest.pk])
        self.assertFalse(form.is_valid())
        self.assertIn("only a job that backs up all", str(form.errors["excluded_guests"]))

    def test_job_form_without_a_node_skips_the_exclusion_check(self) -> None:
        form = self._job_form(node="", selection=ALL)
        self.assertFalse(form.is_valid())
        self.assertIn("node", form.errors)
        self.assertNotIn("excluded_guests", form.errors)


class BackupAPIValidationTest(APITestCase):
    """The same rules through the REST API (400, never a 500)."""

    listing: BackupJob
    everything: BackupJob
    core: Device
    backup: Device

    @classmethod
    def setUpTestData(cls) -> None:
        cls.core = make_device("core")
        cls.backup = make_device("backup")
        cls.listing = make_job(cls.core, job_id="listing")
        cls.everything = make_job(cls.core, job_id="everything", selection=ALL)

    def setUp(self) -> None:
        super().setUp()
        self.add_permissions(
            "netbox_guests.add_guestprofile",
            "netbox_guests.change_guestprofile",
            "netbox_guests.view_guestprofile",
            "netbox_guests.add_backupjob",
            "netbox_guests.change_backupjob",
            "netbox_guests.view_backupjob",
            "virtualization.view_virtualmachine",
            "dcim.view_device",
        )

    def _url(self, name: str, pk: int | None = None) -> str:
        if pk is None:
            return reverse(f"plugins-api:netbox_guests-api:{name}-list")
        return reverse(f"plugins-api:netbox_guests-api:{name}-detail", args=[pk])

    def _post(self, name: str, data: dict[str, Any]) -> Any:
        return self.client.post(self._url(name), data, format="json", **self.header)

    def _patch(self, name: str, pk: int, data: dict[str, Any]) -> Any:
        return self.client.patch(self._url(name, pk), data, format="json", **self.header)

    def test_profile_create_with_jobs(self) -> None:
        base = {"guest_type": "container", "node": self.core.pk}
        second = make_job(self.core, job_id="second")
        response = self._post(
            "guestprofile",
            {**base, "virtual_machine": make_vm("ct-api").pk, "vmid": 500, "backup_jobs": [self.listing.pk, second.pk]},
        )
        self.assertEqual(response.status_code, 201, response.data)
        self.assertEqual(sorted(j["job_id"] for j in response.data["backup_jobs"]), ["listing", "second"])
        response = self._post(
            "guestprofile",
            {**base, "virtual_machine": make_vm("ct-api1").pk, "vmid": 501, "backup_jobs": [self.everything.pk]},
        )
        self.assertEqual(response.status_code, 400)
        self.assertIn("backup_jobs", response.data)

    def test_profile_create_without_a_node(self) -> None:
        response = self._post("guestprofile", {"virtual_machine": make_vm("ct-api3").pk, "guest_type": "container"})
        self.assertEqual(response.status_code, 201, response.data)

    def test_profile_update_checks_its_current_links(self) -> None:
        profile = make_profile("ct-api2", self.core, 502, self.listing)
        response = self._patch("guestprofile", profile.pk, {"node": self.backup.pk})
        self.assertEqual(response.status_code, 400)
        self.assertIn("backup_jobs", response.data)
        response = self._patch("guestprofile", profile.pk, {"description_template": "x"})
        self.assertEqual(response.status_code, 200, response.data)

    def test_job_exclusions(self) -> None:
        guest = make_profile("ct-api4", self.core, 503)
        base = {"node": self.core.pk, "storage": "pbs", "schedule": "05:00"}
        response = self._post(
            "backupjob", {**base, "job_id": "api-all", "selection": "all", "excluded_guests": [guest.pk]}
        )
        self.assertEqual(response.status_code, 201, response.data)
        self.assertEqual((response.data["exclude"], response.data["vmids"]), ([503], []))
        response = self._post("backupjob", {**base, "job_id": "api-list", "excluded_guests": [guest.pk]})
        self.assertEqual(response.status_code, 400)
        self.assertIn("excluded_guests", response.data)
        response = self._patch("backupjob", self.everything.pk, {"excluded_guests": [guest.pk]})
        self.assertEqual(response.status_code, 200, response.data)
        response = self._patch("backupjob", self.listing.pk, {"comment": "nightly"})
        self.assertEqual(response.status_code, 200, response.data)

    def test_job_typed_vmids(self) -> None:
        response = self._patch("backupjob", self.everything.pk, {"excluded_vmids": [58133]})
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual((response.data["excluded_vmids"], response.data["exclude"]), ([58133], [58133]))
        response = self._patch("backupjob", self.listing.pk, {"excluded_vmids": [58133]})
        self.assertEqual(response.status_code, 400)
        self.assertIn("excluded_vmids", response.data)
