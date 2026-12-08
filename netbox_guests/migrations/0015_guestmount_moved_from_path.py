# SPDX-License-Identifier: AGPL-3.0-or-later
# Hand-authored additive migration (NetBox disables makemigrations in production). Verify with:
#   python manage.py makemigrations netbox_guests --check --dry-run   (on a dev/ephemeral NetBox)
#
# Adds GuestMount.moved_from_path: the path a storage volume was first mounted at before the guest's
# data was moved onto it and the mount repathed on purpose (operator 2026-12-08: "Typed field, then
# forget"). It replaces the pipeline's written list of such guests. Blank on every existing row;
# db_default keeps the column insertable by code that predates it.
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = (("netbox_guests", "0014_backupjob_pbs_change_detection_mode"),)

    operations = (
        migrations.AddField(
            model_name="guestmount",
            name="moved_from_path",
            field=models.CharField(
                max_length=255,
                blank=True,
                default="",
                db_default="",
                help_text=(
                    "The path this volume was first allocated and mounted at, when the guest's existing data was then "
                    "moved onto it and the mount repathed to `path` on purpose. Empty: the mount was never repathed."
                ),
            ),
        ),
    )
