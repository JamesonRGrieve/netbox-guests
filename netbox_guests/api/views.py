# SPDX-License-Identifier: AGPL-3.0-or-later
from __future__ import annotations

from typing import TYPE_CHECKING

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

if TYPE_CHECKING:
    from rest_framework.serializers import BaseSerializer
    from utilities.querysets import RestrictedQuerySet


class GuestMountViewSet(NetBoxModelViewSet):
    queryset: RestrictedQuerySet[GuestMount, GuestMount] = GuestMount.objects.prefetch_related(
        "virtual_machine", "tags"
    )
    serializer_class: type[BaseSerializer] | None = GuestMountSerializer
    filterset_class = filtersets.GuestMountFilterSet


class GuestDeviceViewSet(NetBoxModelViewSet):
    queryset: RestrictedQuerySet[GuestDevice, GuestDevice] = GuestDevice.objects.prefetch_related(
        "virtual_machine", "tags"
    )
    serializer_class: type[BaseSerializer] | None = GuestDeviceSerializer
    filterset_class = filtersets.GuestDeviceFilterSet


class GuestProfileViewSet(NetBoxModelViewSet):
    queryset: RestrictedQuerySet[GuestProfile, GuestProfile] = GuestProfile.objects.prefetch_related(
        "virtual_machine", "node", "sandbox_of", "backup_jobs__node", "tags"
    )
    serializer_class: type[BaseSerializer] | None = GuestProfileSerializer
    filterset_class = filtersets.GuestProfileFilterSet


class BackupJobViewSet(NetBoxModelViewSet):
    queryset: RestrictedQuerySet[BackupJob, BackupJob] = BackupJob.objects.prefetch_related(
        "node", "guests", "excluded_guests", "tags"
    )
    serializer_class: type[BaseSerializer] | None = BackupJobSerializer
    filterset_class = filtersets.BackupJobFilterSet


class PveStorageViewSet(NetBoxModelViewSet):
    queryset: RestrictedQuerySet[PveStorage, PveStorage] = PveStorage.objects.prefetch_related("node", "server", "tags")
    serializer_class: type[BaseSerializer] | None = PveStorageSerializer
    filterset_class = filtersets.PveStorageFilterSet


class GuestInterfaceConfigViewSet(NetBoxModelViewSet):
    queryset: RestrictedQuerySet[GuestInterfaceConfig, GuestInterfaceConfig] = (
        GuestInterfaceConfig.objects.prefetch_related("interface", "tags")
    )
    serializer_class: type[BaseSerializer] | None = GuestInterfaceConfigSerializer
    filterset_class = filtersets.GuestInterfaceConfigFilterSet
