# SPDX-License-Identifier: AGPL-3.0-or-later
"""Global search: NetBox's search box finds these records by name first, then by their other text."""

from __future__ import annotations

from netbox.search import SearchIndex

from .models import (
    BackupJob,
    GuestDevice,
    GuestMount,
    GuestNodeMove,
    GuestRollbackBackup,
    GuestVolumeMove,
    PveStorage,
)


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


class GuestNodeMoveIndex(SearchIndex):
    model = GuestNodeMove
    fields: tuple[tuple[str, int], ...] = (("pbs_storage", 150), ("description", 500))
    display_attrs: tuple[str, ...] = ("description",)


class GuestRollbackBackupIndex(SearchIndex):
    model = GuestRollbackBackup
    fields: tuple[tuple[str, int], ...] = (("label", 100), ("storage", 150), ("notes", 300))
    display_attrs: tuple[str, ...] = ()


class GuestVolumeMoveIndex(SearchIndex):
    model = GuestVolumeMove
    fields: tuple[tuple[str, int], ...] = (("volume", 150), ("target_storage", 150), ("description", 500))
    display_attrs: tuple[str, ...] = ("description",)


indexes: tuple[type[SearchIndex], ...] = (
    BackupJobIndex,
    GuestDeviceIndex,
    GuestMountIndex,
    GuestNodeMoveIndex,
    GuestRollbackBackupIndex,
    GuestVolumeMoveIndex,
    PveStorageIndex,
)
