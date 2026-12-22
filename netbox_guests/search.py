# SPDX-License-Identifier: AGPL-3.0-or-later
"""Global search: NetBox's search box finds these records by name first, then by their other text."""

from __future__ import annotations

from netbox.search import SearchIndex

from .models import BackupJob, GuestDevice, GuestMount, PveStorage


class BackupJobIndex(SearchIndex):
    model = BackupJob
    fields: tuple[tuple[str, int], ...] = (("job_id", 100), ("comment", 500), ("description", 500))
    display_attrs: tuple[str, ...] = ("description",)


class GuestDeviceIndex(SearchIndex):
    model = GuestDevice
    fields: tuple[tuple[str, int], ...] = (("selector", 150), ("description", 500))
    display_attrs: tuple[str, ...] = ("description",)


class GuestMountIndex(SearchIndex):
    model = GuestMount
    fields: tuple[tuple[str, int], ...] = (("path", 100), ("volume", 150))
    display_attrs: tuple[str, ...] = ()


class PveStorageIndex(SearchIndex):
    model = PveStorage
    fields: tuple[tuple[str, int], ...] = (("storage_id", 100), ("datastore", 150), ("description", 500))
    display_attrs: tuple[str, ...] = ("description",)


indexes: tuple[type[SearchIndex], ...] = (
    BackupJobIndex,
    GuestDeviceIndex,
    GuestMountIndex,
    PveStorageIndex,
)
