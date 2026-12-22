# SPDX-License-Identifier: AGPL-3.0-or-later
# Hand-authored migration (NetBox disables makemigrations in production). Verify with:
#   python manage.py makemigrations netbox_guests --check --dry-run   (on a dev/ephemeral NetBox)
#
# BackupJob covers every key PVE 9.2 stores on a /cluster/backup job (operator 2026-12-22, OMG
# Meta card 495: "it's supposed to have full coverage"):
# * a guest can be in several jobs: GuestProfile.backup_job (FK) becomes backup_jobs (M2M); each
#   existing link is copied before the FK is dropped, and the reverse copies the first link back;
# * selection (vmid / all / pool), pool and excluded_guests for PVE's all/exclude/pool keys;
# * the remaining vzdump options, each blank or null (= not set on PVE) on every existing row.
# storage becomes optional because PVE takes a dump directory instead.
from __future__ import annotations

from typing import TYPE_CHECKING, Any

import django.contrib.postgres.fields
import django.core.validators
from django.db import migrations, models

if TYPE_CHECKING:
    from django.db.backends.base.schema import BaseDatabaseSchemaEditor
    from django.db.migrations.operations.base import Operation
    from django.db.migrations.state import StateApps


def copy_links_forward(apps: StateApps, schema_editor: BaseDatabaseSchemaEditor) -> None:
    del schema_editor
    profile_model: Any = apps.get_model("netbox_guests", "GuestProfile")
    for profile in profile_model.objects.filter(backup_job__isnull=False):
        profile.backup_jobs.add(profile.backup_job_id)


def copy_links_back(apps: StateApps, schema_editor: BaseDatabaseSchemaEditor) -> None:
    del schema_editor
    profile_model: Any = apps.get_model("netbox_guests", "GuestProfile")
    for profile in profile_model.objects.filter(backup_jobs__isnull=False).distinct():
        profile.backup_job = profile.backup_jobs.order_by("pk").first()
        profile.save(update_fields=["backup_job"])


def _blank_text(max_length: int, help_text: str, verbose_name: str | None = None) -> models.CharField[str]:
    kwargs: dict[str, Any] = {"verbose_name": verbose_name} if verbose_name else {}
    return models.CharField(max_length=max_length, blank=True, default="", db_default="", help_text=help_text, **kwargs)


class Migration(migrations.Migration):
    dependencies: list[tuple[str, str]] = [("netbox_guests", "0015_guestmount_moved_from_path")]

    operations: list[Operation] = [
        migrations.AddField(
            model_name="guestprofile",
            name="backup_jobs",
            field=models.ManyToManyField(blank=True, related_name="+", to="netbox_guests.backupjob"),
        ),
        migrations.RunPython(copy_links_forward, copy_links_back),
        migrations.RemoveField(model_name="guestprofile", name="backup_job"),
        migrations.AlterField(
            model_name="guestprofile",
            name="backup_jobs",
            field=models.ManyToManyField(
                blank=True,
                help_text="The scheduled backup jobs on this guest's node that list it. A job that backs up all "
                "guests needs no link. A job is only deleted once no guest is linked to it.",
                related_name="guests",
                to="netbox_guests.backupjob",
            ),
        ),
        migrations.AlterField(
            model_name="backupjob",
            name="storage",
            field=models.CharField(
                blank=True,
                help_text="PVE storage the backups are written to. Set this or a dump directory, not both.",
                max_length=255,
            ),
        ),
        migrations.AddField(
            model_name="backupjob",
            name="selection",
            field=models.CharField(
                db_default="vmid",
                default="vmid",
                help_text="Which guests: those linked to the job (PVE vmid), every guest on the node but the "
                "excluded ones (all), or one PVE pool (pool).",
                max_length=8,
            ),
        ),
        migrations.AddField(
            model_name="backupjob",
            name="pool",
            field=_blank_text(64, "The PVE pool backed up. Set exactly when the selection is one pool."),
        ),
        migrations.AddField(
            model_name="backupjob",
            name="excluded_guests",
            field=models.ManyToManyField(
                blank=True,
                help_text="Guests a job that backs up all guests leaves out (PVE exclude).",
                related_name="backup_exclusions",
                to="netbox_guests.guestprofile",
            ),
        ),
        migrations.AddField(
            model_name="backupjob",
            name="run_on_node_only",
            field=models.BooleanField(
                db_default=False,
                default=False,
                help_text="Set PVE's node key to this node, so the job runs only there.",
            ),
        ),
        migrations.AddField(
            model_name="backupjob",
            name="comment",
            field=_blank_text(512, "The job's comment in PVE."),
        ),
        migrations.AddField(
            model_name="backupjob",
            name="dumpdir",
            field=_blank_text(255, "Directory the backups are written to, instead of a storage.", "dump directory"),
        ),
        migrations.AddField(
            model_name="backupjob",
            name="tmpdir",
            field=_blank_text(255, "Directory for temporary files.", "temporary directory"),
        ),
        migrations.AddField(
            model_name="backupjob",
            name="compress",
            field=_blank_text(8, "Compression; blank keeps PVE's default (none)."),
        ),
        migrations.AddField(
            model_name="backupjob",
            name="zstd",
            field=models.PositiveSmallIntegerField(
                blank=True, null=True, help_text="Zstandard threads; 0 uses half the node's cores."
            ),
        ),
        migrations.AddField(
            model_name="backupjob",
            name="pigz",
            field=models.PositiveSmallIntegerField(
                blank=True, null=True, help_text="pigz threads for gzip; 0 uses gzip itself, 1 half the cores."
            ),
        ),
        migrations.AddField(
            model_name="backupjob",
            name="bwlimit",
            field=models.PositiveIntegerField(
                blank=True,
                null=True,
                help_text="I/O bandwidth limit in KiB/s; 0 is none.",
                verbose_name="bandwidth limit",
            ),
        ),
        migrations.AddField(
            model_name="backupjob",
            name="ionice",
            field=models.PositiveSmallIntegerField(
                blank=True,
                null=True,
                help_text="I/O priority, 0-8 (8 is idle).",
                validators=[django.core.validators.MaxValueValidator(8)],
                verbose_name="I/O priority",
            ),
        ),
        migrations.AddField(
            model_name="backupjob",
            name="lockwait",
            field=models.PositiveIntegerField(
                blank=True, null=True, help_text="Minutes to wait for the global lock.", verbose_name="lock wait"
            ),
        ),
        migrations.AddField(
            model_name="backupjob",
            name="stopwait",
            field=models.PositiveIntegerField(
                blank=True, null=True, help_text="Minutes to wait for a guest to stop.", verbose_name="stop wait"
            ),
        ),
        migrations.AddField(
            model_name="backupjob",
            name="stdexcludes",
            field=models.BooleanField(
                blank=True,
                null=True,
                help_text="Leave out temporary and log files.",
                verbose_name="standard excludes",
            ),
        ),
        migrations.AddField(
            model_name="backupjob",
            name="exclude_paths",
            field=django.contrib.postgres.fields.ArrayField(
                base_field=models.CharField(max_length=255),
                blank=True,
                default=list,
                help_text="Paths or patterns left out of container backups (PVE exclude-path).",
                size=None,
            ),
        ),
        migrations.AddField(
            model_name="backupjob",
            name="remove",
            field=models.BooleanField(blank=True, null=True, help_text="Prune old backups by the keep settings."),
        ),
        migrations.AddField(
            model_name="backupjob",
            name="protected",
            field=models.BooleanField(blank=True, null=True, help_text="Mark each backup protected."),
        ),
        migrations.AddField(
            model_name="backupjob",
            name="prune_keep_all",
            field=models.BooleanField(blank=True, null=True, help_text="Keep every backup. Not with a keep count."),
        ),
        migrations.AddField(
            model_name="backupjob",
            name="prune_keep_last",
            field=models.PositiveIntegerField(blank=True, null=True, help_text="Keep the last N backups."),
        ),
        migrations.AddField(
            model_name="backupjob",
            name="prune_keep_hourly",
            field=models.PositiveIntegerField(
                blank=True, null=True, help_text="Keep the last backup of each of the last N hours."
            ),
        ),
        migrations.AddField(
            model_name="backupjob",
            name="prune_keep_daily",
            field=models.PositiveIntegerField(
                blank=True, null=True, help_text="Keep the last backup of each of the last N days."
            ),
        ),
        migrations.AddField(
            model_name="backupjob",
            name="prune_keep_weekly",
            field=models.PositiveIntegerField(
                blank=True, null=True, help_text="Keep the last backup of each of the last N weeks."
            ),
        ),
        migrations.AddField(
            model_name="backupjob",
            name="prune_keep_monthly",
            field=models.PositiveIntegerField(
                blank=True, null=True, help_text="Keep the last backup of each of the last N months."
            ),
        ),
        migrations.AddField(
            model_name="backupjob",
            name="prune_keep_yearly",
            field=models.PositiveIntegerField(
                blank=True, null=True, help_text="Keep the last backup of each of the last N years."
            ),
        ),
        migrations.AddField(
            model_name="backupjob",
            name="fleecing_enabled",
            field=models.BooleanField(
                blank=True, null=True, help_text="Cache changed VM blocks on a fleecing storage during the backup."
            ),
        ),
        migrations.AddField(
            model_name="backupjob",
            name="fleecing_storage",
            field=_blank_text(64, "PVE storage for fleecing images. Needed when fleecing is on."),
        ),
        migrations.AddField(
            model_name="backupjob",
            name="performance_max_workers",
            field=models.PositiveSmallIntegerField(
                blank=True,
                null=True,
                help_text="VM I/O workers at once, 1-256.",
                validators=[
                    django.core.validators.MinValueValidator(1),
                    django.core.validators.MaxValueValidator(256),
                ],
            ),
        ),
        migrations.AddField(
            model_name="backupjob",
            name="performance_pbs_entries_max",
            field=models.PositiveIntegerField(
                blank=True,
                null=True,
                help_text="Container entries held in memory at once when backing up to PBS.",
                validators=[django.core.validators.MinValueValidator(1)],
                verbose_name="performance PBS entries max",
            ),
        ),
        migrations.AddField(
            model_name="backupjob",
            name="mailto",
            field=_blank_text(255, "Addresses or users the legacy sendmail path mails, comma-separated.", "mail to"),
        ),
        migrations.AddField(
            model_name="backupjob",
            name="mailnotification",
            field=_blank_text(
                8, "When the legacy sendmail path mails; blank keeps PVE's default (always).", "mail notification"
            ),
        ),
        migrations.AddField(
            model_name="backupjob",
            name="script",
            field=_blank_text(255, "Hook script path on the node."),
        ),
    ]
