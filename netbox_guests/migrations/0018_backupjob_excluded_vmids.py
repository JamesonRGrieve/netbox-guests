# SPDX-License-Identifier: AGPL-3.0-or-later
# Hand-authored additive migration (NetBox disables makemigrations in production). Verify with:
#   python manage.py makemigrations netbox_guests --check --dry-run   (on a dev/ephemeral NetBox)
#
# Adds BackupJob.excluded_vmids (Zephyrex Infrastructure, 2026-12-26): VMIDs with no NetBox guest, such as the build
# runners, that an all-guests job leaves out. Schema only and purely additive: every existing row gets an empty list,
# so each job's derived exclude is unchanged.
from __future__ import annotations

from typing import TYPE_CHECKING

import django.contrib.postgres.fields
import django.core.validators
from django.db import migrations, models

if TYPE_CHECKING:
    from django.db.migrations.operations.base import Operation


class Migration(migrations.Migration):
    dependencies: list[tuple[str, str]] = [("netbox_guests", "0017_guest_operations")]

    operations: list[Operation] = [
        migrations.AddField(
            model_name="backupjob",
            name="excluded_vmids",
            field=django.contrib.postgres.fields.ArrayField(
                base_field=models.PositiveIntegerField(
                    validators=[
                        django.core.validators.MinValueValidator(100),
                        django.core.validators.MaxValueValidator(999999999),
                    ]
                ),
                blank=True,
                default=list,
                help_text="VMIDs with no guest in NetBox that a job backing up all guests leaves out (PVE exclude).",
                size=None,
                verbose_name="excluded VMIDs",
            ),
        ),
    ]
