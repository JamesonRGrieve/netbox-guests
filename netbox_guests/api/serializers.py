# SPDX-License-Identifier: AGPL-3.0-or-later
from __future__ import annotations

from typing import Any

from dcim.api.serializers import DeviceSerializer
from ipam.api.serializers import IPAddressSerializer
from netbox.api.fields import SerializedPKRelatedField
from netbox.api.serializers import NetBoxModelSerializer
from rest_framework import serializers
from virtualization.api.serializers import (
    VirtualMachineSerializer,
    VMInterfaceSerializer,
)

from ..choices import BackupSelectionChoices
from ..models import (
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


def _detail_url(model_name: str) -> serializers.RelatedField | serializers.ManyRelatedField:
    """The plugin's REST detail URL field for one of its models."""
    return serializers.HyperlinkedIdentityField(view_name=f"plugins-api:netbox_guests-api:{model_name}-detail")


class GuestMountSerializer(NetBoxModelSerializer):
    url: Any = _detail_url("guestmount")
    virtual_machine: VirtualMachineSerializer = VirtualMachineSerializer(nested=True)

    class Meta:
        model = GuestMount
        fields: tuple[str, ...] = (
            "id",
            "url",
            "display",
            "virtual_machine",
            "mp",
            "volume",
            "path",
            "read_only",
            "backup",
            "size_gib",
            "moved_from_path",
            "tags",
            "custom_fields",
            "created",
            "last_updated",
        )
        brief_fields: tuple[str, ...] = ("id", "url", "display", "virtual_machine", "mp", "path")


class GuestDeviceSerializer(NetBoxModelSerializer):
    url: Any = _detail_url("guestdevice")
    virtual_machine: VirtualMachineSerializer = VirtualMachineSerializer(nested=True)

    class Meta:
        model = GuestDevice
        fields: tuple[str, ...] = (
            "id",
            "url",
            "display",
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
            "custom_fields",
            "created",
            "last_updated",
        )
        brief_fields: tuple[str, ...] = ("id", "url", "display", "virtual_machine", "kind", "selector", "index")


class BackupJobSerializer(NetBoxModelSerializer):
    url: Any = _detail_url("backupjob")
    node: DeviceSerializer = DeviceSerializer(nested=True)
    vmids: serializers.Field[Any, Any, Any, Any] = serializers.ListField(
        child=serializers.IntegerField(),
        read_only=True,
        help_text="Derived: the VMIDs of the guest profiles linked to this job, ascending. Empty unless "
        "the selection is vmid.",
    )
    exclude: serializers.Field[Any, Any, Any, Any] = serializers.ListField(
        child=serializers.IntegerField(),
        read_only=True,
        help_text="Derived: the VMIDs of the excluded guest profiles and excluded_vmids, ascending and unique. "
        "Empty unless the selection is all.",
    )
    # Plain IDs: a nested GuestProfileSerializer here would make the two serializers refer to each other.
    excluded_guests: Any = serializers.PrimaryKeyRelatedField(
        queryset=GuestProfile.objects.all(), many=True, required=False
    )

    class Meta:
        model = BackupJob
        fields: tuple[str, ...] = (
            "id",
            "url",
            "display",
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
            "excluded_guests",
            "excluded_vmids",
            "vmids",
            "exclude",
            "dumpdir",
            "tmpdir",
            "run_on_node_only",
            "comment",
            "compress",
            "zstd",
            "pigz",
            "bwlimit",
            "ionice",
            "lockwait",
            "stopwait",
            "stdexcludes",
            "exclude_paths",
            "remove",
            "protected",
            "prune_keep_all",
            "prune_keep_last",
            "prune_keep_hourly",
            "prune_keep_daily",
            "prune_keep_weekly",
            "prune_keep_monthly",
            "prune_keep_yearly",
            "fleecing_enabled",
            "fleecing_storage",
            "performance_max_workers",
            "performance_pbs_entries_max",
            "mailto",
            "mailnotification",
            "script",
            "description",
            "tags",
            "custom_fields",
            "created",
            "last_updated",
        )
        brief_fields: tuple[str, ...] = ("id", "url", "display", "node", "job_id")

    def validate(self, data: dict[str, Any]) -> dict[str, Any]:
        data = super().validate(data)
        instance: BackupJob | None = self.instance
        node = data.get("node", instance.node if instance is not None else None)
        selection = data.get("selection", instance.selection if instance is not None else BackupSelectionChoices.VMID)
        if "excluded_guests" in data and node is not None:
            error = job_exclusion_error(node.pk, selection, data["excluded_guests"])
            if error is not None:
                raise serializers.ValidationError({"excluded_guests": error})
        return data


class PveStorageSerializer(NetBoxModelSerializer):
    url: Any = _detail_url("pvestorage")
    node: DeviceSerializer = DeviceSerializer(nested=True)
    server: IPAddressSerializer = IPAddressSerializer(nested=True)

    class Meta:
        model = PveStorage
        fields: tuple[str, ...] = (
            "id",
            "url",
            "display",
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
            "custom_fields",
            "created",
            "last_updated",
        )
        brief_fields: tuple[str, ...] = ("id", "url", "display", "node", "storage_id")


class GuestProfileSerializer(NetBoxModelSerializer):
    url: Any = _detail_url("guestprofile")
    virtual_machine: VirtualMachineSerializer = VirtualMachineSerializer(nested=True)
    node: DeviceSerializer = DeviceSerializer(nested=True, required=False, allow_null=True)
    sandbox_of: VirtualMachineSerializer = VirtualMachineSerializer(nested=True, required=False, allow_null=True)
    backup_jobs: Any = SerializedPKRelatedField(
        queryset=BackupJob.objects.all(), serializer=BackupJobSerializer, nested=True, required=False, many=True
    )

    class Meta:
        model = GuestProfile
        fields: tuple[str, ...] = (
            "id",
            "url",
            "display",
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
            "description_template",
            "bao_secret_path",
            "has_admin_password",
            "has_admin_token",
            "has_db_password",
            "has_secret_key",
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
            "tags",
            "custom_fields",
            "created",
            "last_updated",
        )
        brief_fields: tuple[str, ...] = ("id", "url", "display", "virtual_machine", "guest_type", "vmid")

    def validate(self, data: dict[str, Any]) -> dict[str, Any]:
        data = super().validate(data)
        instance: GuestProfile | None = self.instance
        node = data.get("node", instance.node if instance is not None else None)
        vmid = data.get("vmid", instance.vmid if instance is not None else None)
        current_jobs = instance.backup_jobs.all() if instance is not None else ()
        exclusions = instance.backup_exclusions.all() if instance is not None else ()
        errors = guest_backup_errors(
            node.pk if node is not None else None, vmid, data.get("backup_jobs", current_jobs), exclusions
        )
        if errors:
            raise serializers.ValidationError(errors)
        return data


class GuestInterfaceConfigSerializer(NetBoxModelSerializer):
    url: Any = _detail_url("guestinterfaceconfig")
    interface: VMInterfaceSerializer = VMInterfaceSerializer(nested=True)

    class Meta:
        model = GuestInterfaceConfig
        fields: tuple[str, ...] = (
            "id",
            "url",
            "display",
            "interface",
            "bridge",
            "gateway",
            "tags",
            "custom_fields",
            "created",
            "last_updated",
        )
        brief_fields: tuple[str, ...] = ("id", "url", "display", "interface", "bridge", "gateway")


class _GuestOperationSerializer(NetBoxModelSerializer):
    """The guest as the pipeline needs it: its id and name (nested) and its VMID, from the guest's profile."""

    virtual_machine: VirtualMachineSerializer = VirtualMachineSerializer(nested=True)
    vmid: serializers.Field[Any, Any, Any, Any] = serializers.IntegerField(
        source="virtual_machine.guest_profile.vmid",
        read_only=True,
        allow_null=True,
        help_text="The guest's VMID, from its guest profile.",
    )


_OPERATION_TAIL: tuple[str, ...] = ("tags", "custom_fields", "created", "last_updated")


class GuestNodeMoveSerializer(_GuestOperationSerializer):
    url: Any = _detail_url("guestnodemove")
    source_node: DeviceSerializer = DeviceSerializer(nested=True)

    class Meta:
        model = GuestNodeMove
        fields: tuple[str, ...] = (
            "id",
            "url",
            "display",
            "virtual_machine",
            "vmid",
            "source_node",
            "pbs_storage",
            "allow_isolated_bridge",
            "landed",
            "description",
            *_OPERATION_TAIL,
        )
        brief_fields: tuple[str, ...] = ("id", "url", "display", "virtual_machine", "vmid", "landed")


class GuestRollbackBackupSerializer(_GuestOperationSerializer):
    url: Any = _detail_url("guestrollbackbackup")
    node: DeviceSerializer = DeviceSerializer(nested=True, required=False, allow_null=True)

    class Meta:
        model = GuestRollbackBackup
        fields: tuple[str, ...] = (
            "id",
            "url",
            "display",
            "label",
            "virtual_machine",
            "vmid",
            "storage",
            "node",
            "notes",
            *_OPERATION_TAIL,
        )
        brief_fields: tuple[str, ...] = ("id", "url", "display", "label", "virtual_machine", "vmid")


class GuestVolumeMoveSerializer(_GuestOperationSerializer):
    url: Any = _detail_url("guestvolumemove")
    guest_type: serializers.Field[Any, Any, Any, Any] = serializers.CharField(
        source="virtual_machine.guest_profile.guest_type",
        read_only=True,
        allow_null=True,
        help_text="container or vm, from the guest's profile.",
    )

    class Meta:
        model = GuestVolumeMove
        fields: tuple[str, ...] = (
            "id",
            "url",
            "display",
            "virtual_machine",
            "vmid",
            "guest_type",
            "volume",
            "target_storage",
            "description",
            *_OPERATION_TAIL,
        )
        brief_fields: tuple[str, ...] = ("id", "url", "display", "virtual_machine", "vmid", "volume")
