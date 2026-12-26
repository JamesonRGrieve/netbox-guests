# SPDX-License-Identifier: AGPL-3.0-or-later
from __future__ import annotations

from typing import Any

from dcim.models import Device
from django import forms
from django.utils.translation import gettext_lazy as _
from ipam.models import IPAddress
from netbox.forms import NetBoxModelFilterSetForm, NetBoxModelForm
from tenancy.models import Tenant
from utilities.forms.fields import (
    DynamicModelChoiceField,
    DynamicModelMultipleChoiceField,
    TagFilterField,
)
from utilities.forms.rendering import FieldSet
from virtualization.models import VirtualMachine, VMInterface

from .choices import (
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
    guest_backup_errors,
    job_exclusion_error,
)


class GuestMountForm(NetBoxModelForm):
    virtual_machine: DynamicModelChoiceField = DynamicModelChoiceField(queryset=VirtualMachine.objects.all())

    fieldsets: Any = (
        FieldSet(
            "virtual_machine",
            "mp",
            "volume",
            "path",
            "read_only",
            "backup",
            "size_gib",
            "moved_from_path",
            name="Mount",
        ),
    )

    class Meta:
        model = GuestMount
        fields: tuple[str, ...] = (
            "virtual_machine",
            "mp",
            "volume",
            "path",
            "read_only",
            "backup",
            "size_gib",
            "moved_from_path",
            "tags",
        )


class GuestMountFilterForm(NetBoxModelFilterSetForm):
    model = GuestMount
    virtual_machine_id: DynamicModelMultipleChoiceField = DynamicModelMultipleChoiceField(
        queryset=VirtualMachine.objects.all(), required=False, label="Virtual machine"
    )
    read_only: forms.NullBooleanField = forms.NullBooleanField(required=False)
    tag: TagFilterField = TagFilterField(GuestMount)


class GuestDeviceForm(NetBoxModelForm):
    virtual_machine: DynamicModelChoiceField = DynamicModelChoiceField(queryset=VirtualMachine.objects.all())

    fieldsets: Any = (
        FieldSet("virtual_machine", "kind", "selector", "index", "description", name="Device"),
        FieldSet("cgroup_allow", "mount_entry", "mode", "gid", name="Raw LXC (fallback)"),
    )

    class Meta:
        model = GuestDevice
        fields: tuple[str, ...] = (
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
        )


class GuestDeviceFilterForm(NetBoxModelFilterSetForm):
    model = GuestDevice
    virtual_machine_id: DynamicModelMultipleChoiceField = DynamicModelMultipleChoiceField(
        queryset=VirtualMachine.objects.all(), required=False, label="Virtual machine"
    )
    kind: forms.MultipleChoiceField = forms.MultipleChoiceField(choices=DeviceKindChoices, required=False)
    tag: TagFilterField = TagFilterField(GuestDevice)


class GuestProfileForm(NetBoxModelForm):
    virtual_machine: DynamicModelChoiceField = DynamicModelChoiceField(queryset=VirtualMachine.objects.all())
    node: DynamicModelChoiceField = DynamicModelChoiceField(queryset=Device.objects.all(), required=False)
    sandbox_of: DynamicModelChoiceField = DynamicModelChoiceField(queryset=VirtualMachine.objects.all(), required=False)
    backup_jobs: DynamicModelMultipleChoiceField = DynamicModelMultipleChoiceField(
        queryset=BackupJob.objects.all(),
        required=False,
        query_params={"node_id": "$node", "selection": "vmid"},
        label="Backup jobs",
    )

    fieldsets: Any = (
        FieldSet(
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
            "backup_jobs",
            name="Guest",
        ),
        FieldSet("swap", "unprivileged", "features", "ostemplate", name="Container (LXC)"),
        FieldSet(
            "template",
            "image",
            "iso",
            "bios",
            "cpu_type",
            "sockets",
            "numa",
            "agent",
            "cloud_init",
            name="Virtual machine (KVM)",
        ),
        FieldSet("cpu_units", "balloon", "memory_shares", name="Scheduling priority"),
        FieldSet(
            "bao_secret_path",
            "has_admin_password",
            "has_admin_token",
            "has_db_password",
            "has_secret_key",
            name="Credentials (references only)",
        ),
        FieldSet("sandbox_of", "description_template", name="Provenance"),
    )

    class Meta:
        model = GuestProfile
        fields: tuple[str, ...] = (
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
            "has_admin_password",
            "has_admin_token",
            "has_db_password",
            "has_secret_key",
            "sandbox_of",
            "description_template",
            "tags",
        )

    def clean(self) -> dict[str, Any]:
        super().clean()
        data = self.cleaned_data
        node = data.get("node")
        exclusions = self.instance.backup_exclusions.all() if self.instance.pk is not None else ()
        errors = guest_backup_errors(
            node.pk if node is not None else None, data.get("vmid"), data.get("backup_jobs") or (), exclusions
        )
        for field, message in errors.items():
            self.add_error(field, message)
        return data


class GuestProfileFilterForm(NetBoxModelFilterSetForm):
    model = GuestProfile
    virtual_machine_id: DynamicModelMultipleChoiceField = DynamicModelMultipleChoiceField(
        queryset=VirtualMachine.objects.all(), required=False, label="Virtual machine"
    )
    node_id: DynamicModelMultipleChoiceField = DynamicModelMultipleChoiceField(
        queryset=Device.objects.all(), required=False, label="PVE node"
    )
    backup_job_id: DynamicModelMultipleChoiceField = DynamicModelMultipleChoiceField(
        queryset=BackupJob.objects.all(), required=False, label="Backup job"
    )
    guest_type: forms.MultipleChoiceField = forms.MultipleChoiceField(choices=GuestTypeChoices, required=False)
    bios: forms.MultipleChoiceField = forms.MultipleChoiceField(choices=PveBiosChoices, required=False)
    onboot: forms.NullBooleanField = forms.NullBooleanField(required=False)
    protection: forms.NullBooleanField = forms.NullBooleanField(required=False)
    manage_journald: forms.NullBooleanField = forms.NullBooleanField(required=False)
    unprivileged: forms.NullBooleanField = forms.NullBooleanField(required=False)
    tag: TagFilterField = TagFilterField(GuestProfile)


class BackupJobForm(NetBoxModelForm):
    node: DynamicModelChoiceField = DynamicModelChoiceField(queryset=Device.objects.all())
    excluded_guests: DynamicModelMultipleChoiceField = DynamicModelMultipleChoiceField(
        queryset=GuestProfile.objects.all(),
        required=False,
        query_params={"node_id": "$node"},
        label="Excluded guests",
    )

    fieldsets: Any = (
        FieldSet(
            "node",
            "job_id",
            "storage",
            "dumpdir",
            "schedule",
            "mode",
            "enabled",
            "run_on_node_only",
            "comment",
            "description",
            name="Backup job",
        ),
        FieldSet("selection", "pool", "excluded_guests", "excluded_vmids", name="Guests"),
        FieldSet(
            "notes_template",
            "repeat_missed",
            "notification_mode",
            "mailto",
            "mailnotification",
            "pbs_change_detection_mode",
            "protected",
            name="Options",
        ),
        FieldSet(
            "remove",
            "prune_keep_all",
            "prune_keep_last",
            "prune_keep_hourly",
            "prune_keep_daily",
            "prune_keep_weekly",
            "prune_keep_monthly",
            "prune_keep_yearly",
            name="Retention",
        ),
        FieldSet(
            "compress",
            "zstd",
            "pigz",
            "bwlimit",
            "ionice",
            "lockwait",
            "stopwait",
            "tmpdir",
            "stdexcludes",
            "exclude_paths",
            "script",
            name="How vzdump runs",
        ),
        FieldSet(
            "fleecing_enabled",
            "fleecing_storage",
            "performance_max_workers",
            "performance_pbs_entries_max",
            name="Fleecing and performance",
        ),
    )

    class Meta:
        model = BackupJob
        fields: tuple[str, ...] = (
            "node",
            "job_id",
            "storage",
            "dumpdir",
            "schedule",
            "mode",
            "enabled",
            "run_on_node_only",
            "comment",
            "selection",
            "pool",
            "excluded_guests",
            "excluded_vmids",
            "notes_template",
            "repeat_missed",
            "notification_mode",
            "mailto",
            "mailnotification",
            "pbs_change_detection_mode",
            "protected",
            "remove",
            "prune_keep_all",
            "prune_keep_last",
            "prune_keep_hourly",
            "prune_keep_daily",
            "prune_keep_weekly",
            "prune_keep_monthly",
            "prune_keep_yearly",
            "compress",
            "zstd",
            "pigz",
            "bwlimit",
            "ionice",
            "lockwait",
            "stopwait",
            "tmpdir",
            "stdexcludes",
            "exclude_paths",
            "script",
            "fleecing_enabled",
            "fleecing_storage",
            "performance_max_workers",
            "performance_pbs_entries_max",
            "description",
            "tags",
        )

    def clean(self) -> dict[str, Any]:
        super().clean()
        data = self.cleaned_data
        node = data.get("node")
        excluded = data.get("excluded_guests") or ()
        if node is not None:
            error = job_exclusion_error(node.pk, data.get("selection") or BackupSelectionChoices.VMID, excluded)
            if error is not None:
                self.add_error("excluded_guests", error)
        return data


class BackupJobFilterForm(NetBoxModelFilterSetForm):
    model = BackupJob
    node_id: DynamicModelMultipleChoiceField = DynamicModelMultipleChoiceField(
        queryset=Device.objects.all(), required=False, label="PVE node"
    )
    mode: forms.MultipleChoiceField = forms.MultipleChoiceField(choices=BackupModeChoices, required=False)
    selection: forms.MultipleChoiceField = forms.MultipleChoiceField(choices=BackupSelectionChoices, required=False)
    enabled: forms.NullBooleanField = forms.NullBooleanField(required=False)
    tag: TagFilterField = TagFilterField(BackupJob)


class PveStorageForm(NetBoxModelForm):
    node: DynamicModelChoiceField = DynamicModelChoiceField(queryset=Device.objects.all())
    server: DynamicModelChoiceField = DynamicModelChoiceField(queryset=IPAddress.objects.all())

    fieldsets: Any = (
        FieldSet("node", "storage_id", "type", "content", "enabled", "description", name="Storage"),
        FieldSet("server", "port", "datastore", "username", "bao_secret_path", "fingerprint", name="Server"),
    )

    class Meta:
        model = PveStorage
        fields: tuple[str, ...] = (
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
        )


class PveStorageFilterForm(NetBoxModelFilterSetForm):
    model = PveStorage
    node_id: DynamicModelMultipleChoiceField = DynamicModelMultipleChoiceField(
        queryset=Device.objects.all(), required=False, label="PVE node"
    )
    type: forms.MultipleChoiceField = forms.MultipleChoiceField(choices=PveStorageTypeChoices, required=False)
    enabled: forms.NullBooleanField = forms.NullBooleanField(required=False)
    tag: TagFilterField = TagFilterField(PveStorage)


class GuestInterfaceConfigForm(NetBoxModelForm):
    interface: DynamicModelChoiceField = DynamicModelChoiceField(queryset=VMInterface.objects.all())

    fieldsets: Any = (FieldSet("interface", "bridge", "gateway", name="Guest NIC"),)

    class Meta:
        model = GuestInterfaceConfig
        fields: tuple[str, ...] = ("interface", "bridge", "gateway", "tags")


class GuestInterfaceConfigFilterForm(NetBoxModelFilterSetForm):
    model = GuestInterfaceConfig
    virtual_machine_id: DynamicModelMultipleChoiceField = DynamicModelMultipleChoiceField(
        queryset=VirtualMachine.objects.all(), required=False, label="Virtual machine"
    )
    tag: TagFilterField = TagFilterField(GuestInterfaceConfig)


def _guest_filter() -> DynamicModelMultipleChoiceField:
    return DynamicModelMultipleChoiceField(queryset=VirtualMachine.objects.all(), required=False, label=_("Guest"))


def _tenant_filter() -> DynamicModelMultipleChoiceField:
    return DynamicModelMultipleChoiceField(queryset=Tenant.objects.all(), required=False, label=_("Tenant"))


class GuestNodeMoveForm(NetBoxModelForm):
    virtual_machine: DynamicModelChoiceField = DynamicModelChoiceField(
        queryset=VirtualMachine.objects.all(), label=_("Guest")
    )
    source_node: DynamicModelChoiceField = DynamicModelChoiceField(queryset=Device.objects.all())

    class Meta:
        model = GuestNodeMove
        fields: tuple[str, ...] = (
            "virtual_machine",
            "source_node",
            "pbs_storage",
            "allow_isolated_bridge",
            "landed",
            "description",
            "tags",
        )


class GuestNodeMoveFilterForm(NetBoxModelFilterSetForm):
    model = GuestNodeMove
    virtual_machine_id: DynamicModelMultipleChoiceField = _guest_filter()
    tenant_id: DynamicModelMultipleChoiceField = _tenant_filter()
    landed: forms.NullBooleanField = forms.NullBooleanField(required=False)
    tag: TagFilterField = TagFilterField(GuestNodeMove)


class GuestRollbackBackupForm(NetBoxModelForm):
    virtual_machine: DynamicModelChoiceField = DynamicModelChoiceField(
        queryset=VirtualMachine.objects.all(), label=_("Guest")
    )
    node: DynamicModelChoiceField = DynamicModelChoiceField(queryset=Device.objects.all(), required=False)

    class Meta:
        model = GuestRollbackBackup
        fields: tuple[str, ...] = ("label", "virtual_machine", "storage", "node", "notes", "tags")


class GuestRollbackBackupFilterForm(NetBoxModelFilterSetForm):
    model = GuestRollbackBackup
    virtual_machine_id: DynamicModelMultipleChoiceField = _guest_filter()
    tenant_id: DynamicModelMultipleChoiceField = _tenant_filter()
    tag: TagFilterField = TagFilterField(GuestRollbackBackup)


class GuestVolumeMoveForm(NetBoxModelForm):
    virtual_machine: DynamicModelChoiceField = DynamicModelChoiceField(
        queryset=VirtualMachine.objects.all(), label=_("Guest")
    )

    class Meta:
        model = GuestVolumeMove
        fields: tuple[str, ...] = ("virtual_machine", "volume", "target_storage", "description", "tags")


class GuestVolumeMoveFilterForm(NetBoxModelFilterSetForm):
    model = GuestVolumeMove
    virtual_machine_id: DynamicModelMultipleChoiceField = _guest_filter()
    tenant_id: DynamicModelMultipleChoiceField = _tenant_filter()
    tag: TagFilterField = TagFilterField(GuestVolumeMove)
