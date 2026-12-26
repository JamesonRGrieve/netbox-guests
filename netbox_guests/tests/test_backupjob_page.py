# SPDX-License-Identifier: AGPL-3.0-or-later
"""A backup job's page: every field sits in one section, unset vzdump settings are left out, and the
guests the job backs up are listed by its selection, limited to what the viewer may see."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from dcim.models import Device

from django.db import models
from django.test import SimpleTestCase
from utilities.testing import TestCase

from netbox_guests.choices import BackupSelectionChoices
from netbox_guests.detail import HIDDEN_FIELDS
from netbox_guests.models import BackupJob
from netbox_guests.views import BACKUP_JOB_SECTIONS, backup_job_guests

from .test_backupjob import make_job, make_profile
from .test_profile import make_device


class SectionsTest(SimpleTestCase):
    def test_every_field_is_in_exactly_one_section(self) -> None:
        listed = [name for _, names, _ in BACKUP_JOB_SECTIONS for name in names]
        opts = BackupJob._meta
        # What detail_rows lists: concrete fields and forward many-to-many fields, not NetBox's generic relations.
        fields = {
            f.name
            for f in opts.get_fields()
            if (f in opts.concrete_fields or isinstance(f, models.ManyToManyField)) and f.name not in HIDDEN_FIELDS
        }
        # The excluded guests and the typed excluded VMIDs have their own panel.
        self.assertEqual(sorted(listed), sorted(fields - {"excluded_guests", "excluded_vmids"}))


class GuestsTest(TestCase):
    core: Device
    backup: Device

    @classmethod
    def setUpTestData(cls) -> None:
        cls.core = make_device("core")
        cls.backup = make_device("backup")

    def test_listed_all_and_pool(self) -> None:
        listing = make_job(self.core, job_id="listing")
        everything = make_job(self.core, job_id="everything", selection=BackupSelectionChoices.ALL)
        pool = make_job(self.core, job_id="pool", selection=BackupSelectionChoices.POOL, pool="web")
        listed = make_profile("ct-listed", self.core, 300, listing)
        left_out = make_profile("ct-left-out", self.core, 301)
        everything.excluded_guests.add(left_out)
        in_pool = make_profile("ct-pool", self.core, 302)
        in_pool.pool = "web"
        in_pool.save()
        make_profile("ct-elsewhere", self.backup, 303)
        self.add_permissions("netbox_guests.view_guestprofile")

        included, excluded = backup_job_guests(listing, self.user)
        self.assertEqual((list(included), list(excluded)), ([listed], []))
        included, excluded = backup_job_guests(everything, self.user)
        self.assertEqual((list(included), list(excluded)), ([listed, in_pool], [left_out]))
        included, _ = backup_job_guests(pool, self.user)
        self.assertEqual(list(included), [in_pool])

    def test_guests_follow_the_viewers_permissions(self) -> None:
        job = make_job(self.core, job_id="listing")
        make_profile("ct-hidden", self.core, 310, job)
        self.assertEqual(list(backup_job_guests(job, self.user)[0]), [])


class PageTest(TestCase):
    def _page(self, job: BackupJob) -> Any:
        self.add_permissions("netbox_guests.view_backupjob", "netbox_guests.view_guestprofile")
        return self.client.get(job.get_absolute_url())

    def test_unset_settings_are_left_out(self) -> None:
        node = make_device("core")
        job = make_job(node, job_id="nightly")
        make_profile("ct-web", node, 320, job)
        response = self._page(job)
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "ct-web")
        self.assertContains(response, "Not set on this job, so PVE uses its defaults.")
        self.assertNotContains(response, "Prune keep daily")
        self.assertNotContains(response, "Guests left out")

    def test_set_settings_and_exclusions_are_shown(self) -> None:
        node = make_device("core")
        job = make_job(node, job_id="all", selection=BackupSelectionChoices.ALL, prune_keep_daily=7)
        job.excluded_guests.add(make_profile("ct-skip", node, 101))
        response = self._page(job)
        self.assertContains(response, "Prune keep daily")
        self.assertContains(response, "Guests left out")
        self.assertContains(response, "ct-skip")
        self.assertNotContains(response, "Not in NetBox")

    def test_typed_vmids_are_shown_as_left_out(self) -> None:
        node = make_device("core")
        job = make_job(node, job_id="all", selection=BackupSelectionChoices.ALL, excluded_vmids=[58133])
        response = self._page(job)
        self.assertContains(response, "Not in NetBox")
        self.assertContains(response, "58133")
        self.assertNotContains(response, "No guest is left out.")

    def test_an_all_job_with_nothing_left_out_says_so(self) -> None:
        job = make_job(make_device("core"), job_id="all", selection=BackupSelectionChoices.ALL)
        self.assertContains(self._page(job), "No guest is left out.")
