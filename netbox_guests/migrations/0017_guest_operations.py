# SPDX-License-Identifier: AGPL-3.0-or-later
# Hand-authored additive migration (NetBox disables makemigrations in production). Verify with:
#   python manage.py makemigrations netbox_guests --check --dry-run   (on a dev/ephemeral NetBox)
#
# Adds the one-shot guest operations Tofu reads (operator, 2026-12-22, qq #344): GuestNodeMove, GuestRollbackBackup
# and GuestVolumeMove. Schema only and purely additive: no existing row changes, and a rollback to the previous
# release leaves tables it never reads.
from __future__ import annotations

from typing import TYPE_CHECKING, Any

import django.core.validators
import django.db.models.deletion
import taggit.managers
import utilities.json
from django.db import migrations, models

if TYPE_CHECKING:
    from django.db.migrations.operations.base import Operation

STORAGE_ID = django.core.validators.RegexValidator(
    "^[A-Za-z0-9][A-Za-z0-9_.-]*$", "A PVE storage id: letters, digits, '_', '.' and '-'."
)


def _netbox_fields() -> list[tuple[str, Any]]:
    return [
        ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False)),
        ("created", models.DateTimeField(auto_now_add=True, blank=True, null=True)),
        ("last_updated", models.DateTimeField(auto_now=True, blank=True, null=True)),
        (
            "custom_field_data",
            models.JSONField(blank=True, default=dict, encoder=utilities.json.CustomFieldJSONEncoder),
        ),
    ]


def _tags() -> tuple[str, Any]:
    return ("tags", taggit.managers.TaggableManager(through="extras.TaggedItem", to="extras.Tag"))


class Migration(migrations.Migration):
    dependencies: list[tuple[str, str]] = [
        ("extras", "__first__"),
        ("dcim", "__first__"),
        ("virtualization", "__first__"),
        ("netbox_guests", "0016_backupjob_full_coverage"),
    ]

    operations: list[Operation] = [
        migrations.CreateModel(
            name="GuestNodeMove",
            fields=[
                *_netbox_fields(),
                (
                    "pbs_storage",
                    models.CharField(
                        max_length=64,
                        validators=[STORAGE_ID],
                        help_text="PVE id of the PBS storage both nodes mount.",
                    ),
                ),
                (
                    "allow_isolated_bridge",
                    models.BooleanField(
                        default=False,
                        help_text="Allow the move when the guest's bridge on the destination node has no uplink.",
                    ),
                ),
                (
                    "landed",
                    models.BooleanField(
                        default=False,
                        help_text="The move has applied. A landed row is no longer the guest's open request.",
                    ),
                ),
                ("description", models.CharField(blank=True, max_length=255)),
                (
                    "source_node",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="dcim.device",
                        help_text="The node the guest is on now.",
                    ),
                ),
                (
                    "virtual_machine",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="node_moves",
                        to="virtualization.virtualmachine",
                        help_text="The guest to move. Its GuestProfile names the destination node, VMID and root "
                        "storage.",
                    ),
                ),
                _tags(),
            ],
            options={
                "verbose_name": "guest node move",
                "verbose_name_plural": "guest node moves",
                "ordering": ["virtual_machine", "pk"],
            },
        ),
        migrations.AddConstraint(
            model_name="guestnodemove",
            constraint=models.UniqueConstraint(
                fields=("virtual_machine",),
                condition=models.Q(landed=False),
                name="netbox_guests_guestnodemove_one_open_per_guest",
                violation_error_message="The guest already has an open node move.",
            ),
        ),
        migrations.CreateModel(
            name="GuestRollbackBackup",
            fields=[
                *_netbox_fields(),
                (
                    "label",
                    models.SlugField(max_length=100, unique=True, help_text="Unique name of this rollback point."),
                ),
                (
                    "storage",
                    models.CharField(
                        max_length=64,
                        validators=[STORAGE_ID],
                        help_text="PVE id of the PBS storage the backup goes to.",
                    ),
                ),
                ("notes", models.TextField(blank=True, help_text="Notes stored with the backup.")),
                (
                    "node",
                    models.ForeignKey(
                        blank=True,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="dcim.device",
                        help_text="The node to take the backup on. Blank = the guest's node.",
                    ),
                ),
                (
                    "virtual_machine",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="rollback_backups",
                        to="virtualization.virtualmachine",
                        help_text="The guest to back up. Its GuestProfile gives the VMID.",
                    ),
                ),
                _tags(),
            ],
            options={
                "verbose_name": "guest rollback backup",
                "verbose_name_plural": "guest rollback backups",
                "ordering": ["label"],
            },
        ),
        migrations.CreateModel(
            name="GuestVolumeMove",
            fields=[
                *_netbox_fields(),
                (
                    "volume",
                    models.CharField(
                        max_length=32,
                        validators=[
                            django.core.validators.RegexValidator(
                                "^(rootfs|mp[0-9]+|scsi[0-9]+|virtio[0-9]+|sata[0-9]+|efidisk[0-9]+)$",
                                "rootfs, mpN, scsiN, virtioN, sataN or efidiskN.",
                            )
                        ],
                        help_text="The volume to move, as PVE names it: rootfs, mpN, scsiN, virtioN, sataN or "
                        "efidiskN.",
                    ),
                ),
                (
                    "target_storage",
                    models.CharField(
                        max_length=64,
                        validators=[STORAGE_ID],
                        help_text="PVE id of the storage the volume moves to.",
                    ),
                ),
                ("description", models.CharField(blank=True, max_length=255)),
                (
                    "virtual_machine",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="volume_moves",
                        to="virtualization.virtualmachine",
                        help_text="The guest whose volume moves. Its GuestProfile gives the VMID and the guest kind.",
                    ),
                ),
                _tags(),
            ],
            options={
                "verbose_name": "guest volume move",
                "verbose_name_plural": "guest volume moves",
                "ordering": ["virtual_machine", "volume"],
            },
        ),
        migrations.AddConstraint(
            model_name="guestvolumemove",
            constraint=models.UniqueConstraint(
                fields=("virtual_machine", "volume"), name="netbox_guests_guestvolumemove_unique_guest_volume"
            ),
        ),
    ]
