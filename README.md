# timeshift-btrfs-sync

`timeshift-btrfs-sync` backs up Timeshift Btrfs snapshots and can restore either one backup or a complete UUID-validated backup chain into the configured Timeshift repository. It can pull from or restore to another machine over SSH, or operate locally on the same machine. All restore directions use the same Btrfs, metadata, validation, and safety logic; only the selected backup and Timeshift endpoints change.

## ⚠️ Disclaimer / Liability

**Use this script at your own risk.**

The author takes **no responsibility or liability** for any data loss, service disruption, misconfiguration, service outage, missed backups, credential exposure, or other damage that may occur from using this script.

Before running it in production, you **must**:

- Read the entire source code
- Understand exactly what it does (and what it does *not* do)
- Review and adapt it to your own environment
- Test it carefully in a non‑production setup

By using this script, **you accept full responsibility** for its effects.

⚠️ AI-assisted / vibe-coded experimental software. Use at your own risk.

## Disclaimer

This project is AI-assisted / vibe-coded software created as a hobby project. It has not been professionally audited and may contain bugs, unsafe behavior, data-loss issues, security problems, or incorrect assumptions.

You are responsible for reviewing the code, testing it in a safe environment, making backups, and understanding what it does before using it on real data. The author is not responsible for damage, data loss, broken systems, security issues, or other problems caused by using this software.

---

## Choose the current source application

This source release is **0.2.27**. With Python **3.11 or newer**, run the normal Python script from the extracted project root:

```bash
python3 timeshift_btrfs_sync.py --version
python3 timeshift_btrfs_sync.py --help
python3 timeshift_btrfs_sync.py init-config --profile remote-roundtrip --path ./config.toml
# Edit every path, host and retention setting before contacting a machine.
python3 timeshift_btrfs_sync.py sync --config ./config.toml --dry-run
```

**No venv, pip installation or PyInstaller build is required for core source use.** The script forwards every command/flag to the same CLI used by `python3 -m timeshift_btrfs_sync` and the installed `ts-btrfs` command. It preserves argument handling, exit codes, locks, validation and destructive-action confirmations. Shared help uses the command name `ts-btrfs`; replace that prefix with `python3 timeshift_btrfs_sync.py` in its examples.

Keep [timeshift_btrfs_sync.py](timeshift_btrfs_sync.py) beside the complete `timeshift_btrfs_sync/` package directory; extract the full project ZIP rather than copying the launcher alone. Python imports the adjacent package even though the launcher has the same base name. You can run it from another directory using an absolute path:

```bash
python3 /path/to/TimeShift-BTRFS-Sync/timeshift_btrfs_sync.py --help
```

The launcher does not change your working directory. Relative CLI/config/output paths keep the existing CLI interpretation from the directory where you run it; existing maintenance guards still require absolute metadata paths. The Btrfs roots `source.snapshot_root`, `source.cache_root` and `destination.target_root` must always be absolute. Use absolute configuration and data paths for scheduled jobs.

The launcher has a Python shebang and executable permission, so `./timeshift_btrfs_sync.py --help` also works on Linux when your extractor preserves that permission. If needed, use `chmod +x timeshift_btrfs_sync.py`; explicit `python3 timeshift_btrfs_sync.py` does not need the executable bit.

Optional MQTT notifications/live monitoring still need `paho-mqtt` available to the selected Python interpreter. Install it using your normal environment or distribution packages if those features are enabled; they are disabled in the examples by default. SMTP and local mailx mode need no extra Python package, while mailx mode still needs its external utility and configured MTA. Btrfs, Timeshift, SSH/sudo and optional mbuffer/sshpass remain external system tools. A launcher does not supply these dependencies or configure services. PyInstaller is needed only when building a binary. See [INSTALL.md](INSTALL.md) for both direct-source and optional venv/install/build workflows.

The project ZIP contains no prebuilt executable. Use the Python script above, install the package, or build your own `ts-btrfs` executable from this source as described in [INSTALL.md](INSTALL.md).

All eight complete configuration examples are under `timeshift_btrfs_sync/data/`. `python3 -m timeshift_btrfs_sync` remains supported, and after installation `ts-btrfs` exposes the same commands. All other command examples in this README can use the script prefix above.


## Data Loss Warning

This application can perform destructive operations, including deleting Btrfs subvolumes, snapshots, and backup data. Always test with dry-runs first, check the generated plans, and keep a separate working backup.

## License

MIT License. See [`LICENSE`](LICENSE).

## What it does

`source.mode` is used only by normal sync/source commands: `ssh` reads Timeshift snapshots through SSH and `local` reads them on the current machine. Restore direction is selected separately by `[restore] mode`: `local`, `ssh`, or `ssh-target`.

`timeshift-btrfs-sync` is a destination-pull backup tool for Timeshift Btrfs snapshots. It runs on the backup/destination machine, connects to the source over SSH by default, or uses local source mode on the same machine, and transfers Timeshift snapshots with `btrfs send` / `btrfs receive`.

It supports full and incremental backup sends, Timeshift snapshot discovery, copying each snapshot date’s shared Timeshift `info.json`, writable source snapshots through a read-only send cache, restoring one backup or a full post-common backup chain to Timeshift’s native layout, safe paired retention pruning, optional automatic Timeshift on-demand snapshots, split logs, MQTT notifications, and email notifications with optional log attachments.

### Command topology: the most important configuration rule

Normal `sync` and `restore` deliberately interpret the configuration differently:

| Command | Timeshift side | Backup side | Setting that selects SSH |
|---|---|---|---|
| `sync` with `source.mode = "local"` | Local | Local | SSH is not used. |
| `sync` with `source.mode = "ssh"` | SSH host | Local | `[source].mode` and `[ssh]`. |
| `restore` with `restore.mode = "local"` | Local | Local | SSH is not used. |
| `restore` with `restore.mode = "ssh"` | Local | SSH host | `[restore].mode` and `[ssh]`; this is pull restore. |
| `restore` with `restore.mode = "ssh-target"` | SSH host | Local | `[restore].mode` and `[ssh]`; this is push restore. |

`sync` **never writes the backup destination over SSH**. `destination.target_root` is always local during `sync`. Therefore a pull-restore profile with `restore.mode = "ssh"` must not be used to create the backup: during restore that same path is read on the SSH host, but during sync it would have been written locally. The app refuses this command/config combination instead of silently creating a different repository.

For a reversible remote round trip, run both commands on the backup machine with one SSH host:

```toml
[source]
mode = "ssh"

[restore]
mode = "ssh-target"

[ssh]
host = "the-timeshift-source.example.lan"
```

This means: pull Timeshift snapshots from that SSH host into the local backup, then push the local backup back to that same SSH Timeshift host. For pull restore, use a separate `restore-pull` profile on the Timeshift machine; its SSH host is the backup machine.

Eight complete commented profiles live in `timeshift_btrfs_sync/data/`. Each covers all **108 supported settings**, either as an active value or a commented optional example. Credentials and mutually exclusive alternatives stay commented; do not enable every example together. In particular, `config.example.toml` contains `[mail].use_mailx_util = false` and `to_addr = ""` in its `[mail]` section. See [Configuration](#configuration) and [Config reference](#config-reference) for every option.

| Profile for `init-config --profile` | Complete example | Run on | Intended workflow |
|---|---|---|---|
| `sync` | [config.example.toml](timeshift_btrfs_sync/data/config.example.toml) | Backup host | SSH Timeshift → local backup; local restore default |
| `remote-roundtrip` | [config.remote-roundtrip.example.toml](timeshift_btrfs_sync/data/config.remote-roundtrip.example.toml) | Backup host | SSH Timeshift → local backup → same SSH Timeshift |
| `restore-pull` | [config.restore-pull.example.toml](timeshift_btrfs_sync/data/config.restore-pull.example.toml) | Local Timeshift host | SSH backup → local Timeshift |
| `local-backup` | [example-config-local-backup.toml](timeshift_btrfs_sync/data/example-config-local-backup.toml) | Timeshift host with backup mounted | Local Timeshift → local backup |
| `remote-pull` | [example-config-remote-pull.toml](timeshift_btrfs_sync/data/example-config-remote-pull.toml) | Backup host | SSH Timeshift → local backup |
| `local-restore` | [example-config-local-restore.toml](timeshift_btrfs_sync/data/example-config-local-restore.toml) | Timeshift host with backup mounted | Local backup → local Timeshift |
| `remote-push-restore` | [example-config-remote-push-restore.toml](timeshift_btrfs_sync/data/example-config-remote-push-restore.toml) | Backup host | Local backup → SSH Timeshift |
| `remote-pull-restore` | [example-config-remote-pull-restore.toml](timeshift_btrfs_sync/data/example-config-remote-pull-restore.toml) | Local Timeshift host | SSH backup → local Timeshift |

`remote-pull` is a backup profile; choose `remote-push-restore` to send that backup back to its SSH Timeshift host. The four restore-only examples disable `manual_snapshot.enabled`, which belongs to normal sync; restore ignores that switch and offers the separate explicit `--create-pre-restore-snapshot` option. Existing cleanup consent, ownership checks and default dry-run mode apply.

To generate `config.example.toml` from this source version, run from the extracted project root:

```bash
python3 -m timeshift_btrfs_sync --version
python3 -m timeshift_btrfs_sync init-config --profile sync --path ./config.example.toml
```

The default `init-config` profile is also `sync`. Existing output files are preserved unless `--force` is explicitly given. Generated templates come from the version of the command you actually invoke: an older installed `ts-btrfs` does not pick up an extracted source release automatically. Compare `ts-btrfs --version` with the source command above if a generated config lacks current options. The original preserved executable cannot generate current profiles without its missing runtime and a current rebuild.

```bash
python3 -m timeshift_btrfs_sync init-config --profile local-backup --path ./local-backup.toml
python3 -m timeshift_btrfs_sync init-config --profile remote-pull --path ./remote-pull.toml
python3 -m timeshift_btrfs_sync init-config --profile local-restore --path ./local-restore.toml
python3 -m timeshift_btrfs_sync init-config --profile remote-push-restore --path ./remote-push-restore.toml
python3 -m timeshift_btrfs_sync init-config --profile remote-pull-restore --path ./remote-pull-restore.toml
```

Edit mount paths, SSH host/account, privileges and retention before use. The explicit workflow examples use `/mnt/system/timeshift-btrfs/snapshots` on the Timeshift side and `/mnt/backup/timeshift-btrfs` on the backup side. For pull restore the backup path and optional state file are remote, while `lock_file` and `log_dir` stay local. Restore requires the local lock parent to exist; prepare the explicitly configured local directory before running it. Native Timeshift restore requires `@`, optionally `@home`, under one snapshot root on one filesystem. A home-only/custom backup is not a Timeshift system snapshot, and split-filesystem root/home restore is outside the supported layout.

## Live MQTT snapshot progress and Home Assistant

Live monitoring is optional and independent of existing completion mail/MQTT notifications. Install the MQTT dependency through `python -m pip install -r requirements.txt` in your activated venv (see INSTALL.md), then configure:

```toml
name = "Desktop Timeshift backup"

[mqtt]
host = "homeassistant.local"
port = 1883
username = "mqtt-user"
password_file = "/home/example_user/.config/ts-btrfs-mqtt.password"
qos = 1
timeout = 10
enabled = false  # Existing completion notifications; independent of live status.

[mqtt_monitor]
enabled = true
topic_prefix = "timeshift-btrfs-sync"
heartbeat_interval = 60
expire_after = 180
discovery = true
discovery_prefix = "homeassistant"
events = true
manufacturer = "TimeShift-BTRFS-Sync"
measure_transfers = true
progress_interval = 1
```

This is a fragment to merge into your complete configuration; do not duplicate tables. All eight complete examples include every monitoring option, disabled by default. `[mqtt_monitor]` reuses `[mqtt]` host/port/username/password/password_file/client_id/QoS/timeout. Its enablement, topics and retention are separate from `[mqtt].enabled`, `.topic`, `.retain` and notification filters. Leave existing completion notification settings as you prefer. A missing `name` falls back to the TOML filename without its suffix. Canonical config path plus local hostname determine the stable hashed backup ID, so equal filenames in different directories and jobs on different machines stay separate. Symlinks to the same config share its ID; moving a config or changing hostname creates a new HA device.

Run your ordinary real backup command, for example:

```bash
python3 -m timeshift_btrfs_sync sync --config ./config.toml --run --prune --yes-delete
```

Monitoring starts after the existing exclusive local backup lock is acquired, before inventory or transfer work. A duplicate launch emits only a `duplicate_run` event and cannot replace the owner's live status or last result. Real standalone `prune` publishes the same live metrics for cleanup, with zero transfer dates. Dry-runs, restore and listing do not publish live backup status. Sync and standalone prune using the same config share its device/current/latest-run record; the payload `operation` distinguishes them. Existing completion notifications retain their own behavior for those commands.

The initial total comes from the existing source inventory and retained queue: no stream-size estimate, send dry pass or extra byte preflight is needed. A real sync refreshes the complete Timeshift/JSON/Btrfs inventory after every completed date, before replanning the next one. This metadata refresh works with local and SSH sources and uses the existing Timeshift busy wait. It adds metadata reads, not data reads for stream sizing. New dates and changed O/H/D/W/M/B retention selection can grow or shrink remaining work. Already completed dates stay counted even if removed from the source or no longer selected by their tags. Valid immutable completed backups are not resent just to update a progress count. Changed or non-readonly parent identities lose their in-run trust and must pass the existing lineage checks again.

**A snapshot is one Timeshift date**, with all configured payloads (such as `@` and `@home`) and `info.json` complete. Two payload sends count as one completed snapshot. Source/destination dates already fully synced before this run and dates below the established sync floor are excluded from the transfer total. Existing `--limit` remains a payload limit checked between whole dates: a two-payload date can cross `--limit 1` and still appears as `1 / 1` snapshots. Confirmed unavailable source dates are counted separately as skipped, never as transferred. Dry-run reports planned snapshot dates without claiming completion. Existing `transferred`, `full syncs`, `incremental syncs` and transfer-list entries still count payloads; the new `snapshot progress` line counts dates.

The current total is always **completed dates + remaining planned dates**. For example, `5 / 23` becomes `5 / 22` if an unsent date is no longer retained, then finishes `22 / 22`. If a new date becomes eligible it can become `5 / 24` and finish `24 / 24`. Completed work is retained throughout these updates. A failed second payload or failed metadata copy does not complete the date. Whole-date recovery invalidates its failed version's metrics before retrying. Failures keep truthful partial counts, such as `21 / 22`; the app never turns an actual failure into `22 / 22`. Unexpected unfinished work with a normal CLI return is labeled `incomplete` by monitoring. A cleanup failure can correctly report `failed` with all snapshot transfers complete.

### Cleanup counts and combined progress

When `--prune` or `prune_after_sync = true` requests cleanup, the manufacturer card shows three separate bars: transfer dates, cleanup jobs, and overall steps. No extra monitoring setting is needed. Standalone real `prune --config ./config.toml --run --yes-delete` also publishes cleanup/overall progress while holding the same exclusive lock. It cannot delete redundant-only extras, which still require a successful sync in this invocation.

The first cleanup total is an **estimate**, calculated once the normal source inventory and transfer queue are ready. The app reuses `build_prune_plan` and the redundant-date selectors against a disposable projection of the current state plus queued future sends. It does not run a second send, probe data sizes, authorize deletion, save projected state, or add inventory calls for the forecast. Source inventory/queue refreshes update the estimate as dates/tags change. The card keeps the first estimate alongside the current expected count.

At cleanup start, existing reconciliation and current Timeshift/UUID checks refresh the real paired/source-only plans. Each enabled redundant cache/destination stage then refreshes its physical inventory and replaces its own estimate before processing candidates. Totals can shrink or grow. The same protections, fresh identity/absence checks, successful-sync restriction and `--yes-delete` consent still decide every deletion. A forecast is never permission to delete.

**One cleanup job is one snapshot date workflow**, rather than one Btrfs child subvolume. Paired retention is one job covering all required destination, optional source send-cache and app-created source Timeshift deletions, plus state removal. It completes only when every required action succeeds. Each source-only legacy, redundant cache-only or redundant destination-only date is a separate job. For example, deleting `@`, `@home` and their date container on both paired sides completes one paired job. This matches the whole-date backup model. Existing CLI per-side deletion summaries remain available when individual side totals are needed. Ordinary source H/D/W/M/B snapshot retention remains managed by Timeshift.

The card displays confirmed cleanup jobs / current expected jobs, evaluated items, blocked/unconfirmed items, current group/date and the item number reached. Evaluated includes refusals; it is not a deletion count. A partial paired deletion remains pending and preserves state for retry. Blocked or failed work never advances the confirmed bar. An incomplete inventory remains unknown rather than becoming a fabricated zero. `cleanup_status` is `planning`, `estimated`, `running`, `complete`, `incomplete`, `unverified` or `disabled`. An unchecked forecast or unfinished cleanup produces monitor result `incomplete` even if the command returned normally; the existing CLI return behavior and completion-message format remain unchanged. Such a run does not replace retained last success.

**Overall steps = transfer-date jobs + cleanup-date jobs**, with **completed steps = confirmed transferred dates + confirmed cleanup jobs**. Each is equally weighted; this is not a byte percentage or estimate of remaining time. Planning/inventory/wait/logging are included in runtime but are not separate counted steps. Completed work remains counted when pending plans change; for example `4 / 10` can become `4 / 8` if two pending jobs disappear, or `4 / 12` if two are added. A percentage can decrease when work is added. Unknown component totals keep the overall total unknown. Zero selected work is shown as `0 / 0` with no invented 100%; incomplete percentages are rounded down.

The existing status/result JSON attributes expose these counters without adding or renaming discovery sensors:

| Attribute | Meaning |
|---|---|
| `cleanup_enabled`, `cleanup_status` | Whether requested, and current plan/execution status |
| `cleanup_total`, `cleanup_completed`, `cleanup_remaining` | Current expected, confirmed complete, and still-pending cleanup jobs; unknown totals use `null` |
| `cleanup_processed`, `cleanup_blocked` | Distinct evaluated jobs and blocked/unconfirmed jobs |
| `cleanup_initial_total`, `cleanup_initial_plan_estimated` | First known count and whether it was a forecast |
| `cleanup_plan_estimated` | At least one group's current plan is still provisional |
| `cleanup_current_snapshot`, `cleanup_current_group`, `cleanup_current_number` | Active date, paired/source/cache/destination group and evaluated-item ordinal |
| `cleanup_groups` | Per-group total/completed/blocked/estimated breakdown |
| `overall_total_steps`, `overall_completed_steps`, `overall_remaining_steps` | Combined current work and confirmed progress |
| `overall_plan_estimated`, `overall_progress_basis`, `cleanup_progress_basis` | Provisional flag and explicit counting units |
| `operation` | `sync` or standalone `prune` |

Manufacturer remains the only card selector: every matching config keeps its own counts, runtime and last-success metadata. Older compatible scripts without cleanup/overall fields still display their existing transfer metrics; absent cleanup fields are not invented. Replace the whole supplied card YAML to receive these sections.

| Topic under `<topic_prefix>/<backup_id>/` | Meaning | Retained |
|---|---|---|
| `status` | Running/terminal state, heartbeat and current transfer/cleanup/overall counters | Never |
| `last_result` | Most recent completed real run, including failures/interruption | Yes |
| `events` | Started, completed, failed or duplicate launch | Never |

Payloads contain `backup_id`, `backup_name`, `hostname`, unique `run_id`, version, timestamps, status/phase, current snapshot/subvolume, total/completed/remaining/skipped/failed snapshot counts, whole-run runtime, cumulative streamed bytes and whole-run average speed. The total is `null` and progress is `planning` until inventory is ready. With `measure_transfers = true` (default when live monitoring is enabled), actual Btrfs send-stream bytes handed to receive are counted during the active payload, after mbuffer when it is used or directly from send output otherwise. This uses Linux kernel pipe splice, with a bounded-copy fallback, and does not reread snapshot files or depend on Btrfs verbose output. Counts include failed/retried attempts because they really transferred bytes. They measure stream traffic, not disk allocation, SSH framing or receive success. `average_speed_bytes_per_second` is cumulative streamed bytes divided by full CLI elapsed time, recalculated for every live packet; it is not an average of snapshot speeds. Byte callbacks are throttled by `progress_interval` (default one second) and coalesced by the existing asynchronous publisher. Setting `measure_transfers = false` retains the direct pipeline and legacy confirmed-known-payload totals; `bytes_complete = false` then labels missing payload measurements. This remains a snapshot-count progress bar, not a byte percentage. Runtime starts at CLI entry before argument/config loading and path preparation, includes inventory, Timeshift waits, transfers, cleanup and completion notifications, and freezes when work finalizes. Its own final bounded MQTT drain and interpreter startup/teardown are outside that timestamp. Status is `running`, `success`, `failed`, `interrupted` or `incomplete`; Ctrl+C retains CLI exit 130.

A daemon worker publishes every `heartbeat_interval` seconds, plus coalesced snapshot/phase changes. Inventory and a long send can block the backup thread while heartbeats continue. Network/DNS failures or missing paho do not fail replication. Final publishing gets at most one second to drain before the app releases its lock. If that expires, the worker is cancelled from issuing further publishes, including when a slow connect later returns; packets already on the wire can still arrive late. Delivery is best effort: an outage, slow broker or abrupt process exit can lose events/final packets; there is no on-disk MQTT queue or guaranteed last-will failure assertion. Consumers can use run IDs/timestamps to distinguish runs. Existing completion notification timeouts remain independent. No extra mail/Pushover/start alerts are enabled by this feature; `events = false` disables lifecycle events while retaining live status.

When `discovery = true`, retained MQTT Discovery creates one Home Assistant device per config with fourteen sensors: live status/progress/completed/expected/remaining/failed snapshots, transferred bytes, run average speed, runtime, current snapshot, started time, heartbeat, last result and last successful run. Both real sync and standalone prune use this device; its last success refers to its latest successful monitored operation. Last result and the separate `/last_success` topic are retained and do not expire. Only a successful completed real run updates last success; later failed/interrupted/incomplete runs leave that history intact. Brokers must permit this topic, and an undelivered message cannot update the retained history. Existing successful last-result data is a card fallback until a new successful run publishes the dedicated sensor.

Live sensors expire after `expire_after` seconds without updates, including normal idle expiry after completion. This means **unknown/unavailable**, not proof of backup failure; check the separate retained last result. Keep `expire_after` greater than `heartbeat_interval`. Non-retained live state prevents stale running state being replayed after a restart. These settings follow [Home Assistant MQTT sensor expiry](https://www.home-assistant.io/integrations/sensor.mqtt/) and [MQTT Discovery](https://www.home-assistant.io/integrations/mqtt/#mqtt-discovery).

### One Markdown card for every backup job

Paste the complete [home-assistant/manufacturer-monitor.yaml](home-assistant/manufacturer-monitor.yaml) into a Home Assistant **Manual** card. It is one built-in Markdown card like the Syncerate overview: running/success/failed/other counts, then one entry per backup config with current snapshot and payload, phase, transfer/cleanup/overall progress, initial/current cleanup expectations, current cleanup item, blocked counts, failed/skipped transfers, bytes transferred so far, run-average speed, full script runtime, heartbeat, last-success time and latest result/error. No custom card or per-job `BACKUP_ID` editing is required.

For every backup config in one group, use the same manufacturer value:

```toml
[mqtt_monitor]
enabled = true
discovery = true
manufacturer = "My backup group"
measure_transfers = true
progress_interval = 1
```

Edit the existing table; do not add a duplicate. Configure the broker under `[mqtt]`. In the Markdown card, change **only this one line** to select the group:

```jinja
{% set manufacturer = 'My backup group' -%}
```

The heading, matching devices, status counters, backup names, measurements, runtimes and result timestamps all follow that manufacturer automatically. No backup names, hosts, MQTT topics, unique IDs or entity IDs need to be entered in the card. The match uses the HA device registry manufacturer and is exact/case-sensitive; payload fields cannot move a device into another group. `manufacturer` defaults to `TimeShift-BTRFS-Sync` for older configs. It must be a nonempty string without control characters; surrounding whitespace is trimmed. It is a grouping label, not a job identity or credential.

Run a real monitored sync after changing a config so retained MQTT Discovery refreshes the existing device's manufacturer. Every config keeps its own canonical-path/hostname job ID, sensor IDs, topics and retained history. Several configs or machines can share a manufacturer without merging jobs; give different groups different values. Monitoring/discovery must be enabled for this update. Existing completion notifications remain independent.

Status, last-result and last-success discovery attributes include `live_preview_role`. The card uses those roles before old name/suffix fallbacks, so fully renamed entity IDs and friendly labels work after current discovery/state data has arrived. User device names are respected. Older producers can keep their suggested suffixes/friendly labels until they expose explicit roles.

Other scripts can share the manufacturer if they expose compatible status/result sensors and metrics. The card accepts snapshot fields (`total_snapshots`, `completed_snapshots`, etc.), dataset fields (`total_datasets`, `completed_datasets`, etc.) and generic fields (`total`, `completed`, `failed`, `skipped`, `item_unit`, `transferred_bytes`, `current_item`). It reads runtime from `runtime_seconds`, errors/status/run identity from the status/result attributes, and finish/success timestamps from `ended_at`, `completed_at` or `finished_at`. Unknown unsupported fields remain unknown; assigning the same manufacturer does not translate an arbitrary protocol. Roles are `status`, `last_result` and `last_success`; the application's MQTT attribute templates preserve every original incoming metric while adding the role.

Each entry is a backup job's current/latest run with its separately retained last success. This is not an unlimited history of every past invocation; older overwritten last-result packets cannot be reconstructed from manufacturer metadata.

The card lists all discovered backup jobs, including their current snapshot date/payload. It does not publish a history of individual snapshot names. Progress counts dates only after all configured payloads and info.json complete. Expected total is completed dates plus the current remaining retention-selected plan, refreshed at completed-date and source-recovery inventory checkpoints. Deleted hourly/daily/weekly/monthly snapshots and changed tags can shrink or grow that remaining plan; completed run history is preserved. It is not an unsynchronized background filesystem scan on every heartbeat. With byte measurement enabled, transferred bytes include the active stream and retries; unknown/partial legacy values are labeled when measurement is disabled. A no-op shows `0 / 0` without an invented percentage.

Live availability uses each sensor's configured MQTT expiry. A known unfinished newer run with an expired heartbeat shows **HEARTBEAT LOST / outcome unknown**, rather than borrowing an older success. A matching/newer retained result can resolve stale live state. `incomplete` and `interrupted` remain distinct outcomes. Retained results are labeled historical whenever they are used; they do not establish current activity.

Updates follow measured-byte callbacks (default one-second minimum), snapshot/phase changes and MQTT heartbeats (default 60 seconds during idle/wait periods). Slow broker calls coalesce changes rather than blocking replication. The domain-wide `states.sensor` scan can be limited by HA to one render per second; `now()` is not needed to invent expiry. See [HA template updates](https://www.home-assistant.io/docs/templating/states/#how-often-templates-update), [device manufacturer lookup](https://www.home-assistant.io/template-functions/device_attr/), and the [Markdown card](https://www.home-assistant.io/dashboards/markdown/). The original per-job dashboard below remains available for customized layouts.

### Optional fixed per-job dashboard

Use the built-in-card view in [home-assistant/dashboard.yaml](home-assistant/dashboard.yaml). No custom cards are required. Get this config's ID without contacting the broker:

```bash
python3 -c 'import socket,sys; from timeshift_btrfs_sync.monitor import backup_identity; print(backup_identity(sys.argv[1], socket.gethostname()))' ./config.toml
```

Replace `BACKUP_ID` in the dashboard with that exact ID and paste it as a manual HA dashboard view. Discovery suggests entity IDs `sensor.<backup_id>_<field>`; check actual entity IDs if HA has renamed them or added a collision suffix. Duplicate the cards with each other config's ID for a multi-backup dashboard. Broker credentials must allow writes to your status prefix and `homeassistant/sensor/<backup_id>/.../config` (or your discovery prefix). Monitoring does not change sudo/Btrfs permissions.

[home-assistant/automations.yaml](home-assistant/automations.yaml) supplies optional heartbeat-loss and long-runtime notices, both **disabled initially**. Replace IDs, tune the two-hour runtime example and enable only the automations you want. The heartbeat-loss condition requires a last-seen running status, so normal post-success expiry does not alert. The examples use [Home Assistant automation YAML](https://www.home-assistant.io/docs/automation/yaml/) and the dashboard uses its [built-in Markdown card](https://www.home-assistant.io/dashboards/markdown/). Heartbeat loss can indicate broker/network trouble, not confirmed data loss. Existing mail/MQTT completion filters remain unchanged.

## Waiting for source Timeshift

Use the normal command; no extra flag or config setting is needed:

```bash
python3 -m timeshift_btrfs_sync sync --config ./config.toml --run --prune --yes-delete
```

If local or SSH source Timeshift refuses startup with `Another instance of this application is running (PID=…)`, the app prints the PID and waits **60 seconds** before each retry. It keeps waiting until Timeshift accepts the command. Press **Ctrl+C** to cancel; the CLI exits with status 130 and releases its app lock normally. There is no automatic timeout. An open Timeshift GUI can hold the same lock as a scheduled hourly/daily job; the message alone cannot tell which is running. If the wait persists, check Timeshift on the source machine. The app does not kill that process or alter Timeshift's locks. See [Timeshift's startup lock check](https://github.com/linuxmint/timeshift/blob/master/src/Core/Main.vala) and [PID lock implementation](https://github.com/linuxmint/timeshift/blob/master/src/Utility/AppLock.vala).

Each retry rebuilds the **whole source inventory**, including Timeshift names/tags/comments, readable `info.json`, snapshot_root and cache_root Btrfs identities. Data from a busy attempt is discarded. The existing planner then selects retained snapshots and incremental parents from the refreshed view, accounting for new dates, expired dates and changed O/H/D/W/M/B tags. Inventory reads during transfer recovery use the same wait; these lock waits do not consume `source_change_retry_count`, which still limits actual source-change recovery events. Timeshift can start again later, so the existing live UUID checks and recovery remain necessary.

Standalone source listing, `test-source`, and an app-requested on-demand creation also wait on that exact startup denial. Successful sync on-demand creation is followed by the existing full inventory refresh. Unexpected or translated messages, SSH/permission failures and other Timeshift errors still stop required discovery immediately; optional discovery keeps its existing handling of unrelated errors. A failed create is retried only when it was denied at startup, before work began. Combined destructive delete-and-verify commands are never replayed automatically. `list-snapshots` keeps its existing read-only diagnostic fallback to native Btrfs/JSON when Timeshift listing is unavailable.

## Safety model

The safe defaults are intentionally conservative:

- `default_dry_run = true` previews changes unless `--run` is passed. In strict dry-run mode the app does not prepare the destination, create lock/state directories, run `btrfs receive`, or delete/prune snapshots.
- Destination pruning only deletes when `--run --yes-delete` is used.
- Incremental parents are verified with Btrfs UUID metadata before use.
- Automatic source-side manual snapshot creation requires source identity and sync-parent viability checks before Timeshift is changed.
- Restore refuses to overwrite an existing Timeshift date, intersects the configured physical Timeshift and backup timestamp trees newest-first, requires real Btrfs payloads on both sides, prefers exact state/cache Btrfs lineage, securely falls back to matching same-date `info.json` `sys-uuid`/`type`, always creates an exact receiver-side full seed before later incrementals, exposes writable CoW snapshots in Timeshift’s native layout, and commits only after every payload and metadata check succeeds.
- Normal/user-created Timeshift on-demand snapshots are not pruned unless explicitly enabled.
- **No safety check is skipped because a value is unknown.** An identity that cannot be read is retried once and then treated as "not proven": the item is stopped or the run fails with the reason. Work that is deliberately left for a later retry ends the run as **completed with warnings** (exit code 4), never as a plain success; see [Exit codes and completed with warnings](#exit-codes-and-completed-with-warnings).
- The app does not manage destination Btrfs compression; mount the receiving Btrfs filesystem/subvolume with compression enabled if you want compressed destination storage.

For normal backup, prune, cache cleanup, and Timeshift manual-snapshot operations, the source machine needs passwordless sudo only for Btrfs and Timeshift:

```sudoers
ts-btrfs-sync-user ALL=(root) NOPASSWD: /usr/bin/btrfs *
ts-btrfs-sync-user ALL=(root) NOPASSWD: /usr/bin/timeshift *
```

This is enough because Timeshift listing/creation, Btrfs send, Btrfs metadata checks, read-only cache creation, and source send-cache cleanup use those two commands. Per-snapshot Timeshift `info.json` files are read with ordinary non-sudo `cat`; the SSH/source user therefore needs normal path traversal and file read permission.

The `restore` command additionally scans physical timestamp directories and control files, then creates and renames an ordinary Timeshift date directory and writes its regular `info.json`. The simplest supported setup is to run a local restore as root. For an unprivileged restore, grant narrow source-side passwordless sudo for `/usr/bin/test`, `/usr/bin/ls`, `/usr/bin/base64`, `/usr/bin/mkdir`, `/usr/bin/tee`, `/usr/bin/chmod`, `/usr/bin/mv`, `/usr/bin/rm`, and `/usr/bin/rmdir`, plus the configured Btrfs and Timeshift commands. The backup-side endpoint also needs `test`, `ls`, and `base64` through `destination.sudo` for its read-only physical scan of any folder or file this account cannot read directly. For SSH-target restore these source permissions must exist on the remote Timeshift account; for SSH pull the backup scan permissions must exist on the remote backup account. The app prefixes individual commands and does not require passwordless `sh` or `bash`; granting a general shell is not recommended.

## Remote `info.json` permissions and persistent source mount

The app runs on the backup/destination machine, but `info.json` is read on the source machine by the unprivileged account configured as `[ssh].user`. This is the account the destination uses for the SSH connection. It is not necessarily the local user or `root` account running `ts-btrfs` on the destination.

The combined inventory records the effective source account name and UID without opening another SSH connection. If a required `info.json` cannot be read, the terminal and normal log error include a line like:

```text
remote SSH source account used by this destination: btrbk-source (uid 1001)
```

That exact account must be able to:

- traverse every parent directory leading to `source.snapshot_root` (`x`/search permission);
- list `source.snapshot_root` (`r-x`), because the combined inventory enumerates the timestamp directories in one shell loop;
- traverse each timestamp directory;
- read `<source.snapshot_root>/<date>/info.json`.

A file can be mode `0644` and still be unreadable when one parent such as `/media/<desktop-user>` is mode `0750`. Root may read it locally while the unprivileged SSH account receives `Permission denied`. Diagnose the first blocked component on the source host with:

```bash
sudo -u btrbk-source -- namei -l \
  /path/to/timeshift-btrfs/snapshots/<date>/info.json
```

For a reliable unattended backup source, a privileged administrator should mount the Btrfs filesystem at a stable system path through `/etc/fstab` instead of relying on a private desktop mount below `/media/<user>`. Example for the Btrfs top-level tree:

```bash
sudo install -d -m 0755 /mnt/example-system
sudo blkid
sudoedit /etc/fstab
```

Example `/etc/fstab` entry:

```fstab
UUID=<BTRFS-FILESYSTEM-UUID> /mnt/example-system btrfs defaults,subvolid=5 0 0
```

Mount it and grant the configured SSH account only the access it needs:

```bash
sudo mount /mnt/example-system

# Search-only permission through private parent directories.
sudo setfacl -m u:btrbk-source:--x /mnt/example-system
sudo setfacl -m u:btrbk-source:--x /mnt/example-system/timeshift-btrfs

# The inventory must be able to list the snapshot dates.
sudo setfacl -m u:btrbk-source:r-x \
  /mnt/example-system/timeshift-btrfs/snapshots

# Confirm the exact file is readable as the SSH account.
sudo -u btrbk-source -- cat \
  /mnt/example-system/timeshift-btrfs/snapshots/<date>/info.json
```

Replace `btrbk-source` with the name printed by the application and use its printed UID when checking ownership or ACL results. The mount does not have to be owned by the backup account; it only has to be accessible to that account by name/UID through normal mode bits or a narrow ACL. Btrfs normally keeps Unix ownership in filesystem metadata, so do not rely on FAT/NTFS-style `uid=` or `gid=` mount options to remap ownership. After changing the mount path, update `source.snapshot_root` and `source.cache_root` in the config.

## Source sudoers and source cleanup

`destroy-leftovers --delete-source` keeps the source sudoers model narrow. On the source host it uses passwordless `sudo btrfs` only for Btrfs metadata and subvolume deletion. It does not require passwordless `find`, `test`, `rm`, `mkdir`, or `cat`.

Source cache payloads and timestamp containers are Btrfs subvolumes. Cleanup deletes child cache subvolumes first and then deletes the timestamp parent with `btrfs subvolume delete`. The app does not use ordinary-directory cleanup as a fallback. If a configured cache path is an ordinary non-empty directory, cleanup stops and requires manual inspection.


## Destination layout

The destination `target_root` is the backup job folder. The app creates and owns:

```text
<target_root>/snapshots/                         Btrfs snapshots-root subvolume
<target_root>/snapshots/<date>/                   Btrfs date subvolume
<target_root>/snapshots/<date>/info.json         shared Timeshift control file
<target_root>/snapshots/<date>/@                 received root subvolume, when configured
<target_root>/snapshots/<date>/@home             received home subvolume, when configured
<target_root>/.ts-btrfs-sync/                    state.json, lock file, logs
```

Timeshift uses one `info.json` for the whole snapshot date. It sits beside `@` and optional `@home`; there is not a second combined metadata file to create. The app captures that one file once and writes it once after every subvolume configured for the date has completed. This works with `subvolumes = ["@", "@home"]`, `subvolumes = ["@"]`, or `subvolumes = ["@home"]`.

The destination `target_root`, its managed `snapshots/` child, and every `snapshots/<date>` container must be Btrfs subvolumes. If `target_root` is missing and `destination.create_target_root = true`, the app creates it with `btrfs subvolume create`. Missing `snapshots/` is also created with `btrfs subvolume create`, but unlike state, lock, and optional log helpers it never falls back to `mkdir`. Each date container is created and exact-probed as a Btrfs subvolume before `btrfs receive`. Existing ordinary date folders, files, or symlinks directly below `snapshots/` are refused as an unsupported layout and must be inspected and moved or removed manually. A bulk destination index miss is not enough to classify a date as ordinary: the app first runs an exact `btrfs subvolume show` probe and accepts/adds a real subvolume to the current index.

`state.json` records successfully received snapshots and the metadata needed for incremental sends. Do not manually delete `state.json` while a job is running. Use the guarded `clear-state` command when you intentionally want to remove the configured state file after a failed transfer or before a controlled state-recovery run. Do not delete only `snapshots/` while keeping the corresponding state file.

State schema version 4 (version 3 files are read and written back as 4; 0.2.20 and older cannot read version 4) stores every managed path relative to the configured root that owns it, plus the optional `tracked_dates` map described under [Tracked dates](#tracked-dates-everything-in-the-cache-or-backup-is-in-statejson):

```json
{
  "source_path": "2026-07-15_05-00-02/@",
  "send_path": "2026-07-15_05-00-02/@",
  "send_path_kind": "source-cache",
  "parent_source_path": "2026-07-15_04-00-02/@",
  "parent_source_path_kind": "source-cache",
  "destination_path": "snapshots/2026-07-15_05-00-02/@"
}
```

`source_path` is always relative to `source.snapshot_root`. `send_path` is resolved under `source.cache_root` when `send_path_kind = "source-cache"`, or under `source.snapshot_root` when `send_path_kind = "timeshift-original-readonly"`. `parent_source_path` follows the same rule through `parent_source_path_kind`. `destination_path` remains relative to `destination.target_root`.

This lets you move or remount `source.snapshot_root`, `source.cache_root`, or the whole destination target, then update those roots in the config. State paths resolve below the new locations. Btrfs UUID identity is still required before a moved send-cache or Timeshift path can be used as an incremental parent. `state.json` must use schema version 4 (or 3, which is upgraded) and root-relative managed paths; unsupported versions, absolute stored paths, missing ownership kinds, and mismatching snapshot/subvolume suffixes are rejected.

During `sync` and before standalone `prune`, mutable Timeshift metadata for already-synced snapshots is refreshed from the latest `timeshift --list`. This updates snapshot-level `tags`, `comment`, `created`, and `path` in `state.json` without re-sending data and without changing Btrfs UUID, parent-chain, send-path, destination-path, or status fields. This lets retention follow Timeshift when it later promotes or changes flags such as `O`, `H`, `D`, `W`, or `M`. The metadata refresh uses the fast Timeshift list path and does not run `btrfs subvolume show` for every already-synced snapshot.

Before state reconciliation, snapshot deletion and restore, the app proves that `source.snapshot_root` is on the filesystem Timeshift itself uses. `timeshift --list` prints `UUID   : <uuid>` for its snapshot device in every release from 24.01.1 (Ubuntu 24.04) through 24.06.6 (Debian 13), 25.07.7, 25.12.4 and 26.11.2 (current Linux Mint, also used for Mint 27); the label is not translated, and for an encrypted disk it is the unlocked Btrfs filesystem. The configured side's UUID comes from `findmnt` for `source.snapshot_root`, read in the same session as the source inventory. Both must be known and equal. A missing Timeshift UUID (Timeshift prints none when its snapshot device is `Not Selected` or unavailable), an unreadable `snapshot_root` UUID, or a mismatch stops reconciliation and deletion (and so `sync` and `prune`) and refuses a restore before any change. Before transfers, `sync` reconciles existing destination snapshots with source originals/send-cache even when state already contains records. Standalone `prune` and cleanup after sync also reconcile before building retention decisions. Missing dates are added as proven pairs only when **every configured payload** is present, readonly, and matched by exact send/Received UUIDs at canonical same-date paths. When Timeshift still lists the date, its original must be readable too (one retry after a read error) and the cache's Parent UUID must equal it. A date that cannot be proven this way is recorded as a tracked date with the reason, so it stays in `state.json` and under retention. The destination date container must itself be a verified Btrfs subvolume, and symlinked date paths are refused. Existing complete or partial records are preserved for the normal transfer/recovery workflow. One payload matching is insufficient; names alone are never trusted. Cache lineage must agree with a currently available original. Expired originals use the cache's real Parent UUID and readable destination `info.json` metadata; unknown retention metadata or original identity keeps the pair unadopted. Recovery records no guessed historical incremental parents. Real runs save recovered state; dry-run uses a temporary in-memory view without writing state.json. Unsupported/corrupt state remains an error rather than bypassing schema validation.

A full reset means deleting both the received snapshot subvolumes and `.ts-btrfs-sync/`. Use `destroy-leftovers` for a complete app-owned reset. It deletes nested Btrfs subvolumes deepest-first and does not recursively remove ordinary non-empty backup trees.

## Restore layout and workflow

The backup layout and Timeshift's native source layout are intentionally different:

```text
Backup destination:
<target_root>/snapshots/<date>/              Btrfs date-container subvolume
├── info.json                                regular file
├── @                                        read-only received Btrfs subvolume
└── @home                                    read-only received Btrfs subvolume, when configured

Timeshift repository after restore:
<source.snapshot_root>/<date>/               ordinary directory
├── info.json                                exact original Timeshift file
├── @                                        writable Btrfs subvolume
└── @home                                    writable Btrfs subvolume, when configured
```

The command has two restore selections:

- `restore --snapshot <date>` restores one selected backup.
- `restore --all` finds the newest proven common snapshot and restores every newer backup oldest-to-newest.

### Optional pre-restore safety snapshot

Add `--create-pre-restore-snapshot` to create one Timeshift on-demand/tag O snapshot of the system **being restored** before any hidden receive directory or Btrfs stream is started:

```bash
ts-btrfs restore --config ./config.toml \
  --all \
  --create-pre-restore-snapshot \
  --dry-run
```

In a real run the snapshot is created only after the restore plan, OS identity, target-path checks, and typed confirmations have succeeded. The app then re-reads `timeshift --list`, identifies exactly one newly created timestamp, and exact-checks every configured payload such as `@` and `@home` with Btrfs metadata. Failure aborts before transfer.

The safety snapshot always runs through the configured Timeshift `source` endpoint:

- local backup → local Timeshift: created locally;
- local backup → SSH Timeshift: created on the remote Timeshift machine;
- SSH backup → local Timeshift with `[restore] mode = "ssh"`: created locally.

It is never created on `destination.target_root` or on the SSH backup host. The fixed comment is `TimeShift-BTRFS-Sync pre-restore safety snapshot`. It is intentionally left in Timeshift if the later restore fails, providing a rollback point for the pre-restore system state. The `[manual_snapshot]` section controls automatic snapshots before `sync`; it does not control this restore-only flag.

### Pull a remote SSH backup into local Timeshift

Restore can reverse the normal network direction without a second restore implementation. In pull mode the backup repository is remote and the Timeshift repository is local:

```text
SSH backup host: destination.target_root/snapshots/<date>/@
        btrfs send over SSH
                 ↓
Local machine: source.snapshot_root/<date>/@
        local btrfs receive
```

Generate the complete restore-only profile instead of building it from a shortened snippet:

```bash
ts-btrfs init-config \
  --profile restore-pull \
  --path ./config-restore-pull.toml
```

The generated file includes every supported top-level, restore, SSH, source, destination, stream, retention, manual-snapshot, MQTT, and mail setting with comments. Its `[ssh]` section includes key authentication, `identity_passphrase`/`identity_passphrase_file` for encrypted private keys, optional remote-account `password`/`password_file`, plus port, cipher, compression, ControlMaster, strict host-key checking, timeouts, keepalives, and jump-host examples.

The generated pull profile sets `[restore] mode = "ssh"`, so `destination.target_root` and `state_file` are interpreted on the SSH backup host. `lock_file`, `source.snapshot_root`, and `source.cache_root` remain local to the machine running the restore; neither Timeshift path nor the restore lock is probed on the backup host. `source.mode` is not used to choose restore direction. Use a separate restore config so later normal `sync`, `prune`, and `destroy-leftovers` runs do not accidentally interpret remote restore paths as local backup paths.

Dry-run and real examples:

```bash
ts-btrfs restore --config ./config-restore-pull.toml \
  --all \
  --create-pre-restore-snapshot \
  --dry-run

ts-btrfs restore --config ./config-restore-pull.toml \
  --all \
  --create-pre-restore-snapshot \
  --run \
  --i-understand-this-modifies-timeshift
```

If a local Timeshift repository is accidentally selected as the backup, the app now explains that Timeshift date folders are correctly ordinary directories and points to this transport setting instead of presenting the layout as corrupt.

The remote SSH account needs narrow passwordless permission through `destination.sudo` for the configured Btrfs command plus read-only `test`, `ls`, and `base64` operations used to inventory backup timestamp directories, `info.json`, and `state.json` that the account cannot read directly. The scanner reads readable folders without sudo and prefixes only the individual commands for refused ones; it never runs a privileged shell. The account does not need remote lock-file write permission or `flock`. The local side needs the normal restore permissions for `btrfs receive`, Timeshift, ordinary date directories, `info.json`, and the configured local `lock_file`. The local restore lock is held until all streams and verification complete.

### `info.json` provenance and same-OS warnings

Restore parses Timeshift metadata before changing the source repository. It uses:

- `sys-uuid` as the root-filesystem identity recorded when that snapshot was created.
- `type`, which must identify Btrfs snapshots.
- `sys-distro` as diagnostic context only, because an in-place distribution upgrade can change that text without creating a different root filesystem.

The comparison intentionally ignores snapshot-specific fields that legitimately change between snapshots, including H/D/W/M/O/B tags, comments, creation time, file counts, Timeshift app version, live status, and Btrfs statistics.

The original `info.json` is restored unchanged. Its `sys-uuid` is the stable Timeshift filesystem/OS identity recorded for that snapshot. Restore compares `sys-uuid` and `type` for the **same timestamp** as a secure fallback when exact state/cache Btrfs lineage is unavailable. It never compares the whole JSON object: tags, comments, creation time, counters, and other mutable fields may differ. Exact Btrfs lineage remains the stronger proof when available.

Every backup selected by `--all` must contain one consistent `sys-uuid` and snapshot type. A mixed backup set is refused. The backup provenance is compared with the readable `info.json` files in the current Timeshift repository. When no exact UUID common parent exists and no metadata match can be proven, dry-run prints a cross-OS warning and a real restore requires:

```text
--allow-os-identity-mismatch
```

followed by this exact typed sentence:

```text
I UNDERSTAND THIS BACKUP MAY BELONG TO ANOTHER OS
```

### Common-parent safety

For `restore --all`, restore first intersects the timestamp directories physically present below the configured `source.snapshot_root` and `destination.target_root/snapshots`. It considers candidates newest-to-oldest. `timeshift --list` contributes tags, comments, and diagnostics, but it is not the authority for physical timestamp existence.

A candidate is usable only when every configured payload such as `@` and `@home` is a real Btrfs subvolume on both sides. Restore then accepts the newest candidate proven by either of these methods:

1. **Exact Btrfs lineage proof:** a completed `state.json` record links the current Timeshift payload UUID to `original_source_uuid` and the backup payload `Received UUID` to `send_source_uuid`; or the retained read-only cache proves current Timeshift UUID → cache Parent UUID and cache send identity → backup Received UUID. A natively read-only Timeshift payload may match the backup Received UUID directly.
2. **Same-date Timeshift identity proof:** when exact state/cache lineage is unavailable, the same physical timestamp exists on both sides, all configured payloads are Btrfs subvolumes, and that timestamp's source and backup `info.json` files have the same stable `sys-uuid` and `type`. Mutable tags, comments, creation time, statistics, and Timeshift version are deliberately ignored.

The second method is safe for choosing an already-present timestamp because restore does not use the visible Timeshift payload as the receive parent. It full-receives the exact backup copy of the common timestamp into a hidden receiver-side chain before sending newer incrementals. A matching date alone, a repository-wide `info.json` match from another date, or names in `state.json` without live payloads are never accepted.

`state.json` is therefore preferred evidence, not a mandatory dependency. Missing, unreadable, symlinked, malformed, or unsupported state is never trusted; restore records the validation warning, uses empty state for planning, and continues only if independent retained-cache or matching same-date `info.json` proof succeeds. `destroy-leftovers --delete-destination` may intentionally remove the destination and its state while keeping `source.cache_root`; a later fresh backup can be matched through exact retained-cache lineage. If cache/state evidence is unavailable, matching same-date `info.json` identity still permits the newest physically shared timestamp to be selected.

The read-only repository scan reads folders and `info.json` directly when the account can read them, which is normal for Timeshift and backup trees. It uses the configured privilege prefix only for a folder or file that refuses this account, and then only `test`, `ls` and `base64`, one call for each refused item. It never grants or invokes a privileged shell. Local, SSH pull, and SSH-target restore use the same candidate and proof rules.

If the common timestamp is already the newest backup, there is nothing to restore. If no candidate can be safely confirmed, `--all` prints the newest failed candidate diagnostics and refuses a real full-chain restore unless `--allow-no-common-parent` and the stronger typed confirmations are supplied. The repository-wide `info.json` OS-identity warning remains separate and may require `--allow-os-identity-mismatch` when no exact proof overrides it.

### Receiver-side full seed and incremental chain

When a common parent exists and newer backups must be restored, restore always full-receives the exact common backup into a hidden directory on the **receiving Timeshift filesystem**. It does not use a source-side cache snapshot or an existing writable Timeshift snapshot as an implicit receive parent.

This hidden common backup provides the receiver with the exact parent and clone-source identities referenced by later incremental streams. Every later backup is sent incrementally from the preceding backup and received beside the preceding hidden snapshot. Before each incremental, restore verifies that the hidden receiver-side parent is read-only and that its `Received UUID` matches the effective send identity of the exact backup parent.

If Btrfs explicitly reports that an incremental parent or clone source cannot be found, restore deletes only the exact partial child produced by that failed receive and retries that one payload once as a full stream. Permission, storage, corruption, ENOSPC, and unrelated failures remain hard errors and are never converted into a full retry.

Without any common parent, the oldest backup is full-received as the hidden seed and every later backup is incremental.

### Restored-tag retention warning

Restore writes the original `info.json` unchanged. Original Hourly, Daily, Weekly, and Monthly tags therefore remain active after import. Timeshift may later delete a restored snapshot during scheduled retention cleanup when it falls outside configured keep counts. Importing a tagged restored snapshot can also push an older existing tagged snapshot outside the same keep count.

Every real restore requires this exact acknowledgement before receive begins:

```text
I UNDERSTAND TIMESHIFT MAY DELETE RESTORED SNAPSHOTS OR OLDER THAN RESTORED SNAPSHOTS
```

Review or pause Timeshift scheduling and retention until the intended rollback is complete. This confirmation applies to local and SSH restore.

### Hidden receive chain and writable Timeshift snapshots

Restore receives backup payloads into a hidden read-only chain below `source.snapshot_root`. After all required full/incremental receives succeed, each visible Timeshift payload is created as a writable Btrfs snapshot of the corresponding hidden received payload. The visible snapshots retain shared extents through Btrfs copy-on-write.

The original `info.json` is written into an ordinary staging date directory. That directory is renamed to the final Timeshift timestamp only after every payload and metadata check succeeds. `timeshift --list` must report every restored date before the command reports success. The hidden receive chain is then deleted; visible CoW snapshots remain valid.

Every backup date is validated before use. Its date container must be a Btrfs subvolume, all configured payloads must exist and be read-only, and `info.json` must be readable UTF-8 containing a JSON object. The timestamp directory name is the snapshot identity; restore preserves `info.json` byte-for-byte and does not require a non-standard `date` property. Unknown entries and existing final Timeshift dates are refused.

Each writable Timeshift payload must name its hidden received copy as Parent UUID. If either UUID cannot be read, the lineage is not proven and the restore stops; it never continues on an unproven copy.

If a transfer fails before commit, cleanup removes only exact Btrfs subvolumes and staging files created by the current attempt. It never recursively deletes an ordinary Timeshift tree. Once a visible date is committed, a later verification or hidden-chain cleanup error leaves that potentially usable snapshot in place for manual inspection. Whenever a restore stops, it prints a `RESTORE STOPPED` report: the error, how many backup snapshots were received into the hidden chain, how many writable copies were staged and committed, whether the rollback removed everything this attempt created (or which leftovers need manual cleanup), and the name of the pre-restore safety snapshot when one was made.

Single-snapshot dry-run:

```bash
ts-btrfs restore --config ./config.toml \
  --snapshot 2026-07-15_05-00-02 \
  --dry-run
```

Restore every backup newer than the latest proven common parent:

```bash
ts-btrfs restore --config ./config.toml \
  --all \
  --dry-run
```

Real common-parent chain restore:

```bash
ts-btrfs restore --config ./config.toml \
  --all \
  --run \
  --i-understand-this-modifies-timeshift
```

Dangerous restore when no common parent and/or no matching `info.json` OS identity can be proven:

```bash
ts-btrfs restore --config ./config.toml \
  --all \
  --allow-no-common-parent \
  --allow-os-identity-mismatch \
  --run \
  --i-understand-this-modifies-timeshift
```

## How sync works

Normal sync flow:

```text
1. In real-run mode, run lock path preflight before checking other sync paths. This prepares the lock-file parent first so the app can acquire the lock early. If the lock path chain includes destination.target_root, that component is created by the strict Btrfs subvolume rule.
2. Acquire the lock file.
3. Run sync path preflight for source.snapshot_root, source.cache_root, and destination.target_root. The Timeshift-owned snapshot_root must already exist and may be an ordinary directory on Btrfs. Missing source.cache_root and destination.target_root are created only by their own rules. In SSH mode the source part runs in the single SSH startup session of step 5: that session first proves the connection (a fixed marker must be the first output, so a login banner or shell startup text is reported), then runs the source path checks, and reads the inventory only when every source check passed. The destination checks then run locally, so the source is still verified before anything is created on the backup side.
4. Prepare destination helpers. `destination.snapshots` must be a Btrfs subvolume and has no mkdir fallback; state_file.parent, lock_file.parent, and log_dir may be ordinary directories or Btrfs subvolumes.
5. Build one coherent source inventory. In SSH mode the same SSH session as the connection check and source path checks runs Timeshift listing, reads every readable `<snapshot_root>/<date>/info.json` with ordinary `cat`, and performs bulk Btrfs metadata scans for both source.snapshot_root and source.cache_root, so a sync starts with one SSH call instead of three. In local mode the same information is collected locally.
6. Build one local bulk Btrfs index rooted at `destination.target_root/snapshots`, so mounted-subvolume list paths such as `snapshots/<date>` map to the correct absolute destination paths. Exact-probe any direct date missed by the bulk list before deciding it is ordinary.
7. Compare physical Timeshift/backup timestamp names and prove every payload through current UUID, retained-cache Parent/send UUID, backup Received UUID, and optional state.json evidence to find the newest safe common parent.
8. Skip snapshots already received or older than the confirmed sync floor.
9. Use full send only when the destination was empty at the start of the sync run.
10. Use incremental send when a UUID-confirmed parent is available.
11. Error out if the destination already has snapshots but no matching parent can be proven.
12. Create `<target_root>/snapshots/<snapshot>` as a Btrfs date subvolume.
13. Receive each configured child into `<target_root>/snapshots/<snapshot>/<subvolume>`.
14. Save state after each successful receive, but treat all configured subvolumes for one Timeshift date as one complete version.
15. After the configured `@`, `@home`, or single selected subvolume set is complete, atomically create or refresh `<target_root>/snapshots/<snapshot>/info.json` inside the date subvolume.
16. If a required source/cache/parent path appears to disappear or changes UUID during preparation or transfer, rebuild the complete combined source inventory and exact-probe any required path missing only from that bulk view. Only an exactly confirmed disappearance/UUID change may trigger snapshot-version recovery and a retry within `source.source_change_retry_count`; definitive destination receive/storage failures such as ENOSPC abort instead of entering this retry loop.
```

Normal `sync` always bulk-loads source Btrfs metadata; it does not open one SSH connection per snapshot or subvolume. `source.verify_subvolumes_at_discovery` controls whether missing bulk-index entries are omitted immediately or represented as expected paths for later recovery handling. `list-source` remains a lightweight Timeshift-only command unless `--verify-btrfs` is requested.

### Stopping a running job and source clock problems

- **Stopping:** Ctrl+C (exit 130), `kill`/SIGTERM (exit 143) and SIGHUP (exit 129) all stop running `ssh`, `mbuffer` and `btrfs receive` children before the lock is released. The interrupted date is not recorded as backed up; the next run removes the incomplete copy and sends it again. `kill -9` cannot be handled by any program; with systemd the default `KillMode=control-group` still stops all children.
- **Source clock skew:** snapshot names are timestamps from the source clock. If that clock was ahead when a snapshot was backed up (wrong RTC, dual-boot time offset before NTP, restored VM), later snapshots get older names and fall below the sync floor. The app detects this from Btrfs creation order, prints `WARNING: NEW SNAPSHOTS NOT BACKED UP (SOURCE CLOCK SKEW)` with the affected dates, and the real run ends with an error instead of reporting success. Fix the source clock, then back up each listed date with `sync --run --snapshot DATE`.
- **Confirmations over SSH:** typed or piped confirmations always reach the app's prompts; SSH and other child commands never read the app's standard input.
- **Interrupted restore:** Ctrl+C or SIGTERM during a restore removes the partly received hidden restore chain before the app exits, so the same restore can be run again.
- **Stream buffer cannot start:** if the configured `mbuffer` command cannot be started, the already-started sender (for example `ssh … btrfs send`) is stopped before the error is reported.

### Reading snapshot folders: one combined read per root

Reading what exists never sends one command per snapshot date. Each root is read with a fixed set of commands, however many snapshots it holds: `source.snapshot_root`, `source.cache_root` and the backup repository (`destination.target_root/snapshots`). In SSH mode, both source roots, `timeshift --list` and the filesystem identity are read in **one SSH session**, for `sync`, `prune` and `list-snapshots` alike.

- **Direct children:** one `btrfs subvolume list -o ROOT` per root.
- **Payloads inside date subvolumes:** one whole-filesystem `btrfs subvolume list -p ROOT`, shared by the snapshot root and the send cache because they are on one filesystem. It covers `<date>/@` and `<date>/@home` for every date at once. Each nested subvolume is mapped through its parent's subvolume ID and the parent's printed path. The listing is used only when IDs and UUIDs match, and anything it cannot prove falls back to a scoped listing for exactly that date.
- **Read-only flags:** one whole-filesystem `btrfs subvolume list -r`, matched by subvolume ID.
- **Filesystem identity:** `findmnt --target ROOT` (no sudo) gives the type, filesystem UUID, mountpoint and device of any path, including a folder or subvolume that is not itself mounted. `btrfs filesystem show` accepts only a mountpoint, so it is used only when `findmnt` gives no UUID, and then on the mountpoint `findmnt` found.
- **Reuse within a run:** reconciliation reuses the indexes already read, instead of reading the same roots again. Restore planning reads readable folders and `info.json` directly, without `sudo` per entry. Deleting a tree reads it in one call (one SSH session remotely), deletes in one call, and verifies in one call.

Work done for each new date still runs per date: creating the send-cache snapshots, `btrfs send`/`receive`, verifying the received copy, and one combined source re-read after each completed date, which catches Timeshift creating or removing snapshots during a long catch-up.

Measured with real Timeshift over SSH and 26 snapshots (`sudo` lines on the backup host / on the Timeshift machine; `findmnt` and `df` need no sudo and are not counted):

| Step | SSH sessions | `sudo` backup host / Timeshift machine |
|---|---|---|
| `sync`, nothing new | 1 | 9 / 8 |
| `sync`, one new date | 7 | 15 / 25 |
| `prune`, nothing to delete | 1 | 8 / 6 |
| `list-snapshots` | 1 | 4 / 7 |
| `restore` planning (dry-run) | 5 | 4 / 9 |
| each date deleted by `prune` | 3 | 6 / 6 |

None of the reads in the first five rows names a single snapshot date, so those counts do not grow with the number of snapshots.

### Symlinks and protected paths

Deletion is checked against the physical location, not only the path text. Before deleting any managed tree, the app resolves symlinks and `..` in the tree path and in each protected root (the Timeshift snapshots, and in local mode also the send cache) on the machine that owns them. On an SSH host this uses one unprivileged `realpath -m`, so no extra sudo rule is needed. A tree that is, is inside, or contains a protected root is refused. If the paths cannot be resolved, deletion is refused. With `source.mode = "local"`, the config check also compares the physical paths, so a symlinked `target_root` or `cache_root` that leads into, or contains, the Timeshift snapshots is rejected when the config is loaded.

## Sync path preflight

Before automatic on-demand snapshot creation and before any send/receive work, `sync` verifies that the required configured roots are actually reachable:

```text
source.snapshot_root
source.cache_root, when configured; missing cache roots are created as Btrfs subvolumes in real-run mode when create_readonly_cache = true
destination.target_root
```

The snapshot-root and cache-root source preflight checks are executed inside one source command, and the cache check runs only after the snapshot-root script emits its explicit safe marker. During `sync` in SSH mode, that command is part of the single startup session together with the connection check and the source inventory; `test-source` and `preflight` run the checks on their own. They use the configured source Btrfs command. In SSH mode those source commands are executed through the configured SSH authentication source endpoint; in local mode they run locally. `source.snapshot_root` is Timeshift-owned: it must already exist and it may be an ordinary directory on a Btrfs filesystem. The app never creates or destroys the root, and raw Btrfs/cache cleanup never deletes paths below it. The only normal-prune exception is an app-created tag `O` snapshot that is freshly revalidated by current Timeshift metadata and retired through Timeshift's own delete command after its backup has been proven complete. Snapshot-root verification first tries `btrfs subvolume list -o <snapshot_root>` and then falls back to `btrfs filesystem df <snapshot_root>` so ordinary Timeshift directories can be accepted even when a Btrfs version does not accept the ordinary directory for subvolume listing. This prevents the app from hiding a missing Timeshift mount, wrong OS root, or wrong snapshot path by creating an empty replacement directory, and it prevents generic source cleanup from touching Timeshift-owned snapshots; paired app-snapshot retention uses the separate Timeshift-only guarded path described below. `source.cache_root` is app-owned send-cache storage, must be outside `source.snapshot_root`, and is created as a Btrfs subvolume when it is missing and `create_readonly_cache = true`; an existing ordinary directory is refused. If `destination.target_root` is missing and `destination.create_target_root = true`, the app verifies that its parent already exists and is Btrfs-accessible, then creates the exact target root with `btrfs subvolume create <target_root>` and verifies it with `btrfs subvolume show`. If `destination.target_root` already exists, it must also pass `btrfs subvolume show`; an ordinary directory inside Btrfs is refused. This keeps the app-owned backup root explicit and prevents a later receive/prune run from continuing after a misleading preflight. Dry-run mode describes cache/target creation attempts without creating them, but missing `source.snapshot_root` is still an error.

If `source.snapshot_root` is missing, not a directory, or not Btrfs-accessible through the configured source endpoint, the app fails before creating a fresh Timeshift on-demand snapshot, before creating source cache storage, and before trying to send data. In SSH mode, `snapshot_root` must be the path as seen on the remote source machine, and the source Timeshift filesystem must already be mounted there. The same early failure happens if the cache root exists as an ordinary directory instead of a Btrfs subvolume, the cache-root parent is not accessible, or the destination target-root parent cannot be used for Btrfs subvolume creation. This is intended to prevent avoidable leftover on-demand snapshots after a restored VM, changed mount point, wrong Timeshift snapshot path, wrong send-cache path, or broken destination.

`create-manual` also runs the same preflight before asking Timeshift to create a standalone on-demand snapshot.

## Incremental parent guard

Incremental parent verification is mandatory. If the destination is empty when the sync run starts, the app can start with a normal full sync. If matching snapshots exist, the app uses an incremental send after proving the source parent matches the destination parent. If the destination already contains snapshots but no matching parent can be proven across any usable snapshot, the app refuses to send and tells the user to use an empty/separate backup directory for a new full sync or repair the existing backup state/cache.

There is no setting that permits an unmatched incremental chain. If the destination contains snapshots, sync requires at least one source UUID to match a destination Received UUID. Only a destination that is empty when the run begins may start with a full send.

Incremental Btrfs send uses:

```bash
btrfs send -p <parent> <current>
```

The parent must represent the same Btrfs snapshot on both source and destination. Before using a destination snapshot as an incremental parent, the app compares:

```text
source parent send-stream UUID == destination parent Received UUID
```

This protects the backup from mixing snapshots from another OS, another source host, or a reset backup chain. Parent paths from previous runs are always checked before use. The app first checks whether the indexed source send-cache already contains a read-only snapshot whose UUID exactly matches the destination parent's `Received UUID`. This lets a local run reuse read-only cache snapshots that were created earlier by an SSH pull. If no indexed cache UUID match exists, the app resolves the saved root-relative `send_path` against the current configured source root, then tries any indexed cache path for the UUIDs recorded in state, and finally the original Timeshift source snapshot. It never creates a replacement cache snapshot while choosing an existing parent, because a recreated cache snapshot gets a new UUID and cannot match the destination parent.

### Changing tags, missing hourly snapshots and older daily parents

O/B/H/D/W/M are Timeshift retention labels. Incremental-parent identity uses the send-stream UUID (`Received UUID` for an already received source, otherwise its local UUID), matched to the receiver's `Received UUID`. Both parent payloads must be confirmed read-only. State UUIDs are hints and cannot override a different live receiver identity.

All candidate dates are searched newest-first. If a newer hourly is gone from Timeshift but its exact read-only send-cache still exists, that hourly can remain the parent. If both original and cache are gone, or the destination parent is missing/unusable, the app tries the next older matching date, including a daily. Changing only the tags does not invalidate a matching parent. A recreated cache has a new UUID and cannot substitute for the old streamed cache.

With a matching daily available, retained newer snapshots are sent incrementally from that daily and then from each successful newer snapshot. `sync --run --prune --yes-delete` applies retention after successful transfer. Tracked extra destination hourlies outside all retention/protection rules are deleted, followed by their eligible app-owned cache copies. Scheduled source H/D/W/M/B snapshots remain managed by Timeshift. App-created on-demand source cleanup requires current O tag/marker and complete backup proof. Unknown/untracked destination trees are left for explicit inspection; normal prune does not infer deletion ownership from a date name alone.

```bash
python3 -m timeshift_btrfs_sync sync --config ./remote-pull.toml --dry-run --prune
python3 -m timeshift_btrfs_sync sync --config ./remote-pull.toml --run --prune --yes-delete
```

Continuation restarts a failed snapshot date from a verified parent; it does not resume a byte offset in an interrupted Btrfs stream. Required source-path changes trigger bounded inventory rebuilds and retries. Network/buffer failures and destination storage errors still stop the run. If a nonempty backup has no proven common parent, the app refuses a full-send fallback; repair its exact cache/state or select a separate empty target. Dry-run parent paths are provisional previews; the real transfer verifies the selected parent.

## Transfer-size capacity preflight

Normal `sync` can optionally check the expected Btrfs send size before creating the destination snapshot date or starting `btrfs receive`. The feature is **disabled by default** (`stream.transfer_size_check = false`) so unattended/background backups do not add preflight overhead. Set it to `true` when wanted. The check is performed separately for every configured subvolume, so a later `@home` transfer sees the destination free space remaining after `@` has already been received. Dry-run mode only explains what the real run would check; it does not generate an exact send stream.

With `stream.transfer_size_mode = "exact"`, the app runs the same full or incremental `btrfs send` command that the real transfer will use, including the selected `-p` parent, `source.send_proto`, and `source.send_compressed_data`. The generated stream is piped directly into `wc -c` **on the source endpoint**. It is not written to a temporary stream file. For an SSH source, only the final decimal byte count returns over SSH; the send stream itself does not cross the network during measurement. The reported size is the Btrfs send-stream byte count, not SSH/TCP encryption and protocol overhead on the wire. This exact check adds an additional source read/send-generation pass before the real transfer, so it costs time and source read I/O but does not intentionally add source data writes.

When the check is enabled, `stream.transfer_size_mode = "estimate"` is the **default**. Estimate mode runs `btrfs send --no-data` with the same full/incremental topology and selected `-p` parent, validates that metadata-only stream with `btrfs receive --dump` on the source endpoint, and immediately streams the dump through source-side `LC_ALL=C awk` to total the reported changed `UPDATE_EXTENT` lengths. The full dump is never returned to Python or held in application memory; only one ASCII byte-count marker plus stage return-code markers cross SSH. This avoids text-decoding failures on large/odd real-world dump output while keeping estimate mode parent-specific and much faster than exact mode because file payload is not read. The result is logical changed-data bytes rather than exact encoded stream bytes or guaranteed destination allocation; compression, reflinks, metadata, and later free-space changes can still make the real receive differ, so the safety margin remains important. Select `exact` explicitly when the slower byte-for-byte stream measurement is wanted.

After measuring, the app runs `btrfs filesystem usage -b <destination.target_root>` and uses Btrfs `Free (estimated)`, preferring its `min` lower bound when Btrfs reports one. The send is allowed only when:

```text
Btrfs Free (estimated) >= calculated send-stream bytes + transfer_size_safety_margin
```

`transfer_size_safety_margin` accepts binary `K/M/G/T/P/E` suffixes; for example `1G` means 1 GiB. The margin is important because send-stream bytes and final destination allocation are not guaranteed to be identical, and destination free space can change between the read-only preflight and the real receive. The preflight reduces ENOSPC risk but cannot mathematically guarantee that a later receive will never hit ENOSPC.

A typical exact preflight looks like:

```text
TRANSFER SIZE PREFLIGHT
  snapshot:     2026-08-14_16-33-59/@
  send type:    incremental
  mode:         exact
  send size:    6.36 GiB (...)
  safety margin: 1.00 GiB (...)
  required:     7.36 GiB (...)
  Btrfs free:   11.70 GiB (...)
  result:       OK
```

If calculated size plus margin does not fit, sync refuses that send before creating the destination snapshot date and reports the shortfall.

## Source read-only send cache

`btrfs send` requires read-only source snapshots. If Timeshift snapshots are writable, the app can create read-only source send-cache snapshots under `source.cache_root`.

If a Timeshift snapshot child is already read-only, the app sends directly from that original Timeshift path instead of creating a duplicate source-cache snapshot. The state records the `source_path` and `send_path` as `<date>/<subvolume>` plus `send_path_kind = "timeshift-original-readonly"`; the kind resolves both paths under the current `source.snapshot_root`, and prune treats that path as protected Timeshift-owned data. The app may read and send from `source.snapshot_root`, but it must not delete, prune, destroy, clean, rename, move, or change original Timeshift snapshots; cleanup of `source.snapshot_root` remains Timeshift's job only. Source-side delete functions have an explicit protected-root guard for this.

The top-level `cache_root` does not have to be created manually, but it must not be the Timeshift snapshots directory and must not be inside `source.snapshot_root`. If `cache_root` is missing, real preflight creates it as a Btrfs subvolume before snapshot discovery/send work. The parent directory of `cache_root` must already exist and be Btrfs-accessible. Per-snapshot cache parents and read-only send snapshots are also created with Btrfs commands:

```bash
sudo -n btrfs subvolume create <cache_root>
sudo -n btrfs subvolume create <cache_root>/<snapshot-name>
sudo -n btrfs subvolume snapshot -r <original> <cache_root>/<snapshot>/<subvolume>
```

The app checks cache paths with root-scoped Btrfs subvolume listings under `source.cache_root` and, for deletion, under each timestamp cache parent. Btrfs may report a descendant with an on-disk prefix such as `@root/.../send-cache/<date>/@`, relative to the cache root as `<date>/@`, or relative to one date parent as bare `@`. The root-scoped mapper accepts all three only for commands that were actually restricted with `btrfs subvolume list -o <root>`. Unscoped list output still rejects unmatched paths. This lets existing cache children remain indexed after remounts and mounted-subvolume path changes without guessing unrelated paths below the cache root.

Before creating `<cache_root>/<snapshot>/<subvolume>`, the app first checks the per-run cache index. If the exact child was missed, it performs one authoritative parent-scoped UUID and read-only listing below `<cache_root>/<snapshot>` and reuses the exact child only when it is read-only and its Parent UUID matches the original Timeshift subvolume when both UUIDs are available. If that parent-scoped safety check cannot be completed, creation is refused. Only a target proven absent is passed to `btrfs subvolume snapshot -r`. This is important because Btrfs treats an existing destination as a directory and appends the source basename; passing an existing `<date>/@` as the destination would otherwise attempt `<date>/@/@`.

A missing exact child is expected when the cache snapshot has not been created yet, for example `send-cache/<snapshot>/@home`. Existing ordinary paths, writable cache subvolumes, and cache snapshots whose Parent UUID belongs to a different Timeshift original are refused instead of overwritten or nested. If another process creates the exact read-only child during the final create attempt, the app repeats the authoritative parent-scoped check and reuses it instead of entering recovery and deleting a valid cache snapshot. Required failures and real send/receive failures still print and log full stderr.

Every read-only cache snapshot created by `sync` is kept until retention runs. Its state `send_path` is stored as `<date>/<subvolume>` relative to the current `source.cache_root`, not as an absolute mount path. This preserves more possible source/destination UUID common ground when short-lived snapshots, such as hourly snapshots, disappear later. For each pruned snapshot, `prune` attempts both destination deletion and matching source send-cache deletion in one coordinated item. It removes the `state.json` entry only after destination subvolumes and source send-cache are both confirmed gone or already absent. If either side is unavailable, it still attempts the available side and keeps state so the next prune can retry.

Prune only deletes send paths that are explicitly app-owned source-cache paths below `source.cache_root`. On the destination, prune requires `snapshots/<date>` to be a Btrfs subvolume, deletes its configured received child subvolumes first, and then deletes the date subvolume. The final Btrfs deletion removes the regular `info.json` automatically. Before deleting a timestamp cache parent such as `send-cache/<snapshot>`, prune re-reads live Btrfs children under that parent and deletes remaining child subvolumes deepest-first. No ordinary-directory cleanup fallback is used. Unexpected content, an ordinary date folder, or an ordinary non-empty configured root causes a manual-inspection error. Source delete candidates at or below `source.snapshot_root` are always refused.

## Source/destination Btrfs index optimization

At the beginning of a sync run, the app builds one coherent source inventory and one local destination index. The source inventory contains the Timeshift list, the contents of every readable per-date `<source.snapshot_root>/<date>/info.json`, and short-lived Btrfs indexes for `source.snapshot_root` and `source.cache_root`. In SSH mode one source shell/SSH request runs Timeshift, loops over the date folders, reads each control file with ordinary non-sudo `cat`, and performs both Btrfs root scans—not one connection per root, snapshot, metadata file, or subvolume. `destination.target_root` is indexed locally in bulk. Later Timeshift discovery, parent checks, sync-floor checks, and send-path checks can use dictionary lookups instead of repeatedly starting new source-side `btrfs subvolume list/show` probes. Destructive source send-cache parent cleanup still does a final live child-subvolume listing under the timestamp parent before deleting it, because the index is a performance cache and must not be the final emptiness authority for deletion.

The index is deliberately per-run only. Successful cache preparation performs an exact target probe, optional snapshot creation, and metadata verification in one source command, then inserts or refreshes the result in the cache index. Successful receive refreshes the new destination path, and prune removes deleted source-cache paths from the index. The exact target probe is a safety fallback when a bulk list could not map a remounted filesystem-relative path; it does not add a separate SSH request. Normal discovery and parent comparison still use the bulk inventory without per-parent SSH metadata reads. Safety-critical incremental matching still requires the same identity rule:

```text
source parent send-stream UUID == destination parent Received UUID
```

This reduces the overhead from many small SSH calls, especially when the SSH identity file is password-protected with high key-derivation iterations. The actual `btrfs send`/`receive` stream still uses one SSH pipeline per snapshot/subvolume that must be transferred.

For both an empty destination and an existing incremental backup, normal sync applies the active retention rules to the current source Timeshift list and transfers the selected snapshots oldest-to-newest. Completed destination copies still have their changed tags, comments and `info.json` refreshed before pruning, even when they fall outside the current retention set. An explicit `sync --snapshot DATE` selects that date directly. For example, if retention keeps the newest 6 hourly, 5 daily, 2 weekly, and 6 monthly snapshots, the first seed starts at the oldest snapshot in that kept set and then sends the kept snapshots in date order. Existing safe read-only cache children for those selected dates are reused; only missing cache children are created. Deleting only the destination therefore does not require rebuilding every surviving source-cache snapshot. Existing non-empty destinations still use the normal UUID-confirmed parent/floor safety logic.

## Optional automatic on-demand snapshots

When `manual_snapshot.enabled = true`, `sync` can create a source Timeshift on-demand snapshot before normal syncing.

The app first runs `timeshift --list`. If the destination already contains snapshots, it checks the configured source against existing `state.json` history by Btrfs UUID, then proves sync can actually continue before creating the new source snapshot. That pre-manual check verifies a UUID-confirmed sync floor and a usable incremental parent for the next pending transfer, or a usable parent for the future manual snapshot when no current snapshot needs transfer. If that cannot be proven, the app fails before creating another Timeshift snapshot. If the destination was empty when the run started, the run may create a first snapshot and seed the backup with a full send; later snapshots then become incremental.

The create command intentionally omits `--tags O` because Timeshift creates on-demand/tag `O` snapshots by default, and some Timeshift versions reject explicit `--tags O`.

`timeshift --create` returns only after the snapshot and its `info.json` are written (checked in the Timeshift source of every release from 24.01.1 to 26.11.2); while another Timeshift run holds its lock the app waits and retries every minute. After a successful create the app re-reads `timeshift --list` and requires a new snapshot with tag `O` and the app's comment (the marker when the comment contains it). It checks up to 4 times, 30 seconds apart, each read again waiting while Timeshift is busy. If none appears, the run fails before anything is sent. Timeshift 26.11 and later refuse scripted snapshots while snapshots are paused in Timeshift; the app reports that as its own error. The new snapshot is not sent directly or prioritized. It is sent only when the normal oldest-to-newest snapshot loop reaches its timestamp, using the same full/incremental parent logic as every other snapshot.

Interrupted-run behavior: if a previous run created an app on-demand snapshot and then failed before that snapshot was fully synced, the next normal `sync` detects the existing app-created pending snapshot by tag `O` plus `manual_snapshot.marker`. It considers that older pending snapshot under the configured retention rules in normal oldest-to-newest order, and it still creates a fresh on-demand snapshot for the current run because the older pending snapshot may no longer represent the current system state. Pending app-created snapshots are considered in normal chronological order, subject to the current retention selection; an explicit `--snapshot` can select an otherwise excluded date.

Automatic creation is skipped when `--snapshot <name>` is used, because that command targets one existing snapshot.

## Run summaries

Every `sync` ends with five final human-readable blocks in this exact order: `TRANSFERRED SNAPSHOTS` (or `PLANNED SNAPSHOT TRANSFERS` in dry-run), `SYNC SUMMARY`, `CLEANUP SUMMARY`, `DESTINATION CLEANUP SUMMARY`, then `SOURCE SEND-CACHE CLEANUP SUMMARY`. The transfer block explains that the listed snapshot/subvolume payloads are the ones transferred by that run and shows full/incremental mode plus parent/source/destination paths. `SYNC SUMMARY` stays compact and includes full/incremental counts, already-synced/skipped counts, transferred count, the total actual transferred data size when measurable, and `total backup time`. The data-size field is summed across all successful subvolume sends and automatically displayed as MB, GB, or TB. It uses mbuffer's live byte total when available, or an already-requested exact transfer-size preflight; estimate-mode values are never mislabeled as actual transferred bytes. The app launches mbuffer without a controlling TTY and mirrors its stderr back to the terminal, so interactive mbuffer progress/final summaries are captured for `.mbuffer` logging and transfer accounting instead of bypassing Python via `/dev/tty`. The timer uses a monotonic clock from sync-command start through retention completion, so it includes discovery, preflight, transfer work, and cleanup but excludes later notification delivery time.

The cleanup block is always present, even when zero snapshots were deleted. If retention ran and found nothing to remove it reports `SUCCESS - cleaned 0 snapshot(s)`. If retention was not requested, it explicitly reports that neither `--prune` nor `prune_after_sync=true` enabled cleanup and shows `cleaned snapshots: 0`. Dry-run and failed/not-completed cleanup are labeled separately instead of looking like successful deletion.

When `log_dir` is enabled, terminal and `.log` finish with the same five-block order: transferred snapshots, `SYNC SUMMARY`, overall cleanup, destination cleanup, source send-cache cleanup. The `.log` copy is queued until logger close so these are literally the last human-readable blocks after the internal `Logging finished` marker. `.succes` is rewritten at finalization into the mail-friendly order: configured run name first, then `SYNC SUMMARY`, then all three cleanup blocks (overall, destination, source send-cache), followed by the transfer list. This guarantees the most important status and elapsed time appear at the top of success mail.

If a transfer is interrupted while `btrfs receive` has already created the destination path, that path is not marked as complete in `state.json`. For a destination that was already populated when the next run starts, the app first requires at least one complete UUID-confirmed source/destination snapshot anchor. If no such anchor exists, it errors before deleting recovery data or sending anything; use an empty/separate target for a new full backup. After that guard passes, `destination.cleanup_incomplete_receive = true` makes the real sync treat the whole snapshot date as the recovery unit. If either configured source subvolume for that Timeshift date, for example `@` or `@home`, is incomplete, missing from state, or missing on destination, the app first live-checks every configured subvolume under `source.snapshot_root/<date>`. When all source subvolumes still exist, it removes the current failed `snapshots/<date>` destination version, removes the matching app-owned `source.cache_root/<date>` send-cache version, removes the stale state entry, refreshes the in-memory Btrfs indexes, and then transfers the snapshot again in the normal oldest-to-newest position.

A finished `btrfs receive` is recorded only when the received payload is read-only and its Received UUID equals the UUID of the stream that was sent. Each side's metadata read is retried once after an error. If the send side cannot be read, or the UUIDs differ, the payload is **not** recorded: the app removes that snapshot version's incomplete copy (cache, destination date, state entry), rebuilds the source lists and sends it again in the same run. A second unproven receive of the same payload stops the run, and the path is left for `cleanup_incomplete_receive` on the next sync.

If Timeshift or another process changes the source while a snapshot is being prepared or streamed—for example, an hourly snapshot or selected parent is deleted—the failed command is followed by one complete combined source inventory rebuild. The app compares the before/after UUID identities of the exact current, parent, and configured sibling paths. A required path that existed before the failed pipeline but is absent from the refreshed bulk inventory is rechecked with an exact `btrfs subvolume show` before it is declared gone; if the exact probe finds the same UUID, the bulk omission is reported and is not treated as source churn. Unrelated Timeshift/info.json churn does not hide a network, mbuffer, or destination error. Definitive local receive/storage failures such as `No space left on device`, disk-quota exhaustion, or a read-only destination abort immediately and do not consume `source.source_change_retry_count`, even if upstream `btrfs send`/mbuffer subsequently report `Broken pipe`. When a required source path is exactly confirmed absent or its UUID really changed, the terminal and logs show the complete inventory difference, the app removes the incomplete app-owned cache/destination/state version for that date, rebuilds all source lists and the oldest-to-newest queue, and continues. If the vanished snapshot is no longer available it is skipped; if it still exists with a valid new inventory it can be retried. This is bounded per snapshot/subvolume by `source.source_change_retry_count`; `0` disables automatic continuation. The same snapshot-level cleanup is used at the start of a later sync for stale incomplete state entries whose source Timeshift snapshot is no longer listed.

Recovery cleanup never deletes `source.snapshot_root` or anything below it. Source cleanup is limited to app-owned Btrfs subvolumes under `source.cache_root`. Destination cleanup deletes configured received child subvolumes first and then deletes the `snapshots/<date>` Btrfs subvolume; its regular `info.json` disappears as part of that final Btrfs deletion. Ordinary destination date folders are not supported or cleaned automatically. Complete destination snapshots remain valid even after Timeshift later prunes the original source snapshot.

The copied control file is required for every snapshot date processed by sync. If the source `info.json` is absent, unreadable, malformed in transport framing, or cannot be written safely on the destination, the sync run raises an error instead of silently reporting success for a metadata-less snapshot. For source read failures, the error names the effective SSH/source account and UID and explains the required mount-path traversal/read permissions and persistent `/etc/fstab` option. Existing complete destination snapshots are backfilled or refreshed from the current source inventory when their source snapshot is still available. Destination writes use a temporary file plus atomic replacement, and a symlink at the final `info.json` path is refused.

This also applies when the failed snapshot is an app-created on-demand snapshot. The app does not move the on-demand snapshot to the front of the queue. It keeps the already sorted source snapshot list, recovers or skips the failed snapshot only when that snapshot date is reached, and then continues in the existing oldest-to-newest order. If automatic on-demand creation is enabled, a fresh on-demand snapshot for the current run is still created and then added to the same sorted queue.

Standalone `prune` still prints its detailed `RETENTION SUMMARY`, `RETENTION DELETE PLAN`, optional `SOURCE TIMESHIFT APP-SNAPSHOT RETENTION` block, and `RETENTION DELETE SUMMARY`. During `sync`, those retention details appear before the mandatory final five blocks: transfer list, `SYNC SUMMARY`, overall cleanup, destination cleanup and source send-cache cleanup. Delete candidates are labeled as `WOULD DELETE` in dry-run mode or `DELETE` in real mode, and each entry includes the destination subvolumes, source send-cache subvolumes, Timeshift tags, and the reason it falls outside the active retention rules.

### Separate cleanup results

`DESTINATION CLEANUP SUMMARY` and `SOURCE SEND-CACHE CLEANUP SUMMARY` report each side independently. They appear after the overall cleanup summary in terminal output, `.log` and the `.succes` mail body. Standalone `prune` also prints both side summaries.

Each side reports retention candidates, attempted snapshot dates, `confirmed gone`, and `pending/skipped`. Counts refer to **snapshot dates**, so an `@` + `@home` pair counts once. `confirmed gone` means the existing cleanup routine verified that the required paths were removed or were already absent. It does not measure freed bytes or assert that every counted path existed before cleanup. A destination success remains visible even when later source-cache cleanup fails; its state entry stays available for retry under the existing safety policy.

The source-cache block covers only tracked app-owned send-cache paths selected by retention. Direct sends from protected Timeshift originals do not count as cache cleanup. It reports `disabled; source send-cache left unchanged` when `source.cleanup_superseded_cache = false` or no cache root is configured. These counters describe this retention pass, not earlier cache maintenance during transfer preparation.

The overall block separately labels `Timeshift app candidates`, `Timeshift app authorized` and `Timeshift app confirmed gone`. These refer only to verified app-created on-demand snapshots. Ordinary source snapshot retention remains Timeshift's responsibility. The overall `cleaned snapshots` count represents completed paired/state items plus source-only app items; it is not either side's deletion count.

Dry-run reports candidates with zero actual attempts/confirmations. When cleanup is not requested, both side blocks say so. If cleanup aborts without returning a result, the side counts are `unknown` rather than claiming zero or successful deletion. Pending/skipped items include both failed cleanup and safety-protected work; the preceding retention diagnostics explain why.

## Exit codes and completed with warnings

| Exit code | Meaning | Mail subject / MQTT `state` |
|---|---|---|
| 0 | Everything was done and proven | `SUCCESS` / `success` |
| 4 | Completed with warnings: the work finished, but something was held back for a retry or needs checking | `WARNING` / `warning` |
| 1 (or the failed command's own code) | Failure | `FAILURE` / `failure` |
| 2 | Configuration error | none |
| 3 | Another run holds the lock | none |
| 130, 128+signal | Interrupted | `FAILURE` / `failure` |

Held back means, for example:

- a date outside the retention rules that could not be deleted or proven safe to delete, so it is kept for the next prune;
- an untracked cache or backup date that could not be removed;
- a cache or backup date that is not a proven pair and is newly recorded as a tracked date (reported once);
- a tracked backup date whose `info.json` tags cannot be read (kept and reported on every prune);
- a mail or MQTT notification that failed, or live MQTT monitoring that could not run.

Every held-back item is listed in a final `COMPLETED WITH WARNINGS` block in the terminal, `.log` and `.succes`, in the mail body and in the MQTT payload's `warnings` list. Mail and MQTT warnings are sent when either `notify_on_success` or `notify_on_failure` is enabled. A failed channel is listed in the same `COMPLETED WITH WARNINGS` block (also when the run already ends with exit code 4), written once to the terminal, once to `.err` and once to `.log`, and reported through the other channel: mail carries an MQTT failure, and a mail failure is published once more on MQTT with `notification_errors`. Live MQTT monitoring publishes `status: warning`, the exit code and the list.

## Pruning and retention

### What retention keeps and why a deletion can be held back

Retention decides about **every date the app holds**: the proven pairs in `state.json` and the tracked dates (below). A date is kept if any of its tags keeps it, using Timeshift's own rule by default (`timeshift_age_rule = true`). For hourly, daily, weekly and monthly, a tag is dropped only while more than *N* snapshots carry it **and** the snapshot is older than *N* hours, days, weeks or months; the oldest go first. This is the same logic as Timeshift's own retention in every release from 24.01.1 to 26.11.2. With `keep_commented = true`, a snapshot with a comment never loses its H/D/W/M tags, as in Timeshift. App-created on-demand snapshots (comment with `manual_snapshot.marker`) are excluded from that protection and follow `manual_snapshot.retention_count`. Boot snapshots keep the newest *N* by count. Age is measured from the current time, or from the newest snapshot when its name is later (a source clock that runs ahead). The backup counts are configured separately from Timeshift's, so the backup can keep more or fewer dates than Timeshift.

There are two separate sides, decided separately:

- **Backup and send cache:** everything outside the retention rules is deleted, also when Timeshift still has the date. The send-cache copies are made from the Timeshift snapshots and follow the same rules as the backup.
- **Timeshift snapshot folder:** the app deletes nothing there except its own on-demand snapshots (tag `O` with `manual_snapshot.marker` in the comment), and those by count alone: the newest `manual_snapshot.retention_count` stay, every older one is deleted through `timeshift --delete` once its backup is proven complete. Their H/D/W/M/B tags do not matter on this side. Every other Timeshift snapshot is left to Timeshift.

So an app snapshot beyond the count leaves Timeshift while its backup and cache copies stay as long as a retention rule keeps them (for example its `M` tag); and a date the backup retires leaves the backup and the cache even when its app snapshot is still within the count in Timeshift.

Kept on the backup side regardless of tags:

- `keep_latest`: the newest synced snapshot;
- `keep_latest_common_parent`: the newest snapshot proven on both sides. The next sync sends incrementally from it; without it, the app refuses a full send onto an existing backup, so it is never deleted;
- `protected_snapshots`;
- on-demand (`O`) snapshots: user-created ones only when `cleanup_ondemand = true` (Timeshift itself never deletes them automatically), app-created ones by `manual_snapshot.retention_count`.

With `timeshift_age_rule = false` the count rule alone applies (the newest *N* per tag).

### timeshift-autosnap-apt snapshots

timeshift-autosnap-apt makes a Timeshift snapshot before each APT run and deletes its own oldest ones (its `maxSnapshots` setting). With `follow_autosnap_apt = true` (the default), the app follows those removals: a date whose saved Timeshift comment contains `autosnap_apt_marker` (default `{timeshift-autosnap-apt}`) and that Timeshift no longer lists is removed from the backup and the send cache too, whatever its tags and comment. The reason is printed as `timeshift-autosnap-apt removed it from Timeshift`.

- Dates Timeshift still lists follow the ordinary rules.
- `protected_snapshots`, the newest synced snapshot and the latest common parent are still kept.
- The rule uses the Timeshift list read in the same run. If it was not read, or lists no snapshots at all, the rule is not applied and the run ends as completed with warnings, saying so.
- Only the marker with its braces matches, so a comment of your own that merely mentions timeshift-autosnap-apt is not treated as one of its snapshots. If you changed `snapshotDescription` in `/etc/timeshift-autosnap-apt.conf`, set `autosnap_apt_marker` to its fixed start.
- The app never deletes autosnap-apt snapshots from Timeshift itself; autosnap-apt does that.

With `follow_autosnap_apt = false`, those dates stay in the backup for as long as the ordinary rules keep them.

### Your own on-demand snapshots deleted in Timeshift

With `follow_removed_ondemand = true` (the default), deleting one of your own on-demand (`O`) snapshots in Timeshift also removes its copies from the send cache and the backup, wherever they still are. A date is removed when all of these hold:

- it is recorded in `state.json` (a proven pair or a tracked date);
- it has tag `O` and is neither an app-created snapshot (`manual_snapshot.marker`) nor a timeshift-autosnap-apt one (they have their own rules);
- Timeshift no longer lists it, in a list read in the same run that is not empty.

Its tags do not matter. The reason is printed as `on-demand snapshot removed from Timeshift`. **This includes a date that only the backup still holds, so its last copy is deleted.** To keep such a snapshot, list it in `protected_snapshots`; the newest synced snapshot and the latest common parent are kept as well. Run `ts-btrfs prune --dry-run` first to see which dates would go. If Timeshift's list is missing or empty in a run, the rule is not applied and the run ends as completed with warnings, saying so.

### Tracked dates: everything in the cache or backup is in `state.json`

A date in the send cache or the backup repository stays in `state.json` until it is gone from both. Dates proven as complete pairs are in `snapshots`. Every other date is recorded under `tracked_dates`, with its tags:

- a backup copy whose Timeshift original and cache are gone (or that cannot be proven);
- a cache copy without a backup copy;
- a date whose copies do not prove each other.

Tags come from Timeshift when it still lists the date; otherwise from the backup copy's `info.json`. A cache-only date that Timeshift no longer lists has no tag source, so no tag rule keeps it and it is pruned. A backup copy whose `info.json` cannot be read is never deleted for lack of information: it is kept and reported as held back on every prune.

Tracked dates are kept or pruned by the same rules as proven pairs. They never count as the newest synced snapshot, never become the common parent and are never used as an incremental parent. When a tracked date is deleted, the backup copy goes first (same checks as paired deletion), then the cache copy (only below `cache_root`, never below `snapshot_root`), then the `state.json` entry. A date that is first tracked is reported once as held back; if the same run then transfers it completely (for example after an interrupted receive), it becomes a proven pair and the report is withdrawn. Every sync and prune prints the current list under `TRACKED DATES`.

A date selected for deletion is removed as one unit: the app-created source Timeshift snapshot (only when it is also beyond the app-snapshot count, through Timeshift), then the backup copy, then the send-cache copy, then the `state.json` entry. Each step must be confirmed before the next runs. A date stays for the next prune when a step cannot be confirmed:

- a Btrfs delete fails or a subvolume remains;
- the date folder holds something unexpected (anything other than the configured payloads and `info.json`);
- the cache can no longer be proven to belong to the app;
- Timeshift refuses or fails to delete the app-created snapshot, or its tags or comment no longer prove it is the app's;
- the source cannot be reached.

The reason is printed under `RETENTION DELETE`, and the run ends as completed with warnings, listing every date that is outside the rules but still present.


Pruning applies the backup retention rules to the backup and the send cache and, when `[manual_snapshot].cleanup_enabled = true`, the app-snapshot count to the Timeshift folder. With app snapshots arriving regularly, `retention_count = 10` converges to the 10 newest app-created snapshots in Timeshift after a successful real prune, whatever their tags. On the backup, app-created snapshots are kept by `retention_count` too, and in addition while any other retention rule keeps them. A date in `protected_snapshots` is never deleted from Timeshift.

Until 0.2.23 the Timeshift side was not separate. 0.2.22 decided it a second time from Timeshift's list and 0.2.23 from the backup plan; both mixed in H/D/W/M tags, which Timeshift never removes from a commented snapshot (the app's own included). 0.2.22 could hold such a date back on every run.

Timeshift deletion is still narrower than backup pruning. Before deleting an app-created source snapshot, the app re-reads the current Timeshift list and requires the snapshot to still have tag `O` and `manual_snapshot.marker`. For a normally tracked snapshot, state plus the live destination must prove every configured subvolume is fully backed up. The app then deletes the source snapshot with `timeshift --delete --snapshot <name> --scripted --yes`; it never raw-deletes the Timeshift snapshot with Btrfs or `rm`. When the backup copy is deleted too, the source Timeshift deletion happens **before** it, after backup proof has succeeded; if Timeshift deletion fails, the destination backup is left untouched so a later prune can safely re-prove and retry. When the backup keeps the date, only the Timeshift original is deleted (`SOURCE TIMESHIFT APP-SNAPSHOT RETENTION DELETE`). Without complete backup proof nothing is deleted from Timeshift and the run ends as completed with warnings.

#### Timeshift's qgroup bug

On Btrfs, `timeshift --delete` deletes one subvolume of the snapshot, then tries to destroy that subvolume's quota group (qgroup). In Timeshift releases with the old behaviour, a failure there (`E: Failed to destroy qgroup: '0/N'`) stops the whole removal: the other subvolumes, `info.json` and the snapshot folder stay, Timeshift still lists the snapshot, and it may still exit 0. Each later attempt deletes one more subvolume; the attempt with no subvolume left removes the folder. This happens whether quotas are on or off.

The app works around exactly that output and nothing else:

1. After every `timeshift --delete`, the app lists Timeshift again in the same command, whatever the delete returned.
2. If the snapshot is still listed and the output is exactly: `Deleted subvolume: <name> (Id:N)`, then `E: Failed to destroy qgroup: '0/N'` for that same N, then `E: Failed to remove snapshot: <snapshot>`, with no other `E:` line, the app repeats `timeshift --delete` for that snapshot. That is at most one attempt per configured subvolume plus one (3 for `@` and `@home`), each verified against Timeshift's list. The app never deletes Timeshift's folders itself.
3. The result is classified by `btrfs qgroup show` on the source:
   - **Quotas off:** a clean delete; the log notes `Timeshift qgroup bug worked around`, with no warning.
   - **Quotas on, or their state unreadable:** the snapshot counts as deleted, plus one warning naming the qgroup and suggesting `sudo btrfs qgroup clear-stale /` (Linux 6.10 and newer remove a deleted subvolume's qgroup automatically).
   - **Still listed after the last attempt, or any other Timeshift error:** a real failure. The backup and send-cache copies are kept, the run ends as completed with warnings, and Timeshift's `E:` lines are quoted in the warning.
4. After a confirmed delete, the backup and send-cache copies are deleted in the same run.

To see which case a machine is: `sudo btrfs qgroup show /` (an error saying quotas are not enabled means off) and `grep -i qgroup /etc/timeshift/timeshift.json` (Timeshift's own setting). If Timeshift's setting is on while the disk's quotas are off, switching it off in Timeshift's settings may stop the error at the source.

If old app-created source snapshots exist without matching state entries—for example after backup-side cleanup happened separately—the app treats them as source-only cleanup candidates by the same count. A tracked date (in the cache or backup but not a proven pair) never loses its Timeshift original this way. Such an old source snapshot is eligible only when the complete newest `retention_count` app-created source window is independently proven present in current state and on the live destination. If that retained backup window cannot be proven, source-only deletion is blocked. Normal/user-created Timeshift tag `O` snapshots are never included in this source-app cleanup; `[retention].cleanup_ondemand` continues to control only their backup-side retention.

Pruning can be enabled from config with `prune_after_sync = true` or from CLI with `sync --prune`. Real deletion requires all of these:

```text
1. non-dry-run mode
2. pruning enabled
3. --yes-delete passed
```

Examples:

```bash
ts-btrfs prune --config ./config.toml --dry-run
ts-btrfs prune --config ./config.toml --run --yes-delete
ts-btrfs sync --config ./config.toml --run --prune --yes-delete
```

## Destroy leftovers when retiring this setup

`destroy-leftovers` is a separate destructive command for the case where you no longer want to use this app/setup and want to remove app-created source send-cache and/or destination backup leftovers. It ignores retention rules and `state.json` because it is not a normal prune operation. It never deletes `source.snapshot_root`, because that belongs to Timeshift and contains the user's own source snapshots.

Source send-cache cleanup deletes nested Btrfs subvolumes deepest-first. Cache entries can be container subvolumes such as `send-cache/<snapshot>` with child payload subvolumes such as `send-cache/<snapshot>/@`. The app walks the Btrfs tree, deletes children before parents, and never falls back to recursive ordinary deletion. The destination is handled the same way: received `@`/`@home` subvolumes are deleted before the date subvolume, which also removes `info.json`. An ordinary non-empty configured source or destination root is refused for manual inspection in both dry-run and real-run modes. Destination snapshot-date cleanup also refuses unexpected nested Btrfs subvolumes or unexpected ordinary content instead of deleting an unknown tree.

A real cleanup target is reported as `complete` only after all planned subvolume paths returned exact deletion confirmations and a separate final existence check confirmed that the configured root is absent. The terminal prints `verified configured root absent: yes` immediately before `result: complete`. Zero confirmations, fewer confirmations than planned, an existence-check failure, a surviving configured root, or any remaining child subvolume marks the target `incomplete`. If the root remains, the app rebuilds its Btrfs index and prints every remaining subvolume for diagnosis. The source and destination targets use the same completion rule.

Dry-run is the default:

```bash
ts-btrfs destroy-leftovers --config ./config.toml --delete-both --dry-run
```

Real destruction additionally requires `--run --i-understand-this-destroys-data` and the command's typed confirmations.

## Logging and notifications

Set top-level `log_dir` to enable split per-run logs. Logging starts immediately after the config is loaded and before command work begins. Normal app stdout is copied to `.log`. Normal command stderr is copied to `.err`. Command output in `.log` is kept short: a run of more than 4 `btrfs subvolume list` lines is written as one count line (`[N btrfs subvolume list lines not logged]`), and a base64 field longer than 4096 characters on one of the app's probe lines is written as its decoded size (`<base64 not logged: N bytes, M lines>`). The commands, return codes and all other output are logged as before; the app itself always reads the full output. This applies to sync/prune and also to guarded maintenance/destructive commands such as `destroy-leftovers`, `clear-state`, and `delete-lock`. Transfer stderr is handled differently because successful `btrfs send` and `mbuffer` both write normal status/progress to stderr: that transfer text is kept in `.btrfs`/`.mbuffer`, and is copied to `.err` only if the transfer pipeline fails.

For `destroy-leftovers`, logs must survive the cleanup. If the configured `log_dir` is inside a selected delete target, the command warns and uses a survivor log directory outside the target, such as `./logs` or `~/.cache/timeshift-btrfs-sync/logs`. This avoids opening log files inside a tree that is about to be removed. Local containment is resolved through real filesystem paths, so a symlinked log directory that points inside a delete target is also moved to a survivor location.

```text
*.log      normal command/control output
*.err      real command/pipeline error output
*.btrfs    Btrfs send/receive command headers and status/verbose output
*.mbuffer  mbuffer progress and summary
*.succes   final mail-friendly summary body: run name, sync summary, overall/destination/source-cache cleanup, transfer list
```

Email notifications can attach these log files when `mail.attach_logs = true`. Missing files and 0-byte files are skipped. `mail.max_attachment_bytes` (default `5000000`) leaves out any file larger than the cap and names it in the mail body, so the message stays below common mail-server limits; `0` removes the cap. When `.succes` exists and has content, its text is used as the plain-text email message body. For `sync`, finalization replaces any intermediate `.succes` retention text so the body always starts with the configured top-level `name`, followed immediately by `SYNC SUMMARY` and the overall/destination/source-cache cleanup blocks; the transferred-snapshots list follows those summaries. The full `.log` remains a separate attachment rather than being copied into the message body.

MQTT notifications publish simple JSON status to the configured topic, with `state` `success`, `warning` or `failure`. Failure messages include exit code, error text, and latest captured stderr; warning and failure messages include the held-back items in `warnings`, and a failed mail channel is added as `notification_errors`. MQTT uses optional `paho-mqtt`; email uses Python standard library `smtplib` / `email` by default, or the local `mailx`/`mail` utility when `[mail].use_mailx_util = true`.

## Transfer output

`mbuffer` is the useful live throughput display. It can show rate, total transferred, elapsed time, and buffer fill. TimeShift-BTRFS-Sync runs the mbuffer stage in a fresh session so mbuffer cannot redirect progress directly to `/dev/tty`; stderr is instead captured, written to `.mbuffer`, and mirrored live to the terminal. This also makes the final mbuffer-reported byte total available to `SYNC SUMMARY`. Btrfs verbose output is optional and can be useful for debugging, but it is operation/detail output, not a percentage progress bar.

The app does not estimate a progress bar from Btrfs disk-usage values because those values can be very different from the real send-stream size.

## Destination filesystem compression

The app does not set destination Btrfs compression properties. If you want received backup snapshots to be stored compressed on the receiving end, mount the receiving Btrfs filesystem/subvolume with compression enabled before running the app.

For example, configure the receiving mount outside this app with a Btrfs mount option such as `compress=zstd` or `compress=zstd:<level>` in `/etc/fstab`, then use that mounted path as `destination.target_root`.

`source.send_compressed_data = true` only controls the Btrfs send stream. It can send already-compressed source extents efficiently when supported, but it does not configure destination compression. Destination compression is decided by how the receiving Btrfs filesystem/subvolume is mounted or configured outside the app.

## Installation and executable builds

Install instructions, editable install steps, and PyInstaller executable build commands are kept in [`INSTALL.md`](INSTALL.md).

From the extracted project root, create and activate a Python 3.11+ virtual environment, then install from `requirements.txt`:

```bash
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements.txt
python -m pip check
ts-btrfs --version
```

`python -m pip` uses the activated environment. The requirements file installs this project in editable mode, creates `.venv/bin/ts-btrfs`, and installs both **paho-mqtt** and **PyInstaller** with their dependencies through the existing `pyproject.toml` extras. Run from the project root so `-e .[mqtt,pyinstaller]` resolves correctly. Installing MQTT support does not enable notifications; `[mqtt].enabled` still controls that behavior.

Verify both modules and build with MQTT support:

```bash
python -c "import paho.mqtt.client; import PyInstaller; print('MQTT and PyInstaller imports passed')"
python3 scripts/build_pyinstaller.py --mode onefile --with-mqtt
```

For a smaller source-only installation, use `python -m pip install -e .` instead of the full requirements file. That core application uses Python's standard library.

External tools such as Btrfs, Timeshift and SSH are system packages; pip does not install them. Run `deactivate` when finished, and `. .venv/bin/activate` to reactivate this environment later. No sudo is needed for pip inside the venv. If `python3 -m venv` is unavailable, install your distribution's venv package as described in INSTALL.md.

For PyInstaller builds, see the dedicated `INSTALL.md` section for both folder-style and one-file executables.

The PyInstaller helper bundles the complete `timeshift_btrfs_sync/data/` directory, so executable builds include all eight current `init-config` profiles. After building, verify them with the commands shown in `INSTALL.md`.

## Usual test flow

```bash
ts-btrfs test-source --config ./config.toml
ts-btrfs list-source --config ./config.toml
ts-btrfs sync --config ./config.toml --dry-run
ts-btrfs sync --config ./config.toml --run --limit 1
```

When that looks correct, run a full sync:

```bash
ts-btrfs sync --config ./config.toml --run
```

Run with pruning only when you are ready for destination deletes:

```bash
ts-btrfs sync --config ./config.toml --run --prune --yes-delete
```

Inspect a single or complete-chain restore plan without modifying Timeshift:

```bash
ts-btrfs restore --config ./config.toml \
  --snapshot 2026-07-15_05-00-02 \
  --dry-run

# Or find the newest safely confirmed shared timestamp and preview all newer backups.
ts-btrfs restore --config ./config.toml --all --dry-run
```

## Project tests

The project has two separate test levels.

**Unit tests** need only Python 3.11+ and pytest: no root, Btrfs, Timeshift, SSH, sudo or network. They run in ordinary containers, including ChatGPT/Codex. They also contain the regression tests for every defect found against real Timeshift.

```bash
python3 -m pip install pytest
python3 -m pytest -q
```

To prove that no unit test reaches a real system tool (no root needed):

```bash
tests/integration/check_unit_tests_portable.sh
```

**The real-Timeshift integration lab** in [`tests/integration/`](tests/integration/README.md) runs the app against real Timeshift on a virtual Ubuntu-on-Btrfs system over real SSH. It needs root, installs packages, creates zram and loop devices, mounts filesystems, adds a udev rule and starts two localhost-only sshd processes. So it runs only on a disposable VM or CI runner, and only with `TS_BTRFS_INTEGRATION=1`. Without that setting, a normal `pytest` run skips it, and its scripts refuse with exit code 2. Its README lists the requirements, every host change, the settings and the scenarios.

## Configuration

Generate the complete normal sync/local-restore profile:

```bash
ts-btrfs init-config --profile sync --path ./config.toml
nano config.toml
```

Generate the complete SSH-backup-to-local-Timeshift pull-restore profile:

```bash
ts-btrfs init-config --profile restore-pull --path ./config-restore-pull.toml
nano config-restore-pull.toml
```

Generate the SSH Timeshift source → local backup → push-restore round-trip profile:

```bash
ts-btrfs init-config --profile remote-roundtrip --path ./config-remote-roundtrip.toml
nano config-remote-roundtrip.toml
```

All packaged profiles contain every current configuration key with comments. The pull-restore profile is restore-only and is preconfigured with `[restore] mode = "ssh"`; `sync` refuses it because normal sync cannot write `destination.target_root` to the SSH backup host. The remote-roundtrip profile pairs `source.mode = "ssh"` with `restore.mode = "ssh-target"`, so the same `[ssh]` host is the Timeshift source during backup and the Timeshift target during push restore. The SSH sections document key authentication, encrypted-key `identity_passphrase`/`identity_passphrase_file`, separate remote-account `password`/`password_file`, prompt-aware askpass handling, `sshpass` for password-only authentication, port, cipher, compression, ControlMaster, host-key checking, timeouts, keepalives, and jump-host arguments.

The packaged `timeshift_btrfs_sync/data/config.example.toml` file contains all options with safe defaults. Keep `default_dry_run = true` and `retention.cleanup_ondemand = false` unless you intentionally want less conservative behavior. Incremental sends require a proven matching parent; there is no unsafe override to continue when source and destination parent metadata does not match. Manual snapshot creation follows the same safety model: existing destinations require a UUID-confirmed source/destination anchor and a proven next-parent path before Timeshift is asked to create a new source snapshot, while a destination that was empty at run start may start with a full seed.

## Command reference

Top-level help lists every command and the installed version. Each command-specific help page is intentionally self-contained: `ts-btrfs <command> --help` explains every flag, required combination, config interaction, examples, and the relevant safety/troubleshooting rules. `--version` works both before a command (`ts-btrfs --version`) and after one (`ts-btrfs sync --version`).

### Global

| Flag | What it does | Why it may be needed |
|---|---|---|
| `--help` | Shows help for the main command or subcommand. | Use it to check the exact supported flags in the installed package. |
| `--version` | Prints the installed app version and exits. It works at the top level and after any subcommand. | Useful when confirming exactly which package/source tree is running, including `ts-btrfs sync --version`. |

### `init-config`

Writes one complete commented config profile.

| Flag | What it does | Why it may be needed |
|---|---|---|
| `--path PATH` | Writes the selected profile to `PATH`; default is `./ts-btrfs.toml`. | Lets you create a config in the folder or name you prefer. |
| `--profile sync` | Writes the normal sync/local-restore profile; this is the default. | Use for SSH-source backup, local backup, and restore from a locally mounted backup repository. |
| `--profile restore-pull` | Writes the complete SSH-backup-to-local-Timeshift profile. | Sets `[restore] mode = "ssh"`; this profile is restore-only and `sync` refuses it. |
| `--profile remote-roundtrip` | Writes the SSH Timeshift source → local backup → SSH-target push-restore profile. | Pairs `source.mode = "ssh"` with `restore.mode = "ssh-target"` so backup and restore use the same SSH Timeshift host. |
| `--force` | Overwrites the target file if it already exists. | Needed when refreshing an existing generated template. Review changes before replacing a real config. |

### `test-source`

Tests the configured source endpoint and the required source sudo commands. In `source.mode = "local"`, SSH is skipped.

| Flag | What it does | Why it may be needed |
|---|---|---|
| `--config`, `-c` | Loads the chosen TOML config. | Needed so the app knows source mode, source command paths, and SSH settings when SSH mode is used. |

### `list-source`

Lists source Timeshift snapshots.

| Flag | What it does | Why it may be needed |
|---|---|---|
| `--config`, `-c` | Loads the chosen TOML config. | Needed for source mode and source snapshot settings. |
| `--verify-btrfs` | Runs slower Btrfs checks for every configured source subvolume during listing. | Useful when validating a new `snapshot_root` or subvolume layout. Omit it for faster normal listing. |

### `list-snapshots`

Prints three Timeshift-style snapshot tables, always in this order:

1. **TIMESHIFT SNAPSHOTS** — original snapshots in `source.snapshot_root`, supplemented by `timeshift --list`.
2. **CACHE_ROOT SNAPSHOTS** — physical send-cache snapshots in `source.cache_root`.
3. **TARGET_ROOT SNAPSHOTS** — backup snapshots in `destination.target_root/snapshots`.

Each table shows dates, O/H/D/W/M/B tags, descriptions, Btrfs payload flags (`ro`, `rw`, `?`), verification status, metadata origin, device/filesystem UUID when available and total/used/free space. A date containing both `@` and `@home` counts once.

```bash
ts-btrfs list-snapshots --config ./config.toml
# Explicitly inspect the hosts used by restore:
ts-btrfs list-snapshots --config ./restore.toml --workflow restore
# Source checkout without installation:
python3 -m timeshift_btrfs_sync list-snapshots --config ./config.toml
```

| Flag | Meaning |
|---|---|
| `--config`, `-c` | Required TOML file selecting paths, Btrfs/Timeshift commands, source/destination sudo prefixes and SSH settings. |
| `--workflow auto` | Default: restore host rules when `restore.mode` is `ssh` or `ssh-target`, otherwise backup host rules. Covers all eight supplied profiles. |
| `--workflow backup` | Timeshift/cache follows `source.mode`; target backup repository is local. |
| `--workflow restore` | Both hosts follow `restore.mode`, exactly as `restore` does. With local restore, inspect local Timeshift even if backup uses an SSH source. |
| `--include-timeshift` | Accepted for compatibility; all three tables are now always included, with Timeshift first. |
| `--check-pairs` | Also exit 1 unless an enabled cache and destination have complete inventories and matching readonly send/Received UUIDs for every configured payload of every date. Comparison warnings are always displayed; this flag changes only the exit code. |
| `--help`, `-h` | Describe flags, endpoint ownership, restricted sudo, metadata fallbacks and examples. |
| `--version` | Show the installed source version without loading config or contacting hosts. |

| Workflow | Timeshift/cache side | Target backup repository side |
|---|---|---|
| backup, `source.mode = "local"` | local | local |
| backup, `source.mode = "ssh"` | configured SSH host | local |
| restore, `restore.mode = "local"` | local | local |
| restore, `restore.mode = "ssh"` (pull restore) | local | configured SSH host |
| restore, `restore.mode = "ssh-target"` (push restore) | configured SSH host | local |

Source/cache and target headings keep their configuration meanings during restore even though restored data flows from target backup into Timeshift. Every section prints the actual endpoint and path.

#### Restricted service-account permissions

Run the app as the normal local account and authenticate SSH as your service user. This command **honors `source.sudo` for source Btrfs/Timeshift reads and `destination.sudo` for target Btrfs reads**. For an account with passwordless sudo to these two programs, use `sudo = "sudo -n"` in the relevant sections. It does not require an SSH root login and never requests sudo access to `sh`, `ls`, `cat`, `base64`, `df` or Python.

Snapshot discovery uses configured Btrfs `subvolume list` UUID and readonly views: per root its direct children, and one whole-filesystem listing (shared by the snapshot root and the send cache) for the payloads nested in date subvolumes; a date that listing cannot prove is queried on its own. Exact `btrfs property get -ts PATH ro` is used only when a flag/ordinary-directory discovery needs verification. Each host is read in **one session**: on the Timeshift side `timeshift --list`, then the snapshot root's Btrfs reads, filesystem identity, directory scan and `df`, then the same for the cache. The backup repository side gets its own single session. Follow-up reads run only for what that session could not settle. Captured reads are batched with bounded command size over the existing transport. Denied ordinary `ls`/directory traversal does not hide dates whose payloads are found through Btrfs. Direct readable directory entries supplement the Btrfs inventory and keep missing or symlinked payloads visible. Symlink date/payload/control-file entries are not used as verified payloads or read as metadata. Hidden receive chains and non-date helper files are excluded.

`timeshift --list` runs through the configured source sudo/Timeshift command. Timeshift may mount its normal repository and write its own normal operational logs during listing. The application performs no explicit mount, snapshot creation/deletion, backup, restore, cleanup, app lock/state/log write or notification action. Observations can change during concurrent Timeshift/backup work; Complete proves configured Btrfs payload presence, not transfer/restore eligibility.

#### Metadata and expired originals

The Timeshift source table uses `timeshift --list` for tags and descriptions. Timeshift already reads its control files, so the app does not read `snapshot_root/<date>/info.json` again for dates supplied by that command. Direct source JSON reads remain useful for physically discovered dates omitted by Timeshift, or when its listing fails. A known filesystem-UUID mismatch blocks use of the Timeshift rows and reads the configured snapshot root's own JSON instead, while reporting the mismatch. Timeshift-listed dates not physically confirmed remain visible as unverified.

Cache and target tables read their **own regular `info.json` files as the login user, without sudo**. Btrfs discovers physical payloads and readonly/UUID facts; ordinary JSON reads supply O/H/D/W/M/B tags and descriptions. Readable cache and target files take precedence over source metadata, preserving each repository's stored tags even when the source has changed them. The same readers run locally or through the existing SSH transport in every backup/restore direction. No root file-reader command is needed.

Cache folders created by the app normally contain payload subvolumes and **do not automatically contain their own `info.json`**. The cache's directory scan already looks for one, so no separate read is made for a missing file. For those dates, the report first uses available same-date source metadata (source JSON or current Timeshift listing). If the original expired, a cache row may use target metadata only when every configured payload is physically present, readonly, and its send UUID matches the target's Received UUID. The same proof can supply source metadata to an unreadable target row. Every fallback is labeled with its origin. A readable target control file retains its own stored tags even when current source tags differ. No stale state.json metadata is substituted.

Readable control files need no additional privileges. Missing files, invalid JSON, absent originals or actual read failures remain `?` unless a supported live fallback supplies the metadata. The listing changes no permissions or sudoers, and uses no stale state.json metadata. Tags/description unknown alone do not fail an otherwise complete physical inventory. Metadata comments/control characters are sanitized for terminal output.

#### Space, status and exit codes

Normal GNU `df -h -P -T` reports filesystem availability without sudo. For a Btrfs subvolume that is not itself a mountpoint (typically the send cache and the backup `snapshots` root), df prints `-` as type and device while its size figures are correct. `findmnt` then supplies type, mountpoint, device and filesystem UUID without sudo, labeled `df space; type and mountpoint from findmnt`. A `df` type of `-` is unknown, not a non-Btrfs verdict. Only if df itself fails, or neither `findmnt` nor Btrfs can name the filesystem, does the command try the configured sudo Btrfs `filesystem usage -b` reader. Its origin is labeled: statfs free space when available, otherwise the conservative estimated/minimum free value. Fallback total/used values are Btrfs-reported device/allocation figures, and mount/percentage can be unavailable rather than guessed. A disabled cache remains a separate DISABLED table using the source snapshot-root filesystem for its space report.

Filesystem free space can be shared by multiple tables and is not exclusive snapshot usage or guaranteed receive capacity. Missing/inaccessible roots, wrong filesystem types, required Btrfs/Timeshift failures, incomplete payloads or unavailable space reports keep other tables visible, then exit **1**. Failed nested date queries retain successful dates and mark the section incomplete. **0** means required inventory/space reads completed, including empty repositories or disabled cache; **2** means invalid config/arguments. Counts distinguish dates with at least one verified payload from unverified entries, including incomplete pairs. Pair differences alone are warnings with the default exit policy; `--check-pairs` also exits 1 for any cache-only, destination-only or unproven shared date, incomplete discovery or disabled cache.

#### Cache/destination comparison

After the three tables, **CACHE / DESTINATION COMPARISON** always reports physical cache/destination totals, shared date names, proven readonly UUID pairs, cache-only dates, destination-only dates and unproven shared dates. It lists every differing date. Equal counts and date names alone are insufficient: every configured payload must be readonly and its send UUID must equal the receiver's Received UUID. Changed O/H/D/W/M/B tags do not invalidate that identity. Incomplete discovery is labeled; a date not observed in a partial inventory is not proof it is absent.

Cache-only dates are classified inside/outside the oldest/newest proven shared-pair range. This observed range is diagnostic: actual redundant cleanup uses the latest verified state pair after reconciliation; older dates outside this observed range can also qualify. Listing does not read or rebuild state and never authorizes deletion. A disabled cache is explicitly labeled, and target-only dates can be legitimate when direct readonly originals were sent without caching.

For example, 36 cache dates and 17 destination dates with all 17 shared and UUID-proven yields a warning with **19 cache-only dates**. July leftovers between a June 23 pair and an October 12 pair are inside the range, rather than newer snapshots waiting to be transferred. Ordinary Timeshift originals are a separate inventory and need not equal cache/destination counts.

Preview reconciliation and safe cleanup using the same job config. Real redundant deletion is performed by successful sync with requested cleanup:

```bash
python3 -m timeshift_btrfs_sync prune --config ./config.toml --dry-run
# Apply paired retention only (standalone prune skips redundant cache extras):
python3 -m timeshift_btrfs_sync prune --config ./config.toml --run --yes-delete
# Request cleanup after a real sync:
python3 -m timeshift_btrfs_sync sync --config ./config.toml --run --prune --yes-delete
# Read-only parity check for scripts:
python3 -m timeshift_btrfs_sync list-snapshots --config ./config.toml --check-pairs
```

Sync without requested cleanup does not delete cache leftovers. Cleanup must have `[source].cleanup_superseded_cache = true` and `delete_redundant_snapshots = true` (default), complete inventories, verified ownership/lineage and provable destination absence. Protected/tracked dates, incomplete-transfer parents, uncertain native identities/layouts, and newer dates remain. Ordinary cache access is unnecessary only after complete native ownership proof. Therefore equality after sync is expected only when cleanup was requested and every extra cache date passes those checks. Review the source send-cache cleanup summary for confirmed deletion and blocked/retry counts.

### `sync`

Pulls missing source snapshot subvolumes to the destination.

| Flag | What it does | Why it may be needed |
|---|---|---|
| `--config`, `-c` | Loads the chosen TOML config. | Needed for all source, destination, stream, retention, and notification settings. |
| `--dry-run` | Prints the sync/prune plan without destination preparation, lock creation, receiving, state writing, manual snapshot creation, or deletion. | Safest way to inspect what the app intends to do without touching the destination, except optional log files. |
| `--run` | Forces real send/receive work. | Overrides `default_dry_run = true`; without either run-mode flag, `default_dry_run` decides. |
| `--limit LIMIT` | Soft payload-send limit checked between whole snapshot dates; a started date completes all configured payloads. | For example, `--limit 1` can send both `@` and `@home` for one date. It does not mean one payload or N dates. |
| `--snapshot SNAPSHOT` | Syncs only one Timeshift snapshot name. | Useful for targeted testing or retrying one known snapshot. Automatic manual snapshot creation is skipped. |
| `--resend` | Tries to transfer even if `state.json` says it was already synced. | Useful for controlled repair/testing, but should be used carefully to avoid conflicts. |
| `--prune` | Runs retention pruning after sync. | Applies backup retention and guarded paired cleanup of old app-created `O` snapshots. Real deletion still needs `--run --yes-delete`. |
| `--yes-delete` | Allows real pruning deletes when pruning is enabled and command is non-dry-run. | Extra safety confirmation for destination cleanup and any eligible Timeshift app-snapshot retirement. |

### `prune`

Applies retention without syncing first. Backup snapshots follow `[retention]`; app-created tag `O` snapshots additionally follow `[manual_snapshot].retention_count` on both source and destination when `cleanup_enabled = true`.

| Flag | What it does | Why it may be needed |
|---|---|---|
| `--config`, `-c` | Loads the chosen TOML config. | Needed for destination and retention settings. |
| `--dry-run` | Shows what would be deleted without creating a lock file, saving state, or deleting anything. | Use before real pruning to verify retention behavior. |
| `--run` | Allows pruning to run for real if `--yes-delete` is also present. | Required for actual deletion. |
| `--yes-delete` | Confirms real deletion. | Prevents accidental destructive retention cleanup. |

### `restore`

Restores either one backup or a complete backup chain to `source.snapshot_root` in Timeshift's native layout. `--all` finds the newest timestamp physically present in both configured repositories. It prefers exact `state.json`/Btrfs or retained-cache lineage, and falls back to matching same-date `info.json` `sys-uuid`/`type` when all configured payloads are real Btrfs subvolumes on both sides. A chain always full-receives the exact common backup as a hidden receiver-side seed before later incrementals. Writable Timeshift payloads are CoW snapshots of the hidden received subvolumes.

| Flag | What it does | Why it may be needed |
|---|---|---|
| `--config`, `-c` | Loads source endpoint, backup destination, stream, sudo, state, and lock settings. | Required to locate the backup, current Timeshift repository, and UUID identity history. |
| `--snapshot SNAPSHOT` | Restores exactly one timestamp with a full send. | Use for an isolated snapshot import. Mutually exclusive with `--all`. |
| `--all` | Restores every backup newer than the newest safely confirmed timestamp present in both repositories. | Full-receives the exact common backup as a hidden receiver-side seed, then applies every newer backup incrementally. Mutually exclusive with `--snapshot`. |
| `--allow-no-common-parent` | Allows `--all` to proceed when no shared timestamp passes either exact Btrfs lineage proof or matching same-date `info.json` identity proof. | Dangerous escape hatch for a full oldest-to-newest restore. It adds stronger typed confirmation. |
| `--allow-os-identity-mismatch` | Allows restore when the selected backup identity cannot be matched to the current Timeshift repository and no exact Btrfs proof overrides that warning. | Dangerous escape hatch when the backup may belong to another OS. It requires `I UNDERSTAND THIS BACKUP MAY BELONG TO ANOTHER OS`. |
| `--dry-run` | Validates physical timestamp overlap, exact state/cache Btrfs proof where available, matching same-date `info.json` identity fallback, and the hidden-seed/incremental plan without changing Timeshift. | Always use first; it shows which newest shared timestamp was accepted, the proof method, and the receiver-side seed plan. |
| `--run` | Performs the restore. | Required to modify the Timeshift repository. |
| `--create-pre-restore-snapshot` | Creates and verifies one Timeshift on-demand safety snapshot before any receive. | The snapshot is created only on the Timeshift restore target, never on the backup repository, and is retained if restore later fails. |
| `--i-understand-this-modifies-timeshift` | Required with `--run`. | Confirms direct Timeshift changes; the command then also requires `I UNDERSTAND TIMESHIFT MAY DELETE RESTORED SNAPSHOTS OR OLDER THAN RESTORED SNAPSHOTS` before receiving data. |

A local restore normally needs to run as root unless `source.sudo` can run the exact ordinary filesystem commands listed in the restore-permissions section. In SSH mode those permissions are required on the remote source.

### `create-manual`

Creates one source Timeshift on-demand snapshot using the configured source. Timeshift assigns tag `O` by default.

| Flag | What it does | Why it may be needed |
|---|---|---|
| `--config`, `-c` | Loads the chosen TOML config. | Needed for source mode, Timeshift command, and manual snapshot safety settings. |
| `--comment COMMENT` | Passes a custom comment to `timeshift --create --comments`. | Useful to identify why the snapshot was created and to include the configured marker text. |

### `clear-state`

Removes the configured `state_file` after guarded confirmation. This command does not delete source snapshots, source cache snapshots, destination snapshots, or Timeshift-owned paths. It is useful after a failed transfer when you want the next sync to rebuild state from exact Btrfs UUID matches. When `log_dir` is enabled, the command writes the normal split run logs.

Real removal acquires the existing app lock first, so it refuses to run while another sync/prune job is active. It does not create destination/helper folders as a side effect.

| Flag | What it does | Why it may be needed |
|---|---|---|
| `--config`, `-c` | Loads the chosen TOML config. | Required so the app knows the exact configured `state_file`, `lock_file`, and job name. |
| `--dry-run` | Shows the configured state file that would be removed. | Default mode; does not remove anything. |
| `--run` | Allows real state-file removal. | Still requires the long danger flag and typed confirmations. |
| `--i-understand-this-clears-state` | Required with `--run`. | Confirms you understand removing state can break incremental continuity unless state recovery can prove UUID matches. |

### `delete-lock`

Removes the configured `lock_file` only when it is stale and no running `ts-btrfs` process currently holds it. This command is not for stopping a running sync/prune job. Stop the process first; then use `delete-lock` only if the file remains. When `log_dir` is enabled, the command writes the normal split run logs.

| Flag | What it does | Why it may be needed |
|---|---|---|
| `--config`, `-c` | Loads the chosen TOML config. | Required so the app knows the exact configured `lock_file` and job name. |
| `--dry-run` | Shows the configured lock file that would be removed. | Default mode; does not remove anything. |
| `--run` | Allows real stale-lock removal. | Still requires the long danger flag and typed confirmations. |
| `--i-understand-this-deletes-lock` | Required with `--run`. | Confirms you understand deleting a lock must not be used to bypass an active running job. |

### `show-state`

Shows the local state tracking file.

| Flag | What it does | Why it may be needed |
|---|---|---|
| `--config`, `-c` | Loads the chosen TOML config. | Needed to locate `state.json`. |
| `--json` | Prints raw `state.json`. | Useful for debugging parent metadata or automation parsing. |

### Reconcile and remove redundant cache dates

```toml
[source]
cleanup_superseded_cache = true
delete_redundant_snapshots = true
```

`delete_redundant_snapshots` defaults to **true**, including when omitted. Use a dedicated app-owned native Btrfs `cache_root` per backup job. A verified cache root authorizes removal of qualifying dated Btrfs trees and their contents; keep unrelated data elsewhere. Setting this option to false disables only extra cache cleanup. `cleanup_superseded_cache = false` remains the master switch for paired and redundant cache deletion. Reconciliation still runs with either switch disabled.

**Real redundant cleanup runs only after a successful real sync**, followed by paired retention, with requested cleanup (`--prune` or `prune_after_sync = true`) and `--yes-delete`. A completed no-op sync can qualify when existing full cache/state/destination pairs are freshly proven. Failed sync does not call cleanup. Standalone `prune --dry-run` previews redundant cleanup; standalone real prune still applies paired retention but explicitly skips extra cache deletion because no sync succeeded in that invocation. Listing and restore never delete redundant caches.

```bash
python3 -m timeshift_btrfs_sync prune --config ./config.toml --dry-run
python3 -m timeshift_btrfs_sync sync --config ./config.toml --run --prune --yes-delete
```

Reconciliation recovers missing complete matching dates into state before retention. After paired retention, refresh cache/destination inventories. Verify the native cache root UUID/ID and full numeric containment; reject native identity overlap with Timeshift originals. All cache-backed complete state records must resolve to canonical same-date cache paths and match fresh readonly sender UUIDs and receiver Received UUIDs. Require at least one complete cache-backed anchor. Incomplete transfer state, failed inventory or ambiguous ownership keeps extras.

An untracked, unprotected cache-only **Timeshift-style date no newer than the latest confirmed pair** qualifies when it is a native readonly Btrfs snapshot or a native date container containing readonly snapshots. This includes dates older than the oldest retained pair and partial/legacy readonly layouts. Newer dates and referenced incomplete-transfer parents remain protected. A destination date that exists or whose absence cannot be proven blocks deletion. Known original lineage must match; writable, foreign received or changed native identities are preserved. Bare ordinary directories and non-date entries are never extra-delete candidates.

Once that ownership is proven, ordinary cache listing, cache JSON and ordinary file-entry checks are not deletion prerequisites. Existing files/directories/symlinks inside an authorized dated Btrfs tree are removed as its subvolumes are deleted. No sudo shell/cat/ls/Python is added. The shared tree engine rechecks the exact UUID/ID/readonly lineage and subtree, then uses configured Btrfs `subvolume delete --commit-after --subvolid <id> <verified-cache-root>` deepest-first. Numeric IDs prevent path redirection. Final Btrfs ID enumeration on the unchanged surviving cache root proves the planned IDs are absent; ordinary permission failures are never used as absence proof. Unsupported ID-deletion flags or failed commands leave an explicit retry result. See the [Btrfs subvolume documentation](https://btrfs.readthedocs.io/en/latest/btrfs-subvolume.html).

The source summary separates redundant candidates, confirmed deletion, blocked dates and skip reason from destination/state cleanup. Paired/state counters retain their meaning. For 36 cache dates and 17 UUID-proven retained destination/state pairs, 19 stale cache-only dates can be removed after successful sync without removing a destination or Timeshift original. Ambiguous or protected dates remain.

### Remove redundant destination dates

```toml
[destination]
delete_redundant_snapshots = true
```

This strict boolean defaults to **true** when omitted. It is independent of `[source].delete_redundant_snapshots` and `cleanup_superseded_cache`. Use a dedicated destination repository for this job. The existing sync cleanup command above previews/applies both sides; no new command is needed. Real receiver-only deletion requires successful sync in this invocation, requested cleanup and `--yes-delete`. Standalone real prune skips extra deletion; dry prune previews it. Restore and listing never delete extras.

After missing complete pairs have been recovered into state and paired retention has run, refresh both native inventories. Derive the **newest complete live UUID-confirmed state pair as the inclusive upper limit**. Consider all untracked, unprotected destination dates no newer than that pair that have no native source-cache date/subtree. There is **no lower date limit**: dates older than the oldest retained pair are also checked. Anything newer than the latest confirmed pair remains protected for a future transfer. Require a calendar-valid `YYYY-MM-DD_HH-MM-SS` name and an unchanged native readonly snapshot, or a native date container whose snapshot children are readonly. Partial and bare readonly native snapshot layouts can qualify. Writable or unproven snapshot children block the entire date. Changed O/H/D/W/M/B tags do not affect UUID proof.

Prove the dedicated native cache root, canonical cache-backed state paths and all matching sender/Received UUID pairs, plus the native destination snapshots-root identity and complete containment. Fresh receiver UUIDs/IDs must agree with state and inventory. Require at least one full cache-backed anchor; missing cache_root, partial discovery, incomplete state or uncertain roots preserve extras. Known source/cache snapshot identities, tracked dates, exclusions, active incomplete-transfer parents and dates newer than the latest confirmed pair remain protected. Ordinary Timeshift originals are never deleted by this option.

Recheck the complete source-cache view immediately before deleting each receiver date; a newly appearing cache counterpart or failed read keeps it. The existing tree engine deletes exact native Btrfs IDs deepest-first with transaction commit and proves those IDs absent through the unchanged surviving destination root. No sudo shell/file reader, permission change or ordinary recursive deletion is used. Regular contents inside an authorized dated Btrfs tree disappear with its subvolumes.

`list-snapshots --config ./config.toml` reports destination-only dates, counts at/before versus after the latest shared pair, and labels older-than-first and newer-than-latest dates. `--check-pairs` returns 1 for differences. Listing does not read state; its shared physical range is diagnostic, while actual deletion uses the freshly confirmed **state** upper limit. Older-than-first dates can qualify; newer-than-latest dates cannot qualify. Review `prune --dry-run` for the deletion decision and `DESTINATION CLEANUP SUMMARY` for redundant candidates, confirmed-gone, blocked and skipped counts. Paired/state cleanup counters keep their existing meaning.

Qualifying stale destination dates no newer than the confirmed upper limit are removed when cleanup succeeds, including dates older than the oldest retained pair. **An equal cache/destination count is not guaranteed**: newer, tracked, excluded, writable or uncertain dates deliberately remain. Namespace disappearance is confirmed; asynchronous Btrfs space reclamation can take longer.

### `destroy-leftovers`

Destroys configured source/destination leftovers when this app setup is being retired. This is not a prune command and does not use retention or `state.json` safety. Configured Btrfs roots are scanned recursively and their child subvolumes are deleted deepest-first before the root subvolume. There is no recursive ordinary-directory fallback. A configured ordinary non-empty source cache root or destination root is refused and must be inspected manually in both dry-run and real-run modes; an empty ordinary root may be removed with `rmdir`. Unexpected nested destination Btrfs subvolumes are also refused rather than treated as configured payload children. The command never deletes `source.snapshot_root`.

For a real run, every discovered deletion path must be individually confirmed by the deletion command. The command then checks the configured root again. `result: complete` is printed only together with `verified configured root absent: yes`. When the root still exists, `destroy-leftovers` rebuilds the current Btrfs index below it and prints all remaining subvolumes; the summary counts that target as incomplete and the command returns an error.

Tree discovery first reads the exact root subvolume ID, then uses one filesystem-wide `btrfs subvolume list -a -p <configured-root>` command per endpoint. It follows numeric containing-parent IDs from that root before mapping paths back to the current mount. This is required for nested app layouts because date containers are themselves subvolumes and contain payload subvolumes such as `@` and `@home`. The deletion plan therefore contains payload children first, then date containers, then `snapshots`/cache containers, and finally the configured root. Local source, SSH source, and local destination use the same discovery and deepest-first batch-deletion implementation.

| Flag | What it does | Why it may be needed |
|---|---|---|
| `--config`, `-c` | Loads the chosen TOML config. | Required so the app knows the exact configured paths and job name. |
| `--delete-source` | Deletes `source.cache_root` when configured. | Removes app-created source send-cache leftovers only; never deletes `source.snapshot_root`. |
| `--delete-destination` | Deletes `destination.target_root`. | Removes the backup target tree, including received snapshots and `.ts-btrfs-sync`. |
| `--delete-both` | Deletes `source.cache_root` and `destination.target_root`. | Full retirement cleanup for app-created source send-cache plus backup destination; never deletes `source.snapshot_root`. |
| `--dry-run` | Shows the destructive cleanup plan. | Default mode; does not delete anything. |
| `--run` | Allows real deletion. | Still requires the long danger flag and typed confirmations. |
| `--i-understand-this-destroys-data` | Required with `--run`. | Prevents accidental execution of this destructive command. |

When `--delete-both` is used, the command prints `SOURCE / DESTINATION SNAPSHOT MATCH`. This is a reporting aid only; deletion still ignores state.json and only targets the explicitly configured source cache and destination target.

## Config reference

Every option below is present in all packaged profiles. Commented entries are optional but supported. The files differ only in profile-oriented defaults and path/transport explanations; they expose the same current schema.

### Top-level options

| Option | What it does | Why it may be needed |
|---|---|---|
| `name` | Human-readable job name used in output, notifications, and log filenames; if omitted or blank, uses the config filename without its suffix. | Helps recognize which backup job sent a mail/MQTT message or produced a log. |
| `default_dry_run` | Selects the default for `sync`, `prune`, and `restore` when neither run-mode flag is supplied. Default `true` previews; `false` selects real mode. Explicit `--dry-run`/`--run` overrides it. Maintenance commands default to preview independently; `create-manual` is always real. | Safe default to avoid accidental writes or deletes while checking the plan. |
| `prune_after_sync` | Automatically runs the prune step after successful sync. | Useful for scheduled jobs, but real deletion still requires `--run --yes-delete`. |
| `log_dir` | Directory for split per-run log files; blank/omitted disables file logging. The logger creates only the exact log directory when its parent already exists; destination helper preflight prepares missing log directories during real sync/prune. | Needed for persistent debug logs and email log attachments without letting logging accidentally create destination roots as ordinary directories. |
| `state_file` | Optional custom path for `state.json`; default is under `<target_root>/.ts-btrfs-sync/`. | Use only when you need app metadata outside `target_root`. |
| `lock_file` | Optional custom path for the lock file; default is under `<target_root>/.ts-btrfs-sync/`. In real sync/prune, the lock-file parent is prepared before other path checks and may be either a directory or Btrfs subvolume. | Prevents two jobs from writing the same target at the same time; if the lock path includes `target_root`, that component is created by the strict Btrfs subvolume rule. |

### `[mqtt]`

| Option | What it does | Why it may be needed |
|---|---|---|
| `enabled` | Turns MQTT notifications on or off. | Keep false unless you want MQTT status messages. `paho-mqtt` is needed when completion notifications or live monitoring is enabled. |
| `host` | MQTT broker hostname or IP. | Required when `[mqtt].enabled` or `[mqtt_monitor].enabled` is true. |
| `port` | MQTT broker port, normally `1883`. | Change if your broker uses a non-default port. |
| `topic` | MQTT topic for JSON status messages. | Home Assistant sensors/automations subscribe to this topic. |
| `username` | Optional MQTT username. | Needed for brokers that require authentication. |
| `password` | Optional MQTT password directly in config. | Works, but `password_file` is safer. Use only one of `password` or `password_file`. |
| `password_file` | File containing the MQTT password. | Keeps secrets out of the main config file. |
| `client_id` | Optional fixed MQTT client ID. | Useful when you want a predictable MQTT client name. If omitted, one is generated. |
| `qos` | Publish QoS: `0`, `1`, or `2`. | Higher QoS can improve delivery guarantees but may add broker/client overhead. |
| `retain` | Retains the last status message on the broker. | Useful for Home Assistant to see the latest status after restart, but can show stale status. |
| `timeout` | Connect/publish timeout in seconds. | Avoids notification hangs if the broker is unreachable. |
| `notify_on_success` | Publishes success messages. | Disable if you only want failure alerts. |
| `notify_on_failure` | Publishes failure messages. | Usually keep true so failed backups alert you. |

### `[mqtt_monitor]`

Live status is enabled independently of completion notifications and runs during real `sync` and standalone `prune` under their exclusive lock. It reuses `[mqtt]` broker, credentials, client ID base, QoS and timeout. Dry-run, restore and listing commands publish no live status. All eight complete profiles include these options.

| Option | Default | What it does and why |
|---|---|---|
| `enabled` | `false` | Enables live MQTT progress and heartbeat publishing; requires `[mqtt].host` and the optional `paho-mqtt` dependency. |
| `topic_prefix` | `"timeshift-btrfs-sync"` | Prefix for this backup's live status, events and retained last result. Must be nonempty without MQTT wildcards or NUL. |
| `heartbeat_interval` | `60` | Positive integer seconds between heartbeats, including long sends and Timeshift waits, so consumers can detect an expired live run. |
| `expire_after` | `180` | Home Assistant live-sensor expiry in seconds; must be a positive integer greater than `heartbeat_interval`. Normal idle expiry does not establish backup failure. |
| `discovery` | `true` | Publishes retained Home Assistant discovery for one device and fourteen sensors when monitoring is enabled. Disable if configuring consumers manually. |
| `discovery_prefix` | `"homeassistant"` | Nonempty MQTT discovery prefix without wildcards or NUL; match the Home Assistant discovery configuration. |
| `events` | `true` | Publishes non-retained lifecycle and duplicate-launch events when monitoring is enabled. Duplicate attempts do not overwrite the active run's status or result. |
| `manufacturer` | `"TimeShift-BTRFS-Sync"` | Exact HA device manufacturer for grouping multiple independent configs/scripts. Match the card's sole manufacturer variable. Nonempty string without control characters; outer whitespace is trimmed. A group change updates discovery on the next real monitored run and preserves job IDs/topics/history. |
| `measure_transfers` | `true` | Counts actual send/mbuffer output bytes during a real monitored sync, including active and retry traffic. Disable to retain direct pipes and legacy confirmed-only byte summaries. |
| `progress_interval` | `1` | Positive integer seconds between stream-byte callbacks; publisher coalescing keeps broker work off the transfer path. Idle heartbeat still uses `heartbeat_interval`. |

Live status and events are non-retained; last result, last successful run and discovery are retained. Broker/worker failures do not fail an otherwise healthy backup. Read the retained last result when live state expires.

### `[mail]`

**Choose Python SMTP or local mail delivery.** The default `use_mailx_util = false` sends through Python's `smtplib` using the SMTP settings below. With `use_mailx_util = true`, the app runs the installed `mailx`, otherwise `mail`, otherwise `s-nail` from the running account's `PATH` and passes it the notification body, recipients and optional log attachments. No app SMTP host, username or password is required in this mode. Mailx is a separate mail client; configure it to hand mail to your already working local mail system, such as Postfix. Postfix provides the local mail transport, not the mailx client itself. See [GNU Mailutils invocation](https://mailutils.org/manual/html_node/Invoking-Mail.html), [s-nail options](https://www.sdaoden.eu/code-nail.html) and [Postfix local submission](https://www.postfix.org/sendmail.1.html).

Merge this fragment into your existing `[mail]` table; do not add a duplicate table:

```toml
[mail]
enabled = true
use_mailx_util = true
to_addr = "admin@example.com"
from_addr = ""  # Optional in mailx mode: blank uses the mail utility/system sender.
```

Install a mail client (GNU Mailutils or s-nail for attachments), configure local Postfix/another MTA or relay, and verify it works under the **same user and environment** that runs the backup, including systemd/cron if used. The app runs the utility locally without sudo or SSH and does not install, start or configure Postfix. Its usual mail-client/MTA settings determine routing and any relay credentials; app SMTP settings are ignored while mailx is selected. Supplied SMTP values must still have valid TOML/schema types. Switching back to `false` restores normal SMTP validation, including sender, host, TLS/password conflicts and password-file checks.

`to_addr` is one recipient. A nonblank value overrides `to_addrs`, so adding it to a template will not also notify that template's example recipients. Leave it blank to use the existing `to_addrs = ["one@example.com", "two@example.com"]` list. Both recipient forms work with either backend. Mailx mode accepts plain email addresses or local usernames, with no display names, comma-separated strings, command options or file/pipe destinations. Blank `from_addr` uses the local utility's default sender; set it to a plain address if your MTA requires a specific sender.

Both modes reuse the same success/failure filters, subject, `.succes` body, JSON fallback, attachment filtering and per-file size cap. GNU Mailutils attachments use `--attach`; s-nail uses `-a` and waits for its MTA result. Other POSIX-style utilities can send plain bodies, but if nonempty attachments are selected and their attachment syntax is not recognized the app reports a notification warning rather than silently omitting logs. Use GNU Mailutils/s-nail or explicitly set `attach_logs = false` in that case. Missing utilities, nonzero exits and timeouts are reported on the terminal, in `.log`/`.err` and through MQTT when it works, and turn an otherwise successful run into completed with warnings (exit code 4). Submission is attempted once, without an automatic SMTP fallback; a utility success means handoff/acceptance, not proof of inbox delivery. If a submission times out its delivery is unknown. `timeout` bounds the mailx submission; a separate version probe takes at most five seconds (or the configured timeout if smaller).


| Option | What it does | Why it may be needed |
|---|---|---|
| `enabled` | Turns email notifications on or off for either backend. | Must be true to send notification mail. |
| `use_mailx_util` | Boolean, default `false`: select local mailx/mail instead of Python SMTP. | Use an already configured system mail transport such as Postfix without app SMTP credentials. |
| `to_addr` | Single recipient string, default blank; nonblank overrides `to_addrs`. | Set one address easily for either transport. |
| `smtp_host` | SMTP server hostname or IP. | Required for enabled Python SMTP; ignored by mailx mode. |
| `smtp_port` | SMTP server port, commonly `587` for STARTTLS or `465` for implicit SSL. | Must match your mail provider/server. |
| `smtp_ssl` | Uses implicit SSL with `smtplib.SMTP_SSL`. | Use for port `465` style SMTP. |
| `starttls` | Upgrades a plain SMTP connection with STARTTLS. | Use for port `587` style SMTP when `smtp_ssl = false`. |
| `tls_ca_file` | Optional CA certificate file trusted for the SMTP server. | Implicit TLS and STARTTLS always verify the server certificate and host name. Set this only for a server signed by a private CA; the file must exist. Verification cannot be switched off. |
| `timeout` | Positive seconds: SMTP connect/send timeout or mailx submission timeout; version detection separately uses at most five seconds. | Bounds notification operations; a timeout does not prove the mail was undelivered. |
| `username` | Optional SMTP username. | Needed when the SMTP server requires login. |
| `password` | Optional SMTP password directly in config. | Works, but `password_file` is safer. Use only one of `password` or `password_file`. |
| `password_file` | File containing the SMTP password. | Keeps secrets out of the main config file. |
| `from_addr` | Sender email address. | Required for Python SMTP; optional for mailx, where blank uses the system sender. |
| `to_addrs` | Existing list of recipients; used when `to_addr` is blank. | Enabled mail needs a nonblank `to_addr` or a nonempty list. |
| `subject_prefix` | Prefix added to success/failure subjects. | Helps filter or recognize backup emails. |
| `include_json` | Adds the JSON status payload to the email body. | Useful for debugging or parsing mail content. |
| `attach_logs` | Attaches non-empty `.log`, `.err`, `.btrfs`, `.mbuffer`, and `.succes` files. | Useful for diagnostics without logging into the backup host. Requires `log_dir`. The `.succes` text is also used as the email body when present; sync mail is finalized as run name → SYNC SUMMARY → overall/destination/source-cache cleanup → transferred snapshots. |
| `max_attachment_bytes` | Per-file attachment size cap; default `5000000`, `0` means no cap. | A larger file is left out and named in the mail body, so the message stays below mail-server limits (Postfix's default is 10240000 bytes, and attachments grow by about a third when encoded). |
| `notify_on_success` | Sends success emails. | Disable if you only want failure mail. |
| `notify_on_failure` | Sends failure emails. | Usually keep true so failed backups alert you. |

### `[ssh]`

Used when `source.mode = "ssh"` for normal sync/source commands, or when `[restore] mode` is `"ssh"` or `"ssh-target"`. In restore mode `"ssh"`, the SSH endpoint is the backup host; in `"ssh-target"`, it is the Timeshift target.

| Option | What it does | Why it may be needed |
|---|---|---|
| `host` | SSH endpoint hostname or IP. | In normal SSH source mode this is the Timeshift host; in restore pull mode it is the backup host. |
| `user` | SSH endpoint user. | Use a dedicated low-privilege account with only the permissions required by the selected direction. |
| `port` | Optional SSH port. | Needed if the source does not use port `22`. |
| `identity_file` | SSH private key path passed with `ssh -i`. | Recommended for unattended scheduled jobs. |
| `identity_passphrase` | Passphrase for the encrypted `identity_file`, stored directly in TOML. | Distinct from the remote account password. Works for sync, pull restore, and push restore, but the file-backed option is safer. Do not use with `BatchMode=yes`. |
| `identity_passphrase_file` | Owner-only file containing the encrypted private-key passphrase. | Preferred way to unlock an encrypted identity without `ssh-agent`; use only one identity passphrase setting. |
| `compression` | Adds `ssh -C`. | Can help on slow links; often unnecessary on fast LANs or already-compressed streams. |
| `cipher` | Adds `ssh -c <cipher>`. | Lets you choose a fast cipher for your hardware/network. Omit for OpenSSH defaults. |
| `control_master` | Adds OpenSSH `ControlMaster=auto`. | Reuses an existing SSH connection so password-protected keys are unlocked fewer times. Disabled by default because the local control socket must be protected. |
| `control_persist` | Adds OpenSSH `ControlPersist=<value>`. | Keeps the master connection alive between metadata probes and send commands. Default example is `10m`. |
| `control_path` | Adds OpenSSH `ControlPath=<path>`. | Required when `control_master = true`. If the parent directory is missing, the app creates it with owner-only access (`0700`). Existing parents must already be owned by the app user and private. |
| `password` | Remote SSH account password stored directly in TOML. | Distinct from the private-key passphrase. Password-only authentication uses `sshpass`; when an identity passphrase is also configured, the prompt-aware helper supplies each distinct secret. Do not use with `BatchMode=yes`. |
| `password_file` | Owner-only file containing the remote SSH account password. | Safer than storing the account password directly in config; use only one account-password setting. |
| `extra_args` | Extra OpenSSH arguments as a string list. | Commonly used for `BatchMode=yes` with key auth or host-key behavior. |

#### Encrypted SSH private keys

Use `identity_file` together with exactly one of `identity_passphrase` or `identity_passphrase_file` when the private key is encrypted and should be unlocked non-interactively by the app:

```toml
[ssh]
identity_file = "/root/.ssh/timeshift-btrfs-sync"
identity_passphrase_file = "/root/.config/ts-btrfs/identity.passphrase"
extra_args = ["-o", "ConnectTimeout=15"]
```

`identity_passphrase` is the local private-key passphrase. `password` is the separate remote SSH account password. They may both be configured when a server requires both; the app creates a process-private askpass helper that examines the OpenSSH prompt and returns the matching secret. Unknown prompts, including host-key confirmation questions, are refused. Secret values are inherited through the child environment and are not included in the logged command line.

Do not combine either password/passphrase family with `BatchMode=yes`, because BatchMode disables the prompts the configured secret must answer. `identity_passphrase_file` and `password_file` should be owner-only files containing only their secret plus an optional final newline.

#### Safe SSH ControlMaster use

`control_master` is optional OpenSSH connection multiplexing. The first SSH command authenticates normally, then OpenSSH keeps a local master connection alive for `control_persist`. Later `ssh` commands reuse a Unix-domain control socket instead of unlocking the private key again. This can still help mutation, cleanup, manual-snapshot, and transfer commands. Normal sync discovery already combines Timeshift plus both source Btrfs indexes into one SSH command, so multiplexing is no longer required merely to avoid per-snapshot metadata authentication.

The security tradeoff is important: anyone who can access the local control socket may be able to reuse the already-authenticated SSH connection without knowing the private key passphrase. In this app that connection reaches the source SSH user, which often has restricted passwordless `sudo btrfs`/`timeshift` permissions, so the socket must be private.

A safe setup when the app runs as root on the destination is to use a private path under `/run`:

```toml
[ssh]
control_master = true
control_persist = "10m"
control_path = "/run/ts-btrfs-ssh/%C"
```

The app validates this at config load time. With `control_master = true`, `control_path` must be absolute. If the ControlPath parent directory is missing, the app creates it with owner-only permissions (`0700`) as the user running `ts-btrfs`; missing intermediate directories it creates are also set to `0700`. Existing directories are not ownership-fixed automatically: they must already be owned by the user running `ts-btrfs`, must not be readable/writable/searchable by group or other users, and must not be inside shared temporary locations such as `/tmp`, `/var/tmp`, or `/dev/shm`.

Leave `control_master = false` for maximum isolation, on shared machines, or anywhere you cannot guarantee the socket directory is private.

### `[restore]`

| Option | What it does | Why it may be needed |
|---|---|---|
| `mode` | Selects restore direction: `local` = local backup → local Timeshift; `ssh` = SSH backup → local Timeshift; `ssh-target` = local backup → SSH Timeshift. | Makes the restore transport explicit and independent from `source.mode`, which remains sync-only. |

Timeshift's native timestamp path remains an ordinary directory. Restore mode changes only which endpoint supplies the backup and which endpoint receives Timeshift payloads; it does not change the native Timeshift layout. `source.snapshot_root` and `source.cache_root` are one inseparable Timeshift-side path pair: modes `local` and `ssh` use both locally, while `ssh-target` uses both on the SSH Timeshift host. The remote backup endpoint never reads or creates `source.cache_root`.

### `[manual_snapshot]`

| Option | What it does | Why it may be needed |
|---|---|---|
| `enabled` | Makes normal `sync` create one source Timeshift on-demand snapshot before syncing. | Useful when you want every sync run to start with a fresh source snapshot. |
| `cleanup_enabled` | Enables paired retention for old app-created tag `O` snapshots recognized by marker on the source Timeshift repository and backup destination. | Keeps app-created snapshots from growing forever on either end. Source retirement uses Timeshift only and requires fresh ownership + backup proof. Real deletion still needs prune plus `--yes-delete`. |
| `comment` | Comment passed to `timeshift --create --comments`. | Makes the snapshot recognizable in Timeshift and should include the marker. |
| `marker` | Text used to recognize app-created on-demand snapshots. | Separates app-created on-demand snapshots from your normal manual Timeshift snapshots. |
| `retention_count` | Number of the newest app-created on-demand snapshots (by marker) kept in the Timeshift folder; older ones are deleted through `timeshift --delete` once their backup is proven, whatever their tags. On the backup, app-created snapshots are kept by this count and by any other retention rule. | The only snapshots the app deletes from Timeshift; normal/user `O` snapshots are never touched there. `protected_snapshots` are never deleted from Timeshift. |

### `[source]`

| Option | What it does | Why it may be needed |
|---|---|---|
| `mode` | Chooses where Timeshift source/restore-target commands run. Default is `ssh`. | Use `local` for a local Timeshift repository. SSH-backup pull restore requires `local` because `[ssh]` identifies the backup host in that mode. |
| `sudo` | Source sudo prefix, normally `sudo -n`. | Required for Timeshift/Btrfs commands without interactive prompts. |
| `btrfs_command` | Source Btrfs command name/path. | Use an absolute path if the remote sudo PATH is restricted. |
| `timeshift_command` | Source Timeshift command name/path. | Use an absolute path if needed by sudo or your distro. |
| `snapshot_root` | Source Timeshift snapshot root. | Must be an absolute path, must already exist and may be an ordinary directory on Btrfs. The app never creates/destroys this root and never raw-deletes below it; guarded app-created `O` retention may retire a proven snapshot through Timeshift itself. In SSH mode this must be the path on the remote source. |
| `subvolumes` | Subvolume names expected inside each Timeshift snapshot, usually `@` and `@home`. | Controls what gets sent for each Timeshift snapshot. |
| `verify_subvolumes_at_discovery` | Verifies every listed snapshot/subvolume during discovery. | Slower but useful when validating a new layout. Keep false for fast normal dry-runs. |
| `verify_incremental_parent_once_per_run` | Verifies parent paths from previous runs, then permits paths successfully sent and received by the current process to be reused without another targeted metadata read. | Reduces repeated SSH probes while preserving UUID confirmation for pre-existing parents. |
| `source_change_retry_count` | Maximum automatic full-inventory rebuild/recovery attempts per snapshot/subvolume after a required source or parent path is exactly confirmed missing or changes UUID during preparation or send. `0` disables continuation. | Lets hourly Timeshift pruning be recovered safely without an infinite retry loop. Bulk-index omissions are exact-probed first, and definitive local receive/storage failures such as ENOSPC abort without consuming this retry budget. |
| `cache_root` | Source-side root for read-only send-cache snapshots. | Needed when Timeshift snapshots are writable and cannot be sent directly. Must be an absolute path and must not overlap `source.snapshot_root` in either direction: it may be neither inside the Timeshift snapshots directory nor a parent of it. If missing, real preflight creates it as a Btrfs subvolume when `create_readonly_cache = true`; its parent must already exist and be Btrfs-accessible. `destroy-leftovers --delete-source` checks this path with configured sudo+Btrfs before falling back to source-shell visibility. |
| `create_readonly_cache` | Creates read-only cache snapshots for writable source snapshots. | Required for writable Timeshift snapshots because `btrfs send` needs read-only sources. |
| `cleanup_superseded_cache` | Controls app-owned source send-cache cleanup during retention. | Applies to standalone `prune` and prune invoked after `sync`, in local and SSH modes. The cache date is deleted only after the matching destination date is confirmed gone; normal transfer keeps cache snapshots for incremental parents. |
| `delete_redundant_snapshots` | Default true; remove proven stale readonly dated cache trees after successful sync. | Reconcile complete pairs, run paired retention, refresh native views and prove cache/state/receiver UUID ownership before deleting untracked dates no newer than the latest pair. Requires cleanup_superseded_cache, requested cleanup, real successful sync and --yes-delete; standalone prune only previews extras. Native ID deletion works without ordinary cache access and removes contents of qualifying Btrfs trees. Dedicated cache_root required; tracked/protected/newer dates, Timeshift originals and destinations stay protected. |
| `send_compressed_data` | Adds `btrfs send --compressed-data`. | Attempts to preserve already-compressed source extents when supported. It does not configure destination compression; mount the receiving Btrfs filesystem/subvolume with compression enabled if you want destination compression. |
| `send_proto` | Adds `btrfs send --proto <N>`. | Needed only when you intentionally want a specific Btrfs send protocol version. |

### `[destination]`

| Option | What it does | Why it may be needed |
|---|---|---|
| `target_root` | Backup repository root. | Must be an absolute path. With `source.mode = "local"` it must not overlap `source.snapshot_root` or `source.cache_root` in either direction. Normal sync/prune/destroy use it locally. Restore pull mode reads this path on the SSH backup host. If missing during normal sync and creation is enabled, preflight creates it locally as a Btrfs subvolume. |
| `sudo` | Destination sudo prefix, normally `sudo -n`. | Required for local `btrfs receive` and subvolume delete commands. |
| `btrfs_command` | Destination Btrfs command name/path. | Use an absolute path if needed by sudo or your distro. |
| `create_target_root` | Allows preflight to create a missing `target_root` as a Btrfs subvolume and create internal metadata directories. | Convenient for first setup. Disable if you want missing paths to be an error. |
| `delete_redundant_snapshots` | Default true; remove proven untracked destination-only readonly dated snapshots no newer than the latest confirmed state pair after successful sync, including older-than-first leftovers. | Requires native cache/state/receiver ownership and fresh cache absence, requested sync cleanup and --yes-delete. Independent of source cleanup switches; dry prune previews, standalone real prune skips extras. Tracked/protected/newer/writable/uncertain dates remain; there is no lower date limit. |
| `cleanup_incomplete_receive` | Removes incomplete destination receives not recorded in state. | Allows safe retry after cancelled transfers only after a non-empty-at-start destination has a complete UUID-confirmed chain anchor. Only Btrfs subvolumes or empty dirs are auto-deleted. |

### `[stream]`

| Option | What it does | Why it may be needed |
|---|---|---|
| `transfer_size_check` | Enables a per-subvolume normal-sync capacity preflight before destination receive. Default: `false`. | Disabled by default to avoid extra work for unattended/background backups; enable it when a capacity warning is useful. |
| `transfer_size_mode` | `estimate` (default) uses source-side `btrfs send --no-data` + `btrfs receive --dump` + C-locale streaming summation and returns only the changed-byte total; `exact` generates/counts the real send stream. | `estimate` is parent-specific, avoids reading file payload, and avoids returning/capturing the potentially huge dump, making it suitable for background backups; `exact` is slower but gives the real stream byte count. |
| `transfer_size_safety_margin` | Extra free space required above the measured/estimated stream size, e.g. `1G`. | Accounts for the fact that stream bytes and final Btrfs allocation are not guaranteed to match and that free space can change during the run. |
| `use_mbuffer` | Inserts `mbuffer` between source send and local receive. | Gives useful throughput/total display, smooths network/disk bursts, and supplies the successful live-stream byte total used by `SYNC SUMMARY`. The app captures mbuffer stderr even in interactive runs instead of letting mbuffer bypass logging through `/dev/tty`. |
| `mbuffer_command` | mbuffer command name/path. | Use an absolute path or alternative command name if needed. |
| `mbuffer_size` | Memory buffer size passed to `mbuffer -m`. | Larger buffers can smooth bursts; too large wastes RAM. |
| `mbuffer_rate` | Optional rate limit passed to `mbuffer -R`. | Useful if backups should not saturate network or disks. |
| `mbuffer_extra_args` | Extra mbuffer arguments as a string list. | Allows advanced mbuffer tuning without code changes. |
| `btrfs_verbose` | Adds `-v` to `btrfs send` and `btrfs receive`. | Useful for debugging stream operations. Can be noisy and is not a progress bar. |

### `[retention]`

| Option | What it does | Why it may be needed |
|---|---|---|
| `hourly` | Timeshift `H` snapshots to keep: the newest *N*, plus any younger than *N* hours (count only when `timeshift_age_rule = false`). | Controls hourly backup history on the destination. |
| `daily` | Timeshift `D` snapshots to keep: the newest *N*, plus any younger than *N* days. | Controls daily backup history on the destination. |
| `weekly` | Timeshift `W` snapshots to keep: the newest *N*, plus any younger than *N* weeks. | Controls weekly backup history on the destination. |
| `monthly` | Timeshift `M` snapshots to keep: the newest *N*, plus any younger than *N* months. | Controls monthly backup history on the destination. |
| `boot` | Number of newest Timeshift `B` snapshots to keep. | Controls boot snapshot history on the destination. |
| `ondemand` | Number of newest normal/user-created Timeshift `O` snapshots to keep when `cleanup_ondemand = true`. | Ignored unless normal on-demand cleanup is explicitly enabled. |
| `cleanup_ondemand` | Allows pruning normal/user-created Timeshift `O` snapshots. | Default false protects manually created Timeshift snapshots. |
| `keep_latest` | Always keeps the newest synced snapshot. | Extra safety so retention does not remove the newest backup. |
| `keep_latest_common_parent` | Before retention deletion, prove and protect the newest complete live UUID-matching read-only source/destination pair. | An older matching daily remains protected when newer hourly copies lack a matching source/cache. If no usable pair is proven, cleanup stops. Metadata-only first-seed selection provisionally includes its newest date. |
| `protected_snapshots` | Snapshot names that are never pruned. | Use for important snapshots you want retention to ignore. |
| `timeshift_age_rule` | Default `true`: Timeshift's own rule for H/D/W/M (a tag is dropped only while more than *N* carry it and the snapshot is older than *N* units). `false`: newest *N* only. | Makes the backup keep what Timeshift's own retention would keep, with your counts. |
| `keep_commented` | Default `true`: like Timeshift, a snapshot with a comment never loses its H/D/W/M tags. App-created on-demand snapshots are excluded. | Commented snapshots are usually deliberate; note that a commented backup then stays until you delete it or its tags change. |
| `follow_autosnap_apt` | Default `true`: a timeshift-autosnap-apt date (comment contains `autosnap_apt_marker`) that Timeshift no longer lists is removed from the backup and the send cache, whatever its tags. Protected, newest-synced and common-parent dates stay. | autosnap-apt retires its own snapshots in Timeshift; this keeps the backup from holding them forever. |
| `autosnap_apt_marker` | Default `{timeshift-autosnap-apt}`; must be non-empty. Text that marks an autosnap-apt snapshot in its comment. | Matches the start of every autosnap-apt comment; keep the braces. |
| `follow_removed_ondemand` | Default `true`: your own on-demand snapshot recorded in `state.json` that Timeshift no longer lists is removed from the send cache and the backup wherever its copies are, whatever its tags, including a backup-only last copy. | Deleting your snapshot in Timeshift retires all its copies; protect any you want to keep with `protected_snapshots`. |

## Additional supplied commands and integrations

### `scripts/build_pyinstaller.py`

Build an executable from this source after installing the optional build dependency described in INSTALL.md. `--help` and `--version` exit without starting a build. The helper uses the existing CLI entry point and includes the entire current config-data directory, including all eight profiles.

```bash
python3 scripts/build_pyinstaller.py --help
python3 scripts/build_pyinstaller.py --version
python3 scripts/build_pyinstaller.py --mode onefile
```

### `delete-btrfs-tree.sh`

This preserved standalone helper has broader deletion behavior than `ts-btrfs destroy-leftovers`: it deletes every subvolume and then ordinary files below a supplied destination while preserving the destination itself. It is independent of application state, retention and configured protected roots. Review its source before using it. It rejects `/`, requires root and a writable Btrfs filesystem, and refuses nested mounts. Default mode is a preview; both mode flags are accepted and the last supplied mode wins.

```bash
bash delete-btrfs-tree.sh --help
bash delete-btrfs-tree.sh --version
sudo bash delete-btrfs-tree.sh --dry-run /path/to/destination
```

| Argument | Meaning |
|---|---|
| `DESTINATION` | One existing destination directory on writable Btrfs; not `/`. |
| `--dry-run` | Validate candidates and preview Btrfs deletion; default. |
| `--yes-delete` | Permanently delete every subvolume and ordinary leftover below the destination. |
| `-h`, `--help` | Show usage without checking privileges or paths. |
| `--version` | Print this helper's release version without checking privileges or paths. |

### systemd and sudoers examples

Adapt `systemd/ts-btrfs-sync.service` and `systemd/ts-btrfs-sync.timer` to your installed executable and config paths before enabling them. The supplied service requests a real sync and authorized retention (`--run --prune --yes-delete`); the timer runs hourly with up to ten minutes of randomized delay and catches up missed runs. Validate permissions with the supplied `sudoers/source-minimal.example` and `visudo`. Restore needs additional narrowly scoped permissions documented above.

### Home Assistant queue example

The supplied file named `TimeShift-BTRFS-Sync - Sequential Backup Queue - With continue on failure` is a Home Assistant automation example. It powers on each configured machine, waits for connectivity, starts a backup through MQTT, waits for its result, reports status through Pushover, and continues the queue after failure or timeout. Every machine name (`Machine 1` to `Machine 6`), entity ID (`switch.example_machine_N_power`, `binary_sensor.example_machine_N_ping`), device ID (`REPLACE_WITH_...`), MQTT topic (`example/...`) and payload is a placeholder. Replace them with your own entities, device IDs, MQTT listener topic, backup status topics and notification service before importing it, and remove machine blocks you do not need. Its schedule trigger starts disabled. It is not run by the Python CLI.

## Complete command flag help

These tables come from the current argparse command definitions. Run `ts-btrfs COMMAND --help` for required flag combinations, examples and safety rules.

### Global flags

| Flag | Meaning |
|---|---|
| `-h`, `--help` | show this help message and exit |
| `--version` | print the installed TimeShift-BTRFS-Sync version and exit; valid before or after a subcommand |

### Flags for `init-config`

| Flag | Meaning |
|---|---|
| `-h`, `--help` | show this help message and exit |
| `--version` | print the installed TimeShift-BTRFS-Sync version and exit; valid before or after a subcommand |
| `--path` | output TOML path; parent directories are created as needed; default: ./ts-btrfs.toml |
| `--profile` | complete configuration workflow to write; default: sync.<br>  sync = SSH Timeshift source -> local backup; local restore default<br>  restore-pull = SSH backup -> local Timeshift restore<br>  remote-roundtrip = SSH Timeshift -> local backup -> SSH Timeshift restore<br>  local-backup = local Timeshift -> local backup<br>  remote-pull = SSH Timeshift -> local backup<br>  local-restore = local backup -> local Timeshift restore<br>  remote-push-restore = local backup -> SSH Timeshift restore<br>  remote-pull-restore = SSH backup -> local Timeshift restore |
| `--force` | overwrite FILE if it already exists; without this flag an existing file is left untouched and the command exits with code 2 |

### Flags for `list-snapshots`

| Flag | Meaning |
|---|---|
| `-h`, `--help` | show this help message and exit |
| `--version` | print the installed TimeShift-BTRFS-Sync version and exit; valid before or after a subcommand |
| `--config`, `-c` | required TOML configuration file. It selects the job name, source/restore topology, source and destination paths, SSH/sudo settings, retention, logging/notifications, and default_dry_run behavior. The CLI does not auto-discover a config file. |
| `--check-pairs` | exit 1 unless enabled cache/destination inventories are complete and every date has a matching readonly UUID pair; comparison is always displayed, without cleanup or state writes |
| `--workflow` | endpoint interpretation; auto (default) follows non-local restore.mode, otherwise backup; backup follows source.mode with local destination; restore follows restore.mode for both hosts |
| `--include-timeshift` | accepted for compatibility; Timeshift snapshots are now always included first, followed by cache_root and target_root |

### Flags for `test-source`

| Flag | Meaning |
|---|---|
| `-h`, `--help` | show this help message and exit |
| `--version` | print the installed TimeShift-BTRFS-Sync version and exit; valid before or after a subcommand |
| `--config`, `-c` | required TOML configuration file. It selects the job name, source/restore topology, source and destination paths, SSH/sudo settings, retention, logging/notifications, and default_dry_run behavior. The CLI does not auto-discover a config file. |

### Flags for `list-source`

| Flag | Meaning |
|---|---|
| `-h`, `--help` | show this help message and exit |
| `--version` | print the installed TimeShift-BTRFS-Sync version and exit; valid before or after a subcommand |
| `--config`, `-c` | required TOML configuration file. It selects the job name, source/restore topology, source and destination paths, SSH/sudo settings, retention, logging/notifications, and default_dry_run behavior. The CLI does not auto-discover a config file. |
| `--verify-btrfs` | slow verification mode: probe every configured source payload with Btrfs instead of only trusting the fast Timeshift inventory/expected paths |

### Flags for `sync`

| Flag | Meaning |
|---|---|
| `-h`, `--help` | show this help message and exit |
| `--version` | print the installed TimeShift-BTRFS-Sync version and exit; valid before or after a subcommand |
| `--config`, `-c` | required TOML configuration file. It selects the job name, source/restore topology, source and destination paths, SSH/sudo settings, retention, logging/notifications, and default_dry_run behavior. The CLI does not auto-discover a config file. |
| `--dry-run` | force strict preview mode even when default_dry_run=false: no destination preparation, lock creation, receive, state write, automatic manual snapshot, or deletion |
| `--run` | force real backup mode even when default_dry_run=true: prepare paths/lock and perform send/receive; pruning still cannot delete without --yes-delete |
| `--limit` | soft limit of N configured subvolume payload sends, checked between complete snapshot dates; a started date finishes all payloads, so --limit 1 can send both @ and @home; does not mean N dates |
| `--snapshot` | consider only this Timeshift timestamp (for example 2026-08-14_16-33-59); useful for a targeted retry/test; does not bypass normal safety checks |
| `--resend` | do not skip a payload merely because state.json marks it complete; all UUID/lineage/path/conflict checks still apply, so this is not a force-overwrite option |
| `--prune` | run retention after sync regardless of prune_after_sync=false; if prune_after_sync=true, pruning runs even without this flag; actual deletion also requires real-run mode and --yes-delete |
| `--yes-delete` | authorize actual paired retention and configured redundant cache/destination deletion during a real sync when --prune or prune_after_sync=true requests pruning; has no force/override effect on non-retention safety checks |

### Flags for `prune`

| Flag | Meaning |
|---|---|
| `-h`, `--help` | show this help message and exit |
| `--version` | print the installed TimeShift-BTRFS-Sync version and exit; valid before or after a subcommand |
| `--config`, `-c` | required TOML configuration file. It selects the job name, source/restore topology, source and destination paths, SSH/sudo settings, retention, logging/notifications, and default_dry_run behavior. The CLI does not auto-discover a config file. |
| `--dry-run` | force preview mode: reconcile state in memory and show retention and redundant cache/destination decisions; no lock, state write or deletion |
| `--run` | force real prune mode: acquire the lock and apply retention; actual deletion still requires --yes-delete |
| `--yes-delete` | explicit authorization for real paired retention; post-sync extras require this consent and successful sync; requires real-run mode and never bypasses UUID/layout/ownership protections |

### Flags for `restore`

| Flag | Meaning |
|---|---|
| `-h`, `--help` | show this help message and exit |
| `--version` | print the installed TimeShift-BTRFS-Sync version and exit; valid before or after a subcommand |
| `--config`, `-c` | required TOML configuration file. It selects the job name, source/restore topology, source and destination paths, SSH/sudo settings, retention, logging/notifications, and default_dry_run behavior. The CLI does not auto-discover a config file. |
| `--dry-run` | force restore preview: validate physical overlap, Btrfs/state/cache lineage, same-date info.json identity fallback, target collisions, and the receive plan without modifying Timeshift |
| `--run` | force real restore: acquire the local configured lock and execute receive/commit work; also requires --i-understand-this-modifies-timeshift and typed confirmations |
| `--snapshot` | restore exactly one backup timestamp with a full receive; mutually exclusive with --all; example DATE: 2026-08-14_16-33-59 |
| `--all` | restore the complete safe chain newer than the newest confirmed timestamp physically present in both repositories; mutually exclusive with --snapshot |
| `--create-pre-restore-snapshot` | before any receive in a real run, create and verify one on-demand/tag O Timeshift safety snapshot on the restore target; dry-run reports the action; never snapshots the backup repository |
| `--allow-no-common-parent` | danger override valid only with --all: permit a full oldest-to-newest chain when no shared timestamp can be proven; real execution requires stronger typed confirmations and does not bypass OS-identity checks |
| `--allow-os-identity-mismatch` | danger override when backup identity cannot be matched to the current Timeshift repository and exact Btrfs proof does not resolve it; real execution requires an additional exact typed acknowledgement |
| `--i-understand-this-modifies-timeshift` | mandatory acknowledgement for --run; permits direct Timeshift modification but does not replace the later typed retention-risk confirmation or any no-common-parent/OS-identity confirmations |

### Flags for `create-manual`

| Flag | Meaning |
|---|---|
| `-h`, `--help` | show this help message and exit |
| `--version` | print the installed TimeShift-BTRFS-Sync version and exit; valid before or after a subcommand |
| `--config`, `-c` | required TOML configuration file. It selects the job name, source/restore topology, source and destination paths, SSH/sudo settings, retention, logging/notifications, and default_dry_run behavior. The CLI does not auto-discover a config file. |
| `--comment` | required Timeshift comment passed to `timeshift --create --comments`; quote TEXT when it contains spaces; this does not automatically append manual_snapshot.marker |

### Flags for `destroy-leftovers`

| Flag | Meaning |
|---|---|
| `-h`, `--help` | show this help message and exit |
| `--version` | print the installed TimeShift-BTRFS-Sync version and exit; valid before or after a subcommand |
| `--config`, `-c` | required TOML configuration file. It selects the job name, source/restore topology, source and destination paths, SSH/sudo settings, retention, logging/notifications, and default_dry_run behavior. The CLI does not auto-discover a config file. |
| `--delete-source` | select source.cache_root for recursive Btrfs-subvolume cleanup; never selects or deletes source.snapshot_root |
| `--delete-destination` | select destination.target_root for destructive cleanup, including its received snapshots and app metadata; does not select source.cache_root |
| `--delete-both` | select both source.cache_root and destination.target_root for cleanup; equivalent target set to the two individual selections together; source.snapshot_root remains protected |
| `--dry-run` | force/express preview mode; show the selected destructive tree plan and validation results without deleting anything (also the default when --run is absent) |
| `--run` | perform the selected destructive cleanup; also requires --i-understand-this-destroys-data and the command's typed confirmations |
| `--i-understand-this-destroys-data` | mandatory acknowledgement for --run; confirms that selected configured app-owned trees will be permanently destroyed; does not bypass path/layout safety checks or typed confirmations |

### Flags for `clear-state`

| Flag | Meaning |
|---|---|
| `-h`, `--help` | show this help message and exit |
| `--version` | print the installed TimeShift-BTRFS-Sync version and exit; valid before or after a subcommand |
| `--config`, `-c` | required TOML configuration file. It selects the job name, source/restore topology, source and destination paths, SSH/sudo settings, retention, logging/notifications, and default_dry_run behavior. The CLI does not auto-discover a config file. |
| `--dry-run` | force/express preview mode; show the exact configured state_file that would be removed without changing it (also the default when --run is absent) |
| `--run` | remove the configured state_file after acquiring the existing app lock; also requires --i-understand-this-clears-state and typed confirmations |
| `--i-understand-this-clears-state` | mandatory acknowledgement for --run; confirms that removing state may break incremental continuity unless later recovery can prove exact UUID matches; does not delete any snapshot |

### Flags for `delete-lock`

| Flag | Meaning |
|---|---|
| `-h`, `--help` | show this help message and exit |
| `--version` | print the installed TimeShift-BTRFS-Sync version and exit; valid before or after a subcommand |
| `--config`, `-c` | required TOML configuration file. It selects the job name, source/restore topology, source and destination paths, SSH/sudo settings, retention, logging/notifications, and default_dry_run behavior. The CLI does not auto-discover a config file. |
| `--dry-run` | force/express preview mode; show the exact configured lock_file that would be removed without changing it (also the default when --run is absent) |
| `--run` | remove the configured lock_file only if it is stale/not held; also requires --i-understand-this-deletes-lock and typed confirmations |
| `--i-understand-this-deletes-lock` | mandatory acknowledgement for --run; confirms that deleting a stale file must never be used to bypass a currently running process or held lock |

### Flags for `show-state`

| Flag | Meaning |
|---|---|
| `-h`, `--help` | show this help message and exit |
| `--version` | print the installed TimeShift-BTRFS-Sync version and exit; valid before or after a subcommand |
| `--config`, `-c` | required TOML configuration file. It selects the job name, source/restore topology, source and destination paths, SSH/sudo settings, retention, logging/notifications, and default_dry_run behavior. The CLI does not auto-discover a config file. |
| `--json` | print the complete parsed state.json as formatted JSON instead of the compact snapshot/tag/subvolume table; useful for UUID/parent-path diagnosis and machine parsing |

### Build helper flags

| Flag | Meaning |
|---|---|
| `-h`, `--help` | Show all build options and exit without building. |
| `--version` | Print the source release version and exit without building. |
| `--mode` | Build folder-style executable, one-file executable, or both. Default: onedir. |
| `--name` | Executable name. Default: ts-btrfs. |
| `--with-mqtt` | Include optional paho-mqtt support in the executable. |
| `--no-clean` | Do not pass --clean to PyInstaller. |
| `--extra-pyinstaller-arg` | Extra raw argument passed to PyInstaller. Can be used more than once. |

Project documentation: [VERSIONING.md](VERSIONING.md) records all release changes; [COMMENTED_CODE_MAP.md](COMMENTED_CODE_MAP.md) explains functions and commands.
