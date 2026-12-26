# SPDX-License-Identifier: AGPL-3.0-or-later
from __future__ import annotations

from typing import Any, cast

from django.db.models import Model, QuerySet
from django.http import HttpRequest
from django.utils.translation import gettext_lazy as _
from netbox.views import generic

from . import filtersets, forms, models, tables
from .choices import BackupSelectionChoices
from .detail import GenericDetailView, field_label


class GuestMountView(GenericDetailView):
    queryset: Any = models.GuestMount.objects.all()


class GuestMountListView(generic.ObjectListView):
    queryset: Any = models.GuestMount.objects.all()
    table = tables.GuestMountTable
    filterset = filtersets.GuestMountFilterSet
    filterset_form = forms.GuestMountFilterForm


class GuestMountEditView(generic.ObjectEditView):
    queryset: Any = models.GuestMount.objects.all()
    form = forms.GuestMountForm


class GuestMountDeleteView(generic.ObjectDeleteView):
    queryset: Any = models.GuestMount.objects.all()


class GuestMountBulkDeleteView(generic.BulkDeleteView):
    queryset: Any = models.GuestMount.objects.all()
    table = tables.GuestMountTable


class GuestDeviceView(GenericDetailView):
    queryset: Any = models.GuestDevice.objects.all()


class GuestDeviceListView(generic.ObjectListView):
    queryset: Any = models.GuestDevice.objects.all()
    table = tables.GuestDeviceTable
    filterset = filtersets.GuestDeviceFilterSet
    filterset_form = forms.GuestDeviceFilterForm


class GuestDeviceEditView(generic.ObjectEditView):
    queryset: Any = models.GuestDevice.objects.all()
    form = forms.GuestDeviceForm


class GuestDeviceDeleteView(generic.ObjectDeleteView):
    queryset: Any = models.GuestDevice.objects.all()


class GuestDeviceBulkDeleteView(generic.BulkDeleteView):
    queryset: Any = models.GuestDevice.objects.all()
    table = tables.GuestDeviceTable


class GuestProfileView(GenericDetailView):
    queryset: Any = models.GuestProfile.objects.all()


class GuestProfileListView(generic.ObjectListView):
    queryset: Any = models.GuestProfile.objects.all()
    table = tables.GuestProfileTable
    filterset = filtersets.GuestProfileFilterSet
    filterset_form = forms.GuestProfileFilterForm


class GuestProfileEditView(generic.ObjectEditView):
    queryset: Any = models.GuestProfile.objects.all()
    form = forms.GuestProfileForm


class GuestProfileDeleteView(generic.ObjectDeleteView):
    queryset: Any = models.GuestProfile.objects.all()


class GuestProfileBulkDeleteView(generic.BulkDeleteView):
    queryset: Any = models.GuestProfile.objects.all()
    table = tables.GuestProfileTable


# What a backup job's page groups its fields under, in page order: the first two sections go in the
# left column, the rest in the right. The flag marks optional vzdump settings: only those the job
# sets are shown, since an unset one falls to PVE's default.
BACKUP_JOB_SECTIONS: tuple[tuple[object, tuple[str, ...], bool], ...] = (
    (
        _("Job"),
        ("node", "job_id", "enabled", "schedule", "repeat_missed", "storage", "mode", "comment", "description"),
        False,
    ),
    (_("Which guests"), ("selection", "pool", "run_on_node_only"), False),
    (
        _("Retention"),
        (
            "remove",
            "protected",
            "prune_keep_all",
            "prune_keep_last",
            "prune_keep_hourly",
            "prune_keep_daily",
            "prune_keep_weekly",
            "prune_keep_monthly",
            "prune_keep_yearly",
        ),
        True,
    ),
    (_("Notification"), ("notification_mode", "mailto", "mailnotification", "notes_template"), True),
    (
        _("Output and tuning"),
        (
            "dumpdir",
            "tmpdir",
            "compress",
            "zstd",
            "pigz",
            "bwlimit",
            "ionice",
            "lockwait",
            "stopwait",
            "stdexcludes",
            "exclude_paths",
            "fleecing_enabled",
            "fleecing_storage",
            "performance_max_workers",
            "performance_pbs_entries_max",
            "pbs_change_detection_mode",
            "script",
        ),
        True,
    ),
)


def backup_job_guests(job: models.BackupJob, user: Any) -> tuple[QuerySet[Any], QuerySet[Any]]:
    """The guest profiles ``job`` backs up and those it leaves out, limited to what ``user`` may see.

    A job lists its guests, backs up every guest on its node but the excluded ones, or backs up one
    PVE pool on its node.
    """
    profiles = models.GuestProfile.objects.restrict(user, "view").select_related("virtual_machine")
    excluded = profiles.filter(backup_exclusions=job)
    if job.selection == BackupSelectionChoices.VMID:
        included = profiles.filter(backup_jobs=job)
    elif job.selection == BackupSelectionChoices.ALL:
        included = profiles.filter(node_id=job.node_id).exclude(backup_exclusions=job)
    else:
        included = profiles.filter(node_id=job.node_id, pool=job.pool)
    return included.order_by("vmid"), excluded.order_by("vmid")


class BackupJobView(GenericDetailView):
    queryset: Any = models.BackupJob.objects.all()

    def get_extra_context(self, request: HttpRequest, instance: Model) -> dict[str, object]:
        context = super().get_extra_context(request, instance)
        rows = cast("list[dict[str, object]]", context["detail_rows"])
        by_label = {row["label"]: row for row in rows}
        opts = models.BackupJob._meta
        sections: list[dict[str, object]] = []
        for title, names, only_set in BACKUP_JOB_SECTIONS:
            shown = [by_label[field_label(str(opts.get_field(name).verbose_name))] for name in names]
            if only_set:
                shown = [row for row in shown if row["value"] not in (None, "", [])]
            sections.append({"title": title, "rows": shown})
        job = cast("models.BackupJob", instance)
        included, excluded = backup_job_guests(job, request.user)
        context.update(
            sections=sections,
            included_guests=included,
            excluded_guests=excluded,
            excluded_count=len(excluded) + len(job.excluded_vmids),
        )
        return context


class BackupJobListView(generic.ObjectListView):
    queryset: Any = models.BackupJob.objects.all()
    table = tables.BackupJobTable
    filterset = filtersets.BackupJobFilterSet
    filterset_form = forms.BackupJobFilterForm


class BackupJobEditView(generic.ObjectEditView):
    queryset: Any = models.BackupJob.objects.all()
    form = forms.BackupJobForm


class BackupJobDeleteView(generic.ObjectDeleteView):
    queryset: Any = models.BackupJob.objects.all()


class BackupJobBulkDeleteView(generic.BulkDeleteView):
    queryset: Any = models.BackupJob.objects.all()
    table = tables.BackupJobTable


class PveStorageView(GenericDetailView):
    queryset: Any = models.PveStorage.objects.all()


class PveStorageListView(generic.ObjectListView):
    queryset: Any = models.PveStorage.objects.all()
    table = tables.PveStorageTable
    filterset = filtersets.PveStorageFilterSet
    filterset_form = forms.PveStorageFilterForm


class PveStorageEditView(generic.ObjectEditView):
    queryset: Any = models.PveStorage.objects.all()
    form = forms.PveStorageForm


class PveStorageDeleteView(generic.ObjectDeleteView):
    queryset: Any = models.PveStorage.objects.all()


class PveStorageBulkDeleteView(generic.BulkDeleteView):
    queryset: Any = models.PveStorage.objects.all()
    table = tables.PveStorageTable


class GuestNodeMoveView(GenericDetailView):
    queryset: Any = models.GuestNodeMove.objects.all()


class GuestNodeMoveListView(generic.ObjectListView):
    queryset: Any = models.GuestNodeMove.objects.all()
    table = tables.GuestNodeMoveTable
    filterset = filtersets.GuestNodeMoveFilterSet
    filterset_form = forms.GuestNodeMoveFilterForm


class GuestNodeMoveEditView(generic.ObjectEditView):
    queryset: Any = models.GuestNodeMove.objects.all()
    form = forms.GuestNodeMoveForm


class GuestNodeMoveDeleteView(generic.ObjectDeleteView):
    queryset: Any = models.GuestNodeMove.objects.all()


class GuestNodeMoveBulkDeleteView(generic.BulkDeleteView):
    queryset: Any = models.GuestNodeMove.objects.all()
    table = tables.GuestNodeMoveTable


class GuestRollbackBackupView(GenericDetailView):
    queryset: Any = models.GuestRollbackBackup.objects.all()


class GuestRollbackBackupListView(generic.ObjectListView):
    queryset: Any = models.GuestRollbackBackup.objects.all()
    table = tables.GuestRollbackBackupTable
    filterset = filtersets.GuestRollbackBackupFilterSet
    filterset_form = forms.GuestRollbackBackupFilterForm


class GuestRollbackBackupEditView(generic.ObjectEditView):
    queryset: Any = models.GuestRollbackBackup.objects.all()
    form = forms.GuestRollbackBackupForm


class GuestRollbackBackupDeleteView(generic.ObjectDeleteView):
    queryset: Any = models.GuestRollbackBackup.objects.all()


class GuestRollbackBackupBulkDeleteView(generic.BulkDeleteView):
    queryset: Any = models.GuestRollbackBackup.objects.all()
    table = tables.GuestRollbackBackupTable


class GuestVolumeMoveView(GenericDetailView):
    queryset: Any = models.GuestVolumeMove.objects.all()


class GuestVolumeMoveListView(generic.ObjectListView):
    queryset: Any = models.GuestVolumeMove.objects.all()
    table = tables.GuestVolumeMoveTable
    filterset = filtersets.GuestVolumeMoveFilterSet
    filterset_form = forms.GuestVolumeMoveFilterForm


class GuestVolumeMoveEditView(generic.ObjectEditView):
    queryset: Any = models.GuestVolumeMove.objects.all()
    form = forms.GuestVolumeMoveForm


class GuestVolumeMoveDeleteView(generic.ObjectDeleteView):
    queryset: Any = models.GuestVolumeMove.objects.all()


class GuestVolumeMoveBulkDeleteView(generic.BulkDeleteView):
    queryset: Any = models.GuestVolumeMove.objects.all()
    table = tables.GuestVolumeMoveTable


class GuestInterfaceConfigView(GenericDetailView):
    queryset: Any = models.GuestInterfaceConfig.objects.all()


class GuestInterfaceConfigListView(generic.ObjectListView):
    queryset: Any = models.GuestInterfaceConfig.objects.all()
    table = tables.GuestInterfaceConfigTable
    filterset = filtersets.GuestInterfaceConfigFilterSet
    filterset_form = forms.GuestInterfaceConfigFilterForm


class GuestInterfaceConfigEditView(generic.ObjectEditView):
    queryset: Any = models.GuestInterfaceConfig.objects.all()
    form = forms.GuestInterfaceConfigForm


class GuestInterfaceConfigDeleteView(generic.ObjectDeleteView):
    queryset: Any = models.GuestInterfaceConfig.objects.all()


class GuestInterfaceConfigBulkDeleteView(generic.BulkDeleteView):
    queryset: Any = models.GuestInterfaceConfig.objects.all()
    table = tables.GuestInterfaceConfigTable
