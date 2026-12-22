# SPDX-License-Identifier: AGPL-3.0-or-later
"""Choice sets for the guest models: the passthrough device *kind* (see
:class:`netbox_guests.models.GuestDevice`), the guest kind, the KVM firmware, the backup job's
vzdump and notification modes (:class:`netbox_guests.models.BackupJob`), and the LXC feature
flags. The guest kind, firmware and feature sets replace the ``guest-type`` / ``pve-bios`` /
``lxc-features`` CustomFieldChoiceSets that :class:`netbox_guests.models.GuestProfile`
supersedes -- as real enumerations on real model fields, so an invalid value is a validation
error rather than a string that only fails at converge time."""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any, ClassVar

from utilities.choices import ChoiceSet


class DeviceKindChoices(ChoiceSet):
    """Kind of host device passed through to a guest. ``gpu`` (NVIDIA/AMD render+compute nodes),
    ``usb`` (a USB bus path or vendor:product device — e.g. an OctoPrint printer bridge), ``tty``
    (a serial/character device such as ``/dev/ttyUSB0``), ``pci`` (a raw PCI function), or
    ``other`` (anything else expressed purely via cgroup_allow + mount_entry)."""

    GPU = "gpu"
    USB = "usb"
    TTY = "tty"
    PCI = "pci"
    OTHER = "other"
    CHOICES: ClassVar[Sequence[tuple[Any, ...]]] = (
        (GPU, "GPU", "green"),
        (USB, "USB", "blue"),
        (TTY, "TTY / serial", "cyan"),
        (PCI, "PCI", "purple"),
        (OTHER, "Other", "gray"),
    )


class GuestTypeChoices(ChoiceSet):
    """Whether the guest is an LXC container or a KVM virtual machine. Both are modeled on core
    ``virtualization.VirtualMachine``; this is what distinguishes them, and it decides which half
    of :class:`netbox_guests.models.GuestProfile` applies."""

    CONTAINER = "container"
    VM = "vm"
    CHOICES: ClassVar[Sequence[tuple[Any, ...]]] = (
        (CONTAINER, "Container (LXC)", "cyan"),
        (VM, "Virtual Machine (KVM)", "blue"),
    )


class PveBiosChoices(ChoiceSet):
    """KVM firmware. ``ovmf`` (UEFI) requires an EFI disk on the guest; ``seabios`` is the
    PVE default."""

    SEABIOS = "seabios"
    OVMF = "ovmf"
    CHOICES: ClassVar[Sequence[tuple[Any, ...]]] = (
        (SEABIOS, "SeaBIOS", "gray"),
        (OVMF, "OVMF (UEFI)", "purple"),
    )


class BackupModeChoices(ChoiceSet):
    """vzdump backup mode (PVE ``mode=``): ``snapshot`` keeps the guest running, ``suspend``
    freezes it for the copy, ``stop`` shuts it down for a fully consistent image."""

    SNAPSHOT = "snapshot"
    SUSPEND = "suspend"
    STOP = "stop"
    CHOICES: ClassVar[Sequence[tuple[Any, ...]]] = (
        (SNAPSHOT, "Snapshot", "green"),
        (SUSPEND, "Suspend", "orange"),
        (STOP, "Stop", "red"),
    )


class BackupChangeDetectionModeChoices(ChoiceSet):
    """How a container backup to PBS finds changed files (PVE ``pbs-change-detection-mode=``):
    ``legacy`` re-reads every file into one archive, ``data`` re-reads every file into split
    metadata/payload archives, ``metadata`` reuses unchanged files by their metadata from the previous
    snapshot. Blank leaves PVE's default (legacy)."""

    LEGACY = "legacy"
    DATA = "data"
    METADATA = "metadata"
    CHOICES: ClassVar[Sequence[tuple[Any, ...]]] = (
        (LEGACY, "Legacy", "gray"),
        (DATA, "Data", "blue"),
        (METADATA, "Metadata", "green"),
    )


class BackupNotificationModeChoices(ChoiceSet):
    """How PVE reports a backup job's outcome (``notification-mode=``)."""

    AUTO = "auto"
    LEGACY_SENDMAIL = "legacy-sendmail"
    NOTIFICATION_SYSTEM = "notification-system"
    CHOICES: ClassVar[Sequence[tuple[Any, ...]]] = (
        (AUTO, "Auto", "gray"),
        (LEGACY_SENDMAIL, "Legacy sendmail", "orange"),
        (NOTIFICATION_SYSTEM, "Notification system", "blue"),
    )


class BackupSelectionChoices(ChoiceSet):
    """Which guests a backup job backs up. PVE keeps exactly one of its ``vmid``, ``all`` and
    ``pool`` keys on a job, so the three are one choice here."""

    VMID = "vmid"
    ALL = "all"
    POOL = "pool"
    CHOICES: ClassVar[Sequence[tuple[Any, ...]]] = (
        (VMID, "Listed guests", "blue"),
        (ALL, "All guests", "green"),
        (POOL, "One pool", "purple"),
    )


class BackupCompressChoices(ChoiceSet):
    """vzdump compression (PVE ``compress=``). ``0`` is none; ``1`` is PVE's old name for lzo."""

    NONE = "0"
    LEGACY = "1"
    GZIP = "gzip"
    LZO = "lzo"
    ZSTD = "zstd"
    CHOICES: ClassVar[Sequence[tuple[Any, ...]]] = (
        (NONE, "None", "gray"),
        (LEGACY, "Default (1)", "gray"),
        (GZIP, "gzip", "blue"),
        (LZO, "LZO", "blue"),
        (ZSTD, "Zstandard", "green"),
    )


class BackupMailNotificationChoices(ChoiceSet):
    """When the legacy sendmail path mails ``mailto`` (PVE ``mailnotification=``)."""

    ALWAYS = "always"
    FAILURE = "failure"
    CHOICES: ClassVar[Sequence[tuple[Any, ...]]] = (
        (ALWAYS, "Always", "gray"),
        (FAILURE, "On failure", "red"),
    )


class PveStorageTypeChoices(ChoiceSet):
    """PVE storage backends a :class:`netbox_guests.models.PveStorage` row can declare (the
    ``type`` of ``/storage``). Only what the pipeline realizes is listed."""

    PBS = "pbs"
    CHOICES: ClassVar[Sequence[tuple[Any, ...]]] = ((PBS, "Proxmox Backup Server", "blue"),)


class LxcFeatureChoices(ChoiceSet):
    """LXC feature flags (the PVE ``features=`` key). ``nesting`` is what lets a container run
    containers (podman/docker) and is the one most guests need; the rest widen the container's
    access to host facilities and are granted per guest, never fleet-wide."""

    NESTING = "nesting"
    KEYCTL = "keyctl"
    FUSE = "fuse"
    MOUNT = "mount"
    MKNOD = "mknod"
    CHOICES: ClassVar[Sequence[tuple[Any, ...]]] = (
        (NESTING, "nesting", "green"),
        (KEYCTL, "keyctl", "blue"),
        (FUSE, "fuse", "cyan"),
        (MOUNT, "mount", "orange"),
        (MKNOD, "mknod", "red"),
    )
