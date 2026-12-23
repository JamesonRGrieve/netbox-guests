# SPDX-License-Identifier: AGPL-3.0-or-later
from netbox.api.routers import NetBoxRouter

from . import views

app_name = "netbox_guests"

router: NetBoxRouter = NetBoxRouter()
router.register("mounts", views.GuestMountViewSet)
router.register("devices", views.GuestDeviceViewSet)
router.register("profiles", views.GuestProfileViewSet)
router.register("interface-configs", views.GuestInterfaceConfigViewSet)
router.register("backup-jobs", views.BackupJobViewSet)
router.register("storages", views.PveStorageViewSet)
router.register("node-moves", views.GuestNodeMoveViewSet)
router.register("rollback-backups", views.GuestRollbackBackupViewSet)
router.register("volume-moves", views.GuestVolumeMoveViewSet)

urlpatterns = router.urls
