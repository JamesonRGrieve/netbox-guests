# SPDX-License-Identifier: AGPL-3.0-or-later
from __future__ import annotations

from typing import TYPE_CHECKING

from django.db import migrations, models

if TYPE_CHECKING:
    from django.db.migrations.operations.base import Operation


class Migration(migrations.Migration):

    dependencies: list[tuple[str, str]] = [
        ("netbox_guests", "0006_custom_fields_to_profile"),
    ]

    operations: list[Operation] = [
        migrations.AddField(
            model_name="guestprofile",
            name="protection",
            field=models.BooleanField(
                default=False,
                db_default=False,
                help_text="PVE protection flag: the guest and its disks cannot be removed until "
                "it is cleared. Set on control-plane guests.",
            ),
        ),
    ]
