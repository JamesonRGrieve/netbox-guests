# SPDX-License-Identifier: AGPL-3.0-or-later
from __future__ import annotations

from typing import Any

from dcim.api.serializers import DeviceSerializer
from ipam.api.serializers import IPAddressSerializer
from netbox.api.serializers import NetBoxModelSerializer
from rest_framework import serializers
from virtualization.api.serializers import (
    VirtualMachineSerializer,
    VMInterfaceSerializer,
)

from ..models import (
    BackupJob,
    GuestDevice,
    GuestInterfaceConfig,
    GuestMount,
    GuestProfile,
    PveStorage,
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
        help_text="Derived: the VMIDs of the guest profiles pointing at this job, ascending.",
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
            "vmids",
            "description",
            "tags",
            "custom_fields",
            "created",
            "last_updated",
        )
        brief_fields: tuple[str, ...] = ("id", "url", "display", "node", "job_id")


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
    backup_job: BackupJobSerializer = BackupJobSerializer(nested=True, required=False, allow_null=True)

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
            "backup_job",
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
