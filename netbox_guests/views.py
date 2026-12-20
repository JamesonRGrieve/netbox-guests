# SPDX-License-Identifier: AGPL-3.0-or-later
from __future__ import annotations

from typing import Any

from netbox.views import generic

from . import filtersets, forms, models, tables
from .detail import GenericDetailView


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


class BackupJobView(GenericDetailView):
    queryset: Any = models.BackupJob.objects.all()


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
