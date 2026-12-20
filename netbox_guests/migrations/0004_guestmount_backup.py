# SPDX-License-Identifier: AGPL-3.0-or-later
from __future__ import annotations

from typing import TYPE_CHECKING

from django.db import migrations, models

if TYPE_CHECKING:
    from django.db.migrations.operations.base import Operation


class Migration(migrations.Migration):
    dependencies: list[tuple[str, str]] = [("netbox_guests", "0003_guestdevice")]

    operations: list[Operation] = [
        migrations.AddField(
            model_name="guestmount",
            name="backup",
            field=models.BooleanField(default=False, help_text="Include in vzdump backups (backup=1)."),
        ),
    ]
