# SPDX-License-Identifier: AGPL-3.0-or-later
from __future__ import annotations

from typing import Any

import django_filters
from dcim.models import Device
from django.db.models import Q, QuerySet
from ipam.models import IPAddress
from netbox.filtersets import NetBoxModelFilterSet
from tenancy.models import Tenant
from virtualization.models import VirtualMachine, VMInterface

from .choices import (
    BackupChangeDetectionModeChoices,
    BackupCompressChoices,
    BackupModeChoices,
    BackupSelectionChoices,
    DeviceKindChoices,
    GuestTypeChoices,
    PveBiosChoices,
    PveStorageTypeChoices,
)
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

# Explicit FK filters: django-filter does NOT derive `<fk>_id` from a bare FK in Meta.fields.
# NetBox convention is `<fk>_id` (by PK) + `<fk>` (by natural key/name).


class GuestMountFilterSet(NetBoxModelFilterSet):
    virtual_machine_id: django_filters.ModelMultipleChoiceFilter = django_filters.ModelMultipleChoiceFilter(
        field_name="virtual_machine",
        queryset=VirtualMachine.objects.all(),
        label="Virtual machine (ID)",
    )
    virtual_machine: django_filters.ModelMultipleChoiceFilter = django_filters.ModelMultipleChoiceFilter(
        field_name="virtual_machine__name",
        to_field_name="name",
        queryset=VirtualMachine.objects.all(),
        label="Virtual machine (name)",
    )

    class Meta:
        model = GuestMount
        fields: tuple[str, ...] = ("id", "mp", "volume", "path", "read_only", "backup", "size_gib", "moved_from_path")

    def search(self, queryset: QuerySet[Any], name: str, value: str) -> QuerySet[Any]:
        return queryset.filter(Q(volume__icontains=value) | Q(path__icontains=value))


class GuestDeviceFilterSet(NetBoxModelFilterSet):
    virtual_machine_id: django_filters.ModelMultipleChoiceFilter = django_filters.ModelMultipleChoiceFilter(
        field_name="virtual_machine",
        queryset=VirtualMachine.objects.all(),
        label="Virtual machine (ID)",
    )
    virtual_machine: django_filters.ModelMultipleChoiceFilter = django_filters.ModelMultipleChoiceFilter(
        field_name="virtual_machine__name",
        to_field_name="name",
        queryset=VirtualMachine.objects.all(),
        label="Virtual machine (name)",
    )
    kind: django_filters.MultipleChoiceFilter = django_filters.MultipleChoiceFilter(choices=DeviceKindChoices)

    class Meta:
        model = GuestDevice
        fields: tuple[str, ...] = ("id", "kind", "selector", "index", "mode", "gid")

    def search(self, queryset: QuerySet[Any], name: str, value: str) -> QuerySet[Any]:
        return queryset.filter(Q(selector__icontains=value) | Q(description__icontains=value))


class GuestProfileFilterSet(NetBoxModelFilterSet):
    virtual_machine_id: django_filters.ModelMultipleChoiceFilter = django_filters.ModelMultipleChoiceFilter(
        field_name="virtual_machine",
        queryset=VirtualMachine.objects.all(),
        label="Virtual machine (ID)",
    )
    virtual_machine: django_filters.ModelMultipleChoiceFilter = django_filters.ModelMultipleChoiceFilter(
        field_name="virtual_machine__name",
        to_field_name="name",
        queryset=VirtualMachine.objects.all(),
        label="Virtual machine (name)",
    )
    node_id: django_filters.ModelMultipleChoiceFilter = django_filters.ModelMultipleChoiceFilter(
        field_name="node",
        queryset=Device.objects.all(),
        label="PVE node (ID)",
    )
    node: django_filters.ModelMultipleChoiceFilter = django_filters.ModelMultipleChoiceFilter(
        field_name="node__name",
        to_field_name="name",
        queryset=Device.objects.all(),
        label="PVE node (name)",
    )
    sandbox_of_id: django_filters.ModelMultipleChoiceFilter = django_filters.ModelMultipleChoiceFilter(
        field_name="sandbox_of",
        queryset=VirtualMachine.objects.all(),
        label="Sandbox of (ID)",
    )
    backup_job_id: django_filters.ModelMultipleChoiceFilter = django_filters.ModelMultipleChoiceFilter(
        field_name="backup_jobs",
        queryset=BackupJob.objects.all(),
        label="Backup job (ID)",
    )
    guest_type: django_filters.MultipleChoiceFilter = django_filters.MultipleChoiceFilter(choices=GuestTypeChoices)
    bios: django_filters.MultipleChoiceFilter = django_filters.MultipleChoiceFilter(choices=PveBiosChoices)

    class Meta:
        model = GuestProfile
        fields: tuple[str, ...] = (
            "id",
            "vmid",
            "pool",
            "storage",
            "onboot",
            "start",
            "protection",
            "manage_journald",
            "bao_secret_path",
            "has_admin_password",
            "has_admin_token",
            "has_db_password",
            "has_secret_key",
            "swap",
            "unprivileged",
            "ostemplate",
            "template",
            "image",
            "iso",
            "cpu_type",
            "sockets",
            "numa",
            "agent",
            "cloud_init",
            "cpu_units",
            "balloon",
            "memory_shares",
        )

    def search(self, queryset: QuerySet[Any], name: str, value: str) -> QuerySet[Any]:
        return queryset.filter(
            Q(virtual_machine__name__icontains=value)
            | Q(storage__icontains=value)
            | Q(ostemplate__icontains=value)
            | Q(template__icontains=value)
        )


class BackupJobFilterSet(NetBoxModelFilterSet):
    node_id: django_filters.ModelMultipleChoiceFilter = django_filters.ModelMultipleChoiceFilter(
        field_name="node",
        queryset=Device.objects.all(),
        label="PVE node (ID)",
    )
    node: django_filters.ModelMultipleChoiceFilter = django_filters.ModelMultipleChoiceFilter(
        field_name="node__name",
        to_field_name="name",
        queryset=Device.objects.all(),
        label="PVE node (name)",
    )
    mode: django_filters.MultipleChoiceFilter = django_filters.MultipleChoiceFilter(choices=BackupModeChoices)
    pbs_change_detection_mode: django_filters.MultipleChoiceFilter = django_filters.MultipleChoiceFilter(
        choices=BackupChangeDetectionModeChoices
    )
    selection: django_filters.MultipleChoiceFilter = django_filters.MultipleChoiceFilter(choices=BackupSelectionChoices)
    compress: django_filters.MultipleChoiceFilter = django_filters.MultipleChoiceFilter(choices=BackupCompressChoices)
    excluded_guest_id: django_filters.ModelMultipleChoiceFilter = django_filters.ModelMultipleChoiceFilter(
        field_name="excluded_guests",
        queryset=GuestProfile.objects.all(),
        label="Excluded guest (ID)",
    )

    class Meta:
        model = BackupJob
        fields: tuple[str, ...] = (
            "id",
            "job_id",
            "storage",
            "dumpdir",
            "schedule",
            "enabled",
            "repeat_missed",
            "pool",
            "run_on_node_only",
            "protected",
            "fleecing_enabled",
        )

    def search(self, queryset: QuerySet[Any], name: str, value: str) -> QuerySet[Any]:
        return queryset.filter(
            Q(job_id__icontains=value)
            | Q(storage__icontains=value)
            | Q(comment__icontains=value)
            | Q(description__icontains=value)
        )


class PveStorageFilterSet(NetBoxModelFilterSet):
    node_id: django_filters.ModelMultipleChoiceFilter = django_filters.ModelMultipleChoiceFilter(
        field_name="node",
        queryset=Device.objects.all(),
        label="PVE node (ID)",
    )
    node: django_filters.ModelMultipleChoiceFilter = django_filters.ModelMultipleChoiceFilter(
        field_name="node__name",
        to_field_name="name",
        queryset=Device.objects.all(),
        label="PVE node (name)",
    )
    server_id: django_filters.ModelMultipleChoiceFilter = django_filters.ModelMultipleChoiceFilter(
        field_name="server",
        queryset=IPAddress.objects.all(),
        label="Server (ID)",
    )
    type: django_filters.MultipleChoiceFilter = django_filters.MultipleChoiceFilter(choices=PveStorageTypeChoices)

    class Meta:
        model = PveStorage
        fields: tuple[str, ...] = ("id", "storage_id", "datastore", "username", "enabled")

    def search(self, queryset: QuerySet[Any], name: str, value: str) -> QuerySet[Any]:
        return queryset.filter(
            Q(storage_id__icontains=value) | Q(datastore__icontains=value) | Q(description__icontains=value)
        )


class GuestInterfaceConfigFilterSet(NetBoxModelFilterSet):
    interface_id: django_filters.ModelMultipleChoiceFilter = django_filters.ModelMultipleChoiceFilter(
        field_name="interface",
        queryset=VMInterface.objects.all(),
        label="Interface (ID)",
    )
    virtual_machine_id: django_filters.ModelMultipleChoiceFilter = django_filters.ModelMultipleChoiceFilter(
        field_name="interface__virtual_machine",
        queryset=VirtualMachine.objects.all(),
        label="Virtual machine (ID)",
    )

    class Meta:
        model = GuestInterfaceConfig
        fields: tuple[str, ...] = ("id", "bridge", "gateway")

    def search(self, queryset: QuerySet[Any], name: str, value: str) -> QuerySet[Any]:
        return queryset.filter(Q(bridge__icontains=value) | Q(interface__virtual_machine__name__icontains=value))


class _GuestOperationFilterSet(NetBoxModelFilterSet):
    """The guest and its tenant: the pipeline reads each operation once per root, by tenant."""

    virtual_machine_id: django_filters.ModelMultipleChoiceFilter = django_filters.ModelMultipleChoiceFilter(
        field_name="virtual_machine", queryset=VirtualMachine.objects.all(), label="Guest (ID)"
    )
    virtual_machine: django_filters.ModelMultipleChoiceFilter = django_filters.ModelMultipleChoiceFilter(
        field_name="virtual_machine__name",
        to_field_name="name",
        queryset=VirtualMachine.objects.all(),
        label="Guest (name)",
    )
    tenant_id: django_filters.ModelMultipleChoiceFilter = django_filters.ModelMultipleChoiceFilter(
        field_name="virtual_machine__tenant", queryset=Tenant.objects.all(), label="Guest's tenant (ID)"
    )
    tenant: django_filters.ModelMultipleChoiceFilter = django_filters.ModelMultipleChoiceFilter(
        field_name="virtual_machine__tenant__slug",
        to_field_name="slug",
        queryset=Tenant.objects.all(),
        label="Guest's tenant (slug)",
    )


class GuestNodeMoveFilterSet(_GuestOperationFilterSet):
    source_node_id: django_filters.ModelMultipleChoiceFilter = django_filters.ModelMultipleChoiceFilter(
        field_name="source_node", queryset=Device.objects.all(), label="Source node (ID)"
    )
    source_node: django_filters.ModelMultipleChoiceFilter = django_filters.ModelMultipleChoiceFilter(
        field_name="source_node__name", to_field_name="name", queryset=Device.objects.all(), label="Source node (name)"
    )

    class Meta:
        model = GuestNodeMove
        fields: tuple[str, ...] = ("id", "pbs_storage", "allow_isolated_bridge", "landed")

    def search(self, queryset: QuerySet[Any], name: str, value: str) -> QuerySet[Any]:
        return queryset.filter(
            Q(virtual_machine__name__icontains=value)
            | Q(pbs_storage__icontains=value)
            | Q(description__icontains=value)
        )


class GuestRollbackBackupFilterSet(_GuestOperationFilterSet):
    node_id: django_filters.ModelMultipleChoiceFilter = django_filters.ModelMultipleChoiceFilter(
        field_name="node", queryset=Device.objects.all(), label="Node (ID)"
    )

    class Meta:
        model = GuestRollbackBackup
        fields: tuple[str, ...] = ("id", "label", "storage")

    def search(self, queryset: QuerySet[Any], name: str, value: str) -> QuerySet[Any]:
        return queryset.filter(
            Q(label__icontains=value) | Q(virtual_machine__name__icontains=value) | Q(notes__icontains=value)
        )


class GuestVolumeMoveFilterSet(_GuestOperationFilterSet):
    class Meta:
        model = GuestVolumeMove
        fields: tuple[str, ...] = ("id", "volume", "target_storage")

    def search(self, queryset: QuerySet[Any], name: str, value: str) -> QuerySet[Any]:
        return queryset.filter(
            Q(virtual_machine__name__icontains=value)
            | Q(target_storage__icontains=value)
            | Q(description__icontains=value)
        )
