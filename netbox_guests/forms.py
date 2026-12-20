# SPDX-License-Identifier: AGPL-3.0-or-later
from __future__ import annotations

from typing import Any

from dcim.models import Device
from django import forms
from ipam.models import IPAddress
from netbox.forms import NetBoxModelFilterSetForm, NetBoxModelForm
from utilities.forms.fields import (
    DynamicModelChoiceField,
    DynamicModelMultipleChoiceField,
    TagFilterField,
)
from utilities.forms.rendering import FieldSet
from virtualization.models import VirtualMachine, VMInterface

from .choices import (
    BackupModeChoices,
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
    GuestProfile,
    PveStorage,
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
    backup_job: DynamicModelChoiceField = DynamicModelChoiceField(
        queryset=BackupJob.objects.all(), required=False, query_params={"node_id": "$node"}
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
            "backup_job",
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
            "backup_job",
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

    fieldsets: Any = (
        FieldSet("node", "job_id", "storage", "schedule", "mode", "enabled", "description", name="Backup job"),
        FieldSet("notes_template", "repeat_missed", "notification_mode", "pbs_change_detection_mode", name="Options"),
    )

    class Meta:
        model = BackupJob
        fields: tuple[str, ...] = (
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
            "description",
            "tags",
        )


class BackupJobFilterForm(NetBoxModelFilterSetForm):
    model = BackupJob
    node_id: DynamicModelMultipleChoiceField = DynamicModelMultipleChoiceField(
        queryset=Device.objects.all(), required=False, label="PVE node"
    )
    mode: forms.MultipleChoiceField = forms.MultipleChoiceField(choices=BackupModeChoices, required=False)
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
