# SPDX-License-Identifier: AGPL-3.0-or-later
"""The guest layer is modeled on core ``virtualization.virtual-machine`` (LXC + KVM both), with
native ``VMInterface``/IPAM for the network intent and real plugin models for everything PVE
needs that core does not carry:

* :class:`GuestProfile` -- OneToOne per guest: guest kind, VMID, node, storage, boot behaviour,
  the LXC half, the KVM half, and OpenBao *references*. Supersedes the per-VM custom fields this
  plugin used to install, so ``node`` is a real FK, ``vmid`` has a real unique constraint, and
  mismatched intent fails validation instead of being silently dropped by PVE.
* :class:`GuestInterfaceConfig` -- OneToOne per NIC: bridge + explicit gateway, the only two
  per-interface facts with no native home.
* :class:`GuestMount` / :class:`GuestDevice` -- the repeating structures (``mpN``, ``devN``).
* :class:`BackupJob` -- a PVE scheduled vzdump job on one node, every key of
  ``/cluster/backup``. Its guest list is derived from the profiles linked to it
  (``GuestProfile.backup_jobs``) or from the profiles it excludes, never typed.
* :class:`PveStorage` -- a storage definition on one node (``/storage/<storage_id>``), today a
  Proxmox Backup Server datastore that backup jobs write to.

Secrets are never stored: only an OpenBao path and ``has_*`` existence flags.
"""

from __future__ import annotations

import re
from collections.abc import Iterable
from typing import TYPE_CHECKING, Any, ClassVar

from django.contrib.postgres.fields import ArrayField
from django.core.exceptions import ValidationError
from django.core.validators import MaxValueValidator, MinValueValidator, RegexValidator
from django.db import models
from django.db.models import ProtectedError
from django.db.models.signals import m2m_changed, pre_delete
from django.dispatch import receiver
from django.urls import reverse
from django.utils.functional import Promise
from django.utils.translation import gettext_lazy as _
from netbox.models import NetBoxModel

if TYPE_CHECKING:
    from django.db.models.manager import ManyToManyRelatedManager

from .choices import (
    BackupChangeDetectionModeChoices,
    BackupCompressChoices,
    BackupMailNotificationChoices,
    BackupModeChoices,
    BackupNotificationModeChoices,
    BackupSelectionChoices,
    DeviceKindChoices,
    GuestTypeChoices,
    LxcFeatureChoices,
    PveBiosChoices,
    PveStorageTypeChoices,
)

# A PBS certificate fingerprint as PVE takes it: SHA-256, 32 colon-separated hex octets.
PBS_FINGERPRINT_RE = r"^[0-9A-Fa-f]{2}(:[0-9A-Fa-f]{2}){31}$"


class GuestMount(NetBoxModel):
    """A Proxmox mount point (``mpN``) on a guest: an in-guest path backed by a PVE volume or a
    host directory. Repeating per guest, so it is a child row rather than a custom field. The
    host-side existence of the backing volume/dir is owned by Ansible/host bootstrap, not here."""

    virtual_machine: models.ForeignKey[Any] = models.ForeignKey(
        "virtualization.VirtualMachine", on_delete=models.CASCADE, related_name="guest_mounts"
    )
    mp: models.PositiveSmallIntegerField[int] = models.PositiveSmallIntegerField(
        help_text="Mount index N in the PVE mpN key."
    )
    volume: models.CharField[str] = models.CharField(
        max_length=255,
        help_text="PVE volume or host path (e.g. 'local-zfs:subvol-…' or '/host/dir').",
    )
    path: models.CharField[str] = models.CharField(max_length=255, help_text="In-guest mount path (the mp= target).")
    read_only: models.BooleanField[bool] = models.BooleanField(default=False, help_text="Mount read-only (ro=1).")
    backup: models.BooleanField[bool] = models.BooleanField(
        default=False, help_text="Include in vzdump backups (backup=1)."
    )
    size_gib: models.PositiveIntegerField[int | None] = models.PositiveIntegerField(
        null=True,
        blank=True,
        help_text=(
            "Size in GiB of a PVE storage volume the pipeline allocates once and then references by "
            "its volid (volume 'storage:subvol-<vmid>-disk-N'). Empty for a host bind path."
        ),
    )
    moved_from_path: models.CharField[str] = models.CharField(
        max_length=255,
        blank=True,
        default="",
        db_default="",
        help_text=(
            "The path this volume was first allocated and mounted at, when the guest's existing data was then "
            "moved onto it and the mount repathed to `path` on purpose. Empty: the mount was never repathed."
        ),
    )

    class Meta:
        ordering: ClassVar[list[str]] = ["virtual_machine", "mp"]
        verbose_name = "Guest Mount"
        constraints: tuple[models.UniqueConstraint, ...] = (
            models.UniqueConstraint(
                fields=["virtual_machine", "mp"],
                name="netbox_guests_guestmount_unique_vm_mp",
            ),
        )

    def __str__(self) -> str:
        return f"{self.virtual_machine}: mp{self.mp} → {self.path}"

    def get_absolute_url(self) -> str:
        return reverse("plugins:netbox_guests:guestmount", args=[self.pk])


class GuestDevice(NetBoxModel):
    """A host device passed through to a guest (PVE ``devN`` or the raw
    ``lxc.cgroup2.devices.allow`` + ``lxc.mount.entry`` pair). Repeating per guest, so it is a
    child row rather than a custom field — the sibling of :class:`GuestMount` for devices. This
    is the declared **intent**; the host-side existence of the device node (driver install, the
    ``/dev/nvidia*`` nodes, USB enumeration) is owned by host bootstrap, not here.

    A GPU service (ollama / vllm / comfyui) declares one row per ``/dev/nvidiaN`` plus the control
    nodes; a USB bridge (e.g. OctoPrint) declares the bus path or vendor:product device. The
    ``cgroup_allow`` / ``mount_entry`` fields carry the exact raw-LXC lines for the fallback path
    when a native ``devN`` param cannot express the passthrough."""

    virtual_machine: models.ForeignKey[Any] = models.ForeignKey(
        "virtualization.VirtualMachine", on_delete=models.CASCADE, related_name="devices"
    )
    kind: models.CharField[str] = models.CharField(
        max_length=16,
        choices=DeviceKindChoices,
        help_text="Device class: gpu / usb / tty / pci / other.",
    )
    selector: models.CharField[str] = models.CharField(
        max_length=255,
        help_text=(
            "Host device selector: PCI addr (0000:07:00.0), USB vendor:product (2341:0043) or "
            "bus path (1-1.2), or a /dev/… / /dev/disk/by-id/… path."
        ),
    )
    index: models.PositiveSmallIntegerField[int] = models.PositiveSmallIntegerField(
        default=0,
        help_text="Ordering index (dev0/dev1…); distinguishes multiple GPUs on one guest.",
    )
    cgroup_allow: models.CharField[str] = models.CharField(
        max_length=255,
        blank=True,
        help_text="Raw-mode lxc.cgroup2.devices.allow value (e.g. 'c 195:* rwm' for nvidia).",
    )
    mount_entry: models.CharField[str] = models.CharField(
        max_length=255,
        blank=True,
        help_text="Raw-mode lxc.mount.entry line for the device node.",
    )
    mode: models.CharField[str] = models.CharField(
        max_length=16, blank=True, help_text="Optional device node permission bits (e.g. 0660)."
    )
    gid: models.PositiveIntegerField[int | None] = models.PositiveIntegerField(
        null=True, blank=True, help_text="Optional group id owning the in-guest device node."
    )
    description: models.CharField[str] = models.CharField(max_length=255, blank=True)

    class Meta:
        ordering: ClassVar[list[str]] = ["virtual_machine", "kind", "index", "selector"]
        verbose_name = "Guest Device"
        constraints: tuple[models.UniqueConstraint, ...] = (
            models.UniqueConstraint(
                fields=["virtual_machine", "kind", "selector", "index"],
                name="netbox_guests_guestdevice_unique_vm_kind_selector_index",
            ),
        )

    def __str__(self) -> str:
        return f"{self.virtual_machine}: {self.kind}/{self.selector}"

    def get_absolute_url(self) -> str:
        return reverse("plugins:netbox_guests:guestdevice", args=[self.pk])

    def get_kind_color(self) -> str | None:
        return DeviceKindChoices.colors.get(self.kind)


# PVE's VMID range (pve-vmid: 100 to 999999999).
PVE_VMID_MIN = 100
PVE_VMID_MAX = 999_999_999


class BackupJob(NetBoxModel):
    """A PVE scheduled backup job (``/cluster/backup/<job_id>``): when, where and how vzdump backs
    up a set of guests on one node. Every key PVE stores on a job has a field here (PVE 9.2); the
    legacy ``starttime``/``dow`` are not kept because PVE turns them into ``schedule``.

    ``selection`` says which guests: the profiles linked to the job (:attr:`vmids`), every guest
    on the node but the excluded profiles (:attr:`exclude`), or one PVE ``pool``. Neither list is a
    column, so a list typed by hand can never drift from the guests that exist, and a guest can be
    in several jobs. ``node`` scopes the job: each PVE host is its own cluster, so a job only ever
    backs up that node's guests.

    An optional field left empty (blank or null) is not set on PVE, which then uses its own
    default."""

    node: models.ForeignKey[Any] = models.ForeignKey(
        "dcim.Device",
        on_delete=models.PROTECT,
        related_name="backup_jobs",
        help_text="PVE node (its own cluster) the job runs on.",
    )
    job_id: models.CharField[str] = models.CharField(
        max_length=64,
        help_text="PVE job id (the /cluster/backup/<id> key), e.g. backup-2db1d3a9-96c6.",
    )
    storage: models.CharField[str] = models.CharField(
        max_length=255,
        blank=True,
        help_text="PVE storage the backups are written to. Set this or a dump directory, not both.",
    )
    schedule: models.CharField[str] = models.CharField(
        max_length=128,
        help_text="systemd calendar event in the node's local time (e.g. 21:00).",
    )
    mode: models.CharField[str] = models.CharField(
        max_length=16,
        choices=BackupModeChoices,
        default=BackupModeChoices.SNAPSHOT,
        help_text="vzdump mode.",
    )
    enabled: models.BooleanField[bool] = models.BooleanField(default=True, help_text="Whether the schedule runs.")
    notes_template: models.CharField[str] = models.CharField(
        max_length=1024,
        blank=True,
        help_text="Template for each backup's notes (e.g. {{guestname}}). Never include a secret.",
    )
    repeat_missed: models.BooleanField[bool] = models.BooleanField(
        default=False,
        help_text="Run a missed schedule as soon as the node is back.",
    )
    notification_mode: models.CharField[str] = models.CharField(
        max_length=32,
        choices=BackupNotificationModeChoices,
        default=BackupNotificationModeChoices.AUTO,
        help_text="How PVE reports the outcome.",
    )
    pbs_change_detection_mode: models.CharField[str] = models.CharField(
        max_length=16,
        choices=BackupChangeDetectionModeChoices,
        blank=True,
        default="",
        db_default="",
        help_text="How container backups to PBS find changed files; blank keeps PVE's default (legacy). "
        "metadata reuses unchanged files from the previous snapshot.",
    )
    selection: models.CharField[str] = models.CharField(
        max_length=8,
        choices=BackupSelectionChoices,
        default=BackupSelectionChoices.VMID,
        db_default=BackupSelectionChoices.VMID,
        help_text="Which guests: those linked to the job (PVE vmid), every guest on the node but the "
        "excluded ones (all), or one PVE pool (pool).",
    )
    pool: models.CharField[str] = models.CharField(
        max_length=64,
        blank=True,
        default="",
        db_default="",
        help_text="The PVE pool backed up. Set exactly when the selection is one pool.",
    )
    excluded_guests: models.ManyToManyField[GuestProfile, Any] = models.ManyToManyField(
        "netbox_guests.GuestProfile",
        blank=True,
        related_name="backup_exclusions",
        help_text="Guests a job that backs up all guests leaves out (PVE exclude).",
    )
    excluded_vmids: ArrayField[list[int]] = ArrayField(
        models.PositiveIntegerField(validators=[MinValueValidator(PVE_VMID_MIN), MaxValueValidator(PVE_VMID_MAX)]),
        blank=True,
        default=list,
        verbose_name="excluded VMIDs",
        help_text="VMIDs with no guest in NetBox that a job backing up all guests leaves out (PVE exclude).",
    )
    run_on_node_only: models.BooleanField[bool] = models.BooleanField(
        default=False,
        db_default=False,
        help_text="Set PVE's node key to this node, so the job runs only there.",
    )
    comment: models.CharField[str] = models.CharField(
        max_length=512,
        blank=True,
        default="",
        db_default="",
        help_text="The job's comment in PVE.",
    )
    dumpdir: models.CharField[str] = models.CharField(
        max_length=255,
        blank=True,
        default="",
        db_default="",
        verbose_name="dump directory",
        help_text="Directory the backups are written to, instead of a storage.",
    )
    tmpdir: models.CharField[str] = models.CharField(
        max_length=255,
        blank=True,
        default="",
        db_default="",
        verbose_name="temporary directory",
        help_text="Directory for temporary files.",
    )
    compress: models.CharField[str] = models.CharField(
        max_length=8,
        choices=BackupCompressChoices,
        blank=True,
        default="",
        db_default="",
        help_text="Compression; blank keeps PVE's default (none).",
    )
    zstd: models.PositiveSmallIntegerField[int | None] = models.PositiveSmallIntegerField(
        null=True, blank=True, help_text="Zstandard threads; 0 uses half the node's cores."
    )
    pigz: models.PositiveSmallIntegerField[int | None] = models.PositiveSmallIntegerField(
        null=True, blank=True, help_text="pigz threads for gzip; 0 uses gzip itself, 1 half the cores."
    )
    bwlimit: models.PositiveIntegerField[int | None] = models.PositiveIntegerField(
        null=True, blank=True, verbose_name="bandwidth limit", help_text="I/O bandwidth limit in KiB/s; 0 is none."
    )
    ionice: models.PositiveSmallIntegerField[int | None] = models.PositiveSmallIntegerField(
        null=True,
        blank=True,
        validators=[MaxValueValidator(8)],
        verbose_name="I/O priority",
        help_text="I/O priority, 0-8 (8 is idle).",
    )
    lockwait: models.PositiveIntegerField[int | None] = models.PositiveIntegerField(
        null=True, blank=True, verbose_name="lock wait", help_text="Minutes to wait for the global lock."
    )
    stopwait: models.PositiveIntegerField[int | None] = models.PositiveIntegerField(
        null=True, blank=True, verbose_name="stop wait", help_text="Minutes to wait for a guest to stop."
    )
    stdexcludes: models.BooleanField[bool | None] = models.BooleanField(
        null=True,
        blank=True,
        verbose_name="standard excludes",
        help_text="Leave out temporary and log files.",
    )
    exclude_paths: ArrayField[list[str]] = ArrayField(
        models.CharField(max_length=255),
        blank=True,
        default=list,
        help_text="Paths or patterns left out of container backups (PVE exclude-path).",
    )
    remove: models.BooleanField[bool | None] = models.BooleanField(
        null=True, blank=True, help_text="Prune old backups by the keep settings."
    )
    protected: models.BooleanField[bool | None] = models.BooleanField(
        null=True, blank=True, help_text="Mark each backup protected."
    )
    prune_keep_all: models.BooleanField[bool | None] = models.BooleanField(
        null=True, blank=True, help_text="Keep every backup. Not with a keep count."
    )
    prune_keep_last: models.PositiveIntegerField[int | None] = models.PositiveIntegerField(
        null=True, blank=True, help_text="Keep the last N backups."
    )
    prune_keep_hourly: models.PositiveIntegerField[int | None] = models.PositiveIntegerField(
        null=True, blank=True, help_text="Keep the last backup of each of the last N hours."
    )
    prune_keep_daily: models.PositiveIntegerField[int | None] = models.PositiveIntegerField(
        null=True, blank=True, help_text="Keep the last backup of each of the last N days."
    )
    prune_keep_weekly: models.PositiveIntegerField[int | None] = models.PositiveIntegerField(
        null=True, blank=True, help_text="Keep the last backup of each of the last N weeks."
    )
    prune_keep_monthly: models.PositiveIntegerField[int | None] = models.PositiveIntegerField(
        null=True, blank=True, help_text="Keep the last backup of each of the last N months."
    )
    prune_keep_yearly: models.PositiveIntegerField[int | None] = models.PositiveIntegerField(
        null=True, blank=True, help_text="Keep the last backup of each of the last N years."
    )
    fleecing_enabled: models.BooleanField[bool | None] = models.BooleanField(
        null=True, blank=True, help_text="Cache changed VM blocks on a fleecing storage during the backup."
    )
    fleecing_storage: models.CharField[str] = models.CharField(
        max_length=64,
        blank=True,
        default="",
        db_default="",
        help_text="PVE storage for fleecing images. Needed when fleecing is on.",
    )
    performance_max_workers: models.PositiveSmallIntegerField[int | None] = models.PositiveSmallIntegerField(
        null=True,
        blank=True,
        validators=[MinValueValidator(1), MaxValueValidator(256)],
        help_text="VM I/O workers at once, 1-256.",
    )
    performance_pbs_entries_max: models.PositiveIntegerField[int | None] = models.PositiveIntegerField(
        null=True,
        blank=True,
        validators=[MinValueValidator(1)],
        verbose_name="performance PBS entries max",
        help_text="Container entries held in memory at once when backing up to PBS.",
    )
    mailto: models.CharField[str] = models.CharField(
        max_length=255,
        blank=True,
        default="",
        db_default="",
        verbose_name="mail to",
        help_text="Addresses or users the legacy sendmail path mails, comma-separated.",
    )
    mailnotification: models.CharField[str] = models.CharField(
        max_length=8,
        choices=BackupMailNotificationChoices,
        blank=True,
        default="",
        db_default="",
        verbose_name="mail notification",
        help_text="When the legacy sendmail path mails; blank keeps PVE's default (always).",
    )
    script: models.CharField[str] = models.CharField(
        max_length=255,
        blank=True,
        default="",
        db_default="",
        help_text="Hook script path on the node.",
    )
    description: models.CharField[str] = models.CharField(max_length=255, blank=True)

    class Meta:
        ordering: tuple[str, ...] = ("node", "job_id")
        verbose_name = "Backup Job"
        constraints: tuple[models.UniqueConstraint, ...] = (
            models.UniqueConstraint(
                fields=("node", "job_id"),
                name="netbox_guests_backupjob_unique_node_job_id",
            ),
        )

    if TYPE_CHECKING:
        guests: ManyToManyRelatedManager[GuestProfile, Any, Any]
        node_id: int

        def get_selection_display(self) -> str: ...

    def __str__(self) -> str:
        return f"{self.node}: {self.job_id}"

    def get_absolute_url(self) -> str:
        return reverse("plugins:netbox_guests:backupjob", args=[self.pk])

    def clean(self) -> None:
        super().clean()
        errors: dict[str, str] = {}
        if bool(self.storage) == bool(self.dumpdir):
            errors["storage"] = "Set exactly one of storage and dump directory."
        if (self.selection == BackupSelectionChoices.POOL) != bool(self.pool):
            errors["pool"] = "Set a pool exactly when the selection is one pool."
        if self.fleecing_enabled and not self.fleecing_storage:
            errors["fleecing_storage"] = "Fleecing needs a storage."
        if self.prune_keep_all and any(getattr(self, name) is not None for name in PRUNE_KEEP_COUNTS):
            errors["prune_keep_all"] = "Keep all cannot be combined with a keep count."
        error = excluded_vmids_error(self.node_id, self.selection, self.excluded_vmids)
        if error is not None:
            errors["excluded_vmids"] = error
        if errors:
            raise ValidationError(errors)

    @property
    def vmids(self) -> list[int]:
        """The VMIDs a listed-guests job backs up, ascending: every linked profile with a VMID.
        Empty for any other selection, whatever is still linked."""
        if self.selection != BackupSelectionChoices.VMID:
            return []
        return sorted(self.guests.filter(vmid__isnull=False).values_list("vmid", flat=True))

    @property
    def exclude(self) -> list[int]:
        """The VMIDs an all-guests job leaves out, ascending and unique: the excluded profiles' and
        :attr:`excluded_vmids`. Empty for any other selection."""
        if self.selection != BackupSelectionChoices.ALL:
            return []
        guests = self.excluded_guests.filter(vmid__isnull=False).values_list("vmid", flat=True)
        return sorted({*guests, *self.excluded_vmids})


# The prune-backups counts besides keep-all, in PVE's order.
PRUNE_KEEP_COUNTS: tuple[str, ...] = (
    "prune_keep_last",
    "prune_keep_hourly",
    "prune_keep_daily",
    "prune_keep_weekly",
    "prune_keep_monthly",
    "prune_keep_yearly",
)

_WRONG_SELECTION: dict[str, str] = {
    BackupSelectionChoices.VMID: "only a job with listed guests lists a guest.",
    BackupSelectionChoices.ALL: "only a job that backs up all guests excludes one.",
}


def backup_link_error(
    guest_node_id: int | None, vmid: int | None, job_node_id: int, job_selection: str, wanted: str
) -> str | None:
    """Why a guest cannot be linked to a job as a listed guest (``wanted`` = vmid) or an
    exclusion (``wanted`` = all), or None. PVE names guests by VMID and a job runs on one node."""
    if job_selection != wanted:
        return _WRONG_SELECTION[wanted]
    if vmid is None:
        return "Set vmid: a backup job selects guests by VMID."
    if job_node_id != guest_node_id:
        return "The backup job must run on this guest's node."
    return None


def guest_backup_errors(
    node_id: int | None, vmid: int | None, jobs: Iterable[BackupJob], exclusions: Iterable[BackupJob]
) -> dict[str, str]:
    """The first problem with a guest's backup links, keyed by field: ``backup_jobs`` for the jobs
    listing it, ``vmid`` for the jobs excluding it (they are edited on the job)."""
    errors: dict[str, str] = {}
    for field, wanted, linked in (
        ("backup_jobs", BackupSelectionChoices.VMID, jobs),
        ("vmid", BackupSelectionChoices.ALL, exclusions),
    ):
        for job in linked:
            error = backup_link_error(node_id, vmid, job.node_id, job.selection, wanted)
            if error is not None:
                errors[field] = f"{job.job_id}: {error}"
                break
    return errors


def job_exclusion_error(node_id: int, selection: str, profiles: Iterable[GuestProfile]) -> str | None:
    """The first excluded profile a job cannot exclude, as a message, or None."""
    for profile in profiles:
        error = backup_link_error(profile.node_id, profile.vmid, node_id, selection, BackupSelectionChoices.ALL)
        if error is not None:
            return f"{profile}: {error}"
    return None


def excluded_vmids_error(node_id: int | None, selection: str, vmids: Iterable[int]) -> str | None:
    """Why a job cannot leave out these typed VMIDs, or None. Only an all-guests job excludes, and a
    VMID that is a NetBox guest on the job's node is excluded as that guest, so it is never typed."""
    vmids = list(vmids)
    if not vmids:
        return None
    if selection != BackupSelectionChoices.ALL:
        return _WRONG_SELECTION[BackupSelectionChoices.ALL]
    if len(set(vmids)) != len(vmids):
        return "List each VMID once."
    known = GuestProfile.objects.filter(node_id=node_id, vmid__in=vmids).order_by("vmid").first()
    if known is not None:
        return f"{known.vmid} is the NetBox guest {known}: exclude it as a guest."
    return None


class PveStorage(NetBoxModel):
    """A PVE storage definition on one node (``/storage/<storage_id>``): today a Proxmox Backup
    Server datastore the node's backup jobs write to (``BackupJob.storage`` names it).

    ``server`` is the PBS address as a real IPAM row. The PBS user's password is a secret, so only
    its OpenBao path is stored (``bao_secret_path``, key ``password``). ``fingerprint`` is the PBS
    certificate's public SHA-256 fingerprint, recorded after the server is built and updated if
    its certificate is ever regenerated."""

    node: models.ForeignKey[Any] = models.ForeignKey(
        "dcim.Device",
        on_delete=models.PROTECT,
        related_name="pve_storages",
        help_text="PVE node (its own cluster) the storage is defined on.",
    )
    storage_id: models.CharField[str] = models.CharField(
        max_length=64,
        help_text="PVE storage id (the /storage/<id> key), e.g. pbs.",
    )
    type: models.CharField[str] = models.CharField(
        max_length=16,
        choices=PveStorageTypeChoices,
        default=PveStorageTypeChoices.PBS,
        help_text="PVE storage backend.",
    )
    server: models.ForeignKey[Any] = models.ForeignKey(
        "ipam.IPAddress",
        on_delete=models.PROTECT,
        related_name="pve_storages",
        help_text="Address of the storage server.",
    )
    port: models.PositiveIntegerField[int] = models.PositiveIntegerField(
        default=8007, help_text="Storage server API port."
    )
    datastore: models.CharField[str] = models.CharField(max_length=64, help_text="PBS datastore name.")
    username: models.CharField[str] = models.CharField(
        max_length=128, help_text="PBS user PVE logs in as, e.g. pve@pbs."
    )
    bao_secret_path: models.CharField[str] = models.CharField(
        max_length=255,
        help_text="OpenBao KV path holding the user's password (key `password`). Never the value.",
    )
    fingerprint: models.CharField[str] = models.CharField(
        max_length=95,
        blank=True,
        validators=[
            RegexValidator(
                PBS_FINGERPRINT_RE,
                "A SHA-256 fingerprint is 32 colon-separated hex octets.",
            )
        ],
        help_text="PBS certificate SHA-256 fingerprint (aa:bb:…, 32 octets). Blank until the server exists.",
    )
    content: models.CharField[str] = models.CharField(max_length=64, default="backup", help_text="PVE content types.")
    enabled: models.BooleanField[bool] = models.BooleanField(default=True, help_text="Whether PVE uses the storage.")
    description: models.CharField[str] = models.CharField(max_length=255, blank=True)

    class Meta:
        ordering: tuple[str, ...] = ("node", "storage_id")
        verbose_name = "PVE Storage"
        constraints: tuple[models.UniqueConstraint, ...] = (
            models.UniqueConstraint(
                fields=("node", "storage_id"),
                name="netbox_guests_pvestorage_unique_node_storage_id",
            ),
        )

    def __str__(self) -> str:
        return f"{self.node}: {self.storage_id}"

    def get_absolute_url(self) -> str:
        return reverse("plugins:netbox_guests:pvestorage", args=[self.pk])


class GuestProfile(NetBoxModel):
    """The PVE provisioning intent for one guest, as real typed columns.

    Supersedes the per-VM custom fields the plugin used to install (``guest_type``, ``vmid``,
    ``node``, ``storage``, …). Those were typed, but they were still ``extras.CustomField`` rows:
    a value written into a JSON blob on the VM, with no referential integrity on ``node``, no
    uniqueness on ``vmid``, and no way to require the pair that PVE requires together. A OneToOne
    profile gives each field a column, ``node`` a real FK, ``vmid`` a real unique constraint, and
    ``clean()`` a place to reject a container carrying KVM-only intent.

    One row per guest, created on demand -- a VM with no profile is simply not
    pipeline-provisioned, which is the same meaning an empty custom field carried.

    Secrets are still absent by policy: ``bao_secret_path`` is a *reference* into OpenBao and the
    ``has_*`` booleans only record that a secret exists, so a consumer knows to read it without
    NetBox ever holding one."""

    virtual_machine: models.OneToOneField[Any] = models.OneToOneField(
        "virtualization.VirtualMachine", on_delete=models.CASCADE, related_name="guest_profile"
    )
    guest_type: models.CharField[str] = models.CharField(
        max_length=16,
        choices=GuestTypeChoices,
        help_text="LXC container or KVM virtual machine. Decides which fields below apply.",
    )

    # --- placement ---
    vmid: models.PositiveIntegerField[int | None] = models.PositiveIntegerField(
        null=True,
        blank=True,
        help_text="Explicit Proxmox VMID. Unique fleet-wide; replaces the vlan*1000+octet formula.",
    )
    node: models.ForeignKey[Any | None] = models.ForeignKey(
        "dcim.Device",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="hosted_guests",
        help_text="PVE node the guest runs on. A real FK, so the node cannot be deleted out from under its guests.",
    )
    pool: models.CharField[str] = models.CharField(max_length=128, blank=True, help_text="PVE resource pool.")
    storage: models.CharField[str] = models.CharField(
        max_length=255, blank=True, help_text="PVE storage backing the rootfs / disk."
    )
    onboot: models.BooleanField[bool] = models.BooleanField(
        default=False, help_text="Start the guest when the node boots."
    )
    start: models.BooleanField[bool] = models.BooleanField(
        default=False, help_text="Start the guest immediately on creation."
    )
    # db_default keeps the column insertable by code that predates it, so rolling the plugin
    # back to v0.2.0 over a migrated database needs no restore.
    protection: models.BooleanField[bool] = models.BooleanField(
        default=False,
        db_default=False,
        help_text="PVE protection flag: the guest and its disks cannot be removed until it is "
        "cleared. Set on control-plane guests.",
    )
    manage_journald: models.BooleanField[bool] = models.BooleanField(
        default=False,
        db_default=False,
        help_text="The pipeline manages this guest's journald drop-in. Off by default: only guests "
        "flagged here get one.",
    )
    sandbox_of: models.ForeignKey[Any | None] = models.ForeignKey(
        "virtualization.VirtualMachine",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="sandbox_guests",
        help_text="The production guest this one is a sandbox copy of. Set only on sandbox guests.",
    )
    backup_jobs: models.ManyToManyField[BackupJob, Any] = models.ManyToManyField(
        "netbox_guests.BackupJob",
        blank=True,
        related_name="guests",
        help_text="The scheduled backup jobs on this guest's node that list it. A job that backs up all "
        "guests needs no link. A job is only deleted once no guest is linked to it.",
    )
    description_template: models.TextField[str] = models.TextField(
        blank=True,
        help_text="Template rendered into the PVE guest description. Never include a secret; "
        "the description is visible to anyone with PVE read access.",
    )

    # --- scheduling priority (both kinds) ---
    cpu_units: models.PositiveIntegerField[int | None] = models.PositiveIntegerField(
        null=True,
        blank=True,
        validators=[MinValueValidator(1), MaxValueValidator(262144)],
        help_text="PVE cpuunits: the guest's CPU weight against its node's other guests (cgroup "
        "v2 default 100). 1 is the lowest priority. Blank leaves PVE's default.",
    )

    # --- credentials: references and existence only, never values ---
    bao_secret_path: models.CharField[str] = models.CharField(
        max_length=255,
        blank=True,
        help_text="OpenBao KV path holding this guest's credentials. A reference, never a secret.",
    )
    has_admin_password: models.BooleanField[bool] = models.BooleanField(
        default=False, help_text="OpenBao holds an admin password for this guest."
    )
    has_admin_token: models.BooleanField[bool] = models.BooleanField(
        default=False, help_text="OpenBao holds an admin API token for this guest."
    )
    has_db_password: models.BooleanField[bool] = models.BooleanField(
        default=False, help_text="OpenBao holds a database password for this guest."
    )
    has_secret_key: models.BooleanField[bool] = models.BooleanField(
        default=False, help_text="OpenBao holds an application secret key for this guest."
    )

    # --- LXC (guest_type=container) ---
    swap: models.PositiveIntegerField[int | None] = models.PositiveIntegerField(
        null=True, blank=True, help_text="LXC swap size in MiB."
    )
    unprivileged: models.BooleanField[bool] = models.BooleanField(
        default=True, help_text="Run as an unprivileged container. Privileged is opt-out."
    )
    features: ArrayField[list[str]] = ArrayField(
        models.CharField(max_length=32, choices=LxcFeatureChoices),
        default=list,
        blank=True,
        help_text="LXC feature flags granted to this container (PVE features=).",
    )
    ostemplate: models.CharField[str] = models.CharField(
        max_length=255, blank=True, help_text="LXC ostemplate volume id the guest is built from."
    )

    # --- KVM (guest_type=vm) ---
    template: models.CharField[str] = models.CharField(
        max_length=255, blank=True, help_text="Template the guest is cloned from."
    )
    image: models.CharField[str] = models.CharField(max_length=255, blank=True, help_text="Disk image / import source.")
    iso: models.CharField[str] = models.CharField(max_length=255, blank=True, help_text="ISO mounted as a cdrom.")
    bios: models.CharField[str] = models.CharField(
        max_length=16, choices=PveBiosChoices, blank=True, help_text="KVM firmware."
    )
    cpu_type: models.CharField[str] = models.CharField(max_length=64, blank=True, help_text="KVM CPU type (e.g. host).")
    sockets: models.PositiveSmallIntegerField[int | None] = models.PositiveSmallIntegerField(
        null=True,
        blank=True,
        help_text="CPU sockets. vcpus on the VM is the total; this is how they are split.",
    )
    numa: models.BooleanField[bool] = models.BooleanField(
        default=False, help_text="Expose a NUMA topology to the guest."
    )
    agent: models.BooleanField[bool] = models.BooleanField(default=False, help_text="Enable the qemu-guest-agent.")
    cloud_init: models.BooleanField[bool] = models.BooleanField(
        default=False, help_text="Provision the guest via cloud-init."
    )
    balloon: models.PositiveIntegerField[int | None] = models.PositiveIntegerField(
        null=True,
        blank=True,
        help_text="KVM balloon target in MiB: the least memory the host may squeeze the guest to "
        "under memory pressure. Below the VM's memory enables auto-ballooning; 0 "
        "disables the balloon device. Blank leaves PVE's default (balloon = memory).",
    )
    memory_shares: models.PositiveIntegerField[int | None] = models.PositiveIntegerField(
        null=True,
        blank=True,
        validators=[MaxValueValidator(50000)],
        help_text="KVM auto-ballooning shares (default 1000): the guest's claim on host memory "
        "against other ballooning guests. 0 is the lowest priority. Needs balloon.",
    )

    class Meta:
        ordering: ClassVar[list[str]] = ["virtual_machine"]
        verbose_name = "Guest Profile"
        constraints: tuple[models.UniqueConstraint, ...] = (
            models.UniqueConstraint(
                fields=["vmid"],
                name="netbox_guests_guestprofile_unique_vmid",
                condition=models.Q(vmid__isnull=False),
            ),
        )

    if TYPE_CHECKING:
        virtual_machine_id: int
        sandbox_of_id: int | None
        node_id: int | None
        backup_exclusions: ManyToManyRelatedManager[BackupJob, Any, Any]

        def get_guest_type_display(self) -> str: ...

    def __str__(self) -> str:
        return f"{self.virtual_machine}: {self.get_guest_type_display()}"

    def get_absolute_url(self) -> str:
        return reverse("plugins:netbox_guests:guestprofile", args=[self.pk])

    def get_guest_type_color(self) -> str | None:
        return GuestTypeChoices.colors.get(self.guest_type)

    def clean(self) -> None:
        """Reject intent that belongs to the other guest kind. PVE would silently ignore it, which
        is worse than failing here -- the SoT would claim something the guest does not have."""
        super().clean()
        container_only = {
            "swap": self.swap,
            "features": self.features,
            "ostemplate": self.ostemplate,
        }
        vm_only = {
            "image": self.image,
            "iso": self.iso,
            "bios": self.bios,
            "cpu_type": self.cpu_type,
            "numa": self.numa,
            "agent": self.agent,
            "balloon": self.balloon,
            "memory_shares": self.memory_shares,
        }
        if self.guest_type == GuestTypeChoices.CONTAINER:
            offenders = sorted(k for k, v in vm_only.items() if v not in (None, "", False, []))
            if offenders:
                raise ValidationError({k: "Not applicable to a container guest." for k in offenders})
        elif self.guest_type == GuestTypeChoices.VM:
            offenders = sorted(k for k, v in container_only.items() if v not in (None, "", False, []))
            if offenders:
                raise ValidationError({k: "Not applicable to a KVM guest." for k in offenders})
        if self.memory_shares is not None and not self.balloon:
            raise ValidationError(
                {"memory_shares": "Set balloon below the VM's memory: shares only weigh auto-ballooning guests."}
            )
        memory = self.virtual_machine.memory if self.virtual_machine_id else None
        if self.balloon and memory and self.balloon > memory:
            raise ValidationError({"balloon": f"Cannot exceed the VM's memory ({memory} MiB)."})
        if self.sandbox_of_id and self.sandbox_of_id == self.virtual_machine_id:
            raise ValidationError({"sandbox_of": "A guest cannot be a sandbox of itself."})


class GuestInterfaceConfig(NetBoxModel):
    """The two per-NIC PVE facts with no native NetBox home: which host bridge the NIC attaches
    to, and its explicit default gateway.

    Everything else about a guest NIC is already native and stays there -- the VLAN is
    ``VMInterface.untagged_vlan``, the address is an ``ipam.IPAddress`` on the interface, the MAC
    is ``VMInterface.mac_address``. The gateway is here rather than derived because the
    lowest-usable-address assumption is wrong for routable space."""

    interface: models.OneToOneField[Any] = models.OneToOneField(
        "virtualization.VMInterface", on_delete=models.CASCADE, related_name="guest_config"
    )
    bridge: models.CharField[str] = models.CharField(
        max_length=64, blank=True, help_text="PVE host bridge this NIC attaches to (e.g. vmbr0)."
    )
    gateway: models.GenericIPAddressField[str | None] = models.GenericIPAddressField(
        null=True,
        blank=True,
        help_text="Explicit default gateway for this NIC. Set it: the lowest-usable-address "
        "guess is wrong on routable space.",
    )

    class Meta:
        ordering: ClassVar[list[str]] = ["interface"]
        verbose_name = "Guest Interface Config"

    def __str__(self) -> str:
        return f"{self.interface}: {self.bridge or 'no bridge'}"

    def get_absolute_url(self) -> str:
        return reverse("plugins:netbox_guests:guestinterfaceconfig", args=[self.pk])


@receiver(pre_delete, sender=BackupJob)
def _protect_linked_backup_job(sender: object, instance: BackupJob, **kwargs: object) -> None:
    """A job is only deleted once no guest is linked to it (what PROTECT did for the old FK)."""
    del sender, kwargs
    guests = list(instance.guests.all())
    if guests:
        raise ProtectedError("A backup job is only deleted once no guest is linked to it.", set(guests))


@receiver(m2m_changed, sender=GuestProfile.backup_jobs.through)
def _check_listed_guests(
    sender: object, instance: Any, action: str, reverse: bool, pk_set: set[int] | None, **kwargs: object
) -> None:
    """Backstop for links written past the form and the API (the ORM, a seeder)."""
    del sender, kwargs
    if action != "post_add":
        return
    profiles = GuestProfile.objects.filter(pk__in=pk_set or ()) if reverse else [instance]
    for profile in profiles:
        errors = guest_backup_errors(profile.node_id, profile.vmid, profile.backup_jobs.all(), ())
        if errors:
            raise ValidationError(errors)


@receiver(m2m_changed, sender=BackupJob.excluded_guests.through)
def _check_excluded_guests(
    sender: object, instance: Any, action: str, reverse: bool, pk_set: set[int] | None, **kwargs: object
) -> None:
    """Backstop for exclusions written past the form and the API."""
    del sender, kwargs
    if action != "post_add":
        return
    jobs = BackupJob.objects.filter(pk__in=pk_set or ()) if reverse else [instance]
    for job in jobs:
        error = job_exclusion_error(job.node_id, job.selection, job.excluded_guests.all())
        if error is not None:
            raise ValidationError({"excluded_guests": error})


# One-shot guest operations (operator, 2026-12-22, qq #344, for Tofu): each row asks the pipeline for one node move,
# rollback-point backup or volume storage move. The pipeline reads the rows and performs the operation; deleting a
# row never touches the guest or what the operation made. The VMID, the guest kind and the destination node come
# from the guest's GuestProfile, so a row names only what the profile doesn't hold.
STORAGE_ID_RE = r"^[A-Za-z0-9][A-Za-z0-9_.-]*$"
VOLUME_RE = r"^(rootfs|mp[0-9]+|scsi[0-9]+|virtio[0-9]+|sata[0-9]+|efidisk[0-9]+)$"
CONTAINER_VOLUME_RE = r"^(rootfs|mp[0-9]+)$"
NO_VMID = _("The guest needs a guest profile with a VMID: the pipeline names the guest by it.")


def _storage_id_field(help_text: Any) -> models.CharField[str]:
    return models.CharField(
        max_length=64,
        validators=[RegexValidator(STORAGE_ID_RE, _("A PVE storage id: letters, digits, '_', '.' and '-'."))],
        help_text=help_text,
    )


class GuestNodeMove(NetBoxModel):
    """A request to move one guest from ``source_node`` to the node its GuestProfile names, through a PBS storage
    both nodes mount. A guest has at most one open (not landed) request; a landed row is history."""

    virtual_machine_id: int | None
    virtual_machine: models.ForeignKey[Any] = models.ForeignKey(
        "virtualization.VirtualMachine",
        on_delete=models.CASCADE,
        related_name="node_moves",
        help_text=_("The guest to move. Its GuestProfile names the destination node, VMID and root storage."),
    )
    source_node_id: int | None
    source_node: models.ForeignKey[Any] = models.ForeignKey(
        "dcim.Device",
        on_delete=models.PROTECT,
        related_name="+",
        help_text=_("The node the guest is on now."),
    )
    pbs_storage: models.CharField[str] = _storage_id_field(_("PVE id of the PBS storage both nodes mount."))
    allow_isolated_bridge: models.BooleanField[bool] = models.BooleanField(
        default=False, help_text=_("Allow the move when the guest's bridge on the destination node has no uplink.")
    )
    landed: models.BooleanField[bool] = models.BooleanField(
        default=False, help_text=_("The move has applied. A landed row is no longer the guest's open request.")
    )
    description: models.CharField[str] = models.CharField(max_length=255, blank=True)

    class Meta:
        ordering: ClassVar[list[str]] = ["virtual_machine", "pk"]
        verbose_name: Promise = _("guest node move")
        verbose_name_plural: Promise = _("guest node moves")
        constraints: tuple[models.UniqueConstraint, ...] = (
            models.UniqueConstraint(
                fields=("virtual_machine",),
                condition=models.Q(landed=False),
                name="netbox_guests_guestnodemove_one_open_per_guest",
                violation_error_message=_("The guest already has an open node move."),
            ),
        )

    def __str__(self) -> str:
        return f"{self.virtual_machine}: from {self.source_node}"

    def get_absolute_url(self) -> str:
        return reverse("plugins:netbox_guests:guestnodemove", args=[self.pk])

    def clean(self) -> None:
        super().clean()
        profiles = GuestProfile.objects.filter(virtual_machine_id=self.virtual_machine_id, vmid__isnull=False)
        if not profiles.exists():
            raise ValidationError({"virtual_machine": NO_VMID})
        if profiles.filter(node_id=self.source_node_id).exists():
            raise ValidationError(
                {"source_node": _("The guest's profile names this node as its destination; a move needs another.")}
            )


class GuestRollbackBackup(NetBoxModel):
    """A one-off backup of one guest taken as a rollback point before a risky change. Deleting the row keeps the
    backup on its storage."""

    label: models.SlugField[str] = models.SlugField(
        max_length=100, unique=True, help_text=_("Unique name of this rollback point.")
    )
    virtual_machine_id: int | None
    virtual_machine: models.ForeignKey[Any] = models.ForeignKey(
        "virtualization.VirtualMachine",
        on_delete=models.CASCADE,
        related_name="rollback_backups",
        help_text=_("The guest to back up. Its GuestProfile gives the VMID."),
    )
    storage: models.CharField[str] = _storage_id_field(_("PVE id of the PBS storage the backup goes to."))
    node_id: int | None
    node: models.ForeignKey[Any] = models.ForeignKey(
        "dcim.Device",
        on_delete=models.PROTECT,
        related_name="+",
        blank=True,
        null=True,
        help_text=_("The node to take the backup on. Blank = the guest's node."),
    )
    notes: models.TextField[str] = models.TextField(blank=True, help_text=_("Notes stored with the backup."))

    class Meta:
        ordering: ClassVar[list[str]] = ["label"]
        verbose_name: Promise = _("guest rollback backup")
        verbose_name_plural: Promise = _("guest rollback backups")

    def __str__(self) -> str:
        return self.label

    def get_absolute_url(self) -> str:
        return reverse("plugins:netbox_guests:guestrollbackbackup", args=[self.pk])

    def clean(self) -> None:
        super().clean()
        if not GuestProfile.objects.filter(virtual_machine_id=self.virtual_machine_id, vmid__isnull=False).exists():
            raise ValidationError({"virtual_machine": NO_VMID})


class GuestVolumeMove(NetBoxModel):
    """A request to move one volume of one guest to another storage on its node. ``rootfs`` and ``mpN`` are a
    container's volumes; ``scsiN``, ``virtioN``, ``sataN`` and ``efidiskN`` are a virtual machine's disks."""

    virtual_machine_id: int | None
    virtual_machine: models.ForeignKey[Any] = models.ForeignKey(
        "virtualization.VirtualMachine",
        on_delete=models.CASCADE,
        related_name="volume_moves",
        help_text=_("The guest whose volume moves. Its GuestProfile gives the VMID and the guest kind."),
    )
    volume: models.CharField[str] = models.CharField(
        max_length=32,
        validators=[RegexValidator(VOLUME_RE, _("rootfs, mpN, scsiN, virtioN, sataN or efidiskN."))],
        help_text=_("The volume to move, as PVE names it: rootfs, mpN, scsiN, virtioN, sataN or efidiskN."),
    )
    target_storage: models.CharField[str] = _storage_id_field(_("PVE id of the storage the volume moves to."))
    description: models.CharField[str] = models.CharField(max_length=255, blank=True)

    class Meta:
        ordering: ClassVar[list[str]] = ["virtual_machine", "volume"]
        verbose_name: Promise = _("guest volume move")
        verbose_name_plural: Promise = _("guest volume moves")
        constraints: tuple[models.UniqueConstraint, ...] = (
            models.UniqueConstraint(
                fields=("virtual_machine", "volume"), name="netbox_guests_guestvolumemove_unique_guest_volume"
            ),
        )

    def __str__(self) -> str:
        return f"{self.virtual_machine}: {self.volume} to {self.target_storage}"

    def get_absolute_url(self) -> str:
        return reverse("plugins:netbox_guests:guestvolumemove", args=[self.pk])

    def clean(self) -> None:
        super().clean()
        kind = (
            GuestProfile.objects.filter(virtual_machine_id=self.virtual_machine_id, vmid__isnull=False)
            .values_list("guest_type", flat=True)
            .first()
        )
        if kind is None:
            raise ValidationError({"virtual_machine": NO_VMID})
        if (kind == GuestTypeChoices.CONTAINER) != bool(re.match(CONTAINER_VOLUME_RE, self.volume)):
            raise ValidationError(
                {"volume": _("rootfs and mpN belong to a container; scsiN, virtioN, sataN and efidiskN to a VM.")}
            )
