# SPDX-License-Identifier: AGPL-3.0-or-later
from __future__ import annotations

from collections.abc import Iterable, Sequence
from typing import Any

import django_tables2 as tables
from django.db.models import Model
from netbox.tables import NetBoxTable, columns

from .models import (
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

# An empty list shows the table's dash, like a missing value.
NO_ITEMS = (None, "", list[str]())


class GuestMountTable(NetBoxTable):
    virtual_machine: tables.Column = tables.Column(linkify=True)
    path: tables.Column = tables.Column(linkify=True)
    read_only: columns.BooleanColumn = columns.BooleanColumn()
    backup: columns.BooleanColumn = columns.BooleanColumn()
    tags: columns.TagColumn = columns.TagColumn(url_name="plugins:netbox_guests:guestmount_list")

    class Meta(NetBoxTable.Meta):
        model: type[Model] = GuestMount
        fields: Sequence[str] = (
            "pk",
            "id",
            "virtual_machine",
            "mp",
            "volume",
            "path",
            "read_only",
            "backup",
            "size_gib",
            "moved_from_path",
            "tags",
            "created",
            "last_updated",
        )
        default_columns: Sequence[str] = ("virtual_machine", "mp", "volume", "path", "read_only", "backup")


class GuestDeviceTable(NetBoxTable):
    virtual_machine: tables.Column = tables.Column(linkify=True)
    kind: columns.ChoiceFieldColumn = columns.ChoiceFieldColumn()
    selector: tables.Column = tables.Column(linkify=True)
    tags: columns.TagColumn = columns.TagColumn(url_name="plugins:netbox_guests:guestdevice_list")

    class Meta(NetBoxTable.Meta):
        model: type[Model] = GuestDevice
        fields: Sequence[str] = (
            "pk",
            "id",
            "virtual_machine",
            "kind",
            "selector",
            "index",
            "cgroup_allow",
            "mount_entry",
            "mode",
            "gid",
            "description",
            "tags",
            "created",
            "last_updated",
        )
        default_columns: Sequence[str] = ("virtual_machine", "kind", "selector", "index", "cgroup_allow")


class GuestProfileTable(NetBoxTable):
    virtual_machine: tables.Column = tables.Column(linkify=True)
    guest_type: columns.ChoiceFieldColumn = columns.ChoiceFieldColumn()
    node: tables.Column = tables.Column(linkify=True)
    sandbox_of: tables.Column = tables.Column(linkify=True)
    backup_jobs: columns.ManyToManyColumn = columns.ManyToManyColumn(linkify_item=True)
    onboot: columns.BooleanColumn = columns.BooleanColumn()
    start: columns.BooleanColumn = columns.BooleanColumn()
    protection: columns.BooleanColumn = columns.BooleanColumn()
    manage_journald: columns.BooleanColumn = columns.BooleanColumn()
    unprivileged: columns.BooleanColumn = columns.BooleanColumn()
    numa: columns.BooleanColumn = columns.BooleanColumn()
    agent: columns.BooleanColumn = columns.BooleanColumn()
    cloud_init: columns.BooleanColumn = columns.BooleanColumn()
    tags: columns.TagColumn = columns.TagColumn(url_name="plugins:netbox_guests:guestprofile_list")
    features: columns.ArrayColumn = columns.ArrayColumn(empty_values=NO_ITEMS)

    class Meta(NetBoxTable.Meta):
        model: type[Model] = GuestProfile
        fields: Sequence[str] = (
            "pk",
            "id",
            "virtual_machine",
            "guest_type",
            "vmid",
            "node",
            "pool",
            "storage",
            "onboot",
            "start",
            "protection",
            "manage_journald",
            "sandbox_of",
            "backup_jobs",
            "swap",
            "unprivileged",
            "features",
            "ostemplate",
            "template",
            "image",
            "iso",
            "bios",
            "cpu_type",
            "sockets",
            "numa",
            "agent",
            "cloud_init",
            "cpu_units",
            "balloon",
            "memory_shares",
            "bao_secret_path",
            "tags",
            "created",
            "last_updated",
        )
        default_columns: Sequence[str] = (
            "id",
            "virtual_machine",
            "guest_type",
            "vmid",
            "node",
            "storage",
            "onboot",
            "unprivileged",
        )


class BackupJobTable(NetBoxTable):
    node: tables.Column = tables.Column(linkify=True)
    job_id: tables.Column = tables.Column(linkify=True)
    mode: columns.ChoiceFieldColumn = columns.ChoiceFieldColumn()
    enabled: columns.BooleanColumn = columns.BooleanColumn()
    repeat_missed: columns.BooleanColumn = columns.BooleanColumn()
    notification_mode: columns.ChoiceFieldColumn = columns.ChoiceFieldColumn()
    pbs_change_detection_mode: columns.ChoiceFieldColumn = columns.ChoiceFieldColumn(
        verbose_name="PBS change detection"
    )
    vmids: tables.Column = tables.Column(verbose_name="VMIDs", orderable=False)
    selection: columns.ChoiceFieldColumn = columns.ChoiceFieldColumn()
    # Every VMID the job leaves out (excluded guests and typed VMIDs); excluded_vmids is the typed part alone.
    exclude: tables.Column = tables.Column(verbose_name="Excluded VMIDs", orderable=False)
    excluded_vmids: columns.ArrayColumn = columns.ArrayColumn(
        empty_values=NO_ITEMS, verbose_name="VMIDs not in NetBox", orderable=False
    )
    compress: columns.ChoiceFieldColumn = columns.ChoiceFieldColumn()
    run_on_node_only: columns.BooleanColumn = columns.BooleanColumn()
    protected: columns.BooleanColumn = columns.BooleanColumn()
    fleecing_enabled: columns.BooleanColumn = columns.BooleanColumn()
    tags: columns.TagColumn = columns.TagColumn(url_name="plugins:netbox_guests:backupjob_list")

    class Meta(NetBoxTable.Meta):
        model: type[Model] = BackupJob
        fields: Sequence[str] = (
            "pk",
            "id",
            "node",
            "job_id",
            "storage",
            "schedule",
            "mode",
            "enabled",
            "notes_template",
            "repeat_missed",
            "notification_mode",
            "pbs_change_detection_mode",
            "selection",
            "pool",
            "vmids",
            "exclude",
            "excluded_vmids",
            "dumpdir",
            "run_on_node_only",
            "comment",
            "compress",
            "protected",
            "fleecing_enabled",
            "fleecing_storage",
            "description",
            "tags",
            "created",
            "last_updated",
        )
        default_columns: Sequence[str] = (
            "node",
            "job_id",
            "storage",
            "schedule",
            "mode",
            "enabled",
            "selection",
            "vmids",
            "exclude",
        )

    def render_vmids(self, value: Iterable[Any]) -> str:
        return ", ".join(str(v) for v in value) or "—"

    def render_exclude(self, value: Iterable[Any]) -> str:
        return ", ".join(str(v) for v in value) or "—"


class PveStorageTable(NetBoxTable):
    node: tables.Column = tables.Column(linkify=True)
    storage_id: tables.Column = tables.Column(linkify=True)
    type: columns.ChoiceFieldColumn = columns.ChoiceFieldColumn()
    server: tables.Column = tables.Column(linkify=True)
    enabled: columns.BooleanColumn = columns.BooleanColumn()
    tags: columns.TagColumn = columns.TagColumn(url_name="plugins:netbox_guests:pvestorage_list")

    class Meta(NetBoxTable.Meta):
        model: type[Model] = PveStorage
        fields: Sequence[str] = (
            "pk",
            "id",
            "node",
            "storage_id",
            "type",
            "server",
            "port",
            "datastore",
            "username",
            "bao_secret_path",
            "fingerprint",
            "content",
            "enabled",
            "description",
            "tags",
            "created",
            "last_updated",
        )
        default_columns: Sequence[str] = ("node", "storage_id", "type", "server", "datastore", "enabled")


class GuestInterfaceConfigTable(NetBoxTable):
    interface: tables.Column = tables.Column(linkify=True)
    tags: columns.TagColumn = columns.TagColumn(url_name="plugins:netbox_guests:guestinterfaceconfig_list")

    class Meta(NetBoxTable.Meta):
        model: type[Model] = GuestInterfaceConfig
        fields: Sequence[str] = ("pk", "id", "interface", "bridge", "gateway", "tags", "created", "last_updated")
        default_columns: Sequence[str] = ("id", "interface", "bridge", "gateway")


class GuestNodeMoveTable(NetBoxTable):
    virtual_machine: tables.Column = tables.Column(linkify=True)
    source_node: tables.Column = tables.Column(linkify=True)
    allow_isolated_bridge: columns.BooleanColumn = columns.BooleanColumn()
    landed: columns.BooleanColumn = columns.BooleanColumn()
    tags: columns.TagColumn = columns.TagColumn(url_name="plugins:netbox_guests:guestnodemove_list")

    class Meta(NetBoxTable.Meta):
        model: type[Model] = GuestNodeMove
        fields: Sequence[str] = (
            "pk",
            "id",
            "virtual_machine",
            "source_node",
            "pbs_storage",
            "allow_isolated_bridge",
            "landed",
            "description",
            "tags",
            "created",
            "last_updated",
        )
        default_columns: Sequence[str] = ("id", "virtual_machine", "source_node", "pbs_storage", "landed")


class GuestRollbackBackupTable(NetBoxTable):
    label: tables.Column = tables.Column(linkify=True)
    virtual_machine: tables.Column = tables.Column(linkify=True)
    node: tables.Column = tables.Column(linkify=True)
    tags: columns.TagColumn = columns.TagColumn(url_name="plugins:netbox_guests:guestrollbackbackup_list")

    class Meta(NetBoxTable.Meta):
        model: type[Model] = GuestRollbackBackup
        fields: Sequence[str] = (
            "pk",
            "id",
            "label",
            "virtual_machine",
            "storage",
            "node",
            "notes",
            "tags",
            "created",
            "last_updated",
        )
        default_columns: Sequence[str] = ("label", "virtual_machine", "storage", "node")


class GuestVolumeMoveTable(NetBoxTable):
    virtual_machine: tables.Column = tables.Column(linkify=True)
    volume: tables.Column = tables.Column(linkify=True)
    tags: columns.TagColumn = columns.TagColumn(url_name="plugins:netbox_guests:guestvolumemove_list")

    class Meta(NetBoxTable.Meta):
        model: type[Model] = GuestVolumeMove
        fields: Sequence[str] = (
            "pk",
            "id",
            "virtual_machine",
            "volume",
            "target_storage",
            "description",
            "tags",
            "created",
            "last_updated",
        )
        default_columns: Sequence[str] = ("virtual_machine", "volume", "target_storage")
