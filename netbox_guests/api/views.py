# SPDX-License-Identifier: AGPL-3.0-or-later
from netbox.api.viewsets import NetBoxModelViewSet

from .. import filtersets
from ..models import (
    BackupJob,
    GuestDevice,
    GuestInterfaceConfig,
    GuestMount,
    GuestProfile,
    PveStorage,
)
from .serializers import (
    BackupJobSerializer,
    GuestDeviceSerializer,
    GuestInterfaceConfigSerializer,
    GuestMountSerializer,
    GuestProfileSerializer,
    PveStorageSerializer,
)


class GuestMountViewSet(NetBoxModelViewSet):
    queryset = GuestMount.objects.prefetch_related("virtual_machine", "tags")
    serializer_class = GuestMountSerializer
    filterset_class = filtersets.GuestMountFilterSet


class GuestDeviceViewSet(NetBoxModelViewSet):
    queryset = GuestDevice.objects.prefetch_related("virtual_machine", "tags")
    serializer_class = GuestDeviceSerializer
    filterset_class = filtersets.GuestDeviceFilterSet


class GuestProfileViewSet(NetBoxModelViewSet):
    queryset = GuestProfile.objects.prefetch_related("virtual_machine", "node", "sandbox_of", "backup_job", "tags")
    serializer_class = GuestProfileSerializer
    filterset_class = filtersets.GuestProfileFilterSet


class BackupJobViewSet(NetBoxModelViewSet):
    queryset = BackupJob.objects.prefetch_related("node", "guests", "tags")
    serializer_class = BackupJobSerializer
    filterset_class = filtersets.BackupJobFilterSet


class PveStorageViewSet(NetBoxModelViewSet):
    queryset = PveStorage.objects.prefetch_related("node", "server", "tags")
    serializer_class = PveStorageSerializer
    filterset_class = filtersets.PveStorageFilterSet


class GuestInterfaceConfigViewSet(NetBoxModelViewSet):
    queryset = GuestInterfaceConfig.objects.prefetch_related("interface", "tags")
    serializer_class = GuestInterfaceConfigSerializer
    filterset_class = filtersets.GuestInterfaceConfigFilterSet
