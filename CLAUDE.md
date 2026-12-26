# netbox-guests — Agent Operating Guide

Adapted from the sibling `../netbox-system-services` plugin (same engineering + test
discipline), re-targeted to **Proxmox guests** instead of management-plane services.

`netbox-guests` is an **AGPL-3.0** NetBox 4.6 plugin: a **native source of truth for Proxmox
guests** (LXC containers + KVM VMs), consumed by the `jamesonrgrieve/proxmox` Tofu provider to
*create* guests — **superseding the `netbox-proxbox` sync** (Proxmox→NetBox, wrong direction,
fields unused).

**Approach (operator decision 2026-09-27, superseding 2026-06-17): real plugin models, no core
fork.** Both guest kinds are modeled on core `virtualization.virtual-machine`; the network intent
is **native** — `VMInterface` (multi-NIC, MAC, 802.1Q `untagged_vlan`) + `ipam.IPAddress` on the
interface. Everything else PVE needs is a **model owned by this plugin**:

| Model | Scope | Holds |
|---|---|---|
| `GuestProfile` | OneToOne → VirtualMachine | guest kind, VMID, node, pool, storage, boot behaviour, scheduling priority (`cpu_units` for both kinds; KVM `balloon` + `memory_shares`, shares needing a balloon below the VM's memory), the LXC half, the KVM half, OpenBao *references* |
| `GuestInterfaceConfig` | OneToOne → VMInterface | `bridge` + explicit `gateway` — the only per-NIC facts with no native home |
| `GuestMount` | FK → VirtualMachine | repeating `mpN` |
| `GuestDevice` | FK → VirtualMachine | repeating `devN` / raw-LXC passthrough |
| `BackupJob` | FK → node (`dcim.Device`) | a PVE scheduled vzdump job (`/cluster/backup/<id>`), every key PVE 9.2 stores on one (blank or null = not set, PVE's default); its guest list is derived from `GuestProfile.backup_jobs` (M2M) or, for an all-guests job, from `excluded_guests`, never typed |
| `GuestNodeMove` | FK → VirtualMachine | a one-shot move to the node the GuestProfile names: `source_node`, `pbs_storage` both nodes mount, `allow_isolated_bridge`, `landed`; one open (not landed) row per guest |
| `GuestRollbackBackup` | FK → VirtualMachine | a one-shot rollback-point backup: unique `label`, `storage`, `notes`, optional `node` (blank = the guest's) |
| `GuestVolumeMove` | FK → VirtualMachine | a one-shot move of one volume (`rootfs`/`mpN` for a container; `scsiN`/`virtioN`/`sataN`/`efidiskN` for a VM) to `target_storage`; unique per (guest, volume) |
| `PveStorage` | FK → node (`dcim.Device`) | a PVE storage definition (`/storage/<id>`), today a PBS datastore: server (`ipam.IPAddress`), port, datastore, username, password's OpenBao path, public cert fingerprint |

The 2026-06-17 decision put the PVE scalars in typed **custom fields**. They were typed, but they
were still `extras.CustomField` rows — values in a JSON column, so `node` had no referential
integrity, `vmid` had no uniqueness, and a container could carry KVM-only intent that PVE would
silently ignore. The models fix exactly that. `customfields.py` and migration `0002` remain only
until a later migration drops the fields; **do not add a field there — add a column to the model.**

**Why it matters:** the `hv/pve` Tofu module hardcodes `ip/gw = 192.168.{floor(vlan/10)}.{octet}`
and `vmid = vlan*1000+octet` because it computes addressing from vlan+octet. That formula cannot
express routable fleets (e.g. a CT on routable space like `203.0.113.x`). Explicit per-guest
`vmid`/`ip`/`gw`/`node`/`storage` here let the module read **literals** and de-hardcode. See
`DESIGN.md`.

**Secret policy (load-bearing):** the guest root credential is referenced by an OpenBao **path**
custom field (`root_credential_bao_path`); the password value is **never** stored in NetBox.
NetBox holds the structure; OpenBao holds the secret.

---

## Key Directives / Rules

### DO, ALWAYS:
- If functionality won't work without a parameter, make it a **required positional** parameter —
  never an optional one with an inline presence check.
- Any time you modify a source file, ensure its accompanying test under `netbox_guests/tests/`
  contains **comprehensive tests for the change WITHOUT MOCKS**, so `manage.py test
  netbox_guests` discovers them, and update any `.md` in the same directory that references the
  changed code.
- Write concise code (avoid obvious comments; use one-liners where possible).
- Critically analyze requirements and ask all necessary clarifying questions before implementing
  or refactoring.
- Phrase documentation for yourself (AI) and for autistic/ADHD humans: a clear architectural
  summary you could reconstruct the code from with 95% accuracy, with minimal snippets — **not**
  usage examples (the browsable REST/GraphQL schema is the usage reference).

### DO NOT, EVER, UNDER ANY CIRCUMSTANCE:
- Make assumptions, or answer with "is likely", "probably", or "might be".
- Store a guest root password or any other secret in a model field or custom field. Only a
  logical reference/path that keys OpenBao (`root_credential_bao_path`).
- Put the structured net intent in a JSON custom field. `vlan` → `VMInterface.untagged_vlan`,
  `ip` → `ipam.IPAddress` on the interface, `mac` → `VMInterface.mac_address`; only `bridge` +
  explicit `gateway` are interface custom fields.
- Re-introduce a `config_context` blob or a CustomField-used-as-data-blob — the thing this plugin
  retires.
- Use frame-local or thread-local state instead of passing data via parameters.
- Skip a failing test instead of fixing the root cause.
- Fix broken functionality while keeping the broken path as a fallback.
- **Mock the database, the ORM, the NetBox API test client, or any integration path.** Tests run
  against a **real test database** via NetBox's Django test framework — use real model instances
  (including real `virtualization` Cluster/VirtualMachine/VMInterface and real `extras`
  CustomField). Only pure utility functions may use mocks for isolation.

### Python / Django Guidelines:
- Import children of `datetime`: `from datetime import date` — **never** `import datetime`.
- Imports are package-relative inside `netbox_guests` (`from .models import GuestMount`), never
  `from netbox_guests.models import ...`. Imports of core use the real package path
  (`from virtualization.models import VirtualMachine`).
- Models inherit `netbox.models.NetBoxModel` (custom fields, tags, journaling, change logging,
  GraphQL — for free).
- **SPDX header on every source file**: `# SPDX-License-Identifier: AGPL-3.0-or-later`.

---

## Architecture (NetBox 4.6 plugin)

| File | Responsibility |
|------|----------------|
| `__init__.py` | `PluginConfig` — name `netbox_guests`, `base_url='guests'`, min/max NetBox version (tracks the sibling fleet; bump in lockstep when prod upgrades) |
| `customfields.py` | SUPERSEDED — the legacy CF SPECS + `install`/`uninstall`, retained until a later migration removes the fields |
| `models.py` | `GuestProfile`, `GuestInterfaceConfig`, `GuestMount`, `GuestDevice`, `BackupJob`, `PveStorage`, and the one-shot operations `GuestNodeMove`, `GuestRollbackBackup`, `GuestVolumeMove` |
| `choices.py` | `DeviceKindChoices`, `GuestTypeChoices`, `PveBiosChoices`, `LxcFeatureChoices` (real enumerations replacing the CustomFieldChoiceSets), `BackupModeChoices`, `BackupNotificationModeChoices`, `PveStorageTypeChoices` (`pbs`) |
| `migrations/0001_initial.py` | `GuestMount` table (hand-authored; verify with `makemigrations --check --dry-run`) |
| `migrations/0002_custom_fields.py` | legacy: `RunPython(install, uninstall)` — installs the CFs |
| `migrations/0005_…` | `GuestProfile` + `GuestInterfaceConfig` tables, unique-VMID constraint |
| `migrations/0006_custom_fields_to_profile.py` | `RunPython(forward, backward)` — copies each guest's CF values into its profile. Idempotent (skips a guest that already has one) and reversible (writes the values back into `custom_field_data`). Reads `custom_field_data` directly, so it does not depend on the CF definitions still existing |
| `migrations/0008_backupjob.py` | `BackupJob` table + unique `(node, job_id)` + nullable `GuestProfile.backup_job` (PROTECT); purely additive |
| `migrations/0010_pvestorage.py` | `PveStorage` table + unique `(node, storage_id)`; purely additive |
| `migrations/0017_guest_operations.py` | the three one-shot operation tables, one open node move per guest (partial unique), unique `(guest, volume)`; purely additive |
| `migrations/0018_backupjob_excluded_vmids.py` | `BackupJob.excluded_vmids` (typed VMIDs with no NetBox guest); purely additive |
| `api/serializers.py`, `api/views.py`, `api/urls.py` | REST API (`NetBoxModelViewSet`) — endpoints `/api/plugins/guests/{mounts,devices,profiles,interface-configs,backup-jobs,storages,node-moves,rollback-backups,volume-moves}/`; `backup-jobs` exposes the derived, read-only `vmids`; the three operations expose the guest's `vmid` (and a volume move its `guest_type`) |
| `filtersets.py` | `NetBoxModelFilterSet`: `virtual_machine_id`/`virtual_machine`, `mp`, `read_only`, search |
| `tables.py`, `forms.py`, `navigation.py`, `views.py`, `urls.py` | UI layer (generic NetBox views; `detail.py`'s shared detail page, except BackupJob's own `backupjob.html`: fields in cards, unset vzdump settings left out, and the guests the job backs up) |
| `graphql/__init__.py` | placeholder (no bespoke GraphQL type; `NetBoxModel` still exposes auto GraphQL) |

### Models — the guest SoT
- **Core `virtualization.virtual-machine`** (both LXC + KVM): native `name` (= real hostname,
  no `tofu-` prefix), `cluster` (FK — the PVE node/cluster), `status`, `role`, `vcpus`, `memory`,
  `disk`, `primary_ip`, `tags`.
- **`GuestProfile.guest_type`** (container | vm) distinguishes the two and decides which half of
  the profile applies; `clean()` rejects the other half.
- **Net intent (native):** one `VMInterface` per NIC + `ipam.IPAddress`; `bridge` + `gateway` live
  on `GuestInterfaceConfig` (the only homeless net fields).
- **PVE scalars (`GuestProfile` columns):** `vmid` (unique fleet-wide), `node` (FK → `dcim.Device`,
  PROTECT), `pool`, `storage`, `onboot`, `start`, `sandbox_of` (FK → the prod guest this copies),
  `description_template`, `manage_journald` (bool, default false, `db_default`; the pipeline
  manages the guest's journald drop-in only where true; migration 0012); LXC: `swap`, `unprivileged` (default **true**), `features`, `ostemplate`;
  KVM: `template`, `image`, `iso`, `bios`, `cpu_type`, `sockets`, `numa`, `agent`, `cloud_init`.
- **Credentials:** `bao_secret_path` plus `has_admin_password` / `has_admin_token` /
  `has_db_password` / `has_secret_key`. A path and four existence flags — never a value.
- **`GuestMount`** (FK → VirtualMachine): `mp`, `volume`, `path`, `read_only`; unique per
  `(virtual_machine, mp)`; CASCADE on VM delete. The host-side existence of the backing
  volume/dir is owned by Ansible/host bootstrap, not here.
- **`BackupJob`** (FK → node `dcim.Device`, PROTECT): `job_id` (unique per node — each PVE host is
  its own cluster), `storage`, `schedule` (systemd calendar, node-local time), `mode`
  (snapshot/suspend/stop), `enabled`, `notes_template`, `repeat_missed`, `notification_mode`, and
  every other `/cluster/backup` key (0016): `selection` (vmid/all/pool, PVE keeps one), `pool`,
  `excluded_guests`, `excluded_vmids` (0018), `run_on_node_only`, `comment`, `dumpdir` (or `storage`, exactly one), `tmpdir`,
  `compress`, `zstd`, `pigz`, `bwlimit`, `ionice`, `lockwait`, `stopwait`, `stdexcludes`,
  `exclude_paths`, `remove`, `protected`, the `prune_keep_*` counts, `fleecing_*`, `performance_*`,
  `mailto`, `mailnotification`, `script`. Left out: `starttime`/`dow` (PVE turns them into
  `schedule`) and the run-time switches `stop`/`quiet`. **Guest lists are derived:** `vmids` from the
  profiles in `GuestProfile.backup_jobs` (M2M, so a guest can be in several jobs; empty unless the
  selection is vmid) and `exclude` from `excluded_guests` plus the typed `excluded_vmids` (the union,
  unique and sorted; empty unless the selection is all). `excluded_vmids` holds only VMIDs with no NetBox guest on the
  job's node (build runners stay out of NetBox), each once, in PVE's range 100–999999999, and only on an all job; the
  page lists them under "Guests left out" as "Not in NetBox". A job
  with linked guests cannot be deleted (a `pre_delete` guard, as PROTECT did for the old FK). The
  links are checked in both forms, both serializers and an `m2m_changed` backstop: the guest needs a
  `vmid`, the job runs on the guest's `node`, and its selection fits (vmid to list, all to exclude).
  Realized by the `hv/pve` Tofu module as `/cluster/backup/<job_id>`.
- **`PveStorage`** (FK → node `dcim.Device`, PROTECT): `storage_id` (unique per node), `type`
  (`pbs`), `server` (FK → `ipam.IPAddress`, PROTECT), `port` (8007), `datastore`, `username`,
  `bao_secret_path` (the PBS user's password, key `password`; never the value), `fingerprint`
  (public SHA-256 cert fingerprint, `RegexValidator` 32 hex octets; blank until the server
  exists), `content` (`backup`), `enabled`. Realized by `hv/pve` as `/storage/<storage_id>`;
  `BackupJob.storage` names it.

- **One-shot guest operations** (operator, 2026-12-22, qq #344, for Tofu): `GuestNodeMove`, `GuestRollbackBackup`
  and `GuestVolumeMove` (migration 0017) each ask the pipeline for one operation on one guest. Each needs a
  GuestProfile with a `vmid`; the VMID, the guest kind and a move's destination node come from that profile, and the
  API returns `vmid` (and, for a volume move, `guest_type`) beside the nested guest. Filters: `virtual_machine_id`,
  `virtual_machine` (name), `tenant_id`, `tenant` (the guest's). API: `/api/plugins/guests/{node-moves,
  rollback-backups,volume-moves}/`. Deleting a row never touches the guest or what the operation made. A guest's OS
  override is NetBox's own `VirtualMachine.platform`, not a field here.

The application/service layer that runs *on* a guest is the sibling `../netbox-services`
(`ServiceInstance.parent` → this VM, or a raw-OS `dcim.Device`).

---

## Testing (NO MOCKS — real DB, NetBox test framework)

- Tests live in `netbox_guests/tests/`, one module per layer (`test_models.py`, `test_api.py`,
  `test_filtersets.py`) plus `test_customfields.py` (asserts the data migration installed the CFs
  + choice sets on the right content types). `tests/utils.py` holds `make_vm`.
- Use NetBox's base classes from `utilities.testing`: `APIViewTestCases.*` (explicit CRUD mixins —
  no GraphQL type yet). They exercise model, API, and filters against a **real test database**.
- The `(virtual_machine, mp)` unique constraint means API `create_data` rows each use a distinct
  `mp`.
- **Never skip a failing test** — fix the root cause.
- **Run**: `python /opt/netbox/app/netbox/manage.py test netbox_guests --keepdb -v2`
  (or `pytest` with `pytest-django` + `DJANGO_SETTINGS_MODULE=netbox.settings`).
- **Verification owed (cannot run offline):** `makemigrations netbox_guests --check --dry-run`
  on an ephemeral NetBox, and a full test run — the custom-field model field names
  (`object_types`, `related_object_type`) target NetBox 4.6 and must be confirmed against the
  pinned version. `test_customfields.py` is the loud signal if they drift.

---

## Licensing
- **AGPL-3.0-or-later**, SPDX header in every file (SOP → *Code Quality and Testing*).

## Gate and ratchets

Never run lint, type checks or tests on the desktop. The gate runs on a build runner under a Chief of Staff GO, on an
ephemeral NetBox at prod's release with every SI 186 plugin loaded (SOP *Testing a NetBox Plugin on a Build Runner*),
in two tiers; the slow tier runs only once the fast tier is green at that SHA.

- **Fast:** `tools/test_ratchet.py`, `ruff format --check` (zero diff, hard), then the measured metrics: `ruff check`,
  `basedpyright --strict` (app and tests counted apart), `--verifytypes` (needs `netbox_guests/py.typed`), `vulture
  --min-confidence 80` and `tools/ratchet.py scan`; then `tools/ratchet.py check fast`.
- **Slow:** `makemigrations netbox_guests --check --dry-run`, the suite under coverage (`[tool.coverage]` in
  `pyproject.toml`), then `tools/ratchet.py check slow` and `final`.

`.ratchet-baseline.json` holds every metric; a metric may improve and never regress. The gate never writes the
baseline: a seed or an improvement fails the run with the whole baseline printed between `RATCHET_BASELINE_BEGIN` and
`RATCHET_BASELINE_END`, and that block is committed as the new baseline. `tools/ratchet.py` and `tools/test_ratchet.py`
are byte-identical copies of netbox-host's reference (checked by md5); change them there first.
