# Commented code map — TimeShift-BTRFS-Sync 0.2.27

This file explains every Python class, function, method and nested callback in the current project, plus application commands and supplied shell/integration commands. Line numbers refer to this release. COMMENTED_CODE_MAP.md is the canonical code map; VERSIONING.md is the canonical version ledger. Only these capitalized files are maintained; there are no lowercase copies.

The active package is timeshift_btrfs_sync/, selected by pyproject.toml. Current tests, docs, build helpers and integration examples live at the root. The older nested project was removed in an earlier release. Internal audit, verification and manifest reports are not part of the distributed project.

The current `sync --limit N` is a soft payload-send limit checked only between complete dates. A started two-payload date can send both `@` and `@home` with `--limit 1`; preserving the date avoids misleading partial snapshot progress. `build_parser` exposes this behavior through the existing argparse help; `sync_once` preserves queue/deletion semantics and adds only an optional in-memory cleanup forecast at its existing replan point.

Runtime layers reuse CommandEndpoint, BtrfsOps, CacheManager, inventory, WorkflowPlan/WorkflowExecutor and delete_subvolume_tree. Timeshift original snapshots remain protected; only freshly verified app-created on-demand retention uses Timeshift deletion. Parent recovery now uses live read-only/UUID proof and retention protects the newest complete proven shared date. Ordinary source H/D/W/M/B retention remains managed by Timeshift.

## `timeshift_btrfs_sync.py`

**Role:** Executable direct-source Python launcher alongside the existing package. No new parser or application functions are defined.

**Why:** Allows `python3 timeshift_btrfs_sync.py COMMAND ...` or `./timeshift_btrfs_sync.py COMMAND ...` to reuse the exact existing CLI without installing the app, creating a venv or building an executable.

- `python3 timeshift_btrfs_sync.py --help` / `--version`: Dispatch through the same `cli.main` and complete shared flag/version help as the module/installed command. **Why:** Keeps one maintained command surface and reports current source metadata.
- `python3 timeshift_btrfs_sync.py init-config --profile PROFILE --path FILE`: Generate the same complete bundled profile using existing resource selection and overwrite refusal. **Why:** Direct-source users receive the current templates without depending on an older installed command.
- `python3 timeshift_btrfs_sync.py COMMAND --config FILE ...`: Forward ordinary backup/restore/list/maintenance flags and return codes unchanged. **Why:** Preserve existing source/backup endpoints, locking, validation, consent and safety behavior.
- Main guard: check Python>=3.11 before CLI imports, require adjacent package __init__.py/cli.py, then `raise SystemExit(main())`. **Why:** Avoid unsupported tomllib imports or confusing same-name imports when copied alone, and avoid dispatch on script import. No working-directory or import-path override is used; normal Python resolution selects the adjacent package. Core source use needs no site packages; optional MQTT/external system dependencies remain separate.

## `scripts/build_pyinstaller.py`

**Role:** Current source/build entry. Build ts-btrfs executables with PyInstaller.

**Why:** Builds the existing CLI entry point with complete config data and optional MQTT support instead of introducing another application implementation.

- `build_args` (function/method, line 28): Return the PyInstaller argument list for one build mode. **Why:** Builds the existing CLI entry point with complete config data and optional MQTT support instead of introducing another application implementation.

- `run_pyinstaller` (function/method, line 55): Run PyInstaller with a useful error if it is not installed. **Why:** Builds the existing CLI entry point with complete config data and optional MQTT support instead of introducing another application implementation.

- `main` (function/method, line 71): Parse arguments and run the requested build. **Why:** Builds the existing CLI entry point with complete config data and optional MQTT support instead of introducing another application implementation.

## `tests/integration/test_timeshift_lab.py`

**Role:** Opt-in wrapper that builds the real-Timeshift lab and runs every scenario from `run_timeshift_scenarios.sh`.

**Why:** Lets CI or a disposable VM run the lab through pytest/unittest, while a plain test run (including ChatGPT/Codex containers) skips it: it runs only with `TS_BTRFS_INTEGRATION=1` and as root.

- `RealTimeshiftLabTests` (class, line 28): Skipped unless opted in and root.

- `RealTimeshiftLabTests.run_script` (function/method, line 29): Run one lab script with stdin closed, capture and print its combined output.

- `RealTimeshiftLabTests.test_all_real_timeshift_scenarios` (function/method, line 42): Set up a fresh lab, run all scenarios, require `0 failed` and exit 0; tear down only when `TS_LAB_TEARDOWN=1`. Setup runs inside the `try`, so a failed setup is torn down too; an incomplete teardown fails an otherwise passing run without hiding an earlier failure.

## `tests/test_app_snapshot_count.py`

**Role:** Regression tests for 0.2.24: the Timeshift side and the backup side are decided separately.

**Why:** In the Timeshift folder the app deletes only its own on-demand snapshots, by count alone and after backup proof; the backup and send cache follow the retention rules. Five of the tests fail on 0.2.23.

- `snap` (function/method, line 31): Build a Timeshift snapshot with the app comment unless another is given.

- `entry` (function/method, line 35): Build a proven state entry with given tags and comment.

- `config` (function/method, line 41): Test config with an app-snapshot count, hourly 3, monthly 12 and no send-cache cleanup.

- `CountOnlyCandidateTests` (class, line 53): Which Timeshift snapshots are candidates.

- `CountOnlyCandidateTests.setUp` (function/method, line 54): Four app snapshots with different tags and one user O snapshot.

- `CountOnlyCandidateTests.test_oldest_app_snapshots_beyond_the_count_whatever_their_tags` (function/method, line 60): Regression assertion: the two oldest app snapshots, one with H and one with M, are the candidates for count 2.

- `CountOnlyCandidateTests.test_a_users_own_on_demand_snapshot_is_never_a_candidate` (function/method, line 63): Regression assertion: a user O snapshot is not a candidate even at count 0.

- `CountOnlyCandidateTests.test_count_zero_retires_every_app_snapshot` (function/method, line 66): Regression assertion: count 0 makes every app snapshot a candidate.

- `CountOnlyCandidateTests.test_tracked_and_protected_dates_are_never_candidates` (function/method, line 69): Regression assertion: tracked and `protected_snapshots` dates are excluded.

- `CountOnlyCandidateTests.test_cleanup_disabled_retires_nothing` (function/method, line 74): Regression assertion: `cleanup_enabled = false` gives no candidates.

- `PruneSidesTests` (class, line 80): End to end through `prune` with Timeshift and backup deletions recorded.

- `PruneSidesTests.setUp` (function/method, line 83): Reset held-back items.

- `PruneSidesTests._prune` (function/method, line 86): Run a real prune with recorded deletions and a destination index proving the given dates.

- `PruneSidesTests._prune.timeshift_delete` (function/method, line 89): Record a Timeshift deletion and drop it from the index.

- `PruneSidesTests._prune.backup_delete` (function/method, line 94): Record a backup deletion.

- `PruneSidesTests.test_backup_keeps_a_monthly_date_while_its_timeshift_original_goes_by_count` (function/method, line 108): Regression assertion: the reported case; only the Timeshift original goes, after backup proof, and the backup keeps the date by its M tag.

- `PruneSidesTests.test_a_date_outside_both_goes_everywhere_timeshift_first` (function/method, line 118): Regression assertion: a date beyond the count and outside the backup rules goes from Timeshift first, then the backup.

- `PruneSidesTests.test_backup_retires_a_date_timeshift_keeps_by_count` (function/method, line 127): Regression assertion: the backup and cache copies go while the Timeshift original within the count stays.

- `PruneSidesTests.test_an_unproven_backup_blocks_the_timeshift_deletion_and_is_reported` (function/method, line 139): Regression assertion: without complete backup proof nothing leaves Timeshift and the date is reported.

## `tests/test_autosnap_apt_follow.py`

**Role:** Regression tests for 0.2.25: following timeshift-autosnap-apt's own removals in the backup and the send cache.

**Why:** A date autosnap-apt removed from Timeshift must leave the backup and cache whatever its tags, only with the option on, only by the braced marker, only with a read and non-empty Timeshift list, and never past the safety keeps. Fourteen of its checks fail on 0.2.24.

- `entry` (function/method, line 32): Build a proven state entry with given tags and comment.

- `config` (function/method, line 38): Test config with Timeshift-like counts, comment protection on, no common-parent keep and `follow_removed_ondemand` off so the autosnap-apt rule is tested alone.

- `state` (function/method, line 47): Five autosnap-apt dates with tags that would keep them, plus one newest plain date.

- `SettingTests` (class, line 56): The two settings.

- `SettingTests.test_defaults` (function/method, line 57): Regression assertion: on by default with the braced marker.

- `SettingTests._load` (function/method, line 62): Load the template with one line replaced.

- `SettingTests.test_option_can_be_turned_off` (function/method, line 69): Regression assertion: `follow_autosnap_apt = false` is read.

- `SettingTests.test_empty_marker_is_refused` (function/method, line 72): Regression assertion: a blank marker is a config error.

- `PlanTests` (class, line 81): The rule in `build_prune_plan`.

- `PlanTests.test_dates_autosnap_apt_removed_go_whatever_their_tags` (function/method, line 82): Regression assertion: the three dates Timeshift no longer lists go, with the autosnap reason, though their M/H/D tags and comments would keep them.

- `PlanTests.test_option_off_leaves_the_ordinary_rules` (function/method, line 89): Regression assertion: with the option off nothing goes.

- `PlanTests.test_unread_or_empty_timeshift_list_proves_nothing` (function/method, line 93): Regression assertion: no Timeshift list or an empty one deletes nothing.

- `PlanTests.test_only_the_marker_with_braces_matches` (function/method, line 98): Regression assertion: a comment that only mentions timeshift-autosnap-apt is not matched.

- `PlanTests.test_custom_marker` (function/method, line 105): Regression assertion: a configured marker is used.

- `PlanTests.test_safety_keeps_still_win` (function/method, line 112): Regression assertion: protected, latest common parent and newest synced dates stay.

- `PlanTests.test_a_tracked_autosnap_date_goes_from_both_places` (function/method, line 122): Regression assertion: a tracked autosnap-apt date is a tracked deletion.

- `PruneTests` (class, line 131): The rule through `prune`.

- `PruneTests.setUp` (function/method, line 132): Reset held-back items.

- `PruneTests._dry_prune` (function/method, line 135): Dry-run prune with a given Timeshift index.

- `PruneTests.test_prune_uses_the_timeshift_list_it_was_given` (function/method, line 140): Regression assertion: prune passes Timeshift's list to the plan and holds nothing back.

- `PruneTests.test_not_applied_is_reported_never_silent` (function/method, line 149): Regression assertion: an unread or empty Timeshift list deletes nothing and is reported once as held back.

## `tests/test_btrfs_only_layout.py`

**Role:** Regression tests. Keeps test fixtures and assertions close to the behavior they verify so regressions can be reproduced without production data.

**Why:** Keeps test fixtures and assertions close to the behavior they verify so regressions can be reproduced without production data.

- `DestinationDateSubvolumeTests` (class, line 19): Groups DestinationDateSubvolume regression cases and their isolated fixtures. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed.

- `DestinationDateSubvolumeTests.make_config` (function/method, line 20): Test support: make config; prepares, simulates or formats the isolated data used by these regression cases. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `DestinationDateSubvolumeTests` to use its existing endpoint, state or callback context.

- `DestinationDateSubvolumeTests.test_new_date_path_is_created_as_btrfs_subvolume_once` (function/method, line 26): Regression assertion: new date path is created as btrfs subvolume once. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `DestinationDateSubvolumeTests` to use its existing endpoint, state or callback context.

- `DestinationDateSubvolumeTests.test_new_date_path_is_created_as_btrfs_subvolume_once.fake_create` (function/method, line 36): Test support: fake create; prepares, simulates or formats the isolated data used by these regression cases. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `DestinationDateSubvolumeTests.test_new_date_path_is_created_as_btrfs_subvolume_once` to use its existing endpoint, state or callback context.

- `DestinationDateSubvolumeTests.test_new_date_path_is_created_as_btrfs_subvolume_once.fake_refresh` (function/method, line 40): Test support: fake refresh; prepares, simulates or formats the isolated data used by these regression cases. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `DestinationDateSubvolumeTests.test_new_date_path_is_created_as_btrfs_subvolume_once` to use its existing endpoint, state or callback context.

- `DestinationDateSubvolumeTests.test_existing_ordinary_date_folder_is_refused` (function/method, line 56): Regression assertion: existing ordinary date folder is refused. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `DestinationDateSubvolumeTests` to use its existing endpoint, state or callback context.

- `DestroyBtrfsOnlyTests` (class, line 73): Groups DestroyBtrfsOnly regression cases and their isolated fixtures. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed.

- `DestroyBtrfsOnlyTests.test_nonempty_ordinary_root_is_refused_by_shared_tree_engine` (function/method, line 74): Regression assertion: nonempty ordinary root is refused by shared tree engine. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `DestroyBtrfsOnlyTests` to use its existing endpoint, state or callback context.

- `DestroyBtrfsOnlyTests.test_batch_delete_uses_only_btrfs_and_rejects_bad_confirmations` (function/method, line 87): Regression assertion: batch delete uses only btrfs and rejects bad confirmations. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `DestroyBtrfsOnlyTests` to use its existing endpoint, state or callback context.

- `DestroyBtrfsOnlyTests.test_batch_delete_uses_only_btrfs_and_rejects_bad_confirmations.fake_run` (function/method, line 97): Test support: fake run; prepares, simulates or formats the isolated data used by these regression cases. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `DestroyBtrfsOnlyTests.test_batch_delete_uses_only_btrfs_and_rejects_bad_confirmations` to use its existing endpoint, state or callback context.

- `DestroyBtrfsOnlyTests.test_runtime_package_contains_no_recursive_rm_fallback` (function/method, line 108): Regression assertion: runtime package contains no recursive rm fallback. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `DestroyBtrfsOnlyTests` to use its existing endpoint, state or callback context.

## `tests/test_cache_exact_reuse.py`

**Role:** Regression tests. Keeps test fixtures and assertions close to the behavior they verify so regressions can be reproduced without production data.

**Why:** Keeps test fixtures and assertions close to the behavior they verify so regressions can be reproduced without production data.

- `FakeSource` (class, line 13): Groups FakeSource regression cases and their isolated fixtures. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed.

- `FakeSource.__init__` (function/method, line 17): Test support: init; prepares, simulates or formats the isolated data used by these regression cases. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `FakeSource` to use its existing endpoint, state or callback context.

- `FakeSource.run` (function/method, line 21): Test support: run; prepares, simulates or formats the isolated data used by these regression cases. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `FakeSource` to use its existing endpoint, state or callback context.

- `make_index` (function/method, line 28): Test support: make index; prepares, simulates or formats the isolated data used by these regression cases. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed.

- `CacheExactReuseTests` (class, line 35): Groups CacheExactReuse regression cases and their isolated fixtures. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed.

- `CacheExactReuseTests.test_stale_bulk_index_reuses_exact_existing_cache_snapshot_without_nested_name` (function/method, line 36): Regression assertion: stale bulk index reuses exact existing cache snapshot without nested name. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `CacheExactReuseTests` to use its existing endpoint, state or callback context.

- `CacheExactReuseTests.test_root_scoped_bare_relative_cache_child_is_indexed_and_reused` (function/method, line 87): Regression assertion: root scoped bare relative cache child is indexed and reused. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `CacheExactReuseTests` to use its existing endpoint, state or callback context.

- `CacheExactReuseTests.test_existing_cache_without_parent_uuid_is_refused` (function/method, line 103): Regression assertion: existing cache without parent uuid is refused. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `CacheExactReuseTests` to use its existing endpoint, state or callback context.

- `CacheExactReuseTests.test_existing_non_subvolume_target_is_refused_before_snapshot_creation` (function/method, line 109): Regression assertion: existing non subvolume target is refused before snapshot creation. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `CacheExactReuseTests` to use its existing endpoint, state or callback context.

- `CacheExactReuseTests.test_concurrent_exact_cache_creator_is_reused_after_create_failure` (function/method, line 131): Regression assertion: concurrent exact cache creator is reused after create failure. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `CacheExactReuseTests` to use its existing endpoint, state or callback context.

- `MountedSubvolumePathResolutionTests` (class, line 166): Groups MountedSubvolumePathResolution regression cases and their isolated fixtures. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed.

- `MountedSubvolumePathResolutionTests.test_bulk_index_resolves_on_disk_prefix_absent_from_mount_path` (function/method, line 167): Regression assertion: bulk index resolves on disk prefix absent from mount path. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `MountedSubvolumePathResolutionTests` to use its existing endpoint, state or callback context.

- `MountedSubvolumePathResolutionTests.test_parse_bulk_list_keeps_existing_cache_child_after_remount` (function/method, line 173): Regression assertion: parse bulk list keeps existing cache child after remount. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `MountedSubvolumePathResolutionTests` to use its existing endpoint, state or callback context.

## `tests/test_cleanup_superseded_cache_modes.py`

**Role:** Regression tests. Keeps test fixtures and assertions close to the behavior they verify so regressions can be reproduced without production data.

**Why:** Keeps test fixtures and assertions close to the behavior they verify so regressions can be reproduced without production data.

- `CleanupSupersededCacheModeTests` (class, line 16): Groups CleanupSupersededCacheMode regression cases and their isolated fixtures. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed.

- `CleanupSupersededCacheModeTests._config_path` (function/method, line 17): Test support: config path; prepares, simulates or formats the isolated data used by these regression cases. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `CleanupSupersededCacheModeTests` to use its existing endpoint, state or callback context.

- `CleanupSupersededCacheModeTests.test_current_option_loads_for_local_and_ssh_sources` (function/method, line 35): Regression assertion: current option loads for local and ssh sources. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `CleanupSupersededCacheModeTests` to use its existing endpoint, state or callback context.

- `CleanupSupersededCacheModeTests.test_sync_accepts_option_for_local_and_remote_transfer_modes` (function/method, line 43): Regression assertion: sync accepts option for local and remote transfer modes. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `CleanupSupersededCacheModeTests` to use its existing endpoint, state or callback context.

- `CleanupSupersededCacheModeTests.test_sync_accepts_option_for_local_and_remote_transfer_modes.fake_sync` (function/method, line 61): Test support: fake sync; prepares, simulates or formats the isolated data used by these regression cases. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `CleanupSupersededCacheModeTests.test_sync_accepts_option_for_local_and_remote_transfer_modes` to use its existing endpoint, state or callback context.

- `CleanupSupersededCacheModeTests.test_prune_after_transfer_builds_correct_local_or_ssh_cache_runner` (function/method, line 78): Regression assertion: prune after transfer builds correct local or ssh cache runner. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `CleanupSupersededCacheModeTests` to use its existing endpoint, state or callback context.

- `CleanupSupersededCacheModeTests.test_prune_after_transfer_builds_correct_local_or_ssh_cache_runner.fake_delete` (function/method, line 92): Test support: fake delete; prepares, simulates or formats the isolated data used by these regression cases. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `CleanupSupersededCacheModeTests.test_prune_after_transfer_builds_correct_local_or_ssh_cache_runner` to use its existing endpoint, state or callback context.

- `CleanupSupersededCacheModeTests.test_destroy_leftovers_accepts_option_for_all_targets_in_both_modes` (function/method, line 109): Regression assertion: destroy leftovers accepts option for all targets in both modes. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `CleanupSupersededCacheModeTests` to use its existing endpoint, state or callback context.

- `CleanupSupersededCacheModeTests.test_destroy_leftovers_accepts_option_for_all_targets_in_both_modes.fake_destroy` (function/method, line 135): Test support: fake destroy; prepares, simulates or formats the isolated data used by these regression cases. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `CleanupSupersededCacheModeTests.test_destroy_leftovers_accepts_option_for_all_targets_in_both_modes` to use its existing endpoint, state or callback context.

- `CleanupSupersededCacheModeTests.test_accidental_rename_is_not_part_of_current_config_schema` (function/method, line 160): Regression assertion: accidental rename is not part of current config schema. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `CleanupSupersededCacheModeTests` to use its existing endpoint, state or callback context.

- `CleanupSupersededCacheModeTests.test_disabled_option_skips_cache_runner_in_both_modes` (function/method, line 172): Regression assertion: disabled option skips cache runner in both modes. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `CleanupSupersededCacheModeTests` to use its existing endpoint, state or callback context.

- `CleanupSupersededCacheModeTests.test_disabled_option_skips_cache_runner_in_both_modes.fake_delete` (function/method, line 185): Test support: fake delete; prepares, simulates or formats the isolated data used by these regression cases. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `CleanupSupersededCacheModeTests.test_disabled_option_skips_cache_runner_in_both_modes` to use its existing endpoint, state or callback context.

## `tests/test_cli_help_contract.py`

**Role:** Regression tests. Keeps test fixtures and assertions close to the behavior they verify so regressions can be reproduced without production data.

**Why:** Keeps test fixtures and assertions close to the behavior they verify so regressions can be reproduced without production data.

- `_subparsers` (function/method, line 18): Test support: subparsers; prepares, simulates or formats the isolated data used by these regression cases. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed.

- `CliHelpContractTests` (class, line 26): Groups CliHelpContract regression cases and their isolated fixtures. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed.

- `CliHelpContractTests.test_top_level_help_is_self_contained_and_shows_version` (function/method, line 27): Regression assertion: top level help is self contained and shows version. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `CliHelpContractTests` to use its existing endpoint, state or callback context.

- `CliHelpContractTests.test_every_public_option_has_meaningful_help_and_is_rendered` (function/method, line 38): Regression assertion: every public option has meaningful help and is rendered. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `CliHelpContractTests` to use its existing endpoint, state or callback context.

- `CliHelpContractTests.test_every_subcommand_help_shows_version_relationships_or_examples` (function/method, line 56): Regression assertion: every subcommand help shows version relationships or examples. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `CliHelpContractTests` to use its existing endpoint, state or callback context.

- `CliHelpContractTests.test_version_works_top_level_and_after_every_subcommand` (function/method, line 69): Regression assertion: version works top level and after every subcommand. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `CliHelpContractTests` to use its existing endpoint, state or callback context.

- `CliHelpContractTests.test_help_action_exits_successfully_before_required_command_flags` (function/method, line 86): Regression assertion: help action exits successfully before required command flags. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `CliHelpContractTests` to use its existing endpoint, state or callback context.

## `tests/test_config_attribute_surface.py`

**Role:** Regression tests. Keeps test fixtures and assertions close to the behavior they verify so regressions can be reproduced without production data.

**Why:** Keeps test fixtures and assertions close to the behavior they verify so regressions can be reproduced without production data.

- `ConfigAttributeSurfaceTests` (class, line 10): Groups ConfigAttributeSurface regression cases and their isolated fixtures. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed.

- `ConfigAttributeSurfaceTests.test_runtime_config_section_attributes_exist` (function/method, line 11): Catch stale config attributes left behind by refactors. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `ConfigAttributeSurfaceTests` to use its existing endpoint, state or callback context.

## `tests/test_config_profiles.py`

**Role:** Regression tests. Keeps test fixtures and assertions close to the behavior they verify so regressions can be reproduced without production data.

**Why:** Keeps test fixtures and assertions close to the behavior they verify so regressions can be reproduced without production data.

- `ConfigProfileTests` (class, line 43): Groups ConfigProfile regression cases and their isolated fixtures. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed.

- `ConfigProfileTests._write_profile` (function/method, line 44): Test support: write profile; prepares, simulates or formats the isolated data used by these regression cases. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `ConfigProfileTests` to use its existing endpoint, state or callback context.

- `ConfigProfileTests.test_all_profiles_are_packaged_resources` (function/method, line 56): Regression assertion: all profiles are packaged resources. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `ConfigProfileTests` to use its existing endpoint, state or callback context.

- `ConfigProfileTests.test_init_config_sync_profile_matches_packaged_template` (function/method, line 64): Regression assertion: init config sync profile matches packaged template. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `ConfigProfileTests` to use its existing endpoint, state or callback context.

- `ConfigProfileTests.test_init_config_restore_pull_profile_matches_packaged_template` (function/method, line 70): Regression assertion: init config restore pull profile matches packaged template. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `ConfigProfileTests` to use its existing endpoint, state or callback context.

- `ConfigProfileTests.test_init_config_remote_roundtrip_profile_matches_packaged_template` (function/method, line 77): Regression assertion: init config remote roundtrip profile matches packaged template. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `ConfigProfileTests` to use its existing endpoint, state or callback context.

- `ConfigProfileTests.test_remote_roundtrip_profile_uses_same_ssh_host_for_sync_and_push_restore` (function/method, line 83): Regression assertion: remote roundtrip profile uses same ssh host for sync and push restore. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `ConfigProfileTests` to use its existing endpoint, state or callback context.

- `ConfigProfileTests.test_restore_pull_profile_loads_remote_backup_ssh_settings` (function/method, line 89): Regression assertion: restore pull profile loads remote backup ssh settings. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `ConfigProfileTests` to use its existing endpoint, state or callback context.

- `ConfigProfileTests.test_sync_profile_keeps_local_backup_transport_default` (function/method, line 106): Regression assertion: sync profile keeps local backup transport default. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `ConfigProfileTests` to use its existing endpoint, state or callback context.

- `ConfigProfileTests.test_every_current_option_is_documented_in_all_profiles` (function/method, line 110): Regression assertion: every current option is documented in all profiles. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `ConfigProfileTests` to use its existing endpoint, state or callback context.

- `ConfigProfileTests.test_ssh_password_and_connection_examples_are_commented` (function/method, line 148): Regression assertion: ssh password and connection examples are commented. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `ConfigProfileTests` to use its existing endpoint, state or callback context.

## `tests/test_current_surface.py`

**Role:** Regression tests. Keeps test fixtures and assertions close to the behavior they verify so regressions can be reproduced without production data.

**Why:** Keeps test fixtures and assertions close to the behavior they verify so regressions can be reproduced without production data.

- `CurrentPublicSurfaceTests` (class, line 32): Groups CurrentPublicSurface regression cases and their isolated fixtures. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed.

- `CurrentPublicSurfaceTests.test_cli_contains_only_current_commands` (function/method, line 33): Regression assertion: cli contains only current commands. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `CurrentPublicSurfaceTests` to use its existing endpoint, state or callback context.

- `CurrentPublicSurfaceTests.test_runtime_package_contains_only_current_modules` (function/method, line 41): Regression assertion: runtime package contains only current modules. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `CurrentPublicSurfaceTests` to use its existing endpoint, state or callback context.

- `CurrentPublicSurfaceTests.test_state_schema_contains_only_current_fields` (function/method, line 46): Regression assertion: state schema contains only current fields. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `CurrentPublicSurfaceTests` to use its existing endpoint, state or callback context.

- `CurrentPublicSurfaceTests.test_local_config_does_not_construct_ssh_settings` (function/method, line 50): Regression assertion: local config does not construct ssh settings. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `CurrentPublicSurfaceTests` to use its existing endpoint, state or callback context.

- `CurrentPublicSurfaceTests.test_unknown_config_key_is_rejected` (function/method, line 59): Regression assertion: unknown config key is rejected. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `CurrentPublicSurfaceTests` to use its existing endpoint, state or callback context.

## `tests/test_destination_inventory_regression.py`

**Role:** Regression tests. Keeps test fixtures and assertions close to the behavior they verify so regressions can be reproduced without production data.

**Why:** Keeps test fixtures and assertions close to the behavior they verify so regressions can be reproduced without production data.

- `DestinationInventoryRegressionTests` (class, line 21): Groups DestinationInventoryRegression regression cases and their isolated fixtures. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed.

- `DestinationInventoryRegressionTests.make_config` (function/method, line 22): Test support: make config; prepares, simulates or formats the isolated data used by these regression cases. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `DestinationInventoryRegressionTests` to use its existing endpoint, state or callback context.

- `DestinationInventoryRegressionTests.test_mounted_destination_list_path_maps_from_snapshots_root` (function/method, line 30): Regression assertion: mounted destination list path maps from snapshots root. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `DestinationInventoryRegressionTests` to use its existing endpoint, state or callback context.

- `DestinationInventoryRegressionTests.test_sync_builds_destination_index_from_snapshots_subvolume` (function/method, line 44): Regression assertion: sync builds destination index from snapshots subvolume. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `DestinationInventoryRegressionTests` to use its existing endpoint, state or callback context.

- `DestinationInventoryRegressionTests.test_sync_builds_destination_index_from_snapshots_subvolume.StopAfterIndex` (class, line 45): Groups StopAfterIndex regression cases and their isolated fixtures. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed.

- `DestinationInventoryRegressionTests.test_sync_builds_destination_index_from_snapshots_subvolume.LocalSource` (class, line 48): Groups LocalSource regression cases and their isolated fixtures. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed.

- `DestinationInventoryRegressionTests.test_sync_builds_destination_index_from_snapshots_subvolume.stop_index` (function/method, line 56): Test support: stop index; prepares, simulates or formats the isolated data used by these regression cases. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `DestinationInventoryRegressionTests.test_sync_builds_destination_index_from_snapshots_subvolume` to use its existing endpoint, state or callback context.

- `DestinationInventoryRegressionTests.test_bulk_index_miss_is_exact_probed_before_layout_rejection` (function/method, line 71): Regression assertion: bulk index miss is exact probed before layout rejection. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `DestinationInventoryRegressionTests` to use its existing endpoint, state or callback context.

- `DestinationInventoryRegressionTests.test_exact_probe_still_refuses_real_ordinary_date_directory` (function/method, line 84): Regression assertion: exact probe still refuses real ordinary date directory. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `DestinationInventoryRegressionTests` to use its existing endpoint, state or callback context.

- `DestinationInventoryRegressionTests.test_destination_snapshots_never_falls_back_to_mkdir` (function/method, line 95): Regression assertion: destination snapshots never falls back to mkdir. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `DestinationInventoryRegressionTests` to use its existing endpoint, state or callback context.

- `DestinationInventoryRegressionTests.test_btrfs_create_operation_uses_subvolume_create` (function/method, line 123): Regression assertion: btrfs create operation uses subvolume create. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `DestinationInventoryRegressionTests` to use its existing endpoint, state or callback context.

- `DestinationInventoryRegressionTests.test_btrfs_create_operation_uses_subvolume_create.fake_run` (function/method, line 126): Test support: fake run; prepares, simulates or formats the isolated data used by these regression cases. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `DestinationInventoryRegressionTests.test_btrfs_create_operation_uses_subvolume_create` to use its existing endpoint, state or callback context.

## `tests/test_destroy_both_payload_match.py`

**Role:** Regression tests. Keeps test fixtures and assertions close to the behavior they verify so regressions can be reproduced without production data.

**Why:** Keeps test fixtures and assertions close to the behavior they verify so regressions can be reproduced without production data.

- `DestroyBothPayloadMatchTests` (class, line 18): Groups DestroyBothPayloadMatch regression cases and their isolated fixtures. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed.

- `DestroyBothPayloadMatchTests._config` (function/method, line 19): Test support: config; prepares, simulates or formats the isolated data used by these regression cases. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `DestroyBothPayloadMatchTests` to use its existing endpoint, state or callback context.

- `DestroyBothPayloadMatchTests._successful_tree` (function/method, line 36): Test support: successful tree; prepares, simulates or formats the isolated data used by these regression cases. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `DestroyBothPayloadMatchTests` to use its existing endpoint, state or callback context.

- `DestroyBothPayloadMatchTests.test_delete_both_completes_payload_comparison_for_local_and_ssh_sources` (function/method, line 46): Regression assertion: delete both completes payload comparison for local and ssh sources. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `DestroyBothPayloadMatchTests` to use its existing endpoint, state or callback context.

- `DestroyBothPayloadMatchTests.test_delete_both_completes_payload_comparison_for_local_and_ssh_sources.fake_delete` (function/method, line 68): Test support: fake delete; prepares, simulates or formats the isolated data used by these regression cases. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `DestroyBothPayloadMatchTests.test_delete_both_completes_payload_comparison_for_local_and_ssh_sources` to use its existing endpoint, state or callback context.

- `DestroyBothPayloadMatchTests.test_every_destroy_source_config_attribute_exists` (function/method, line 99): Regression assertion: every destroy source config attribute exists. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `DestroyBothPayloadMatchTests` to use its existing endpoint, state or callback context.

## `tests/test_destroy_post_verification.py`

**Role:** Regression tests. Keeps test fixtures and assertions close to the behavior they verify so regressions can be reproduced without production data.

**Why:** Keeps test fixtures and assertions close to the behavior they verify so regressions can be reproduced without production data.

- `ops` (function/method, line 19): Test support: ops; prepares, simulates or formats the isolated data used by these regression cases. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed.

- `SharedTreePostVerificationTests` (class, line 23): Groups SharedTreePostVerification regression cases and their isolated fixtures. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed.

- `SharedTreePostVerificationTests.test_zero_confirmed_deletions_and_existing_root_is_incomplete` (function/method, line 24): Regression assertion: zero confirmed deletions and existing root is incomplete. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `SharedTreePostVerificationTests` to use its existing endpoint, state or callback context.

- `SharedTreePostVerificationTests.test_all_confirmed_and_absent_root_is_complete` (function/method, line 40): Regression assertion: all confirmed and absent root is complete. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `SharedTreePostVerificationTests` to use its existing endpoint, state or callback context.

- `SharedTreePostVerificationTests.test_partial_confirmations_remain_incomplete_even_if_root_is_absent` (function/method, line 53): Regression assertion: partial confirmations remain incomplete even if root is absent. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `SharedTreePostVerificationTests` to use its existing endpoint, state or callback context.

- `SharedTreePostVerificationTests.test_failed_final_existence_check_is_incomplete` (function/method, line 66): Regression assertion: failed final existence check is incomplete. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `SharedTreePostVerificationTests` to use its existing endpoint, state or callback context.

- `DestroySummaryVerificationTests` (class, line 79): Groups DestroySummaryVerification regression cases and their isolated fixtures. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed.

- `DestroySummaryVerificationTests.test_dry_run_blocking_error_is_reported_incomplete` (function/method, line 80): Regression assertion: dry run blocking error is reported incomplete. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `DestroySummaryVerificationTests` to use its existing endpoint, state or callback context.

- `DestroySummaryVerificationTests.test_unverified_tree_is_counted_incomplete` (function/method, line 110): Regression assertion: unverified tree is counted incomplete. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `DestroySummaryVerificationTests` to use its existing endpoint, state or callback context.

## `tests/test_hardening_regressions.py`

**Role:** Regression tests for the 0.2.15 hardening fixes. Each test fails on 0.2.14.

**Why:** Pins symlink-proof deletion and config checks, verified SMTP TLS, restore rollback on interruption, sender cleanup when the stream buffer cannot start, and Git-ignored split run logs, using only temporary files, mocks and harmless local processes.

- `_delete` (function/method, line 31): Dry-run the shared tree engine with filesystem probes faked.

- `SymlinkProtectionTests` (class, line 46): Protection holds for the physical path, not only the path text.

- `SymlinkProtectionTests.setUp` (function/method, line 49): Create a temporary Timeshift-like snapshots folder.

- `SymlinkProtectionTests.test_root_reaching_protected_tree_through_symlink_is_refused` (function/method, line 56): A deletion root that leads into the snapshots through a symlink is refused.

- `SymlinkProtectionTests.test_ancestor_of_protected_tree_reached_through_symlink_is_refused` (function/method, line 61): A root that physically contains a protected root named through a symlink is refused.

- `SymlinkProtectionTests.test_separate_physical_paths_are_still_allowed` (function/method, line 66): Genuinely separate paths are not refused.

- `SymlinkProtectionTests.test_remote_paths_are_resolved_on_their_own_host_without_sudo` (function/method, line 92): Remote paths are resolved with one unprivileged `realpath -m --` on the remote endpoint.

- `SymlinkProtectionTests.test_unresolvable_remote_paths_fail_closed` (function/method, line 105): If remote resolution fails, deletion is refused.

- `SymlinkProtectionTests.write_local_config` (function/method, line 114): Write a local-mode config with the given target and cache roots.

- `SymlinkProtectionTests.test_local_config_rejects_target_resolving_inside_snapshots` (function/method, line 125): A local target root that resolves into the snapshots is rejected.

- `SymlinkProtectionTests.test_local_config_rejects_cache_containing_snapshots_through_symlink` (function/method, line 131): A local cache root that physically contains the snapshots is rejected.

- `SymlinkProtectionTests.test_local_config_with_separate_roots_still_loads` (function/method, line 137): Separate local roots still load.

- `_RecordingSMTP` (class, line 142): SMTP stand-in that records constructor and STARTTLS arguments; no network.

- `_RecordingSMTP.__init__` (function/method, line 145): Record constructor keyword arguments.

- `_RecordingSMTP.__enter__` (function/method, line 150): Context-manager entry returning itself.

- `_RecordingSMTP.__exit__` (function/method, line 153): Context-manager exit.

- `_RecordingSMTP.starttls` (function/method, line 156): Record STARTTLS arguments.

- `_RecordingSMTP.login` (function/method, line 159): Accept a login.

- `_RecordingSMTP.send_message` (function/method, line 162): Accept a message.

- `_verifies` (function/method, line 166): True for a context that requires a valid certificate and checks the host name.

- `SmtpTlsVerificationTests` (class, line 170): SMTP TLS verification regressions.

- `SmtpTlsVerificationTests.setUp` (function/method, line 171): Reset recorded connections.

- `SmtpTlsVerificationTests.send` (function/method, line 174): Send one status mail through the recording SMTP class.

- `SmtpTlsVerificationTests.test_implicit_tls_verifies_certificate_and_hostname` (function/method, line 182): Implicit TLS gets a verifying context.

- `SmtpTlsVerificationTests.test_starttls_verifies_certificate_and_hostname` (function/method, line 186): STARTTLS gets a verifying context.

- `SmtpTlsVerificationTests.test_private_ca_file_is_trusted_without_disabling_verification` (function/method, line 190): `tls_ca_file` is loaded and verification stays on.

- `SmtpTlsVerificationTests.test_tls_ca_file_must_exist` (function/method, line 197): A missing CA file is a config error.

- `RestoreInterruptRollbackTests` (class, line 213): Ctrl+C and SIGTERM during a restore still remove the partial receive.

- `RestoreInterruptRollbackTests.interrupt_receive` (function/method, line 221): Run a single-snapshot restore whose receive is interrupted; return the cleanup mock.

- `RestoreInterruptRollbackTests.test_ctrl_c_during_receive_rolls_back` (function/method, line 244): Ctrl+C rolls back and is re-raised.

- `RestoreInterruptRollbackTests.test_sigterm_during_receive_rolls_back` (function/method, line 249): SIGTERM (`TerminationRequested`) rolls back and is re-raised.

- `PipelineStartupTests` (class, line 254): Pipeline startup failure regressions.

- `PipelineStartupTests.test_sender_is_stopped_when_stream_buffer_cannot_start` (function/method, line 255): A real sender process is stopped when the buffer executable is missing.

- `PipelineStartupTests.test_sender_is_stopped_when_stream_buffer_cannot_start.tracking_popen` (function/method, line 259): Record started processes while delegating to the real `Popen`.

- `RuntimeLogIgnoreTests` (class, line 279): Git ignores every split run log.

- `RuntimeLogIgnoreTests.test_every_split_run_log_suffix_is_ignored` (function/method, line 280): `.log`, `.err`, `.btrfs`, `.mbuffer` and `.succes` are in `.gitignore`.

## `tests/test_incremental_parent_recovery.py`

**Role:** Regression tests. Regression scenarios for snapshot churn, live UUID proof and retention.

**Why:** Keeps test fixtures and assertions close to the behavior they verify so regressions can be reproduced without production data.

- `IncrementalParentRecoveryTests` (class, line 18): Groups IncrementalParentRecovery regression cases and their isolated fixtures. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed.

- `IncrementalParentRecoveryTests.setUp` (function/method, line 19): Build isolated inventories so tests never run Btrfs, sudo or SSH. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `IncrementalParentRecoveryTests` to use its existing endpoint, state or callback context.

- `IncrementalParentRecoveryTests.add_pair` (function/method, line 33): Represent an immutable send-cache and its completed received copy. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `IncrementalParentRecoveryTests` to use its existing endpoint, state or callback context.

- `IncrementalParentRecoveryTests.select_parent` (function/method, line 54): Choose a parent using only the fake filesystem metadata. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `IncrementalParentRecoveryTests` to use its existing endpoint, state or callback context.

- `IncrementalParentRecoveryTests.test_newest_cache_match_wins_when_original_hourly_is_gone` (function/method, line 67): Regression assertion: newest cache match wins when original hourly is gone. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `IncrementalParentRecoveryTests` to use its existing endpoint, state or callback context.

- `IncrementalParentRecoveryTests.test_newer_filesystem_match_wins_over_older_state_parent` (function/method, line 72): Regression assertion: newer filesystem match wins over older state parent. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `IncrementalParentRecoveryTests` to use its existing endpoint, state or callback context.

- `IncrementalParentRecoveryTests.test_missing_newer_destination_falls_back_to_daily` (function/method, line 78): Regression assertion: missing newer destination falls back to daily. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `IncrementalParentRecoveryTests` to use its existing endpoint, state or callback context.

- `IncrementalParentRecoveryTests.test_stale_state_uuid_cannot_override_actual_destination` (function/method, line 85): Regression assertion: stale state uuid cannot override actual destination. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `IncrementalParentRecoveryTests` to use its existing endpoint, state or callback context.

- `IncrementalParentRecoveryTests.test_unknown_source_readonly_is_not_a_verified_parent` (function/method, line 96): Regression assertion: unknown source readonly is not a verified parent. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `IncrementalParentRecoveryTests` to use its existing endpoint, state or callback context.

- `IncrementalParentRecoveryTests.test_writable_destination_is_not_a_verified_parent` (function/method, line 102): Regression assertion: writable destination is not a verified parent. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `IncrementalParentRecoveryTests` to use its existing endpoint, state or callback context.

- `IncrementalParentRecoveryTests.test_state_adoption_rejects_unproven_cache_or_receiver` (function/method, line 108): Regression assertion: state adoption rejects unproven cache or receiver. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `IncrementalParentRecoveryTests` to use its existing endpoint, state or callback context.

- `IncrementalParentRecoveryTests.test_floor_requires_all_configured_payloads` (function/method, line 122): Regression assertion: floor requires all configured payloads. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `IncrementalParentRecoveryTests` to use its existing endpoint, state or callback context.

- `IncrementalParentRecoveryTests.test_floor_finds_relocated_cache_by_uuid_after_original_disappears` (function/method, line 132): Regression assertion: floor finds relocated cache by uuid after original disappears. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `IncrementalParentRecoveryTests` to use its existing endpoint, state or callback context.

- `IncrementalParentRecoveryTests.test_tag_changes_do_not_change_verified_parent` (function/method, line 144): Regression assertion: tag changes do not change verified parent. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `IncrementalParentRecoveryTests` to use its existing endpoint, state or callback context.

- `IncrementalParentRecoveryTests.test_hourly_without_original_or_cache_falls_back_to_daily` (function/method, line 149): Regression assertion: hourly without original or cache falls back to daily. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `IncrementalParentRecoveryTests` to use its existing endpoint, state or callback context.

- `IncrementalParentRecoveryTests.test_existing_destination_cannot_silently_full_send_without_parent` (function/method, line 155): Regression assertion: existing destination cannot silently full send without parent. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `IncrementalParentRecoveryTests` to use its existing endpoint, state or callback context.

- `IncrementalParentRecoveryTests.test_full_seed_is_allowed_only_with_explicit_empty_start_permission` (function/method, line 161): Regression assertion: full seed is allowed only with explicit empty start permission. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `IncrementalParentRecoveryTests` to use its existing endpoint, state or callback context.

- `IncrementalParentRecoveryTests.test_verified_daily_survives_retention_when_newest_hourly_is_not_shared` (function/method, line 168): Regression assertion: verified daily survives retention when newest hourly is not shared. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `IncrementalParentRecoveryTests` to use its existing endpoint, state or callback context.

- `IncrementalParentRecoveryTests.test_prune_anchor_uses_the_same_live_floor_proof` (function/method, line 178): Regression assertion: prune anchor uses the same live floor proof. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `IncrementalParentRecoveryTests` to use its existing endpoint, state or callback context.

- `IncrementalParentRecoveryTests.test_prune_without_proven_anchor_stops_before_any_delete` (function/method, line 191): Regression assertion: prune without proven anchor stops before any delete. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `IncrementalParentRecoveryTests` to use its existing endpoint, state or callback context.

- `IncrementalParentRecoveryTests.test_retention_selection_avoids_sending_unneeded_hourlies` (function/method, line 204): Regression assertion: retention selection avoids sending unneeded hourlies. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `IncrementalParentRecoveryTests` to use its existing endpoint, state or callback context.

- `IncrementalParentRecoveryTests.test_completed_outside_retention_is_kept_in_queue_for_metadata_refresh` (function/method, line 213): Regression assertion: completed outside retention is kept in queue for metadata refresh. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `IncrementalParentRecoveryTests` to use its existing endpoint, state or callback context.

## `tests/test_integration_lab_isolation.py`

**Role:** Keeps the real-Timeshift lab in `tests/integration` separate from the ordinary unit suite.

**Why:** The unit suite must keep running without root, Btrfs, Timeshift, SSH or sudo (for example in ChatGPT/Codex containers); the privileged lab must never start without explicit opt-in.

- `IntegrationLabIsolationTests` (class, line 32): Groups the isolation guarantees.

- `IntegrationLabIsolationTests.test_unit_tests_do_not_use_the_lab` (function/method, line 33): No unit test imports the lab or reads its opt-in variable.

- `IntegrationLabIsolationTests.test_privileged_scripts_check_opt_in_before_anything_else` (function/method, line 41): Setup, run and teardown check opt-in, then root, before any other command.

- `IntegrationLabIsolationTests.test_scripts_refuse_without_opt_in_and_change_nothing` (function/method, line 54): Without `TS_BTRFS_INTEGRATION=1` each script exits 2 and creates nothing.

- `IntegrationLabIsolationTests.test_lab_wrapper_is_skipped_by_default` (function/method, line 72): The pytest wrapper keeps both skip conditions.

- `IntegrationLabIsolationTests.test_lab_ships_no_keys_secrets_or_machine_specific_paths` (function/method, line 78): Lab files contain no private keys, password values, key files or machine-specific home paths; keys are generated at setup.

- `_bash` (function/method, line 90): Source `lab_common.sh` in a fresh bash and run one snippet, optionally with stub commands first on PATH; never needs root.

- `_stub` (function/method, line 103): Write one executable stub command.

- `LabPathSafetyTests` (class, line 110): A mistyped `TS_LAB_DIR` or `TS_LAB_ROOT` is never emptied, mounted over or deleted.

- `LabPathSafetyTests.setUp` (function/method, line 113): Create a temporary base folder.

- `LabPathSafetyTests.test_unsafe_spellings_are_refused_after_resolution` (function/method, line 118): `/tmp/`, `//tmp`, `/tmp/.`, `..` forms, home folders, system folders, relative paths and symlinks to `/tmp` are refused.

- `LabPathSafetyTests.test_dedicated_lab_paths_are_accepted` (function/method, line 127): The defaults and a dedicated temporary folder are accepted.

- `LabPathSafetyTests.test_purge_never_deletes_unsafe_or_unmarked_folders` (function/method, line 132): With `rm` replaced by a recorder, unsafe, unmarked and still-recorded folders are refused and `rm` is never called.

- `LabPathSafetyTests.test_purge_removes_a_marked_lab_folder` (function/method, line 152): A marked lab folder is removed and verified gone.

- `LabPathSafetyTests.test_setup_refuses_foreign_non_empty_folders` (function/method, line 160): Setup refuses a non-empty unmarked lab folder and a non-empty guest root, and accepts new ones.

- `LabTeardownVerificationTests` (class, line 181): Teardown reports success and forgets its record only when everything is gone.

- `LabTeardownVerificationTests.run_release` (function/method, line 184): Run `lab_release_resources` with a stubbed `mountpoint` and a failing `umount`.

- `LabTeardownVerificationTests.test_failed_unmount_is_reported_and_the_record_is_kept` (function/method, line 199): A mount that stays returns 1, lists the leftover and keeps `lab-state.env`.

- `LabTeardownVerificationTests.test_verified_teardown_removes_the_record` (function/method, line 207): A clean release returns 0 and removes the record.

- `LabTeardownVerificationTests.test_teardown_script_fails_when_release_fails` (function/method, line 213): The script propagates release and purge failures.

- `LabWrapperTeardownTests` (class, line 219): The opt-in pytest wrapper always runs a requested teardown.

- `LabWrapperTeardownTests.load_wrapper` (function/method, line 220): Import the wrapper module from its file.

- `LabWrapperTeardownTests.test_failed_setup_still_runs_requested_teardown` (function/method, line 227): With `TS_LAB_TEARDOWN=1`, a failed setup is followed by teardown.

- `LabWrapperTeardownTests.test_failed_setup_still_runs_requested_teardown.fake_run` (function/method, line 232): Fail setup and record script calls.

- `LabWrapperTeardownTests.test_incomplete_teardown_fails_an_otherwise_passing_run` (function/method, line 242): A failing teardown fails a run whose scenarios passed.

- `LabWrapperTeardownTests.test_incomplete_teardown_fails_an_otherwise_passing_run.fake_run` (function/method, line 246): Pass the scenarios and fail teardown.

## `tests/test_live_monitor.py`

**Role:** Regression tests. Regressions for dynamic snapshot totals and independent MQTT monitoring.

**Why:** Keeps test fixtures and assertions close to the behavior they verify so regressions can be reproduced without production data.

- `ProgressTests` (class, line 15): Groups Progress regression cases and their isolated fixtures. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed.

- `ProgressTests.test_unknown_total_until_inventory_ready` (function/method, line 16): Regression assertion: unknown total until inventory ready. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `ProgressTests` to use its existing endpoint, state or callback context.

- `ProgressTests.test_two_payloads_count_only_one_complete_date` (function/method, line 18): Regression assertion: two payloads count only one complete date. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `ProgressTests` to use its existing endpoint, state or callback context.

- `ProgressTests.test_shrinking_plan_finishes_22_of_22` (function/method, line 23): Regression assertion: shrinking plan finishes 22 of 22. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `ProgressTests` to use its existing endpoint, state or callback context.

- `ProgressTests.test_growing_plan_keeps_completed_history` (function/method, line 29): Regression assertion: growing plan keeps completed history. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `ProgressTests` to use its existing endpoint, state or callback context.

- `ProgressTests.test_changed_completed_tags_and_duplicate_plans_do_not_reset_or_double_count` (function/method, line 35): Regression assertion: changed completed tags and duplicate plans do not reset or double count. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `ProgressTests` to use its existing endpoint, state or callback context.

- `ProgressTests.test_recovery_invalidates_only_failed_version_bytes` (function/method, line 38): Regression assertion: recovery invalidates only failed version bytes. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `ProgressTests` to use its existing endpoint, state or callback context.

- `ProgressTests.test_unknown_byte_measurements_stay_labeled` (function/method, line 41): Regression assertion: unknown byte measurements stay labeled. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `ProgressTests` to use its existing endpoint, state or callback context.

- `ProgressTests.test_source_unavailable_is_skipped_not_transferred` (function/method, line 43): Regression assertion: source unavailable is skipped not transferred. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `ProgressTests` to use its existing endpoint, state or callback context.

- `ProgressTests.test_observer_failure_does_not_fail_backup` (function/method, line 46): Regression assertion: observer failure does not fail backup. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `ProgressTests` to use its existing endpoint, state or callback context.

- `MonitorConfigTests` (class, line 49): Groups MonitorConfig regression cases and their isolated fixtures. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed.

- `MonitorConfigTests.load_extra` (function/method, line 50): Test support: load extra; prepares, simulates or formats the isolated data used by these regression cases. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `MonitorConfigTests` to use its existing endpoint, state or callback context.

- `MonitorConfigTests.test_old_config_opts_out_and_filename_is_name_fallback` (function/method, line 53): Regression assertion: old config opts out and filename is name fallback. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `MonitorConfigTests` to use its existing endpoint, state or callback context.

- `MonitorConfigTests.test_live_monitor_is_independent_of_completion_enablement` (function/method, line 55): Regression assertion: live monitor is independent of completion enablement. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `MonitorConfigTests` to use its existing endpoint, state or callback context.

- `MonitorConfigTests.test_enabled_requires_broker` (function/method, line 57): Regression assertion: enabled requires broker. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `MonitorConfigTests` to use its existing endpoint, state or callback context.

- `MonitorConfigTests.test_strict_schema_types_expiry_and_topic_prefixes` (function/method, line 59): Regression assertion: strict schema types expiry and topic prefixes. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `MonitorConfigTests` to use its existing endpoint, state or callback context.

- `MonitorConfigTests.test_identity_is_canonical_path_and_hostname_not_filename_only` (function/method, line 62): Regression assertion: identity is canonical path and hostname not filename only. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `MonitorConfigTests` to use its existing endpoint, state or callback context.

- `MonitorConfigTests.test_every_profile_contains_exact_monitor_options` (function/method, line 67): Regression assertion: every profile contains exact monitor options. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `MonitorConfigTests` to use its existing endpoint, state or callback context.

- `MonitorLifecycleTests` (class, line 96): Groups MonitorLifecycle regression cases and their isolated fixtures. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed.

- `MonitorLifecycleTests.setUp` (function/method, line 97): Test support: setUp; prepares, simulates or formats the isolated data used by these regression cases. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `MonitorLifecycleTests` to use its existing endpoint, state or callback context.

- `MonitorLifecycleTests.publish` (function/method, line 99): Test support: publish; prepares, simulates or formats the isolated data used by these regression cases. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `MonitorLifecycleTests` to use its existing endpoint, state or callback context.

- `MonitorLifecycleTests.last` (function/method, line 101): Test support: last; prepares, simulates or formats the isolated data used by these regression cases. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `MonitorLifecycleTests` to use its existing endpoint, state or callback context.

- `MonitorLifecycleTests.test_discovery_groups_live_expiring_and_durable_result_sensors` (function/method, line 103): Regression assertion: discovery groups live expiring and durable result sensors. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `MonitorLifecycleTests` to use its existing endpoint, state or callback context.

- `MonitorLifecycleTests.test_live_and_events_nonretained_last_result_retained` (function/method, line 109): Regression assertion: live and events nonretained last result retained. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `MonitorLifecycleTests` to use its existing endpoint, state or callback context.

- `MonitorLifecycleTests.test_failure_preserves_truthful_21_of_22` (function/method, line 117): Regression assertion: failure preserves truthful 21 of 22. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `MonitorLifecycleTests` to use its existing endpoint, state or callback context.

- `MonitorLifecycleTests.test_unfinished_work_is_never_labeled_success` (function/method, line 124): Regression assertion: unfinished work is never labeled success. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `MonitorLifecycleTests` to use its existing endpoint, state or callback context.

- `MonitorLifecycleTests.test_cleanup_failure_preserves_completed_transfers` (function/method, line 128): Regression assertion: cleanup failure preserves completed transfers. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `MonitorLifecycleTests` to use its existing endpoint, state or callback context.

- `MonitorLifecycleTests.test_keyboard_interrupt_is_130` (function/method, line 133): Regression assertion: keyboard interrupt is 130. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `MonitorLifecycleTests` to use its existing endpoint, state or callback context.

- `MonitorLifecycleTests.test_duplicate_event_never_replaces_live_or_last_result` (function/method, line 137): Regression assertion: duplicate event never replaces live or last result. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `MonitorLifecycleTests` to use its existing endpoint, state or callback context.

- `MonitorLifecycleTests.test_missing_paho_or_broker_does_not_escape` (function/method, line 141): Regression assertion: missing paho or broker does not escape. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `MonitorLifecycleTests` to use its existing endpoint, state or callback context.

- `MonitorLifecycleTests.test_heartbeat_without_transfer_callbacks` (function/method, line 145): Regression assertion: heartbeat without transfer callbacks. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `MonitorLifecycleTests` to use its existing endpoint, state or callback context.

- `MonitorLifecycleTests.test_heartbeat_without_transfer_callbacks.record` (function/method, line 147): Test support: record; prepares, simulates or formats the isolated data used by these regression cases. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `MonitorLifecycleTests.test_heartbeat_without_transfer_callbacks` to use its existing endpoint, state or callback context.

- `MonitorLifecycleTests.test_network_worker_final_drain_is_bounded` (function/method, line 152): Regression assertion: network worker final drain is bounded. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `MonitorLifecycleTests` to use its existing endpoint, state or callback context.

- `MonitorLifecycleTests.test_network_worker_final_drain_is_bounded.block` (function/method, line 154): Test support: block; prepares, simulates or formats the isolated data used by these regression cases. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `MonitorLifecycleTests.test_network_worker_final_drain_is_bounded` to use its existing endpoint, state or callback context.

- `MonitorLifecycleTests.test_worker_start_failure_does_not_fail_finalization` (function/method, line 158): Regression assertion: worker start failure does not fail finalization. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `MonitorLifecycleTests` to use its existing endpoint, state or callback context.

- `MonitorLifecycleTests.test_payload_excludes_credentials_and_config_path` (function/method, line 162): Regression assertion: payload excludes credentials and config path. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `MonitorLifecycleTests` to use its existing endpoint, state or callback context.

- `fake_paho` (function/method, line 166): Provide one isolated Paho module tree for both supported callback APIs. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed.

- `PublisherTests` (class, line 173): Groups Publisher regression cases and their isolated fixtures. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed.

- `PublisherTests.test_shared_publisher_has_network_loop_qos_credentials_and_retention` (function/method, line 174): Regression assertion: shared publisher has network loop qos credentials and retention. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `PublisherTests` to use its existing endpoint, state or callback context.

- `PublisherTests.test_disabled_legacy_notifications_do_not_connect` (function/method, line 182): Regression assertion: disabled legacy notifications do not connect. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `PublisherTests` to use its existing endpoint, state or callback context.

- `PublisherTests.test_connect_failure_disconnects_without_starting_network_thread` (function/method, line 186): Regression assertion: connect failure disconnects without starting network thread. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `PublisherTests` to use its existing endpoint, state or callback context.

- `PublisherTests.test_publish_ack_timeout_stops_network_loop` (function/method, line 191): Regression assertion: publish ack timeout stops network loop. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `PublisherTests` to use its existing endpoint, state or callback context.

- `PublisherTests.test_cancelled_slow_connection_cannot_publish_after_drain_deadline` (function/method, line 196): Regression assertion: cancelled slow connection cannot publish after drain deadline. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `PublisherTests` to use its existing endpoint, state or callback context.

- `PublisherTests.test_legacy_callback_api_still_uses_unique_live_client_suffix` (function/method, line 201): Regression assertion: legacy callback api still uses unique live client suffix. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `PublisherTests` to use its existing endpoint, state or callback context.

- `SyncReplanTests` (class, line 206): Groups SyncReplan regression cases and their isolated fixtures. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed.

- `SyncReplanTests.ident` (function/method, line 207): Test support: ident; prepares, simulates or formats the isolated data used by these regression cases. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `SyncReplanTests` to use its existing endpoint, state or callback context.

- `SyncReplanTests.exercise` (function/method, line 209): Exercise actual sync, state and refreshed queues with isolated stream readers. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `SyncReplanTests` to use its existing endpoint, state or callback context.

- `SyncReplanTests.exercise.scan` (function/method, line 215): Return the next fresh flags/JSON/native generation at a real boundary. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `SyncReplanTests.exercise` to use its existing endpoint, state or callback context.

- `SyncReplanTests.exercise.meta` (function/method, line 222): Provide immutable sender/receiver identities for existing validation. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `SyncReplanTests.exercise` to use its existing endpoint, state or callback context.

- `SyncReplanTests.exercise.receive` (function/method, line 226): Model namespace appearance after a confirmed stream or raise its failure. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `SyncReplanTests.exercise` to use its existing endpoint, state or callback context.

- `SyncReplanTests.exercise.ensure` (function/method, line 233): Create an ordinary date container, never a native Btrfs subvolume. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `SyncReplanTests.exercise` to use its existing endpoint, state or callback context.

- `SyncReplanTests.exercise.info` (function/method, line 236): Copy fixture control metadata before the date completion callback. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `SyncReplanTests.exercise` to use its existing endpoint, state or callback context.

- `SyncReplanTests.test_new_date_grows_total_without_losing_changed_completed_date` (function/method, line 247): Regression assertion: new date grows total without losing changed completed date. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `SyncReplanTests` to use its existing endpoint, state or callback context.

- `SyncReplanTests.test_expired_pending_date_shrinks_total_and_keeps_completed` (function/method, line 251): Regression assertion: expired pending date shrinks total and keeps completed. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `SyncReplanTests` to use its existing endpoint, state or callback context.

- `SyncReplanTests.test_two_payloads_count_once_and_soft_limit_keeps_whole_date` (function/method, line 255): Regression assertion: two payloads count once and soft limit keeps whole date. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `SyncReplanTests` to use its existing endpoint, state or callback context.

- `SyncReplanTests.test_second_payload_failure_keeps_unfinished_snapshot_visible` (function/method, line 260): Regression assertion: second payload failure keeps unfinished snapshot visible. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `SyncReplanTests` to use its existing endpoint, state or callback context.

- `SyncReplanTests.test_metadata_failure_does_not_count_a_received_date_complete` (function/method, line 265): Regression assertion: metadata failure does not count a received date complete. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `SyncReplanTests` to use its existing endpoint, state or callback context.

- `SyncReplanTests.test_actual_22_date_workflow_keeps_completed_date_after_source_expiry` (function/method, line 269): Regression assertion: actual 22 date workflow keeps completed date after source expiry. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `SyncReplanTests` to use its existing endpoint, state or callback context.

- `SyncReplanTests.test_noop_is_zero_of_zero` (function/method, line 273): Regression assertion: noop is zero of zero. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `SyncReplanTests` to use its existing endpoint, state or callback context.

- `LockedCLITests` (class, line 277): Groups LockedCLI regression cases and their isolated fixtures. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed.

- `LockedCLITests.run_cli` (function/method, line 281): Run actual CLI logging/lock/monitor lifetimes with a simulated sync body. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `LockedCLITests` to use its existing endpoint, state or callback context.

- `LockedCLITests.run_cli.publish` (function/method, line 288): Test support: publish; prepares, simulates or formats the isolated data used by these regression cases. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `LockedCLITests.run_cli` to use its existing endpoint, state or callback context.

- `LockedCLITests.run_cli.work` (function/method, line 294): Test support: work; prepares, simulates or formats the isolated data used by these regression cases. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `LockedCLITests.run_cli` to use its existing endpoint, state or callback context.

- `LockedCLITests.test_live_status_is_published_only_while_actual_lock_is_owned` (function/method, line 304): Regression assertion: live status is published only while actual lock is owned. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `LockedCLITests` to use its existing endpoint, state or callback context.

- `LockedCLITests.test_duplicate_launch_never_replaces_original_status_or_result` (function/method, line 306): Regression assertion: duplicate launch never replaces original status or result. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `LockedCLITests` to use its existing endpoint, state or callback context.

- `LockedCLITests.test_dry_run_never_publishes_live_status` (function/method, line 308): Regression assertion: dry run never publishes live status. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `LockedCLITests` to use its existing endpoint, state or callback context.

- `LockedCLITests.test_work_io_error_is_failed_backup_not_duplicate_launch` (function/method, line 310): Regression assertion: work io error is failed backup not duplicate launch. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `LockedCLITests` to use its existing endpoint, state or callback context.


- `MonitorConfigTests.test_manufacturer_default_and_custom_group` (function/method, line 72): Preserve old configs while allowing an exact shared manufacturer group. **Why:** Protects truthful run/byte/result accounting through isolated real-pipe or HA-style fixtures without production snapshots or an external broker.

- `MonitorConfigTests.test_manufacturer_strict_validation` (function/method, line 77): Reject empty, mistyped or control-containing registry manufacturer names. **Why:** Protects truthful run/byte/result accounting through isolated real-pipe or HA-style fixtures without production snapshots or an external broker.

- `MonitorConfigTests.test_manufacturer_changes_group_without_changing_job_identity` (function/method, line 83): Changing only the manufacturer must not merge jobs or fork MQTT history. **Why:** Protects truthful run/byte/result accounting through isolated real-pipe or HA-style fixtures without production snapshots or an external broker.
## `tests/test_manual_snapshot_retention.py`

**Role:** Regression tests. Keeps test fixtures and assertions close to the behavior they verify so regressions can be reproduced without production data.

**Why:** Keeps test fixtures and assertions close to the behavior they verify so regressions can be reproduced without production data.

- `_config` (function/method, line 25): Test support: config; prepares, simulates or formats the isolated data used by these regression cases. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed.

- `_name` (function/method, line 65): Test support: name; prepares, simulates or formats the isolated data used by these regression cases. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed.

- `_source_snapshot` (function/method, line 69): Test support: source snapshot; prepares, simulates or formats the isolated data used by these regression cases. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed.

- `_synced_state_entry` (function/method, line 80): Test support: synced state entry; prepares, simulates or formats the isolated data used by these regression cases. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed.

- `_state` (function/method, line 104): Test support: state; prepares, simulates or formats the isolated data used by these regression cases. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed.

- `_destination_index` (function/method, line 111): Test support: destination index; prepares, simulates or formats the isolated data used by these regression cases. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed.

- `ManualSnapshotRetentionTests` (class, line 119): Groups ManualSnapshotRetention regression cases and their isolated fixtures. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed.

- `ManualSnapshotRetentionTests.test_app_created_source_retention_keeps_newest_ten` (function/method, line 120): Regression assertion: app created source retention keeps newest ten. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `ManualSnapshotRetentionTests` to use its existing endpoint, state or callback context.

- `ManualSnapshotRetentionTests.test_destination_app_retention_keeps_the_same_newest_ten` (function/method, line 128): Regression assertion: destination app retention keeps the same newest ten. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `ManualSnapshotRetentionTests` to use its existing endpoint, state or callback context.

- `ManualSnapshotRetentionTests.test_marker_without_o_tag_is_not_a_source_delete_candidate` (function/method, line 135): Regression assertion: marker without o tag is not a source delete candidate. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `ManualSnapshotRetentionTests` to use its existing endpoint, state or callback context.

- `ManualSnapshotRetentionTests.test_cleanup_disabled_never_creates_source_delete_candidates` (function/method, line 143): Regression assertion: cleanup disabled never creates source delete candidates. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `ManualSnapshotRetentionTests` to use its existing endpoint, state or callback context.

- `ManualSnapshotRetentionTests.test_normal_user_created_ondemand_is_never_source_app_candidate` (function/method, line 148): Regression assertion: normal user created ondemand is never source app candidate. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `ManualSnapshotRetentionTests` to use its existing endpoint, state or callback context.

- `ManualSnapshotRetentionTests.test_tracked_source_delete_requires_complete_live_backup` (function/method, line 156): Regression assertion: tracked source delete requires complete live backup. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `ManualSnapshotRetentionTests` to use its existing endpoint, state or callback context.

- `ManualSnapshotRetentionTests.test_legacy_01373_source_only_backlog_is_allowed_after_retained_window_is_proven` (function/method, line 168): Regression assertion: legacy 01373 source only backlog is allowed after retained window is proven. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `ManualSnapshotRetentionTests` to use its existing endpoint, state or callback context.

- `ManualSnapshotRetentionTests.test_legacy_backlog_is_blocked_when_one_retained_backup_is_not_proven` (function/method, line 181): Regression assertion: legacy backlog is blocked when one retained backup is not proven. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `ManualSnapshotRetentionTests` to use its existing endpoint, state or callback context.

- `ManualSnapshotRetentionTests.test_source_timeshift_delete_revalidates_current_o_tag_and_marker` (function/method, line 194): Regression assertion: source timeshift delete revalidates current o tag and marker. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `ManualSnapshotRetentionTests` to use its existing endpoint, state or callback context.

- `ManualSnapshotRetentionTests.test_timeshift_delete_command_uses_timeshift_not_raw_btrfs_or_rm` (function/method, line 206): Regression assertion: timeshift delete command uses timeshift not raw btrfs or rm. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `ManualSnapshotRetentionTests` to use its existing endpoint, state or callback context.

- `ManualSnapshotRetentionTests.test_timeshift_delete_verifies_snapshot_is_absent_after_delete` (function/method, line 215): Regression assertion: timeshift delete verifies snapshot is absent after delete. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `ManualSnapshotRetentionTests` to use its existing endpoint, state or callback context.

- `ManualSnapshotRetentionTests.test_timeshift_delete_fails_if_snapshot_is_still_listed` (function/method, line 230): Regression assertion: timeshift delete fails if snapshot is still listed. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `ManualSnapshotRetentionTests` to use its existing endpoint, state or callback context.

- `ManualSnapshotRetentionTests.test_failed_source_timeshift_delete_leaves_destination_untouched_for_retry` (function/method, line 246): Regression assertion: failed source timeshift delete leaves destination untouched for retry. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `ManualSnapshotRetentionTests` to use its existing endpoint, state or callback context.

- `ManualSnapshotRetentionTests.test_successful_source_delete_allows_destination_cleanup` (function/method, line 271): Regression assertion: successful source delete allows destination cleanup. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `ManualSnapshotRetentionTests` to use its existing endpoint, state or callback context.

- `ManualSnapshotRetentionTests.test_successful_source_delete_allows_destination_cleanup.source_ok` (function/method, line 280): Test support: source ok; prepares, simulates or formats the isolated data used by these regression cases. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `ManualSnapshotRetentionTests.test_successful_source_delete_allows_destination_cleanup` to use its existing endpoint, state or callback context.

- `ManualSnapshotRetentionTests.test_successful_source_delete_allows_destination_cleanup.destination_ok` (function/method, line 285): Test support: destination ok; prepares, simulates or formats the isolated data used by these regression cases. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `ManualSnapshotRetentionTests.test_successful_source_delete_allows_destination_cleanup` to use its existing endpoint, state or callback context.

- `ManualSnapshotRetentionTests.test_prune_action_order_preserves_backup_until_source_delete_is_confirmed` (function/method, line 306): Regression assertion: prune action order preserves backup until source delete is confirmed. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `ManualSnapshotRetentionTests` to use its existing endpoint, state or callback context.

## `tests/test_pipeline_failure_diagnostics.py`

**Role:** Regression tests. Keeps test fixtures and assertions close to the behavior they verify so regressions can be reproduced without production data.

**Why:** Keeps test fixtures and assertions close to the behavior they verify so regressions can be reproduced without production data.

- `PipelineFailureDiagnosticsTests` (class, line 18): Groups PipelineFailureDiagnostics regression cases and their isolated fixtures. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed.

- `PipelineFailureDiagnosticsTests.test_enospc_from_receive_is_terminal_destination_failure` (function/method, line 19): Regression assertion: enospc from receive is terminal destination failure. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `PipelineFailureDiagnosticsTests` to use its existing endpoint, state or callback context.

- `PipelineFailureDiagnosticsTests.test_stream_pipeline_preserves_receive_stage_failure_details` (function/method, line 37): Regression assertion: stream pipeline preserves receive stage failure details. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `PipelineFailureDiagnosticsTests` to use its existing endpoint, state or callback context.

- `PipelineFailureDiagnosticsTests.test_broken_pipe_without_receive_storage_signature_is_not_terminal_destination_failure` (function/method, line 54): Regression assertion: broken pipe without receive storage signature is not terminal destination failure. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `PipelineFailureDiagnosticsTests` to use its existing endpoint, state or callback context.

- `PipelineFailureDiagnosticsTests.test_exact_probe_repairs_bulk_cache_omission_before_change_detection` (function/method, line 67): Regression assertion: exact probe repairs bulk cache omission before change detection. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `PipelineFailureDiagnosticsTests` to use its existing endpoint, state or callback context.

- `PipelineFailureDiagnosticsTests.test_exact_probe_repairs_bulk_cache_omission_before_change_detection.fake_refresh` (function/method, line 79): Test support: fake refresh; prepares, simulates or formats the isolated data used by these regression cases. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `PipelineFailureDiagnosticsTests.test_exact_probe_repairs_bulk_cache_omission_before_change_detection` to use its existing endpoint, state or callback context.

- `PipelineFailureDiagnosticsTests.test_exact_probe_confirmed_absence_remains_a_source_change` (function/method, line 107): Regression assertion: exact probe confirmed absence remains a source change. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `PipelineFailureDiagnosticsTests` to use its existing endpoint, state or callback context.

## `tests/test_pre_restore_snapshot.py`

**Role:** Regression tests. Keeps test fixtures and assertions close to the behavior they verify so regressions can be reproduced without production data.

**Why:** Keeps test fixtures and assertions close to the behavior they verify so regressions can be reproduced without production data.

- `FakeTargetSource` (class, line 20): Groups FakeTargetSource regression cases and their isolated fixtures. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed.

- `FakeTargetSource.__init__` (function/method, line 21): Test support: init; prepares, simulates or formats the isolated data used by these regression cases. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `FakeTargetSource` to use its existing endpoint, state or callback context.

- `FakeTargetSource.command` (function/method, line 28): Test support: command; prepares, simulates or formats the isolated data used by these regression cases. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `FakeTargetSource` to use its existing endpoint, state or callback context.

- `FakeTargetSource.run` (function/method, line 31): Test support: run; prepares, simulates or formats the isolated data used by these regression cases. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `FakeTargetSource` to use its existing endpoint, state or callback context.

- `FakeTargetSource.environment` (function/method, line 45): Test support: environment; prepares, simulates or formats the isolated data used by these regression cases. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `FakeTargetSource` to use its existing endpoint, state or callback context.

- `FakeOps` (class, line 49): Groups FakeOps regression cases and their isolated fixtures. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed.

- `FakeOps.__init__` (function/method, line 50): Test support: init; prepares, simulates or formats the isolated data used by these regression cases. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `FakeOps` to use its existing endpoint, state or callback context.

- `FakeOps.meta` (function/method, line 53): Test support: meta; prepares, simulates or formats the isolated data used by these regression cases. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `FakeOps` to use its existing endpoint, state or callback context.

- `PreRestoreSnapshotTests` (class, line 58): Groups PreRestoreSnapshot regression cases and their isolated fixtures. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed.

- `PreRestoreSnapshotTests.make_config` (function/method, line 59): Test support: make config; prepares, simulates or formats the isolated data used by these regression cases. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `PreRestoreSnapshotTests` to use its existing endpoint, state or callback context.

- `PreRestoreSnapshotTests.test_shared_helper_creates_and_verifies_snapshot_on_local_and_ssh_targets` (function/method, line 72): Regression assertion: shared helper creates and verifies snapshot on local and ssh targets. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `PreRestoreSnapshotTests` to use its existing endpoint, state or callback context.

- `PreRestoreSnapshotTests.test_failed_safety_snapshot_aborts_before_any_restore_stream` (function/method, line 95): Regression assertion: failed safety snapshot aborts before any restore stream. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `PreRestoreSnapshotTests` to use its existing endpoint, state or callback context.

- `PreRestoreSnapshotTests.test_pull_restore_uses_local_timeshift_target_not_remote_backup_for_safety_snapshot` (function/method, line 106): Regression assertion: pull restore uses local timeshift target not remote backup for safety snapshot. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `PreRestoreSnapshotTests` to use its existing endpoint, state or callback context.

- `PreRestoreSnapshotTests.test_pull_restore_uses_local_timeshift_target_not_remote_backup_for_safety_snapshot.safety` (function/method, line 158): Test support: safety; prepares, simulates or formats the isolated data used by these regression cases. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `PreRestoreSnapshotTests.test_pull_restore_uses_local_timeshift_target_not_remote_backup_for_safety_snapshot` to use its existing endpoint, state or callback context.

- `PreRestoreSnapshotTests.test_pull_restore_uses_local_timeshift_target_not_remote_backup_for_safety_snapshot.stop_stream` (function/method, line 162): Test support: stop stream; prepares, simulates or formats the isolated data used by these regression cases. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `PreRestoreSnapshotTests.test_pull_restore_uses_local_timeshift_target_not_remote_backup_for_safety_snapshot` to use its existing endpoint, state or callback context.

- `PreRestoreSnapshotTests.test_dry_run_reports_safety_snapshot_without_creating_it` (function/method, line 195): Regression assertion: dry run reports safety snapshot without creating it. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `PreRestoreSnapshotTests` to use its existing endpoint, state or callback context.

- `PreRestoreSnapshotTests.test_restore_cli_exposes_pre_restore_snapshot_flag` (function/method, line 259): Regression assertion: restore cli exposes pre restore snapshot flag. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `PreRestoreSnapshotTests` to use its existing endpoint, state or callback context.

## `tests/test_profiles_and_packaging.py`

**Role:** Regression tests. Keeps test fixtures and assertions close to the behavior they verify so regressions can be reproduced without production data.

**Why:** Keeps test fixtures and assertions close to the behavior they verify so regressions can be reproduced without production data.

- `ConfigProfileTests` (class, line 31): Groups ConfigProfile regression cases and their isolated fixtures. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed.

- `ConfigProfileTests.test_all_packaged_profiles_exist_and_load` (function/method, line 32): Regression assertion: all packaged profiles exist and load. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `ConfigProfileTests` to use its existing endpoint, state or callback context.

- `ConfigProfileTests.test_every_profile_mentions_every_current_config_option` (function/method, line 57): Regression assertion: every profile mentions every current config option. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `ConfigProfileTests` to use its existing endpoint, state or callback context.

- `ConfigProfileTests.test_init_config_generates_every_profile` (function/method, line 78): Regression assertion: init config generates every profile. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `ConfigProfileTests` to use its existing endpoint, state or callback context.

- `ConfigProfileTests.test_init_config_help_describes_every_profile` (function/method, line 108): Regression assertion: init config help describes every profile. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `ConfigProfileTests` to use its existing endpoint, state or callback context.

- `ConfigProfileTests.test_pyproject_package_data_lists_every_profile` (function/method, line 122): Regression assertion: pyproject package data lists every profile. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `ConfigProfileTests` to use its existing endpoint, state or callback context.

- `ConfigProfileTests.test_pyinstaller_bundles_the_complete_data_directory` (function/method, line 131): Regression assertion: pyinstaller bundles the complete data directory. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `ConfigProfileTests` to use its existing endpoint, state or callback context.

- `ConfigProfileTests.test_profile_headers_match_package_version` (function/method, line 152): Regression assertion: profile headers match package version. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `ConfigProfileTests` to use its existing endpoint, state or callback context.

## `tests/test_recursive_bulk_deletion.py`

**Role:** Regression tests. Keeps test fixtures and assertions close to the behavior they verify so regressions can be reproduced without production data.

**Why:** Keeps test fixtures and assertions close to the behavior they verify so regressions can be reproduced without production data.

- `RecursiveBulkListTests` (class, line 21): Groups RecursiveBulkList regression cases and their isolated fixtures. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed.

- `RecursiveBulkListTests.test_cache_tree_includes_date_payload_children_from_one_all_filesystem_list` (function/method, line 22): Regression assertion: cache tree includes date payload children from one all filesystem list. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `RecursiveBulkListTests` to use its existing endpoint, state or callback context.

- `RecursiveBulkListTests.test_cache_tree_includes_date_payload_children_from_one_all_filesystem_list.run_argv` (function/method, line 36): Test support: run argv; prepares, simulates or formats the isolated data used by these regression cases. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `RecursiveBulkListTests.test_cache_tree_includes_date_payload_children_from_one_all_filesystem_list` to use its existing endpoint, state or callback context.

- `RecursiveBulkListTests.test_destination_tree_includes_payload_children_before_all_parent_containers` (function/method, line 59): Regression assertion: destination tree includes payload children before all parent containers. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `RecursiveBulkListTests` to use its existing endpoint, state or callback context.

- `RecursiveBulkListTests.test_ssh_source_uses_same_single_graph_command` (function/method, line 84): Regression assertion: ssh source uses same single graph command. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `RecursiveBulkListTests` to use its existing endpoint, state or callback context.

- `RecursiveBulkListTests.test_ssh_source_uses_same_single_graph_command.run` (function/method, line 94): Test support: run; prepares, simulates or formats the isolated data used by these regression cases. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `RecursiveBulkListTests.test_ssh_source_uses_same_single_graph_command` to use its existing endpoint, state or callback context.

- `RecursiveBulkListTests.test_subvolume_show_parses_numeric_containment_ids` (function/method, line 112): Regression assertion: subvolume show parses numeric containment ids. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `RecursiveBulkListTests` to use its existing endpoint, state or callback context.

- `RecursiveBulkListTests.test_shared_delete_engine_passes_complete_deepest_first_plan_to_one_batch` (function/method, line 122): Regression assertion: shared delete engine passes complete deepest first plan to one batch. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `RecursiveBulkListTests` to use its existing endpoint, state or callback context.

## `tests/test_release_hygiene.py`

**Role:** Regression tests. Keeps test fixtures and assertions close to the behavior they verify so regressions can be reproduced without production data.

**Why:** Keeps test fixtures and assertions close to the behavior they verify so regressions can be reproduced without production data.

- `ReleaseHygieneTests` (class, line 35): Groups ReleaseHygiene regression cases and their isolated fixtures. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed.

- `ReleaseHygieneTests.test_preserved_helper_is_separate_from_runtime` (function/method, line 36): Regression assertion: preserved helper is separate from runtime. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `ReleaseHygieneTests` to use its existing endpoint, state or callback context.

- `ReleaseHygieneTests.test_runtime_success_logs_are_ignored_and_not_shipped` (function/method, line 41): Regression assertion: runtime success logs are ignored and not shipped. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `ReleaseHygieneTests` to use its existing endpoint, state or callback context.

- `ReleaseHygieneTests.test_version_metadata_is_consistent` (function/method, line 57): Regression assertion: version metadata is consistent. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `ReleaseHygieneTests` to use its existing endpoint, state or callback context.

- `ReleaseHygieneTests.test_readme_documents_every_cli_command` (function/method, line 63): Regression assertion: readme documents every cli command. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `ReleaseHygieneTests` to use its existing endpoint, state or callback context.

- `ReleaseHygieneTests.test_parser_command_set_matches_documented_command_set` (function/method, line 69): Regression assertion: parser command set matches documented command set. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `ReleaseHygieneTests` to use its existing endpoint, state or callback context.

- `ReleaseHygieneTests.test_readme_mentions_every_public_parser_option` (function/method, line 79): Regression assertion: readme mentions every public parser option. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `ReleaseHygieneTests` to use its existing endpoint, state or callback context.

- `ReleaseHygieneTests.test_code_map_names_every_runtime_and_build_symbol` (function/method, line 95): Regression assertion: code map names every runtime and build symbol. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `ReleaseHygieneTests` to use its existing endpoint, state or callback context.

- `ReleaseHygieneTests.test_no_python_cache_or_build_cache_is_present_in_source_tree` (function/method, line 111): Regression assertion: no python cache or build cache is present in source tree. It also asserts that no `dist/` directory (prebuilt executable) is distributed. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `ReleaseHygieneTests` to use its existing endpoint, state or callback context.

- `ReleaseHygieneTests.test_only_capitalized_versioning_and_code_map_exist` (function/method, line 124): Regression assertion: only the capitalized `VERSIONING.md` and `COMMENTED_CODE_MAP.md` exist; lowercase copies are absent. Compares exact directory entry names so the check also works on case-insensitive filesystems. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed.

- `TEXT_SUFFIXES` / `INTERNAL_REPORTS` / `QUEUE_EXAMPLE` (module constants): File types scanned by the privacy tests, internal report names that must never ship, and the Home Assistant queue example path.

- `_distributed_text_files` (function/method, line 147): Return every distributed text file below the project root, skipping hidden directories except `.gitignore`. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed.

- `PrivacyRegressionTests` (class, line 158): Groups privacy regression checks that keep environment-specific data out of the release. **Why:** Detects re-introduction of internal reports, real Home Assistant identifiers, private addresses or personal paths without exposing any real value in test output.

- `PrivacyRegressionTests.test_internal_reports_are_not_distributed_and_are_ignored` (function/method, line 161): Regression assertion: internal audit/verification/manifest reports are absent and their patterns are in `.gitignore`. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed.

- `PrivacyRegressionTests.test_gitignore_covers_secrets_runtime_and_build_outputs` (function/method, line 170): Regression assertion: `.gitignore` covers environment files, keys, credential files, state/PID/lock/log files, virtual environments, the contents of `dist/` (`dist/*`), archives and IDE folders. **0.2.22:** checks `dist/*` instead of `dist/`. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed.

- `PrivacyRegressionTests.test_gitignore_tracks_only_the_folder_mode_launcher_under_dist` (function/method, line 177): Regression assertion: `.gitignore` has no plain `dist/` rule and lists `dist/*`, `!dist/ts-btrfs/`, `dist/ts-btrfs/*`, `!dist/ts-btrfs/ts-btrfs` in that order. **Why:** Git cannot re-include a file inside an ignored folder, and each exception only works after its ignore rule. **0.2.22:** new.
- `PrivacyRegressionTests.test_git_tracks_the_launcher_and_ignores_the_rest_of_dist` (function/method, line 185): Regression assertion: in a temporary Git repository with the project's `.gitignore`, `git check-ignore` leaves `dist/ts-btrfs/ts-btrfs` tracked and ignores `_internal/` files, other `dist/` files and other `dist/` folders. Skipped when Git is not installed. **Why:** Proves the rule with Git itself instead of only reading the file; global and system Git config are disabled so a user's own excludes cannot change the result. **0.2.22:** new.
- `PrivacyRegressionTests.test_git_tracks_the_launcher_and_ignores_the_rest_of_dist.ignored` (function/method, line 196): Return whether Git ignores one path; any exit code other than 0 or 1 fails the test. **Why:** A Git error must not be read as "not ignored".
- `PrivacyRegressionTests.test_queue_example_contains_only_placeholders` (function/method, line 207): Regression assertion: the Home Assistant queue example contains no 32-character registry IDs and only `example/` MQTT topics, `example_` entities and `REPLACE_WITH_` device IDs. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed.

- `PrivacyRegressionTests.test_no_private_addresses_or_personal_paths_in_distributed_text` (function/method, line 223): Regression assertion: distributed text files contain no private IPv4 addresses, non-example email domains, `/home/<user>` paths other than `/home/example_user`, or environment-specific example names. Reports only file names and finding types, never matched values. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed.

## `tests/test_remote_file_lock.py`

**Role:** Regression tests. Keeps test fixtures and assertions close to the behavior they verify so regressions can be reproduced without production data.

**Why:** Keeps test fixtures and assertions close to the behavior they verify so regressions can be reproduced without production data.

- `FakeRunner` (class, line 14): Groups FakeRunner regression cases and their isolated fixtures. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed.

- `FakeRunner.__init__` (function/method, line 17): Test support: init; prepares, simulates or formats the isolated data used by these regression cases. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `FakeRunner` to use its existing endpoint, state or callback context.

- `FakeRunner.command` (function/method, line 20): Test support: command; prepares, simulates or formats the isolated data used by these regression cases. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `FakeRunner` to use its existing endpoint, state or callback context.

- `FakeRunner.environment` (function/method, line 24): Test support: environment; prepares, simulates or formats the isolated data used by these regression cases. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `FakeRunner` to use its existing endpoint, state or callback context.

- `FakeStdin` (class, line 28): Groups FakeStdin regression cases and their isolated fixtures. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed.

- `FakeProcess` (class, line 32): Groups FakeProcess regression cases and their isolated fixtures. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed.

- `FakeProcess.__init__` (function/method, line 33): Test support: init; prepares, simulates or formats the isolated data used by these regression cases. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `FakeProcess` to use its existing endpoint, state or callback context.

- `FakeProcess.wait` (function/method, line 42): Test support: wait; prepares, simulates or formats the isolated data used by these regression cases. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `FakeProcess` to use its existing endpoint, state or callback context.

- `FakeProcess.terminate` (function/method, line 46): Test support: terminate; prepares, simulates or formats the isolated data used by these regression cases. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `FakeProcess` to use its existing endpoint, state or callback context.

- `FakeProcess.kill` (function/method, line 49): Test support: kill; prepares, simulates or formats the isolated data used by these regression cases. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `FakeProcess` to use its existing endpoint, state or callback context.

- `RemoteFileLockTests` (class, line 54): Groups RemoteFileLock regression cases and their isolated fixtures. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed.

- `RemoteFileLockTests.test_holds_remote_flock_until_context_exit` (function/method, line 55): Regression assertion: holds remote flock until context exit. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `RemoteFileLockTests` to use its existing endpoint, state or callback context.

- `RemoteFileLockTests.test_busy_remote_lock_raises_blocking_error` (function/method, line 74): Regression assertion: busy remote lock raises blocking error. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `RemoteFileLockTests` to use its existing endpoint, state or callback context.

- `RemoteFileLockTests.test_timeout_terminates_remote_lock_process` (function/method, line 85): Regression assertion: timeout terminates remote lock process. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `RemoteFileLockTests` to use its existing endpoint, state or callback context.

- `RemoteFileLockTests.test_requires_ssh_runner` (function/method, line 97): Regression assertion: requires ssh runner. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `RemoteFileLockTests` to use its existing endpoint, state or callback context.

## `tests/test_removed_ondemand_follow.py`

**Role:** Regression tests for 0.2.26: your own on-demand snapshot deleted in Timeshift leaves the send cache and the backup.

**Why:** A date `state.json` records (proven pair or tracked) that a read, non-empty Timeshift list no longer shows goes wherever its copies are, a backup-only last copy included; app-created and autosnap-apt dates are not this rule; protected and newest-synced dates stay; an unprovable run is reported.

- `entry` (function/method, line 33): Build a proven state entry with given tags and comment.

- `config` (function/method, line 39): Test config with Timeshift-like counts, no common-parent keep and the autosnap-apt rule off.

- `state` (function/method, line 46): Your own O snapshots (plain, tagged, backup-only, still listed), one app, one autosnap-apt, one newest plain date and one tracked O date.

- `SettingTests` (class, line 65): The option.

- `SettingTests.test_default_is_on_and_can_be_turned_off` (function/method, line 66): Regression assertion: on by default, `false` is read.

- `PlanTests` (class, line 75): The rule in `build_prune_plan`.

- `PlanTests.test_every_copy_of_a_snapshot_you_deleted_goes_whatever_its_tags` (function/method, line 76): Regression assertion: the three proven pairs (the backup-only one included) and the tracked date go, with the rule's reason.

- `PlanTests.test_listed_app_and_autosnap_dates_are_not_this_rule` (function/method, line 82): Regression assertion: listed, app-created and autosnap-apt dates are not selected.

- `PlanTests.test_option_off_or_timeshift_unread_or_empty_deletes_nothing` (function/method, line 85): Regression assertion: option off, unread or empty Timeshift list delete nothing.

- `PlanTests.test_protected_snapshots_are_kept` (function/method, line 93): Regression assertion: a protected backup-only date stays.

- `PlanTests.test_newest_synced_snapshot_is_kept` (function/method, line 97): Regression assertion: the newest synced date stays.

- `PruneTests` (class, line 105): The rule through `prune`.

- `PruneTests.setUp` (function/method, line 106): Reset held-back items.

- `PruneTests._dry_prune` (function/method, line 109): Dry-run prune with a given Timeshift index.

- `PruneTests.test_prune_uses_the_timeshift_list_it_was_given` (function/method, line 115): Regression assertion: prune passes Timeshift's list and holds nothing back.

- `PruneTests.test_not_applied_is_reported_never_silent` (function/method, line 121): Regression assertion: an unread or empty Timeshift list deletes nothing and is reported once.

## `tests/test_repository_reconciliation.py`

**Role:** Regression tests. State repair and bounded cache cleanup with actual ordinary files and simulated Btrfs.

**Why:** Keeps test fixtures and assertions close to the behavior they verify so regressions can be reproduced without production data.

- `RepositoryReconciliationTests` (class, line 27): Prevent state gaps or cache leaks without ever deleting real Btrfs snapshots. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed.

- `RepositoryReconciliationTests.setUp` (function/method, line 30): Create readable ordinary fixtures and isolated immutable identity indexes. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `RepositoryReconciliationTests` to use its existing endpoint, state or callback context.

- `RepositoryReconciliationTests.add_cache` (function/method, line 54): Model a native app-cache container and two readonly snapshots of known originals. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `RepositoryReconciliationTests` to use its existing endpoint, state or callback context.

- `RepositoryReconciliationTests.add_pair` (function/method, line 66): Build a complete matching received pair with valid current state when requested. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `RepositoryReconciliationTests` to use its existing endpoint, state or callback context.

- `RepositoryReconciliationTests.recover` (function/method, line 93): Run real whole-date recovery against fixtures while observing state writes. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `RepositoryReconciliationTests` to use its existing endpoint, state or callback context.

- `RepositoryReconciliationTests.cleanup` (function/method, line 102): Mock only storage metadata/deletion while exercising actual ordinary filesystem safety checks. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `RepositoryReconciliationTests` to use its existing endpoint, state or callback context.

- `RepositoryReconciliationTests.cleanup.meta` (function/method, line 105): Return current metadata without invoking sudo or Btrfs. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `RepositoryReconciliationTests.cleanup` to use its existing endpoint, state or callback context.

- `RepositoryReconciliationTests.add_window` (function/method, line 118): Retain two proven bounds around a missing cache-only middle date. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `RepositoryReconciliationTests` to use its existing endpoint, state or callback context.

- `RepositoryReconciliationTests.test_populated_state_recovers_missing_complete_pair_without_overwrite` (function/method, line 124): Regression assertion: populated state recovers missing complete pair without overwrite. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `RepositoryReconciliationTests` to use its existing endpoint, state or callback context.

- `RepositoryReconciliationTests.test_empty_state_recovers_expired_original_from_cache_and_target_json` (function/method, line 135): Regression assertion: empty state recovers expired original from cache and target json. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `RepositoryReconciliationTests` to use its existing endpoint, state or callback context.

- `RepositoryReconciliationTests.test_partial_or_mismatched_pairs_never_create_partial_state` (function/method, line 144): Regression assertion: partial or mismatched pairs never create partial state. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `RepositoryReconciliationTests` to use its existing endpoint, state or callback context.

- `RepositoryReconciliationTests.test_unknown_retention_metadata_preserves_untracked_expired_pair` (function/method, line 158): Regression assertion: unknown retention metadata preserves untracked expired pair. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `RepositoryReconciliationTests` to use its existing endpoint, state or callback context.

- `RepositoryReconciliationTests.test_changed_original_cannot_be_mislabelled_as_already_backed_up` (function/method, line 164): Regression assertion: changed original cannot be mislabelled as already backed up. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `RepositoryReconciliationTests` to use its existing endpoint, state or callback context.

- `RepositoryReconciliationTests.test_ordinary_or_symlinked_destination_container_is_not_adopted` (function/method, line 170): Regression assertion: ordinary or symlinked destination container is not adopted. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `RepositoryReconciliationTests` to use its existing endpoint, state or callback context.

- `RepositoryReconciliationTests.test_relocated_cache_identity_is_not_relabelled_as_another_date` (function/method, line 183): Regression assertion: relocated cache identity is not relabelled as another date. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `RepositoryReconciliationTests` to use its existing endpoint, state or callback context.

- `RepositoryReconciliationTests.test_dry_recovery_uses_memory_without_writing_state` (function/method, line 191): Regression assertion: dry recovery uses memory without writing state. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `RepositoryReconciliationTests` to use its existing endpoint, state or callback context.

- `RepositoryReconciliationTests.test_existing_partial_state_is_preserved_for_normal_recovery` (function/method, line 197): Regression assertion: existing partial state is preserved for normal recovery. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `RepositoryReconciliationTests` to use its existing endpoint, state or callback context.

- `RepositoryReconciliationTests.test_incomplete_index_blocks_state_recovery` (function/method, line 204): Regression assertion: incomplete index blocks state recovery. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `RepositoryReconciliationTests` to use its existing endpoint, state or callback context.

- `RepositoryReconciliationTests.test_redundant_middle_cache_is_deleted_without_destination_or_state_deletion` (function/method, line 211): Regression assertion: redundant middle cache is deleted without destination or state deletion. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `RepositoryReconciliationTests` to use its existing endpoint, state or callback context.

- `RepositoryReconciliationTests.test_user_29_cache_17_destination_case_retires_only_12_middle_leftovers` (function/method, line 221): Regression assertion: user 29 cache 17 destination case retires only 12 middle leftovers. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `RepositoryReconciliationTests` to use its existing endpoint, state or callback context.

- `RepositoryReconciliationTests.test_newer_cache_remains_and_explicitly_protected_older_cache_is_preserved` (function/method, line 232): Regression assertion: newer cache remains and explicitly protected older cache is preserved. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `RepositoryReconciliationTests` to use its existing endpoint, state or callback context.

- `RepositoryReconciliationTests.test_existing_destination_or_unknown_absence_blocks_cleanup` (function/method, line 241): Regression assertion: existing destination or unknown absence blocks cleanup. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `RepositoryReconciliationTests` to use its existing endpoint, state or callback context.

- `RepositoryReconciliationTests.test_receiver_appearing_during_checks_is_preserved` (function/method, line 251): Regression assertion: receiver appearing during checks is preserved. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `RepositoryReconciliationTests` to use its existing endpoint, state or callback context.

- `RepositoryReconciliationTests.test_owned_native_date_contents_do_not_require_ordinary_listing` (function/method, line 257): Regression assertion: owned native date contents do not require ordinary listing. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `RepositoryReconciliationTests` to use its existing endpoint, state or callback context.

- `RepositoryReconciliationTests.test_changed_writable_or_foreign_cache_uuid_blocks_cleanup` (function/method, line 273): Regression assertion: changed writable or foreign cache uuid blocks cleanup. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `RepositoryReconciliationTests` to use its existing endpoint, state or callback context.

- `RepositoryReconciliationTests.test_changed_writable_or_foreign_cache_uuid_blocks_cleanup.live` (function/method, line 276): Alter one live payload to exercise identity and ownership refusal. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `RepositoryReconciliationTests.test_changed_writable_or_foreign_cache_uuid_blocks_cleanup` to use its existing endpoint, state or callback context.

- `RepositoryReconciliationTests.test_incomplete_transfer_parent_is_protected` (function/method, line 286): Regression assertion: incomplete transfer parent is protected. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `RepositoryReconciliationTests` to use its existing endpoint, state or callback context.

- `RepositoryReconciliationTests.test_disabled_option_master_switch_and_dry_run_never_delete` (function/method, line 295): Regression assertion: disabled option master switch and dry run never delete. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `RepositoryReconciliationTests` to use its existing endpoint, state or callback context.

- `RepositoryReconciliationTests.test_real_cleanup_requires_existing_yes_delete_consent` (function/method, line 307): Regression assertion: real cleanup requires existing yes delete consent. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `RepositoryReconciliationTests` to use its existing endpoint, state or callback context.

- `RepositoryReconciliationTests.test_failed_deletion_stays_pending_for_next_run` (function/method, line 312): Regression assertion: failed deletion stays pending for next run. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `RepositoryReconciliationTests` to use its existing endpoint, state or callback context.

- `RepositoryReconciliationTests.test_prune_reconciles_then_cleans_even_with_zero_paired_candidates` (function/method, line 318): Regression assertion: prune reconciles then cleans even with zero paired candidates. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `RepositoryReconciliationTests` to use its existing endpoint, state or callback context.

- `RepositoryReconciliationTests.test_config_option_defaults_true_can_disable_and_rejects_non_boolean` (function/method, line 331): Regression assertion: config option defaults true can disable and rejects non boolean. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `RepositoryReconciliationTests` to use its existing endpoint, state or callback context.

- `RepositoryReconciliationTests.test_no_confirmed_state_window_preserves_all_cache` (function/method, line 342): Regression assertion: no confirmed state window preserves all cache. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `RepositoryReconciliationTests` to use its existing endpoint, state or callback context.

- `RepositoryReconciliationTests.test_cache_payload_symlink_and_changed_container_are_preserved` (function/method, line 350): Regression assertion: cache payload symlink and changed container are preserved. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `RepositoryReconciliationTests` to use its existing endpoint, state or callback context.

- `RepositoryReconciliationTests.test_cache_payload_symlink_and_changed_container_are_preserved.live` (function/method, line 360): Simulate replacement of a date container after the inventory was collected. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `RepositoryReconciliationTests.test_cache_payload_symlink_and_changed_container_are_preserved` to use its existing endpoint, state or callback context.

- `RepositoryReconciliationTests.test_partial_nested_inventory_stops_reconciliation_before_adoption` (function/method, line 368): Regression assertion: partial nested inventory stops reconciliation before adoption. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `RepositoryReconciliationTests` to use its existing endpoint, state or callback context.

- `RepositoryReconciliationTests.test_wrong_timeshift_filesystem_stops_reconciliation_before_state_or_deletes` (function/method, line 376): Regression assertion: wrong timeshift filesystem stops reconciliation before state or deletes. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `RepositoryReconciliationTests` to use its existing endpoint, state or callback context.

- `RepositoryReconciliationTests.test_summary_does_not_claim_full_success_when_extra_cache_is_blocked` (function/method, line 384): Regression assertion: summary does not claim full success when extra cache is blocked. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `RepositoryReconciliationTests` to use its existing endpoint, state or callback context.

- `RepositoryReconciliationTests.test_real_redundant_cleanup_requires_current_successful_sync` (function/method, line 395): Regression assertion: real redundant cleanup requires current successful sync. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `RepositoryReconciliationTests` to use its existing endpoint, state or callback context.

- `RepositoryReconciliationTests.test_proven_root_cleanup_does_not_run_ordinary_cache_checks` (function/method, line 402): Regression assertion: proven root cleanup does not run ordinary cache checks. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `RepositoryReconciliationTests` to use its existing endpoint, state or callback context.

- `RepositoryReconciliationTests.test_date_style_readonly_snapshot_and_partial_cache_are_stale_candidates` (function/method, line 410): Regression assertion: date style readonly snapshot and partial cache are stale candidates. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `RepositoryReconciliationTests` to use its existing endpoint, state or callback context.

- `RepositoryReconciliationTests.test_older_than_first_pair_is_removed_but_newer_is_preserved` (function/method, line 424): Regression assertion: older than first pair is removed but newer is preserved. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `RepositoryReconciliationTests` to use its existing endpoint, state or callback context.

- `RepositoryReconciliationTests.test_root_state_uuid_mismatch_foreign_root_and_incomplete_state_preserve_cache` (function/method, line 433): Regression assertion: root state uuid mismatch foreign root and incomplete state preserve cache. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `RepositoryReconciliationTests` to use its existing endpoint, state or callback context.

- `RepositoryReconciliationTests.test_writable_nested_cache_subvolume_blocks_only_its_date` (function/method, line 447): Regression assertion: writable nested cache subvolume blocks only its date. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `RepositoryReconciliationTests` to use its existing endpoint, state or callback context.

- `RepositoryReconciliationTests.test_36_cache_17_pairs_remove_19_stale_dates_without_ordinary_cache_access` (function/method, line 455): Regression assertion: 36 cache 17 pairs remove 19 stale dates without ordinary cache access. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `RepositoryReconciliationTests` to use its existing endpoint, state or callback context.

- `NativeCacheTreeTests` (class, line 468): Exercise numeric deletion and privileged final proof with simulated Btrfs commands only. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed.

- `NativeCacheTreeTests._run` (function/method, line 471): Model a native root/date/payload ID graph; ordinary readers must never be called. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `NativeCacheTreeTests` to use its existing endpoint, state or callback context.

- `NativeCacheTreeTests._run.meta` (function/method, line 485): Return stable live native metadata, with optional replacement refusal. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `NativeCacheTreeTests._run` to use its existing endpoint, state or callback context.

- `NativeCacheTreeTests._run.run` (function/method, line 489): Only simulated native Btrfs list/delete commands are supported. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `NativeCacheTreeTests._run` to use its existing endpoint, state or callback context.

- `NativeCacheTreeTests.test_numeric_delete_proves_absence_without_any_ordinary_reader` (function/method, line 507): Regression assertion: numeric delete proves absence without any ordinary reader. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `NativeCacheTreeTests` to use its existing endpoint, state or callback context.

- `NativeCacheTreeTests.test_uuid_replacement_or_unexpected_subvolume_blocks_before_delete` (function/method, line 513): Regression assertion: uuid replacement or unexpected subvolume blocks before delete. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `NativeCacheTreeTests` to use its existing endpoint, state or callback context.

- `NativeCacheTreeTests.test_failed_delete_remaining_ids_and_unsupported_tool_never_claim_success` (function/method, line 519): Regression assertion: failed delete remaining ids and unsupported tool never claim success. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `NativeCacheTreeTests` to use its existing endpoint, state or callback context.

- `PostSyncCleanupOrderTests` (class, line 526): Keep real extra cleanup behind the successful sync return, including verified no-op runs. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed.

- `PostSyncCleanupOrderTests.test_successful_noop_sync_passes_gate_and_failed_sync_never_calls_prune` (function/method, line 529): Regression assertion: successful noop sync passes gate and failed sync never calls prune. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `PostSyncCleanupOrderTests` to use its existing endpoint, state or callback context.

- `DestinationReconciliationTests` (class, line 544): Exercise bounded receiver-only cleanup without mutating actual storage. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed.

- `DestinationReconciliationTests.setUp` (function/method, line 547): Reuse repository fixtures and give receiver roots/payloads exact native identities. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `DestinationReconciliationTests` to use its existing endpoint, state or callback context.

- `DestinationReconciliationTests.add_receiver` (function/method, line 562): Add a dated native receiver tree whose sending cache has disappeared. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `DestinationReconciliationTests` to use its existing endpoint, state or callback context.

- `DestinationReconciliationTests.cleanup` (function/method, line 576): Mock native storage while using real cleanup/ownership/range logic. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `DestinationReconciliationTests` to use its existing endpoint, state or callback context.

- `DestinationReconciliationTests.cleanup.meta` (function/method, line 579): Return indexed identities or an explicitly simulated changed native path. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `DestinationReconciliationTests.cleanup` to use its existing endpoint, state or callback context.

- `DestinationReconciliationTests.cleanup.tree` (function/method, line 584): Return scoped containment below the selected native repository root. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `DestinationReconciliationTests.cleanup` to use its existing endpoint, state or callback context.

- `DestinationReconciliationTests.cleanup.index` (function/method, line 587): Return complete source/receiver views or a scheduled race/failure fixture. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `DestinationReconciliationTests.cleanup` to use its existing endpoint, state or callback context.

- `DestinationReconciliationTests.test_destination_only_middle_deleted_without_changing_state_or_cache` (function/method, line 597): Regression assertion: destination only middle deleted without changing state or cache. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `DestinationReconciliationTests` to use its existing endpoint, state or callback context.

- `DestinationReconciliationTests.test_destination_upper_limit_includes_older_but_preserves_newer_bad_dates_and_names` (function/method, line 608): Regression assertion: destination upper limit includes older but preserves newer bad dates and names. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `DestinationReconciliationTests` to use its existing endpoint, state or callback context.

- `DestinationReconciliationTests.test_source_counterpart_protected_even_if_missing_from_state` (function/method, line 617): Regression assertion: source counterpart protected even if missing from state. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `DestinationReconciliationTests` to use its existing endpoint, state or callback context.

- `DestinationReconciliationTests.test_tracked_and_explicitly_protected_receiver_dates_preserved` (function/method, line 623): Regression assertion: tracked and explicitly protected receiver dates preserved. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `DestinationReconciliationTests` to use its existing endpoint, state or callback context.

- `DestinationReconciliationTests.test_no_successful_sync_skip_and_dry_preview_no_delete` (function/method, line 634): Regression assertion: no successful sync skip and dry preview no delete. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `DestinationReconciliationTests` to use its existing endpoint, state or callback context.

- `DestinationReconciliationTests.test_destination_option_independent_of_source_cleanup_switches` (function/method, line 643): Regression assertion: destination option independent of source cleanup switches. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `DestinationReconciliationTests` to use its existing endpoint, state or callback context.

- `DestinationReconciliationTests.test_disabled_destination_option_does_not_call_storage` (function/method, line 650): Regression assertion: disabled destination option does not call storage. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `DestinationReconciliationTests` to use its existing endpoint, state or callback context.

- `DestinationReconciliationTests.test_real_delete_requires_explicit_yes_delete` (function/method, line 657): Regression assertion: real delete requires explicit yes delete. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `DestinationReconciliationTests` to use its existing endpoint, state or callback context.

- `DestinationReconciliationTests.test_incomplete_or_missing_cache_inventory_preserves_receivers` (function/method, line 661): Regression assertion: incomplete or missing cache inventory preserves receivers. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `DestinationReconciliationTests` to use its existing endpoint, state or callback context.

- `DestinationReconciliationTests.test_missing_cache_configuration_preserves_receivers` (function/method, line 672): Regression assertion: missing cache configuration preserves receivers. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `DestinationReconciliationTests` to use its existing endpoint, state or callback context.

- `DestinationReconciliationTests.test_writable_unknown_or_changed_payload_cannot_be_deleted` (function/method, line 678): Regression assertion: writable unknown or changed payload cannot be deleted. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `DestinationReconciliationTests` to use its existing endpoint, state or callback context.

- `DestinationReconciliationTests.test_replaced_or_snapshot_destination_root_blocks_cleanup` (function/method, line 688): Regression assertion: replaced or snapshot destination root blocks cleanup. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `DestinationReconciliationTests` to use its existing endpoint, state or callback context.

- `DestinationReconciliationTests.test_mismatched_state_pair_blocks_receiver_ownership` (function/method, line 694): Regression assertion: mismatched state pair blocks receiver ownership. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `DestinationReconciliationTests` to use its existing endpoint, state or callback context.

- `DestinationReconciliationTests.test_cache_appearing_immediately_before_delete_blocks_receiver_removal` (function/method, line 700): Regression assertion: cache appearing immediately before delete blocks receiver removal. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `DestinationReconciliationTests` to use its existing endpoint, state or callback context.

- `DestinationReconciliationTests.test_cache_appearing_immediately_before_delete_blocks_receiver_removal.race` (function/method, line 702): Create a source counterpart after the first complete absence check. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `DestinationReconciliationTests.test_cache_appearing_immediately_before_delete_blocks_receiver_removal` to use its existing endpoint, state or callback context.

- `DestinationReconciliationTests.test_cache_becoming_unreadable_before_delete_blocks_receiver_removal` (function/method, line 714): Regression assertion: cache becoming unreadable before delete blocks receiver removal. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `DestinationReconciliationTests` to use its existing endpoint, state or callback context.

- `DestinationReconciliationTests.test_cache_becoming_unreadable_before_delete_blocks_receiver_removal.race` (function/method, line 716): Simulate an unavailable cache between checks without claiming absence. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `DestinationReconciliationTests.test_cache_becoming_unreadable_before_delete_blocks_receiver_removal` to use its existing endpoint, state or callback context.

- `DestinationReconciliationTests.test_bare_and_partial_readonly_receiver_dates_use_shared_tree_engine` (function/method, line 727): Regression assertion: bare and partial readonly receiver dates use shared tree engine. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `DestinationReconciliationTests` to use its existing endpoint, state or callback context.

- `DestinationReconciliationTests.test_known_source_uuid_under_another_date_preserves_receiver` (function/method, line 736): Regression assertion: known source uuid under another date preserves receiver. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `DestinationReconciliationTests` to use its existing endpoint, state or callback context.

- `DestinationReconciliationTests.test_deletion_not_confirmed_is_retry_without_state_loss` (function/method, line 743): Regression assertion: deletion not confirmed is retry without state loss. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `DestinationReconciliationTests` to use its existing endpoint, state or callback context.

- `DestinationReconciliationTests.test_destination_boolean_default_disable_and_strict_validation` (function/method, line 751): Regression assertion: destination boolean default disable and strict validation. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `DestinationReconciliationTests` to use its existing endpoint, state or callback context.

- `DestinationReconciliationTests.test_receiver_only_counters_do_not_inflate_paired_state_cleanup` (function/method, line 764): Regression assertion: receiver only counters do not inflate paired state cleanup. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `DestinationReconciliationTests` to use its existing endpoint, state or callback context.

- `DestinationReconciliationTests.test_all_older_valid_dates_are_candidates_without_a_lower_limit` (function/method, line 778): Regression assertion: all older valid dates are candidates without a lower limit. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `DestinationReconciliationTests` to use its existing endpoint, state or callback context.

- `DestinationReconciliationTests.test_older_receiver_preserved_when_ownership_uuid_pair_is_invalid` (function/method, line 788): Regression assertion: older receiver preserved when ownership uuid pair is invalid. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `DestinationReconciliationTests` to use its existing endpoint, state or callback context.

- `DestinationReconciliationTests.test_older_excluded_or_writable_snapshots_remain_protected` (function/method, line 798): Regression assertion: older excluded or writable snapshots remain protected. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `DestinationReconciliationTests` to use its existing endpoint, state or callback context.

- `DestinationReconciliationTests.test_dry_preview_includes_older_snapshots_but_never_newer_snapshots` (function/method, line 813): Regression assertion: dry preview includes older snapshots but never newer snapshots. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `DestinationReconciliationTests` to use its existing endpoint, state or callback context.

## `tests/test_restore_remote_backup.py`

**Role:** Regression tests. Keeps test fixtures and assertions close to the behavior they verify so regressions can be reproduced without production data.

**Why:** Keeps test fixtures and assertions close to the behavior they verify so regressions can be reproduced without production data.

- `FakeRunner` (class, line 23): Groups FakeRunner regression cases and their isolated fixtures. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed.

- `FakeRunner.__init__` (function/method, line 24): Test support: init; prepares, simulates or formats the isolated data used by these regression cases. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `FakeRunner` to use its existing endpoint, state or callback context.

- `FakeRunner.command` (function/method, line 30): Test support: command; prepares, simulates or formats the isolated data used by these regression cases. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `FakeRunner` to use its existing endpoint, state or callback context.

- `FakeRunner.run` (function/method, line 33): Test support: run; prepares, simulates or formats the isolated data used by these regression cases. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `FakeRunner` to use its existing endpoint, state or callback context.

- `FakeRunner.environment` (function/method, line 41): Test support: environment; prepares, simulates or formats the isolated data used by these regression cases. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `FakeRunner` to use its existing endpoint, state or callback context.

- `FakeEndpoint` (class, line 45): Groups FakeEndpoint regression cases and their isolated fixtures. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed.

- `FakeEndpoint.__init__` (function/method, line 46): Test support: init; prepares, simulates or formats the isolated data used by these regression cases. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `FakeEndpoint` to use its existing endpoint, state or callback context.

- `FakeEndpoint.run_shell` (function/method, line 52): Test support: run shell; prepares, simulates or formats the isolated data used by these regression cases. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `FakeEndpoint` to use its existing endpoint, state or callback context.

- `FakeEndpoint.run_argv` (function/method, line 56): Test support: run argv; prepares, simulates or formats the isolated data used by these regression cases. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `FakeEndpoint` to use its existing endpoint, state or callback context.

- `RemoteBackupRestoreTests` (class, line 61): Groups RemoteBackupRestore regression cases and their isolated fixtures. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed.

- `RemoteBackupRestoreTests.make_config` (function/method, line 62): Test support: make config; prepares, simulates or formats the isolated data used by these regression cases. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `RemoteBackupRestoreTests` to use its existing endpoint, state or callback context.

- `RemoteBackupRestoreTests.plan` (function/method, line 86): Test support: plan; prepares, simulates or formats the isolated data used by these regression cases. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `RemoteBackupRestoreTests` to use its existing endpoint, state or callback context.

- `RemoteBackupRestoreTests.source_meta` (function/method, line 110): Test support: source meta; prepares, simulates or formats the isolated data used by these regression cases. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `RemoteBackupRestoreTests` to use its existing endpoint, state or callback context.

- `RemoteBackupRestoreTests.test_remote_backup_streams_ssh_send_into_local_receive` (function/method, line 129): Regression assertion: remote backup streams ssh send into local receive. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `RemoteBackupRestoreTests` to use its existing endpoint, state or callback context.

- `RemoteBackupRestoreTests.test_remote_backup_streams_ssh_send_into_local_receive.capture` (function/method, line 143): Test support: capture; prepares, simulates or formats the isolated data used by these regression cases. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `RemoteBackupRestoreTests.test_remote_backup_streams_ssh_send_into_local_receive` to use its existing endpoint, state or callback context.

- `RemoteBackupRestoreTests.test_remote_backup_all_uses_remote_incremental_parent_paths` (function/method, line 184): Regression assertion: remote backup all uses remote incremental parent paths. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `RemoteBackupRestoreTests` to use its existing endpoint, state or callback context.

- `RemoteBackupRestoreTests.test_remote_backup_all_uses_remote_incremental_parent_paths.capture` (function/method, line 221): Test support: capture; prepares, simulates or formats the isolated data used by these regression cases. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `RemoteBackupRestoreTests.test_remote_backup_all_uses_remote_incremental_parent_paths` to use its existing endpoint, state or callback context.

- `RemoteBackupRestoreTests.test_remote_backup_mode_ignores_sync_source_mode_and_targets_local_timeshift` (function/method, line 259): Regression assertion: remote backup mode ignores sync source mode and targets local timeshift. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `RemoteBackupRestoreTests` to use its existing endpoint, state or callback context.

- `RemoteBackupRestoreTests.test_pull_restore_indexes_snapshot_and_cache_on_local_timeshift_runner` (function/method, line 280): Regression assertion: pull restore indexes snapshot and cache on local timeshift runner. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `RemoteBackupRestoreTests` to use its existing endpoint, state or callback context.

- `RemoteBackupRestoreTests.test_pull_restore_live_common_proof_probes_local_timeshift_cache_path` (function/method, line 308): Regression assertion: pull restore live common proof probes local timeshift cache path. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `RemoteBackupRestoreTests` to use its existing endpoint, state or callback context.

- `RemoteBackupRestoreTests.test_pull_restore_live_common_proof_probes_local_timeshift_cache_path.CapturingOps` (class, line 317): Groups CapturingOps regression cases and their isolated fixtures. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed.

- `RemoteBackupRestoreTests.test_pull_restore_live_common_proof_probes_local_timeshift_cache_path.CapturingOps.__init__` (function/method, line 318): Test support: init; prepares, simulates or formats the isolated data used by these regression cases. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `RemoteBackupRestoreTests.test_pull_restore_live_common_proof_probes_local_timeshift_cache_path.CapturingOps` to use its existing endpoint, state or callback context.

- `RemoteBackupRestoreTests.test_pull_restore_live_common_proof_probes_local_timeshift_cache_path.CapturingOps.meta` (function/method, line 321): Test support: meta; prepares, simulates or formats the isolated data used by these regression cases. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `RemoteBackupRestoreTests.test_pull_restore_live_common_proof_probes_local_timeshift_cache_path.CapturingOps` to use its existing endpoint, state or callback context.

- `RemoteBackupRestoreTests.test_remote_backup_scan_never_uses_local_timeshift_cache_root` (function/method, line 354): Regression assertion: remote backup scan never uses local timeshift cache root. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `RemoteBackupRestoreTests` to use its existing endpoint, state or callback context.

- `RemoteBackupRestoreTests.test_timeshift_path_probe_uses_source_privilege_prefix` (function/method, line 373): Regression assertion: timeshift path probe uses source privilege prefix. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `RemoteBackupRestoreTests` to use its existing endpoint, state or callback context.

- `RemoteBackupRestoreTests.test_repository_scan_uses_configured_privilege_prefix` (function/method, line 391): Regression assertion: repository scan uses configured privilege prefix. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `RemoteBackupRestoreTests` to use its existing endpoint, state or callback context.

- `RemoteBackupRestoreTests.test_local_physical_scanner_executes_and_preserves_info_json` (function/method, line 413): Regression assertion: local physical scanner executes and preserves info json. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `RemoteBackupRestoreTests` to use its existing endpoint, state or callback context.

- `RemoteBackupRestoreTests.test_remote_backup_scan_reads_entries_and_info_in_one_command` (function/method, line 437): Regression assertion: remote backup scan reads entries and info in one command. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `RemoteBackupRestoreTests` to use its existing endpoint, state or callback context.

- `RemoteBackupRestoreTests.test_privileged_file_reader_executes_and_preserves_content` (function/method, line 456): Regression assertion: privileged file reader executes and preserves content. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `RemoteBackupRestoreTests` to use its existing endpoint, state or callback context.

- `RemoteBackupRestoreTests.test_remote_backup_state_is_read_and_validated_on_backup_endpoint` (function/method, line 471): Regression assertion: remote backup state is read and validated on backup endpoint. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `RemoteBackupRestoreTests` to use its existing endpoint, state or callback context.

- `RemoteBackupRestoreTests.test_restore_mode_ssh_loads_ssh_even_when_sync_source_mode_is_local` (function/method, line 483): Regression assertion: restore mode ssh loads ssh even when sync source mode is local. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `RemoteBackupRestoreTests` to use its existing endpoint, state or callback context.

- `RemoteBackupRestoreTests.test_real_pull_restore_uses_local_process_lock` (function/method, line 494): Regression assertion: real pull restore uses local process lock. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `RemoteBackupRestoreTests` to use its existing endpoint, state or callback context.

- `RemoteBackupRestoreTests.test_real_pull_restore_uses_local_process_lock.FakeLock` (class, line 502): Groups FakeLock regression cases and their isolated fixtures. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed.

- `RemoteBackupRestoreTests.test_real_pull_restore_uses_local_process_lock.FakeLock.__init__` (function/method, line 503): Test support: init; prepares, simulates or formats the isolated data used by these regression cases. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `RemoteBackupRestoreTests.test_real_pull_restore_uses_local_process_lock.FakeLock` to use its existing endpoint, state or callback context.

- `RemoteBackupRestoreTests.test_real_pull_restore_uses_local_process_lock.FakeLock.__enter__` (function/method, line 506): Test support: enter; prepares, simulates or formats the isolated data used by these regression cases. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `RemoteBackupRestoreTests.test_real_pull_restore_uses_local_process_lock.FakeLock` to use its existing endpoint, state or callback context.

- `RemoteBackupRestoreTests.test_real_pull_restore_uses_local_process_lock.FakeLock.__exit__` (function/method, line 510): Test support: exit; prepares, simulates or formats the isolated data used by these regression cases. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `RemoteBackupRestoreTests.test_real_pull_restore_uses_local_process_lock.FakeLock` to use its existing endpoint, state or callback context.

- `RemoteBackupRestoreTests.test_pull_restore_does_not_require_remote_lock_directory` (function/method, line 544): Regression assertion: pull restore does not require remote lock directory. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `RemoteBackupRestoreTests` to use its existing endpoint, state or callback context.

- `RemoteBackupRestoreTests.test_restore_refuses_missing_local_lock_directory` (function/method, line 576): Regression assertion: restore refuses missing local lock directory. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `RemoteBackupRestoreTests` to use its existing endpoint, state or callback context.

- `RemoteBackupRestoreTests.test_restore_cli_uses_config_selected_transport` (function/method, line 599): Regression assertion: restore cli uses config selected transport. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `RemoteBackupRestoreTests` to use its existing endpoint, state or callback context.

## `tests/test_restore_snapshot.py`

**Role:** Regression tests. Keeps test fixtures and assertions close to the behavior they verify so regressions can be reproduced without production data.

**Why:** Keeps test fixtures and assertions close to the behavior they verify so regressions can be reproduced without production data.

- `info` (function/method, line 22): Test support: info; prepares, simulates or formats the isolated data used by these regression cases. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed.

- `FakeSource` (class, line 30): Groups FakeSource regression cases and their isolated fixtures. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed.

- `FakeSource.__init__` (function/method, line 31): Test support: init; prepares, simulates or formats the isolated data used by these regression cases. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `FakeSource` to use its existing endpoint, state or callback context.

- `FakeSource.command` (function/method, line 37): Test support: command; prepares, simulates or formats the isolated data used by these regression cases. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `FakeSource` to use its existing endpoint, state or callback context.

- `FakeSource.run` (function/method, line 40): Test support: run; prepares, simulates or formats the isolated data used by these regression cases. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `FakeSource` to use its existing endpoint, state or callback context.

- `FakeSource.environment` (function/method, line 50): Test support: environment; prepares, simulates or formats the isolated data used by these regression cases. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `FakeSource` to use its existing endpoint, state or callback context.

- `RestoreSnapshotTests` (class, line 54): Groups RestoreSnapshot regression cases and their isolated fixtures. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed.

- `RestoreSnapshotTests.make_config` (function/method, line 55): Test support: make config; prepares, simulates or formats the isolated data used by these regression cases. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `RestoreSnapshotTests` to use its existing endpoint, state or callback context.

- `RestoreSnapshotTests.backup` (function/method, line 85): Test support: backup; prepares, simulates or formats the isolated data used by these regression cases. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `RestoreSnapshotTests` to use its existing endpoint, state or callback context.

- `RestoreSnapshotTests.single_plan` (function/method, line 98): Test support: single plan; prepares, simulates or formats the isolated data used by these regression cases. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `RestoreSnapshotTests` to use its existing endpoint, state or callback context.

- `RestoreSnapshotTests.chain_plan` (function/method, line 109): Test support: chain plan; prepares, simulates or formats the isolated data used by these regression cases. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `RestoreSnapshotTests` to use its existing endpoint, state or callback context.

- `RestoreSnapshotTests.meta_side_effect` (function/method, line 120): Test support: meta side effect; prepares, simulates or formats the isolated data used by these regression cases. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `RestoreSnapshotTests` to use its existing endpoint, state or callback context.

- `RestoreSnapshotTests.run_execution` (function/method, line 138): Test support: run execution; prepares, simulates or formats the isolated data used by these regression cases. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `RestoreSnapshotTests` to use its existing endpoint, state or callback context.

- `RestoreSnapshotTests.run_execution.capture_pipeline` (function/method, line 142): Test support: capture pipeline; prepares, simulates or formats the isolated data used by these regression cases. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `RestoreSnapshotTests.run_execution` to use its existing endpoint, state or callback context.

- `RestoreSnapshotTests.test_single_local_restore_uses_full_receive_then_writable_cow_snapshot` (function/method, line 171): Regression assertion: single local restore uses full receive then writable cow snapshot. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `RestoreSnapshotTests` to use its existing endpoint, state or callback context.

- `RestoreSnapshotTests.test_single_remote_restore_uses_same_flow_over_ssh` (function/method, line 186): Regression assertion: single remote restore uses same flow over ssh. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `RestoreSnapshotTests` to use its existing endpoint, state or callback context.

- `RestoreSnapshotTests.test_restore_cli_requires_exactly_one_selection_and_exposes_no_common_override` (function/method, line 199): Regression assertion: restore cli requires exactly one selection and exposes no common override. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `RestoreSnapshotTests` to use its existing endpoint, state or callback context.

- `RestoreSnapshotTests.test_common_parent_chain_full_seeds_common_then_sends_incrementals` (function/method, line 217): Regression assertion: common parent chain full seeds common then sends incrementals. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `RestoreSnapshotTests` to use its existing endpoint, state or callback context.

- `RestoreSnapshotTests.test_no_common_parent_full_restores_oldest_then_incrementals` (function/method, line 236): Regression assertion: no common parent full restores oldest then incrementals. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `RestoreSnapshotTests` to use its existing endpoint, state or callback context.

- `RestoreSnapshotTests.test_no_common_parent_real_restore_requires_explicit_override` (function/method, line 249): Regression assertion: no common parent real restore requires explicit override. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `RestoreSnapshotTests` to use its existing endpoint, state or callback context.

- `RestoreSnapshotTests.test_all_with_one_backup_still_warns_when_no_common_parent_exists` (function/method, line 270): Regression assertion: all with one backup still warns when no common parent exists. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `RestoreSnapshotTests` to use its existing endpoint, state or callback context.

- `RestoreSnapshotTests.test_restore_retention_confirmation_sentence_is_exact` (function/method, line 289): Regression assertion: restore retention confirmation sentence is exact. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `RestoreSnapshotTests` to use its existing endpoint, state or callback context.

- `RestoreSnapshotTests.test_restore_plan_warns_that_timeshift_retention_can_delete_restored_snapshots` (function/method, line 295): Regression assertion: restore plan warns that timeshift retention can delete restored snapshots. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `RestoreSnapshotTests` to use its existing endpoint, state or callback context.

- `RestoreSnapshotTests.test_real_restore_rejects_missing_retention_risk_sentence_before_streaming` (function/method, line 316): Regression assertion: real restore rejects missing retention risk sentence before streaming. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `RestoreSnapshotTests` to use its existing endpoint, state or callback context.

- `RestoreSnapshotTests.test_dry_run_warns_without_common_parent_and_does_not_stream` (function/method, line 341): Regression assertion: dry run warns without common parent and does not stream. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `RestoreSnapshotTests` to use its existing endpoint, state or callback context.

- `RestoreSnapshotTests.test_build_all_plan_restores_only_snapshots_after_newest_common_parent` (function/method, line 369): Regression assertion: build all plan restores only snapshots after newest common parent. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `RestoreSnapshotTests` to use its existing endpoint, state or callback context.

- `RestoreSnapshotTests.test_build_all_plan_with_retained_cache_full_seeds_exact_common_backup` (function/method, line 414): Destination-only reset keeps cache but still needs a receiver-side full seed. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `RestoreSnapshotTests` to use its existing endpoint, state or callback context.

- `RestoreSnapshotTests.test_same_date_info_identity_fallback_ignores_changed_tags_and_comments` (function/method, line 472): Regression assertion: same date info identity fallback ignores changed tags and comments. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `RestoreSnapshotTests` to use its existing endpoint, state or callback context.

- `RestoreSnapshotTests.test_invalid_state_is_ignored_when_same_date_info_proves_common_parent` (function/method, line 512): Regression assertion: invalid state is ignored when same date info proves common parent. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `RestoreSnapshotTests` to use its existing endpoint, state or callback context.

- `RestoreSnapshotTests.test_older_unreadable_dates_do_not_hide_newest_same_date_common_parent` (function/method, line 554): Old source metadata failures must not overwrite a newer valid overlap. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `RestoreSnapshotTests` to use its existing endpoint, state or callback context.

- `RestoreSnapshotTests.test_build_all_plan_with_newest_common_parent_has_nothing_to_restore` (function/method, line 599): Regression assertion: build all plan with newest common parent has nothing to restore. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `RestoreSnapshotTests` to use its existing endpoint, state or callback context.

- `RestoreSnapshotTests.test_latest_common_parent_uses_state_and_live_endpoint_uuid_identity` (function/method, line 643): Regression assertion: latest common parent uses state and live endpoint uuid identity. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `RestoreSnapshotTests` to use its existing endpoint, state or callback context.

- `RestoreSnapshotTests.test_latest_common_parent_rejects_newer_candidate_when_uuid_and_info_proofs_both_fail` (function/method, line 719): Regression assertion: latest common parent rejects newer candidate when uuid and info proofs both fail. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `RestoreSnapshotTests` to use its existing endpoint, state or callback context.

- `RestoreSnapshotTests.test_latest_common_parent_does_not_fail_on_info_json_provenance_change` (function/method, line 771): Scheduled/retained metadata must not overrule exact Btrfs lineage. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `RestoreSnapshotTests` to use its existing endpoint, state or callback context.

- `RestoreSnapshotTests.test_uuid_proven_common_parent_overrides_repository_info_json_mismatch` (function/method, line 836): Regression assertion: uuid proven common parent overrides repository info json mismatch. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `RestoreSnapshotTests` to use its existing endpoint, state or callback context.

- `RestoreSnapshotTests.test_existing_restore_target_is_never_overwritten` (function/method, line 902): Regression assertion: existing restore target is never overwritten. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `RestoreSnapshotTests` to use its existing endpoint, state or callback context.

- `RestoreSnapshotTests.test_real_timeshift_info_json_without_date_is_accepted` (function/method, line 924): Regression assertion: real timeshift info json without date is accepted. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `RestoreSnapshotTests` to use its existing endpoint, state or callback context.

- `RestoreSnapshotTests.test_real_timeshift_info_json_without_date_is_accepted.meta` (function/method, line 936): Test support: meta; prepares, simulates or formats the isolated data used by these regression cases. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `RestoreSnapshotTests.test_real_timeshift_info_json_without_date_is_accepted` to use its existing endpoint, state or callback context.

- `RestoreSnapshotTests.test_restore_all_discovers_multiple_real_timeshift_info_files_without_date` (function/method, line 951): Regression assertion: restore all discovers multiple real timeshift info files without date. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `RestoreSnapshotTests` to use its existing endpoint, state or callback context.

- `RestoreSnapshotTests.test_restore_all_discovers_multiple_real_timeshift_info_files_without_date.meta` (function/method, line 963): Test support: meta; prepares, simulates or formats the isolated data used by these regression cases. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `RestoreSnapshotTests.test_restore_all_discovers_multiple_real_timeshift_info_files_without_date` to use its existing endpoint, state or callback context.

- `RestoreSnapshotTests.test_common_parent_always_full_seeds_hidden_chain_in_local_and_ssh_target_modes` (function/method, line 980): Regression assertion: common parent always full seeds hidden chain in local and ssh target modes. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `RestoreSnapshotTests` to use its existing endpoint, state or callback context.

- `RestoreSnapshotTests.test_restore_inventory_includes_physical_snapshot_omitted_by_timeshift_list` (function/method, line 1014): Regression assertion: restore inventory includes physical snapshot omitted by timeshift list. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `RestoreSnapshotTests` to use its existing endpoint, state or callback context.

- `RestoreSnapshotTests.test_ssh_target_inventory_keeps_snapshot_and_cache_on_same_remote_runner` (function/method, line 1057): Regression assertion: ssh target inventory keeps snapshot and cache on same remote runner. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `RestoreSnapshotTests` to use its existing endpoint, state or callback context.

- `RestoreSnapshotTests.test_live_common_proof_requires_exact_readonly_cache_parent_chain` (function/method, line 1087): Regression assertion: live common proof requires exact readonly cache parent chain. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `RestoreSnapshotTests` to use its existing endpoint, state or callback context.

- `RestoreSnapshotTests.test_missing_clone_source_retries_only_exact_payload_once_as_full` (function/method, line 1138): Regression assertion: missing clone source retries only exact payload once as full. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `RestoreSnapshotTests` to use its existing endpoint, state or callback context.

- `RestoreSnapshotTests.test_missing_clone_source_retries_only_exact_payload_once_as_full.FakeOps` (class, line 1147): Groups FakeOps regression cases and their isolated fixtures. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed.

- `RestoreSnapshotTests.test_missing_clone_source_retries_only_exact_payload_once_as_full.FakeOps.__init__` (function/method, line 1148): Test support: init; prepares, simulates or formats the isolated data used by these regression cases. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `RestoreSnapshotTests.test_missing_clone_source_retries_only_exact_payload_once_as_full.FakeOps` to use its existing endpoint, state or callback context.

- `RestoreSnapshotTests.test_missing_clone_source_retries_only_exact_payload_once_as_full.FakeOps.meta` (function/method, line 1153): Test support: meta; prepares, simulates or formats the isolated data used by these regression cases. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `RestoreSnapshotTests.test_missing_clone_source_retries_only_exact_payload_once_as_full.FakeOps` to use its existing endpoint, state or callback context.

- `RestoreSnapshotTests.test_missing_clone_source_retries_only_exact_payload_once_as_full.FakeOps.delete` (function/method, line 1176): Test support: delete; prepares, simulates or formats the isolated data used by these regression cases. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `RestoreSnapshotTests.test_missing_clone_source_retries_only_exact_payload_once_as_full.FakeOps` to use its existing endpoint, state or callback context.

- `RestoreSnapshotTests.test_unrelated_incremental_receive_failure_is_not_retried_as_full` (function/method, line 1208): Regression assertion: unrelated incremental receive failure is not retried as full. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `RestoreSnapshotTests` to use its existing endpoint, state or callback context.

- `RestoreSnapshotTests.test_unrelated_incremental_receive_failure_is_not_retried_as_full.FakeOps` (class, line 1216): Groups FakeOps regression cases and their isolated fixtures. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed.

- `RestoreSnapshotTests.test_unrelated_incremental_receive_failure_is_not_retried_as_full.FakeOps.meta` (function/method, line 1219): Test support: meta; prepares, simulates or formats the isolated data used by these regression cases. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `RestoreSnapshotTests.test_unrelated_incremental_receive_failure_is_not_retried_as_full.FakeOps` to use its existing endpoint, state or callback context.

- `RestoreSnapshotTests.test_unrelated_incremental_receive_failure_is_not_retried_as_full.FakeOps.delete` (function/method, line 1229): Test support: delete; prepares, simulates or formats the isolated data used by these regression cases. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `RestoreSnapshotTests.test_unrelated_incremental_receive_failure_is_not_retried_as_full.FakeOps` to use its existing endpoint, state or callback context.

- `RestoreSnapshotTests.test_info_json_os_identity_ignores_snapshot_specific_fields` (function/method, line 1253): Regression assertion: info json os identity ignores snapshot specific fields. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `RestoreSnapshotTests` to use its existing endpoint, state or callback context.

- `RestoreSnapshotTests.test_real_restore_requires_explicit_override_when_info_json_os_identity_is_not_proven` (function/method, line 1269): Regression assertion: real restore requires explicit override when info json os identity is not proven. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `RestoreSnapshotTests` to use its existing endpoint, state or callback context.

- `RestoreSnapshotTests.test_os_identity_override_requires_exact_sentence_before_streaming` (function/method, line 1292): Regression assertion: os identity override requires exact sentence before streaming. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `RestoreSnapshotTests` to use its existing endpoint, state or callback context.

- `RestoreSnapshotTests.test_effective_send_uuid_prefers_received_uuid_for_received_backups` (function/method, line 1323): Regression assertion: effective send uuid prefers received uuid for received backups. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `RestoreSnapshotTests` to use its existing endpoint, state or callback context.

- `RestoreSnapshotTests.test_btrfs_snapshot_operation_builds_writable_and_readonly_commands` (function/method, line 1329): Regression assertion: btrfs snapshot operation builds writable and readonly commands. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `RestoreSnapshotTests` to use its existing endpoint, state or callback context.

## `tests/test_restore_timeshift_layout.py`

**Role:** Regression tests. Keeps test fixtures and assertions close to the behavior they verify so regressions can be reproduced without production data.

**Why:** Keeps test fixtures and assertions close to the behavior they verify so regressions can be reproduced without production data.

- `TimeshiftNativeLayoutTests` (class, line 15): Groups TimeshiftNativeLayout regression cases and their isolated fixtures. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed.

- `TimeshiftNativeLayoutTests.test_home_only_or_custom_payload_restore_is_rejected_before_commands` (function/method, line 16): Regression assertion: home only or custom payload restore is rejected before commands. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `TimeshiftNativeLayoutTests` to use its existing endpoint, state or callback context.

- `TimeshiftNativeLayoutTests.test_misrouted_native_timeshift_date_gets_transport_guidance` (function/method, line 26): Regression assertion: misrouted native timeshift date gets transport guidance. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `TimeshiftNativeLayoutTests` to use its existing endpoint, state or callback context.

- `TimeshiftNativeLayoutTests.test_pull_profile_transport_is_enabled_without_cli_flag` (function/method, line 60): Regression assertion: pull profile transport is enabled without cli flag. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `TimeshiftNativeLayoutTests` to use its existing endpoint, state or callback context.

## `tests/test_restore_topology_regressions.py`

**Role:** Regression tests. Keeps test fixtures and assertions close to the behavior they verify so regressions can be reproduced without production data.

**Why:** Keeps test fixtures and assertions close to the behavior they verify so regressions can be reproduced without production data.

- `_UnusedTimeshiftOps` (class, line 29): Groups _UnusedTimeshiftOps regression cases and their isolated fixtures. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed.

- `_UnusedTimeshiftOps.meta` (function/method, line 30): Test support: meta; prepares, simulates or formats the isolated data used by these regression cases. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `_UnusedTimeshiftOps` to use its existing endpoint, state or callback context.

- `_CapturingEndpoint` (class, line 34): Groups _CapturingEndpoint regression cases and their isolated fixtures. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed.

- `_CapturingEndpoint.__init__` (function/method, line 35): Test support: init; prepares, simulates or formats the isolated data used by these regression cases. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `_CapturingEndpoint` to use its existing endpoint, state or callback context.

- `_CapturingEndpoint.run_shell` (function/method, line 39): Test support: run shell; prepares, simulates or formats the isolated data used by these regression cases. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `_CapturingEndpoint` to use its existing endpoint, state or callback context.

- `RestoreTopologyRegressionTests` (class, line 44): Groups RestoreTopologyRegression regression cases and their isolated fixtures. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed.

- `RestoreTopologyRegressionTests.test_pull_restore_profile_is_refused_for_sync` (function/method, line 45): Regression assertion: pull restore profile is refused for sync. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `RestoreTopologyRegressionTests` to use its existing endpoint, state or callback context.

- `RestoreTopologyRegressionTests.test_remote_roundtrip_uses_one_ssh_timeshift_host_in_both_directions` (function/method, line 50): Regression assertion: remote roundtrip uses one ssh timeshift host in both directions. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `RestoreTopologyRegressionTests` to use its existing endpoint, state or callback context.

- `RestoreTopologyRegressionTests.test_pull_and_push_restore_directions_are_described_separately` (function/method, line 62): Regression assertion: pull and push restore directions are described separately. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `RestoreTopologyRegressionTests` to use its existing endpoint, state or callback context.

- `RestoreTopologyRegressionTests.test_no_overlap_diagnostic_reports_counts_and_newest_dates` (function/method, line 72): Regression assertion: no overlap diagnostic reports counts and newest dates. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `RestoreTopologyRegressionTests` to use its existing endpoint, state or callback context.

- `RestoreTopologyRegressionTests.test_same_date_info_identity_recovers_when_state_and_cache_proof_are_missing` (function/method, line 94): Regression assertion: same date info identity recovers when state and cache proof are missing. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `RestoreTopologyRegressionTests` to use its existing endpoint, state or callback context.

- `RestoreTopologyRegressionTests.test_exact_state_uuid_proof_remains_authoritative` (function/method, line 133): Regression assertion: exact state uuid proof remains authoritative. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `RestoreTopologyRegressionTests` to use its existing endpoint, state or callback context.

- `RestoreTopologyRegressionTests.test_os_identity_matching_ignores_distro_text` (function/method, line 179): Regression assertion: os identity matching ignores distro text. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `RestoreTopologyRegressionTests` to use its existing endpoint, state or callback context.

- `RestoreTopologyRegressionTests.test_privileged_physical_scanner_prefixes_individual_read_only_commands` (function/method, line 193): Regression assertion: privileged physical scanner prefixes individual read only commands. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `RestoreTopologyRegressionTests` to use its existing endpoint, state or callback context.

## `tests/test_restricted_snapshot_listing.py`

**Role:** Regression tests. Restricted sudo discovery and truthful metadata fallbacks for service accounts.

**Why:** Keeps test fixtures and assertions close to the behavior they verify so regressions can be reproduced without production data.

- `_row` (function/method, line 23): Build a two-payload observed date with exact source/received stream identities. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed.

- `RestrictedSnapshotListingTests` (class, line 33): Check the user's Btrfs/Timeshift-only sudo model without requiring a root login. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed.

- `RestrictedSnapshotListingTests.test_timeshift_is_primary_only_for_originals` (function/method, line 36): Current Timeshift tags replace source observations while own cache/target tags stay independent. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `RestrictedSnapshotListingTests` to use its existing endpoint, state or callback context.

- `RestrictedSnapshotListingTests.test_source_metadata_reads_skip_only_compatible_timeshift_names` (function/method, line 49): Avoid rereading known source JSON, but retain ordinary reads for omitted dates or a mismatched root. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `RestrictedSnapshotListingTests` to use its existing endpoint, state or callback context.

- `RestrictedSnapshotListingTests.test_failed_ordinary_scan_still_skips_known_source_json` (function/method, line 60): A Btrfs-only physical inventory does not trigger redundant reads of Timeshift-supplied JSON. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `RestrictedSnapshotListingTests` to use its existing endpoint, state or callback context.

- `RestrictedSnapshotListingTests.test_ordinary_json_fallback_reads_only_unlisted_dates` (function/method, line 68): Read omitted-date metadata as the login user without opening the known date's file. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `RestrictedSnapshotListingTests` to use its existing endpoint, state or callback context.

- `RestrictedSnapshotListingTests.test_skipping_source_json_preserves_restore_scanner_default` (function/method, line 87): Listing can skip file contents while restore's default still reads the original JSON and entries. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `RestrictedSnapshotListingTests` to use its existing endpoint, state or callback context.

- `RestrictedSnapshotListingTests._collect` (function/method, line 101): Isolate transport reads while retaining the real merge, proof and table ordering. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `RestrictedSnapshotListingTests` to use its existing endpoint, state or callback context.

- `RestrictedSnapshotListingTests.test_default_order_and_timeshift_metadata_survive_denied_json` (function/method, line 111): Regression assertion: default order and timeshift metadata survive denied json. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `RestrictedSnapshotListingTests` to use its existing endpoint, state or callback context.

- `RestrictedSnapshotListingTests.test_timeshift_failure_keeps_physical_rows_and_other_sides` (function/method, line 126): Regression assertion: timeshift failure keeps physical rows and other sides. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `RestrictedSnapshotListingTests` to use its existing endpoint, state or callback context.

- `RestrictedSnapshotListingTests.test_wrong_timeshift_filesystem_cannot_supply_tags` (function/method, line 136): Regression assertion: wrong timeshift filesystem cannot supply tags. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `RestrictedSnapshotListingTests` to use its existing endpoint, state or callback context.

- `RestrictedSnapshotListingTests.test_expired_original_cache_uses_verified_target_metadata` (function/method, line 144): Regression assertion: expired original cache uses verified target metadata. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `RestrictedSnapshotListingTests` to use its existing endpoint, state or callback context.

- `RestrictedSnapshotListingTests.test_mismatch_missing_or_writable_sibling_blocks_metadata_borrowing` (function/method, line 153): Regression assertion: mismatch missing or writable sibling blocks metadata borrowing. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `RestrictedSnapshotListingTests` to use its existing endpoint, state or callback context.

- `RestrictedSnapshotListingTests.test_btrfs_discovery_queries_nested_date_containers_with_only_approved_commands` (function/method, line 168): Regression assertion: btrfs discovery queries nested date containers with only approved commands. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `RestrictedSnapshotListingTests` to use its existing endpoint, state or callback context.

- `RestrictedSnapshotListingTests.test_btrfs_discovery_queries_nested_date_containers_with_only_approved_commands.batches` (function/method, line 171): Simulate root-only enumeration and second-level readonly payloads. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `RestrictedSnapshotListingTests.test_btrfs_discovery_queries_nested_date_containers_with_only_approved_commands` to use its existing endpoint, state or callback context.

- `RestrictedSnapshotListingTests.test_denied_ls_does_not_prevent_complete_btrfs_inventory` (function/method, line 201): Regression assertion: denied ls does not prevent complete btrfs inventory. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `RestrictedSnapshotListingTests` to use its existing endpoint, state or callback context.

- `RestrictedSnapshotListingTests.test_failed_date_query_retains_other_dates_and_reports_partial_inventory` (function/method, line 215): Regression assertion: failed date query retains other dates and reports partial inventory. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `RestrictedSnapshotListingTests` to use its existing endpoint, state or callback context.

- `RestrictedSnapshotListingTests.test_failed_date_query_retains_other_dates_and_reports_partial_inventory.batches` (function/method, line 217): Simulate one vanished date without losing a different successful date. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `RestrictedSnapshotListingTests.test_failed_date_query_retains_other_dates_and_reports_partial_inventory` to use its existing endpoint, state or callback context.

- `RestrictedSnapshotListingTests.test_df_denial_falls_back_to_sudo_btrfs_usage` (function/method, line 234): Regression assertion: df denial falls back to sudo btrfs usage. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `RestrictedSnapshotListingTests` to use its existing endpoint, state or callback context.

- `RestrictedSnapshotListingTests.test_json_reads_are_unprivileged_and_refuse_symlinks` (function/method, line 248): Regression assertion: json reads are unprivileged and refuse symlinks. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `RestrictedSnapshotListingTests` to use its existing endpoint, state or callback context.

- `RestrictedSnapshotListingTests.test_unconfirmed_timeshift_dates_are_visible_and_not_counted_as_verified` (function/method, line 265): Regression assertion: unconfirmed timeshift dates are visible and not counted as verified. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `RestrictedSnapshotListingTests` to use its existing endpoint, state or callback context.

## `tests/test_retention_cleanup_accounting.py`

**Role:** Regression tests. Verify each retention side is counted without changing deletion safety.

**Why:** Keeps test fixtures and assertions close to the behavior they verify so regressions can be reproduced without production data.

- `RetentionCleanupAccountingTests` (class, line 13): Groups RetentionCleanupAccounting regression cases and their isolated fixtures. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed.

- `RetentionCleanupAccountingTests._execute` (function/method, line 14): Reuse existing fixtures and mocked deletion endpoints for one date. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `RetentionCleanupAccountingTests` to use its existing endpoint, state or callback context.

- `RetentionCleanupAccountingTests.test_two_payload_subvolumes_count_as_one_snapshot_date_per_side` (function/method, line 40): Regression assertion: two payload subvolumes count as one snapshot date per side. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `RetentionCleanupAccountingTests` to use its existing endpoint, state or callback context.

- `RetentionCleanupAccountingTests.test_cache_failure_preserves_destination_success_and_state_for_retry` (function/method, line 48): Regression assertion: cache failure preserves destination success and state for retry. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `RetentionCleanupAccountingTests` to use its existing endpoint, state or callback context.

- `RetentionCleanupAccountingTests.test_destination_failure_does_not_attempt_cache_cleanup` (function/method, line 60): Regression assertion: destination failure does not attempt cache cleanup. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `RetentionCleanupAccountingTests` to use its existing endpoint, state or callback context.

- `RetentionCleanupAccountingTests.test_disabled_cache_is_not_counted_or_deleted` (function/method, line 67): Regression assertion: disabled cache is not counted or deleted. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `RetentionCleanupAccountingTests` to use its existing endpoint, state or callback context.

- `RetentionCleanupAccountingTests.test_direct_timeshift_send_is_not_counted_as_a_cache_snapshot` (function/method, line 76): Regression assertion: direct timeshift send is not counted as a cache snapshot. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `RetentionCleanupAccountingTests` to use its existing endpoint, state or callback context.

- `RetentionCleanupAccountingTests.test_blocked_source_authorization_keeps_both_sides_untouched` (function/method, line 82): Regression assertion: blocked source authorization keeps both sides untouched. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `RetentionCleanupAccountingTests` to use its existing endpoint, state or callback context.

- `RetentionCleanupAccountingTests.test_prune_returns_side_counts_when_cache_failure_prevents_state_removal` (function/method, line 102): Regression assertion: prune returns side counts when cache failure prevents state removal. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `RetentionCleanupAccountingTests` to use its existing endpoint, state or callback context.

- `RetentionCleanupAccountingTests.test_dry_run_uses_candidates_and_never_claims_real_deletion` (function/method, line 122): Regression assertion: dry run uses candidates and never claims real deletion. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `RetentionCleanupAccountingTests` to use its existing endpoint, state or callback context.

- `RetentionCleanupAccountingTests.test_missing_result_labels_both_sides_unknown_instead_of_zero` (function/method, line 140): Regression assertion: missing result labels both sides unknown instead of zero. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `RetentionCleanupAccountingTests` to use its existing endpoint, state or callback context.

- `RetentionCleanupAccountingTests.test_not_requested_still_has_both_side_summaries` (function/method, line 145): Regression assertion: not requested still has both side summaries. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `RetentionCleanupAccountingTests` to use its existing endpoint, state or callback context.

- `RetentionCleanupAccountingTests.test_original_timeshift_cleanup_is_labeled_separately_from_cache` (function/method, line 151): Regression assertion: original timeshift cleanup is labeled separately from cache. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `RetentionCleanupAccountingTests` to use its existing endpoint, state or callback context.

- `RetentionCleanupAccountingTests.test_source_app_success_is_counted_before_later_destination_failure` (function/method, line 157): Regression assertion: source app success is counted before later destination failure. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `RetentionCleanupAccountingTests` to use its existing endpoint, state or callback context.

## `tests/test_real_timeshift_regressions.py`

**Role:** Regression tests for defects found while testing against real Timeshift 24.01.1 on a virtual Ubuntu-on-Btrfs system reached over SSH.

**Why:** Pins the fixes for child processes reading the app's stdin, SIGTERM leaving orphaned transfers, and snapshots silently skipped after source clock skew, without needing the lab.

- `ChildStdinTests` (class, line 24): Children never consume the app's stdin.

- `ChildStdinTests.test_run_local_gives_children_devnull_stdin` (function/method, line 27): `run_local` passes `/dev/null` as stdin.

- `ChildStdinTests.test_explicit_input_is_still_delivered` (function/method, line 33): Explicit `input_text` still reaches the child.

- `ChildStdinTests.test_pipeline_sender_gets_devnull_stdin` (function/method, line 37): The pipeline's sending process gets `/dev/null` as stdin.

- `TerminationSignalTests` (class, line 43): SIGTERM/SIGHUP run the same cleanup as Ctrl+C.

- `TerminationSignalTests.test_main_maps_termination_to_signal_exit_code_and_restores_handlers` (function/method, line 46): A real SIGTERM during a command returns 143 and restores the previous handler.

- `TerminationSignalTests.test_main_maps_termination_to_signal_exit_code_and_restores_handlers.fake_command` (function/method, line 49): Command that signals its own process.

- `TerminationSignalTests.test_sigterm_during_quiet_pipeline_stops_every_child` (function/method, line 61): A real SIGTERM during a silent three-process pipeline terminates and reaps every child.

- `TerminationSignalTests.test_sigterm_during_quiet_pipeline_stops_every_child.tracking_popen` (function/method, line 66): Record child PIDs while delegating to the real `Popen`.

- `_snapshot` (function/method, line 88): Build a two-payload source snapshot with creation-order IDs.

- `_synced` (function/method, line 97): Build a state document with the given dates fully synced.

- `ClockSkewTests` (class, line 101): Groups clock-skew detection regressions.

- `ClockSkewTests.test_creation_order_inversion_is_reported` (function/method, line 106): A never-backed-up date created after a later-named backup is reported; a genuinely old one is not.

- `ClockSkewTests.test_normal_clock_reports_nothing` (function/method, line 119): With a correct clock nothing is reported.

- `ClockSkewTests.test_summary_flags_unbacked_snapshots` (function/method, line 129): The sync summary lists the NOT backed up count.

## `tests/test_review_regressions.py`

**Role:** Regression tests for defects found in the 0.2.12 full code review. Each test reproduces a failure of 0.2.11 that was also reproduced end to end on a real loopback Btrfs filesystem.

**Why:** Keeps the review findings fixed: Timeshift list parsing, protected-ancestor deletion, root/overlap configuration safety, received-payload proof, nested local indexes, restore commit races, durable state writes and lock-handle cleanup.

- `TIMESHIFT_GRID` (module constant): Timeshift-style padded `--list` output with descriptions that start with tag letters.

- `TimeshiftListParsingTests` (class, line 43): Groups list-parsing regressions. **Why:** A description such as `DB migration` must never become tags.

- `TimeshiftListParsingTests.parse` (function/method, line 46): Parse text into a name → (tags, comment) map.

- `TimeshiftListParsingTests.test_header_columns_keep_description_words_out_of_tags` (function/method, line 49): Header column offsets keep `DB migration` and `MOB hour notes` as descriptions.

- `TimeshiftListParsingTests.test_headerless_rows_accept_only_single_letter_runs_or_one_compact_token` (function/method, line 56): Header-less rows accept `O B D`, `DWM` and `H`, but not a later multi-letter word.

- `TimeshiftListParsingTests.test_misparsed_tags_no_longer_take_a_daily_retention_slot` (function/method, line 70): With `daily = 2` both real dailies are kept.

- `ProtectedAncestorDeletionTests` (class, line 91): Groups protected-root deletion regressions.

- `ProtectedAncestorDeletionTests.test_ancestor_of_protected_root_is_refused_without_running_commands` (function/method, line 94): An ancestor of a protected root is refused before any Btrfs or shell command.

- `ProtectedAncestorDeletionTests.test_equal_and_descendant_paths_remain_refused` (function/method, line 104): Existing refusals are unchanged.

- `ConfigRootSafetyTests` (class, line 113): Groups configuration root-safety regressions.

- `ConfigRootSafetyTests.load` (function/method, line 116): Write and load one minimal TOML configuration.

- `ConfigRootSafetyTests.assert_rejected` (function/method, line 127): Assert a ConfigError containing a fragment.

- `ConfigRootSafetyTests.test_relative_roots_are_rejected` (function/method, line 132): Relative snapshot, cache and target roots are rejected.

- `ConfigRootSafetyTests.test_cache_root_must_not_contain_snapshot_root` (function/method, line 137): Cache root may be neither inside nor above the snapshot root.

- `ConfigRootSafetyTests.test_local_target_root_must_not_overlap_source_storage` (function/method, line 141): Local-mode target root may not overlap source storage.

- `ConfigRootSafetyTests.test_ssh_source_paths_live_on_another_machine_and_may_match_lexically` (function/method, line 146): SSH-mode remote paths are not compared with local paths.

- `ConfigRootSafetyTests.test_booleans_are_not_accepted_as_integers` (function/method, line 150): `true` is not accepted for integer settings.

- `ConfigRootSafetyTests.test_all_shipped_profiles_still_load` (function/method, line 154): All eight bundled profiles still load.

- `ReceivedPayloadVerificationTests` (class, line 161): Groups received-payload proof regressions.

- `ReceivedPayloadVerificationTests.test_missing_writable_or_mismatched_receives_are_rejected` (function/method, line 164): Missing, writable, UUID-less and wrong-stream receives are rejected.

- `ReceivedPayloadVerificationTests.test_complete_receive_is_accepted` (function/method, line 176): A read-only receive with the matching Received UUID is accepted. **0.2.20:** no longer accepts a missing send side.

- `ReceivedPayloadVerificationTests.test_unreadable_send_side_is_never_verified` (function/method, line 181): An unreadable send side or one without UUID is "not verified" (fails on 0.2.19).

- `NestedLocalIndexTests` (class, line 190): Groups nested local index regressions.

- `NestedLocalIndexTests.test_payloads_below_date_containers_are_indexed_with_flags` (function/method, line 193): Payloads below date subvolumes are indexed with read-only flag and Received UUID.

- `NestedLocalIndexTests.test_payloads_below_date_containers_are_indexed_with_flags.run_argv` (function/method, line 199): Fake `btrfs subvolume list` responses shaped like real btrfs-progs output.

- `RestoreCommitRaceTests` (class, line 226): Reuses the restore harness helpers without re-collecting its tests.

- `RestoreCommitRaceTests.run_commit` (function/method, line 235): Run one patched single-snapshot restore; the target can appear only after receive.

- `RestoreCommitRaceTests.test_target_appearing_before_commit_is_refused_without_moving` (function/method, line 269): A target appearing after planning is refused; nothing is moved or committed.

- `RestoreCommitRaceTests.test_normal_commit_uses_no_target_directory_move` (function/method, line 276): A normal commit renames with `mv -T`.

- `DurabilityAndLockTests` (class, line 283): Groups durability and lock regressions.

- `DurabilityAndLockTests.test_save_state_fsyncs_file_and_directory` (function/method, line 284): State writes fsync file and directory.

- `DurabilityAndLockTests.test_failed_lock_acquisition_closes_its_file_handle` (function/method, line 292): A failed lock acquisition leaves no open handle.

## `tests/test_run_report_regressions.py`

**Role:** Regression tests for 0.2.23, from a real run that ended "completed with warnings" with 26 held-back items.

**Why:** Keeps three of the four fixes in place: withdrawn tracked-date warnings, complete notification-failure reporting and short `.log` command output, plus the default mail attachment cap. The app-snapshot fix moved to `tests/test_app_snapshot_count.py` in 0.2.24.

- `TrackedWarningWithdrawnTests` (class, line 38): A "now tracked" warning and a same-run deletion of that date.

- `TrackedWarningWithdrawnTests.setUp` (function/method, line 39): Reset held-back items.

- `TrackedWarningWithdrawnTests._prune_tracked` (function/method, line 42): Run `prune` on one cache-only tracked date whose cache deletion succeeds or fails.

- `TrackedWarningWithdrawnTests.test_warning_is_withdrawn_when_the_date_is_pruned_in_the_same_run` (function/method, line 57): Regression assertion: no held-back item remains after the date is pruned.

- `TrackedWarningWithdrawnTests.test_warning_stays_when_the_date_could_not_be_pruned` (function/method, line 61): Regression assertion: the warning stays, next to the retry item, when deletion fails.

- `NotificationFailureReportTests` (class, line 68): Failed mail reporting through `_with_logging` with real run logs.

- `NotificationFailureReportTests.setUp` (function/method, line 69): Template config with mail on and a temporary `log_dir`.

- `NotificationFailureReportTests.tearDown` (function/method, line 81): Remove the temporary log directory.

- `NotificationFailureReportTests._run` (function/method, line 84): Run `_with_logging` with a mail transport that refuses the message; return exit code, terminal output and the run's files.

- `NotificationFailureReportTests._run.refuse` (function/method, line 85): Raise like a refused mail message.

- `NotificationFailureReportTests.test_failed_mail_joins_the_block_when_the_run_already_has_warnings` (function/method, line 93): Regression assertion: with exit 4 already set, the block lists 2 items in the terminal, `.log` and `.succes`; the failure is once in `.err`, once on the terminal and also in `.log`.

- `NotificationFailureReportTests.test_failed_mail_joins_the_block_when_the_run_already_has_warnings.work` (function/method, line 94): Hold back one retention item.

- `NotificationFailureReportTests.test_failed_mail_turns_a_clean_run_into_warnings` (function/method, line 106): Regression assertion: a clean run with failed mail ends with exit 4 and one item.

- `_b64` (function/method, line 112): Base64-encode a text.

- `LogCompactionTests` (class, line 116): `compact_command_output` and its use in `RunLogger.completed`.

- `LogCompactionTests.test_long_subvolume_list_becomes_a_count` (function/method, line 119): Regression assertion: 300 listing lines become one count line between the kept markers.

- `LogCompactionTests.test_short_listing_and_other_lines_are_kept` (function/method, line 124): Regression assertion: two listing lines and other output are unchanged.

- `LogCompactionTests.test_long_base64_probe_field_becomes_its_size` (function/method, line 128): Regression assertion: a whole-filesystem probe field becomes its byte and line count.

- `LogCompactionTests.test_subvolume_show_payload_and_non_base64_text_are_kept` (function/method, line 134): Regression assertion: a `subvolume show` payload and long plain text are kept.

- `LogCompactionTests.test_run_logger_writes_the_compact_form_to_log` (function/method, line 140): Regression assertion: `.log` holds the count line, not the listing.

- `AttachmentCapDefaultTests` (class, line 150): The 5000000-byte default attachment cap.

- `AttachmentCapDefaultTests.test_default_cap_is_five_million_bytes` (function/method, line 151): Regression assertion: `MailConfig` and the template default to 5000000.

- `AttachmentCapDefaultTests.test_a_larger_file_is_left_out_and_named` (function/method, line 155): Regression assertion: a file one byte over the cap is left out and named; a small one is attached.

## `tests/test_runtime_safety.py`

**Role:** Regression tests. Keeps test fixtures and assertions close to the behavior they verify so regressions can be reproduced without production data.

**Why:** Keeps test fixtures and assertions close to the behavior they verify so regressions can be reproduced without production data.

- `PreflightParserTests` (class, line 18): Groups PreflightParser regression cases and their isolated fixtures. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed.

- `PreflightParserTests.test_shared_parser_handles_ok_failure_and_detail` (function/method, line 19): Regression assertion: shared parser handles ok failure and detail. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `PreflightParserTests` to use its existing endpoint, state or callback context.

- `PreflightParserTests.test_source_path_checks_executes_parser_after_lock_stage` (function/method, line 32): Regression assertion: source path checks executes parser after lock stage. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `PreflightParserTests` to use its existing endpoint, state or callback context.

- `StaticRuntimeSymbolTests` (class, line 56): Groups StaticRuntimeSymbol regression cases and their isolated fixtures. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed.

- `StaticRuntimeSymbolTests.test_no_package_function_references_an_undefined_module_global` (function/method, line 57): Regression assertion: no package function references an undefined module global. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `StaticRuntimeSymbolTests` to use its existing endpoint, state or callback context.

- `StaticRuntimeSymbolTests.test_no_package_function_references_an_undefined_module_global.walk` (function/method, line 77): Test support: walk; prepares, simulates or formats the isolated data used by these regression cases. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `StaticRuntimeSymbolTests.test_no_package_function_references_an_undefined_module_global` to use its existing endpoint, state or callback context.

- `LocalPathSafetyTests` (class, line 89): Groups LocalPathSafety regression cases and their isolated fixtures. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed.

- `LocalPathSafetyTests.test_source_normalization_preserves_disabled_empty_path` (function/method, line 90): Regression assertion: source normalization preserves disabled empty path. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `LocalPathSafetyTests` to use its existing endpoint, state or callback context.

- `LocalPathSafetyTests.test_local_containment_resolves_symlinks` (function/method, line 95): Regression assertion: local containment resolves symlinks. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `LocalPathSafetyTests` to use its existing endpoint, state or callback context.

- `LocalPathSafetyTests.test_unmatched_btrfs_list_path_is_not_guessed_below_root` (function/method, line 106): Regression assertion: unmatched btrfs list path is not guessed below root. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `LocalPathSafetyTests` to use its existing endpoint, state or callback context.

- `SharedTreeSafetyTests` (class, line 111): Groups SharedTreeSafety regression cases and their isolated fixtures. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed.

- `SharedTreeSafetyTests.setUp` (function/method, line 112): Test support: setUp; prepares, simulates or formats the isolated data used by these regression cases. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `SharedTreeSafetyTests` to use its existing endpoint, state or callback context.

- `SharedTreeSafetyTests.test_dry_run_refuses_nonempty_ordinary_root` (function/method, line 115): Regression assertion: dry run refuses nonempty ordinary root. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `SharedTreeSafetyTests` to use its existing endpoint, state or callback context.

- `SharedTreeSafetyTests.test_destination_cleanup_refuses_unexpected_nested_subvolume` (function/method, line 130): Regression assertion: destination cleanup refuses unexpected nested subvolume. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `SharedTreeSafetyTests` to use its existing endpoint, state or callback context.

## `tests/test_shared_workflows.py`

**Role:** Regression tests. Keeps test fixtures and assertions close to the behavior they verify so regressions can be reproduced without production data.

**Why:** Keeps test fixtures and assertions close to the behavior they verify so regressions can be reproduced without production data.

- `snapshot` (function/method, line 22): Test support: snapshot; prepares, simulates or formats the isolated data used by these regression cases. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed.

- `SharedWorkflowTests` (class, line 34): Groups SharedWorkflow regression cases and their isolated fixtures. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed.

- `SharedWorkflowTests.source_snapshots` (function/method, line 35): Test support: source snapshots; prepares, simulates or formats the isolated data used by these regression cases. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `SharedWorkflowTests` to use its existing endpoint, state or callback context.

- `SharedWorkflowTests.test_sync_planner_is_pure_and_orders_oldest_to_newest` (function/method, line 38): Regression assertion: sync planner is pure and orders oldest to newest. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `SharedWorkflowTests` to use its existing endpoint, state or callback context.

- `SharedWorkflowTests.test_planner_and_executor_compose_in_the_same_order` (function/method, line 62): Regression assertion: planner and executor compose in the same order. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `SharedWorkflowTests` to use its existing endpoint, state or callback context.

- `SharedWorkflowTests.test_planner_and_executor_compose_in_the_same_order.handle` (function/method, line 66): Test support: handle; prepares, simulates or formats the isolated data used by these regression cases. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `SharedWorkflowTests.test_planner_and_executor_compose_in_the_same_order` to use its existing endpoint, state or callback context.

- `SharedWorkflowTests.test_prune_plan_preserves_destination_cache_state_order` (function/method, line 75): Regression assertion: prune plan preserves destination cache state order. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `SharedWorkflowTests` to use its existing endpoint, state or callback context.

- `SharedWorkflowTests.test_recovery_plan_uses_cache_destination_state_order` (function/method, line 82): Regression assertion: recovery plan uses cache destination state order. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `SharedWorkflowTests` to use its existing endpoint, state or callback context.

- `SharedWorkflowTests.test_all_cleanup_workflows_use_one_tree_delete_implementation` (function/method, line 89): Regression assertion: all cleanup workflows use one tree delete implementation. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `SharedWorkflowTests` to use its existing endpoint, state or callback context.

- `SharedWorkflowTests.test_cache_operation_uses_one_btrfs_facade_and_exact_target` (function/method, line 94): Regression assertion: cache operation uses one btrfs facade and exact target. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `SharedWorkflowTests` to use its existing endpoint, state or callback context.

- `SharedWorkflowTests.test_cache_operation_uses_one_btrfs_facade_and_exact_target.run_shell` (function/method, line 117): Test support: run shell; prepares, simulates or formats the isolated data used by these regression cases. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `SharedWorkflowTests.test_cache_operation_uses_one_btrfs_facade_and_exact_target` to use its existing endpoint, state or callback context.

- `SharedWorkflowTests.test_tree_discovery_uses_one_bulk_child_listing` (function/method, line 135): Regression assertion: tree discovery uses one bulk child listing. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `SharedWorkflowTests` to use its existing endpoint, state or callback context.

- `SharedWorkflowTests.test_operation_modules_have_single_authoritative_definitions` (function/method, line 148): Regression assertion: operation modules have single authoritative definitions. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `SharedWorkflowTests` to use its existing endpoint, state or callback context.

## `tests/test_snapshot_info_json.py`

**Role:** Regression tests. Keeps test fixtures and assertions close to the behavior they verify so regressions can be reproduced without production data.

**Why:** Keeps test fixtures and assertions close to the behavior they verify so regressions can be reproduced without production data.

- `inventory_with_info` (function/method, line 18): Test support: inventory with info; prepares, simulates or formats the isolated data used by these regression cases. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed.

- `InfoJsonFrameTests` (class, line 27): Groups InfoJsonFrame regression cases and their isolated fixtures. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed.

- `InfoJsonFrameTests.test_parser_preserves_content_with_final_newline` (function/method, line 28): Regression assertion: parser preserves content with final newline. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `InfoJsonFrameTests` to use its existing endpoint, state or callback context.

- `InfoJsonFrameTests.test_local_reader_loads_only_timeshift_date_directories` (function/method, line 39): Regression assertion: local reader loads only timeshift date directories. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `InfoJsonFrameTests` to use its existing endpoint, state or callback context.

- `InfoJsonFrameTests.test_parser_preserves_content_without_final_newline` (function/method, line 52): Regression assertion: parser preserves content without final newline. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `InfoJsonFrameTests` to use its existing endpoint, state or callback context.

- `DestinationInfoJsonTests` (class, line 64): Groups DestinationInfoJson regression cases and their isolated fixtures. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed.

- `DestinationInfoJsonTests.make_config` (function/method, line 65): Test support: make config; prepares, simulates or formats the isolated data used by these regression cases. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `DestinationInfoJsonTests` to use its existing endpoint, state or callback context.

- `DestinationInfoJsonTests.test_single_subvolume_snapshot_writes_shared_info_json` (function/method, line 71): Regression assertion: single subvolume snapshot writes shared info json. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `DestinationInfoJsonTests` to use its existing endpoint, state or callback context.

- `DestinationInfoJsonTests.test_home_only_snapshot_writes_shared_info_json` (function/method, line 85): Regression assertion: home only snapshot writes shared info json. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `DestinationInfoJsonTests` to use its existing endpoint, state or callback context.

- `DestinationInfoJsonTests.test_paired_snapshot_is_complete_only_after_both_subvolumes_exist` (function/method, line 93): Regression assertion: paired snapshot is complete only after both subvolumes exist. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `DestinationInfoJsonTests` to use its existing endpoint, state or callback context.

- `DestinationInfoJsonTests.test_existing_file_is_updated_and_then_idempotent` (function/method, line 118): Regression assertion: existing file is updated and then idempotent. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `DestinationInfoJsonTests` to use its existing endpoint, state or callback context.

- `DestinationInfoJsonTests.test_missing_source_metadata_is_a_hard_error` (function/method, line 128): Regression assertion: missing source metadata is a hard error. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `DestinationInfoJsonTests` to use its existing endpoint, state or callback context.

- `DestinationInfoJsonTests.test_missing_metadata_error_names_remote_user_uid_and_fstab_fix` (function/method, line 138): Regression assertion: missing metadata error names remote user uid and fstab fix. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `DestinationInfoJsonTests` to use its existing endpoint, state or callback context.

- `DestinationInfoJsonTests.test_symlink_destination_is_refused` (function/method, line 155): Regression assertion: symlink destination is refused. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `DestinationInfoJsonTests` to use its existing endpoint, state or callback context.

- `DestinationInfoJsonTests.test_prune_preserves_info_json_when_unknown_content_remains` (function/method, line 168): Regression assertion: prune preserves info json when unknown content remains. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `DestinationInfoJsonTests` to use its existing endpoint, state or callback context.

- `DestinationInfoJsonTests.test_prune_deletes_date_subvolume_after_children_and_info_json_disappears_with_it` (function/method, line 183): Regression assertion: prune deletes date subvolume after children and info json disappears with it. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `DestinationInfoJsonTests` to use its existing endpoint, state or callback context.

- `DestinationInfoJsonTests.test_prune_refuses_ordinary_date_folder` (function/method, line 205): Regression assertion: prune refuses ordinary date folder. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `DestinationInfoJsonTests` to use its existing endpoint, state or callback context.

## `tests/test_snapshot_listing.py`

**Role:** Regression tests. Non-root inventory tests with physical local fixtures and simulated Btrfs/SSH.

**Why:** Keeps test fixtures and assertions close to the behavior they verify so regressions can be reproduced without production data.

- `_record` (function/method, line 29): Create a discovered physical date with native Timeshift metadata. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed.

- `SnapshotListingTests` (class, line 35): Verify truthful reports and transport/privilege boundaries across every profile. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed.

- `SnapshotListingTests._section` (function/method, line 38): Reuse the shared config fixture and isolate only external discovery/probes. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `SnapshotListingTests` to use its existing endpoint, state or callback context.

- `SnapshotListingTests.test_named_tags_do_not_invent_ondemand_or_boot` (function/method, line 47): Regression assertion: named tags do not invent ondemand or boot. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `SnapshotListingTests` to use its existing endpoint, state or callback context.

- `SnapshotListingTests.test_compact_tags_and_unknown_metadata` (function/method, line 51): Regression assertion: compact tags and unknown metadata. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `SnapshotListingTests` to use its existing endpoint, state or callback context.

- `SnapshotListingTests.test_remote_comments_cannot_inject_terminal_controls` (function/method, line 59): Regression assertion: remote comments cannot inject terminal controls. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `SnapshotListingTests` to use its existing endpoint, state or callback context.

- `SnapshotListingTests.test_pair_counts_once_and_readonly_is_visible` (function/method, line 66): Regression assertion: pair counts once and readonly is visible. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `SnapshotListingTests` to use its existing endpoint, state or callback context.

- `SnapshotListingTests.test_incomplete_and_unverified_dates_stay_visible` (function/method, line 80): Regression assertion: incomplete and unverified dates stay visible. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `SnapshotListingTests` to use its existing endpoint, state or callback context.

- `SnapshotListingTests.test_permission_denied_is_visible_without_fallback` (function/method, line 90): Regression assertion: permission denied is visible without fallback. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `SnapshotListingTests` to use its existing endpoint, state or callback context.

- `SnapshotListingTests.test_symlink_date_and_payload_not_probed` (function/method, line 96): Regression assertion: symlink date and payload not probed. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `SnapshotListingTests` to use its existing endpoint, state or callback context.

- `SnapshotListingTests.test_cache_own_metadata_precedes_live_source_fallback` (function/method, line 108): Regression assertion: cache own metadata precedes live source fallback. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `SnapshotListingTests` to use its existing endpoint, state or callback context.

- `SnapshotListingTests.test_disabled_cache_reports_source_filesystem` (function/method, line 119): Regression assertion: disabled cache reports source filesystem. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `SnapshotListingTests` to use its existing endpoint, state or callback context.

- `SnapshotListingTests.test_empty_repository_is_distinct_from_unavailable` (function/method, line 127): Regression assertion: empty repository is distinct from unavailable. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `SnapshotListingTests` to use its existing endpoint, state or callback context.

- `SnapshotListingTests.test_empty_repository_is_distinct_from_unavailable.failed_reads` (function/method, line 129): Answer every batched Btrfs read as failed. **Why:** Keeps the test independent of an installed `btrfs`; before 0.2.14 it ran real Btrfs commands against `/cache`.

- `SnapshotListingTests.test_wrong_filesystem_is_reported_even_for_empty_repository` (function/method, line 139): Regression assertion: wrong filesystem is reported even for empty repository. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `SnapshotListingTests` to use its existing endpoint, state or callback context.

- `SnapshotListingTests.test_real_batch_execution_quotes_paths_and_preserves_failures` (function/method, line 145): Regression assertion: real batch execution quotes paths and preserves failures. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `SnapshotListingTests` to use its existing endpoint, state or callback context.

- `SnapshotListingTests.test_all_eight_profiles_choose_actual_hosts_in_auto` (function/method, line 157): Regression assertion: all eight profiles choose actual hosts in auto. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `SnapshotListingTests` to use its existing endpoint, state or callback context.

- `SnapshotListingTests.test_explicit_restore_local_ignores_sync_ssh_source` (function/method, line 177): Regression assertion: explicit restore local ignores sync ssh source. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `SnapshotListingTests` to use its existing endpoint, state or callback context.

- `SnapshotListingTests.test_source_failure_does_not_hide_destination` (function/method, line 185): Regression assertion: source failure does not hide destination. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `SnapshotListingTests` to use its existing endpoint, state or callback context.

- `SnapshotListingTests.test_source_failure_does_not_hide_destination.scan` (function/method, line 186): Simulate inaccessible source and a readable backup date. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `SnapshotListingTests.test_source_failure_does_not_hide_destination` to use its existing endpoint, state or callback context.

- `SnapshotListingTests.test_cli_returns_failure_after_printing_all_sections_without_run_logging` (function/method, line 202): Regression assertion: cli returns failure after printing all sections without run logging. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `SnapshotListingTests` to use its existing endpoint, state or callback context.

- `SnapshotListingTests.test_df_parses_localized_environment_and_spaced_mount` (function/method, line 211): Regression assertion: df parses localized environment and spaced mount. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `SnapshotListingTests` to use its existing endpoint, state or callback context.

- `SnapshotListingTests.test_actual_local_scan_and_df_need_no_privilege` (function/method, line 224): Regression assertion: actual local scan and df need no privilege. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `SnapshotListingTests` to use its existing endpoint, state or callback context.

- `SnapshotListingTests.test_batch_probes_reuse_btrfs_argv_and_do_not_inject_sudo` (function/method, line 236): Regression assertion: batch probes reuse btrfs argv and do not inject sudo. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `SnapshotListingTests` to use its existing endpoint, state or callback context.

- `SnapshotListingTests.test_truncated_or_duplicate_batch_response_fails` (function/method, line 251): Regression assertion: truncated or duplicate batch response fails. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `SnapshotListingTests` to use its existing endpoint, state or callback context.

- `SnapshotListingTests.test_large_repository_uses_bounded_batches_without_losing_rows` (function/method, line 258): Regression assertion: large repository uses bounded batches without losing rows. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `SnapshotListingTests` to use its existing endpoint, state or callback context.

- `SnapshotListingTests.test_large_repository_uses_bounded_batches_without_losing_rows.respond` (function/method, line 261): Return one flag frame per request in each bounded transport batch. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `SnapshotListingTests.test_large_repository_uses_bounded_batches_without_losing_rows` to use its existing endpoint, state or callback context.

- `SnapshotPairComparisonTests` (class, line 274): Expose cache leftovers and UUID mismatches without changing storage or default exit policy. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed.

- `SnapshotPairComparisonTests._rows` (function/method, line 277): Build both configured payload identities; differing local UUIDs share a valid send identity. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `SnapshotPairComparisonTests` to use its existing endpoint, state or callback context.

- `SnapshotPairComparisonTests._compare` (function/method, line 286): Keep endpoint discovery separate from the comparison's captured physical observations. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `SnapshotPairComparisonTests` to use its existing endpoint, state or callback context.

- `SnapshotPairComparisonTests.test_user_36_cache_17_target_sample_reports_all_19_july_leftovers` (function/method, line 292): Regression assertion: user 36 cache 17 target sample reports all 19 july leftovers. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `SnapshotPairComparisonTests` to use its existing endpoint, state or callback context.

- `SnapshotPairComparisonTests.test_equal_counts_with_different_dates_are_not_parity` (function/method, line 309): Regression assertion: equal counts with different dates are not parity. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `SnapshotPairComparisonTests` to use its existing endpoint, state or callback context.

- `SnapshotPairComparisonTests.test_changed_flags_do_not_invalidate_an_immutable_pair` (function/method, line 315): Regression assertion: changed flags do not invalidate an immutable pair. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `SnapshotPairComparisonTests` to use its existing endpoint, state or callback context.

- `SnapshotPairComparisonTests.test_same_names_with_uuid_mismatch_missing_sibling_or_writable_payload_are_unproven` (function/method, line 322): Regression assertion: same names with uuid mismatch missing sibling or writable payload are unproven. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `SnapshotPairComparisonTests` to use its existing endpoint, state or callback context.

- `SnapshotPairComparisonTests.test_received_sender_uses_original_stream_identity` (function/method, line 336): Regression assertion: received sender uses original stream identity. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `SnapshotPairComparisonTests` to use its existing endpoint, state or callback context.

- `SnapshotPairComparisonTests.test_outside_window_is_distinguished_without_a_deletion_claim` (function/method, line 343): Regression assertion: outside window is distinguished without a deletion claim. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `SnapshotPairComparisonTests` to use its existing endpoint, state or callback context.

- `SnapshotPairComparisonTests.test_incomplete_discovery_never_confirms_parity_or_absence` (function/method, line 352): Regression assertion: incomplete discovery never confirms parity or absence. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `SnapshotPairComparisonTests` to use its existing endpoint, state or callback context.

- `SnapshotPairComparisonTests.test_disabled_cache_is_explicit_and_empty_enabled_roots_match` (function/method, line 359): Regression assertion: disabled cache is explicit and empty enabled roots match. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `SnapshotPairComparisonTests` to use its existing endpoint, state or callback context.

- `SnapshotPairComparisonTests.test_opt_in_cli_exit_check_and_default_warning_have_no_run_logging` (function/method, line 367): Regression assertion: opt in cli exit check and default warning have no run logging. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `SnapshotPairComparisonTests` to use its existing endpoint, state or callback context.

- `SnapshotPairComparisonTests.test_df_unknown_type_preserves_space_when_native_identity_confirms_btrfs` (function/method, line 378): Regression assertion: df unknown type preserves space when native identity confirms btrfs. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `SnapshotPairComparisonTests` to use its existing endpoint, state or callback context.

- `SnapshotPairComparisonTests.test_df_unknown_type_without_identity_uses_existing_btrfs_reader` (function/method, line 389): Regression assertion: df unknown type without identity uses existing btrfs reader. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `SnapshotPairComparisonTests` to use its existing endpoint, state or callback context.

- `SnapshotPairComparisonTests.test_partial_native_index_marks_comparison_incomplete` (function/method, line 400): Regression assertion: partial native index marks comparison incomplete. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `SnapshotPairComparisonTests` to use its existing endpoint, state or callback context.

## `tests/test_source_inventory.py`

**Role:** Regression tests. Keeps test fixtures and assertions close to the behavior they verify so regressions can be reproduced without production data.

**Why:** Keeps test fixtures and assertions close to the behavior they verify so regressions can be reproduced without production data.

- `FakeSource` (class, line 19): Groups FakeSource regression cases and their isolated fixtures. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed.

- `FakeSource.__init__` (function/method, line 20): Test support: init; prepares, simulates or formats the isolated data used by these regression cases. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `FakeSource` to use its existing endpoint, state or callback context.

- `FakeSource.run` (function/method, line 26): Test support: run; prepares, simulates or formats the isolated data used by these regression cases. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `FakeSource` to use its existing endpoint, state or callback context.

- `index` (function/method, line 31): Test support: index; prepares, simulates or formats the isolated data used by these regression cases. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed.

- `CombinedInventoryTests` (class, line 38): Groups CombinedInventory regression cases and their isolated fixtures. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed.

- `CombinedInventoryTests.test_build_source_inventory_uses_one_source_command_and_parses_all_sections` (function/method, line 39): Regression assertion: build source inventory uses one source command and parses all sections. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `CombinedInventoryTests` to use its existing endpoint, state or callback context.

- `CombinedInventoryTests.test_index_finds_received_copy_by_effective_send_uuid` (function/method, line 121): Regression assertion: index finds received copy by effective send uuid. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `CombinedInventoryTests` to use its existing endpoint, state or callback context.

- `CombinedInventoryTests.test_unreadable_snapshot_root_is_applied_to_each_missing_info_json` (function/method, line 135): Regression assertion: unreadable snapshot root is applied to each missing info json. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `CombinedInventoryTests` to use its existing endpoint, state or callback context.

- `CombinedInventoryTests.test_required_path_changes_ignore_unrelated_churn` (function/method, line 164): Regression assertion: required path changes ignore unrelated churn. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `CombinedInventoryTests` to use its existing endpoint, state or callback context.

- `CombinedInventoryTests.test_required_path_changes_detect_disappearance_and_uuid_replacement` (function/method, line 196): Regression assertion: required path changes detect disappearance and uuid replacement. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `CombinedInventoryTests` to use its existing endpoint, state or callback context.

- `PreflightBatchTests` (class, line 223): Groups PreflightBatch regression cases and their isolated fixtures. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed.

- `PreflightBatchTests.test_cache_check_runs_only_after_snapshot_ok_inside_one_shell` (function/method, line 224): Regression assertion: cache check runs only after snapshot ok inside one shell. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `PreflightBatchTests` to use its existing endpoint, state or callback context.

- `PreflightBatchTests.test_cache_check_is_skipped_when_snapshot_fails` (function/method, line 234): Regression assertion: cache check is skipped when snapshot fails. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `PreflightBatchTests` to use its existing endpoint, state or callback context.

- `CacheCreationBatchTests` (class, line 244): Groups CacheCreationBatch regression cases and their isolated fixtures. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed.

- `CacheCreationBatchTests.test_create_and_show_metadata_are_parsed_from_one_source_command` (function/method, line 245): Regression assertion: create and show metadata are parsed from one source command. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `CacheCreationBatchTests` to use its existing endpoint, state or callback context.

- `SyncContinuationTests` (class, line 281): Groups SyncContinuation regression cases and their isolated fixtures. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed.

- `SyncContinuationTests.test_failed_send_rebuilds_inventory_recovers_version_and_continues` (function/method, line 282): Regression assertion: failed send rebuilds inventory recovers version and continues. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `SyncContinuationTests` to use its existing endpoint, state or callback context.

- `SyncContinuationTests.test_failed_send_rebuilds_inventory_recovers_version_and_continues.SyncSource` (class, line 312): Groups SyncSource regression cases and their isolated fixtures. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed.

- `SyncContinuationTests.test_failed_send_rebuilds_inventory_recovers_version_and_continues.SyncSource.command` (function/method, line 316): Test support: command; prepares, simulates or formats the isolated data used by these regression cases. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `SyncContinuationTests.test_failed_send_rebuilds_inventory_recovers_version_and_continues.SyncSource` to use its existing endpoint, state or callback context.

- `SyncContinuationTests.test_failed_send_rebuilds_inventory_recovers_version_and_continues.SyncSource.environment` (function/method, line 319): Test support: environment; prepares, simulates or formats the isolated data used by these regression cases. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `SyncContinuationTests.test_failed_send_rebuilds_inventory_recovers_version_and_continues.SyncSource` to use its existing endpoint, state or callback context.

- `SyncContinuationTests.test_failed_send_rebuilds_inventory_recovers_version_and_continues.SyncSource.run` (function/method, line 322): Test support: run; prepares, simulates or formats the isolated data used by these regression cases. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `SyncContinuationTests.test_failed_send_rebuilds_inventory_recovers_version_and_continues.SyncSource` to use its existing endpoint, state or callback context.

- `wait_inventory_reply` (function/method, line 372): Model the real remote inventory protocol with independently dated UUIDs. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed.

- `startup_reply` (function/method, line 360): Frame an inventory reply as the SSH startup session of `sync` returns it.

- `TimeshiftWaitTests` (class, line 390): Groups TimeshiftWait regression cases and their isolated fixtures. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed.

- `TimeshiftWaitTests.test_startup_denial_recognized_in_either_stream_with_color_and_timestamp` (function/method, line 391): Regression assertion: startup denial recognized in either stream with color and timestamp. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `TimeshiftWaitTests` to use its existing endpoint, state or callback context.

- `TimeshiftWaitTests.test_success_and_transport_exit_codes_never_classified_as_busy` (function/method, line 398): Regression assertion: success and transport exit codes never classified as busy. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `TimeshiftWaitTests` to use its existing endpoint, state or callback context.

- `TimeshiftWaitTests.test_unrelated_busy_messages_and_missing_pid_do_not_retry` (function/method, line 402): Regression assertion: unrelated busy messages and missing pid do not retry. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `TimeshiftWaitTests` to use its existing endpoint, state or callback context.

- `TimeshiftWaitTests.test_multiple_polls_are_exactly_one_minute_and_log_resume` (function/method, line 406): Regression assertion: multiple polls are exactly one minute and log resume. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `TimeshiftWaitTests` to use its existing endpoint, state or callback context.

- `TimeshiftWaitTests.test_ctrl_c_during_wait_propagates_without_retry` (function/method, line 416): Regression assertion: ctrl c during wait propagates without retry. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `TimeshiftWaitTests` to use its existing endpoint, state or callback context.

- `TimeshiftWaitTests.test_different_failure_after_busy_stops_immediately` (function/method, line 423): Regression assertion: different failure after busy stops immediately. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `TimeshiftWaitTests` to use its existing endpoint, state or callback context.

- `TimeshiftWaitTests.build` (function/method, line 431): Test support: build; prepares, simulates or formats the isolated data used by these regression cases. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `TimeshiftWaitTests` to use its existing endpoint, state or callback context.

- `TimeshiftWaitTests.test_ssh_discards_busy_inventory_and_refreshes_dates_tags_json_and_uuid` (function/method, line 434): Regression assertion: ssh discards busy inventory and refreshes dates tags json and uuid. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `TimeshiftWaitTests` to use its existing endpoint, state or callback context.

- `TimeshiftWaitTests.test_optional_ssh_inventory_still_waits_for_known_busy` (function/method, line 466): Regression assertion: optional ssh inventory still waits for known busy. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `TimeshiftWaitTests` to use its existing endpoint, state or callback context.

- `TimeshiftWaitTests.test_ssh_transport_error_is_fatal_even_if_old_busy_text_is_present` (function/method, line 473): Regression assertion: ssh transport error is fatal even if old busy text is present. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `TimeshiftWaitTests` to use its existing endpoint, state or callback context.

- `TimeshiftWaitTests.test_ssh_other_timeshift_error_is_fatal_without_polling` (function/method, line 481): Regression assertion: ssh other timeshift error is fatal without polling. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `TimeshiftWaitTests` to use its existing endpoint, state or callback context.

- `TimeshiftWaitTests.test_ssh_busy_then_permission_error_does_not_use_the_old_index` (function/method, line 488): Regression assertion: ssh busy then permission error does not use the old index. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `TimeshiftWaitTests` to use its existing endpoint, state or callback context.

- `TimeshiftWaitTests.test_local_reads_native_metadata_only_after_timeshift_becomes_available` (function/method, line 497): Regression assertion: local reads native metadata only after timeshift becomes available. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `TimeshiftWaitTests` to use its existing endpoint, state or callback context.

- `TimeshiftWaitTests.test_local_nonbusy_error_never_reads_native_metadata_or_sleeps` (function/method, line 508): Regression assertion: local nonbusy error never reads native metadata or sleeps. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `TimeshiftWaitTests` to use its existing endpoint, state or callback context.

- `TimeshiftWaitTests.test_local_interrupt_does_not_read_native_metadata` (function/method, line 517): Regression assertion: local interrupt does not read native metadata. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `TimeshiftWaitTests` to use its existing endpoint, state or callback context.

- `TimeshiftWaitTests.test_single_list_command_waits_and_parses_only_new_output` (function/method, line 526): Regression assertion: single list command waits and parses only new output. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `TimeshiftWaitTests` to use its existing endpoint, state or callback context.

- `TimeshiftWaitTests.test_on_demand_create_retries_only_startup_denial` (function/method, line 535): Regression assertion: on demand create retries only startup denial. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `TimeshiftWaitTests` to use its existing endpoint, state or callback context.

- `TimeshiftWaitTests.test_on_demand_create_other_failure_is_not_repeated` (function/method, line 545): Regression assertion: on demand create other failure is not repeated. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `TimeshiftWaitTests` to use its existing endpoint, state or callback context.

- `TimeshiftWaitTests.test_actual_sync_dry_planner_runs_after_wait_with_only_refreshed_dates` (function/method, line 554): Regression assertion: actual sync dry planner runs after wait with only refreshed dates. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `TimeshiftWaitTests` to use its existing endpoint, state or callback context.

- `TimeshiftWaitTests.test_cli_busy_interrupt_returns_130` (function/method, line 590): Regression assertion: cli busy interrupt returns 130. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `TimeshiftWaitTests` to use its existing endpoint, state or callback context.

- `TimeshiftWaitTests.test_combined_destructive_delete_verification_is_never_replayed` (function/method, line 600): Regression assertion: combined destructive delete verification is never replayed. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `TimeshiftWaitTests` to use its existing endpoint, state or callback context.

## `tests/test_ssh_auth_regressions.py`

**Role:** Regression tests. Keeps test fixtures and assertions close to the behavior they verify so regressions can be reproduced without production data.

**Why:** Keeps test fixtures and assertions close to the behavior they verify so regressions can be reproduced without production data.

- `SSHAuthenticationRegressionTests` (class, line 13): Groups SSHAuthenticationRegression regression cases and their isolated fixtures. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed.

- `SSHAuthenticationRegressionTests.tearDown` (function/method, line 14): Test support: tearDown; prepares, simulates or formats the isolated data used by these regression cases. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `SSHAuthenticationRegressionTests` to use its existing endpoint, state or callback context.

- `SSHAuthenticationRegressionTests._write_config` (function/method, line 17): Test support: write config; prepares, simulates or formats the isolated data used by these regression cases. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `SSHAuthenticationRegressionTests` to use its existing endpoint, state or callback context.

- `SSHAuthenticationRegressionTests.test_password_only_behavior_still_uses_sshpass_environment` (function/method, line 39): Regression assertion: password only behavior still uses sshpass environment. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `SSHAuthenticationRegressionTests` to use its existing endpoint, state or callback context.

- `SSHAuthenticationRegressionTests.test_direct_identity_passphrase_uses_prompt_aware_askpass` (function/method, line 44): Regression assertion: direct identity passphrase uses prompt aware askpass. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `SSHAuthenticationRegressionTests` to use its existing endpoint, state or callback context.

- `SSHAuthenticationRegressionTests.test_file_backed_identity_passphrase_allows_one_final_newline` (function/method, line 58): Regression assertion: file backed identity passphrase allows one final newline. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `SSHAuthenticationRegressionTests` to use its existing endpoint, state or callback context.

- `SSHAuthenticationRegressionTests.test_key_and_account_secrets_can_be_distinct` (function/method, line 71): Regression assertion: key and account secrets can be distinct. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `SSHAuthenticationRegressionTests` to use its existing endpoint, state or callback context.

- `SSHAuthenticationRegressionTests.test_askpass_dispatches_key_and_account_prompts_and_refuses_unknown_prompt` (function/method, line 85): Regression assertion: askpass dispatches key and account prompts and refuses unknown prompt. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `SSHAuthenticationRegressionTests` to use its existing endpoint, state or callback context.

- `SSHAuthenticationRegressionTests.test_batch_mode_yes_is_rejected_with_password_or_passphrase` (function/method, line 127): Regression assertion: batch mode yes is rejected with password or passphrase. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `SSHAuthenticationRegressionTests` to use its existing endpoint, state or callback context.

- `SSHAuthenticationRegressionTests.test_identity_passphrase_requires_identity_file` (function/method, line 138): Regression assertion: identity passphrase requires identity file. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `SSHAuthenticationRegressionTests` to use its existing endpoint, state or callback context.

- `SSHAuthenticationRegressionTests.test_identity_passphrase_file_must_exist` (function/method, line 144): Regression assertion: identity passphrase file must exist. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `SSHAuthenticationRegressionTests` to use its existing endpoint, state or callback context.

- `SSHAuthenticationRegressionTests.test_direct_and_file_secret_are_mutually_exclusive` (function/method, line 154): Regression assertion: direct and file secret are mutually exclusive. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `SSHAuthenticationRegressionTests` to use its existing endpoint, state or callback context.

- `SSHAuthenticationRegressionTests.test_empty_secrets_fail_closed` (function/method, line 167): Regression assertion: empty secrets fail closed. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `SSHAuthenticationRegressionTests` to use its existing endpoint, state or callback context.

- `SSHAuthenticationRegressionTests.test_runner_stream_environment_uses_same_authentication_builder` (function/method, line 180): Regression assertion: runner stream environment uses same authentication builder. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `SSHAuthenticationRegressionTests` to use its existing endpoint, state or callback context.

## `tests/test_ssh_identity_passphrase.py`

**Role:** Regression tests. Keeps test fixtures and assertions close to the behavior they verify so regressions can be reproduced without production data.

**Why:** Keeps test fixtures and assertions close to the behavior they verify so regressions can be reproduced without production data.

- `SSHIdentityPassphraseTests` (class, line 15): Groups SSHIdentityPassphrase regression cases and their isolated fixtures. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed.

- `SSHIdentityPassphraseTests.test_password_only_keeps_established_sshpass_path` (function/method, line 16): Regression assertion: password only keeps established sshpass path. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `SSHIdentityPassphraseTests` to use its existing endpoint, state or callback context.

- `SSHIdentityPassphraseTests.test_identity_passphrase_uses_prompt_aware_askpass_without_sshpass` (function/method, line 21): Regression assertion: identity passphrase uses prompt aware askpass without sshpass. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `SSHIdentityPassphraseTests` to use its existing endpoint, state or callback context.

- `SSHIdentityPassphraseTests.test_distinct_key_and_account_secrets_are_dispatched_by_prompt` (function/method, line 40): Regression assertion: distinct key and account secrets are dispatched by prompt. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `SSHIdentityPassphraseTests` to use its existing endpoint, state or callback context.

- `SSHIdentityPassphraseTests.test_identity_passphrase_file_is_read_without_final_newline` (function/method, line 86): Regression assertion: identity passphrase file is read without final newline. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `SSHIdentityPassphraseTests` to use its existing endpoint, state or callback context.

- `SSHIdentityPassphraseTests.test_empty_identity_passphrase_file_is_refused_at_use` (function/method, line 99): Regression assertion: empty identity passphrase file is refused at use. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `SSHIdentityPassphraseTests` to use its existing endpoint, state or callback context.

- `SSHIdentityPassphraseTests.test_ssh_runner_and_streaming_runner_share_prompt_dispatch` (function/method, line 111): Regression assertion: ssh runner and streaming runner share prompt dispatch. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `SSHIdentityPassphraseTests` to use its existing endpoint, state or callback context.

- `SSHIdentityPassphraseConfigTests` (class, line 141): Groups SSHIdentityPassphraseConfig regression cases and their isolated fixtures. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed.

- `SSHIdentityPassphraseConfigTests._write_config` (function/method, line 142): Test support: write config; prepares, simulates or formats the isolated data used by these regression cases. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `SSHIdentityPassphraseConfigTests` to use its existing endpoint, state or callback context.

- `SSHIdentityPassphraseConfigTests.test_loader_accepts_direct_identity_passphrase` (function/method, line 169): Regression assertion: loader accepts direct identity passphrase. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `SSHIdentityPassphraseConfigTests` to use its existing endpoint, state or callback context.

- `SSHIdentityPassphraseConfigTests.test_loader_accepts_identity_passphrase_file` (function/method, line 182): Regression assertion: loader accepts identity passphrase file. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `SSHIdentityPassphraseConfigTests` to use its existing endpoint, state or callback context.

- `SSHIdentityPassphraseConfigTests.test_loader_rejects_both_identity_passphrase_sources` (function/method, line 197): Regression assertion: loader rejects both identity passphrase sources. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `SSHIdentityPassphraseConfigTests` to use its existing endpoint, state or callback context.

- `SSHIdentityPassphraseConfigTests.test_loader_requires_identity_file` (function/method, line 212): Regression assertion: loader requires identity file. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `SSHIdentityPassphraseConfigTests` to use its existing endpoint, state or callback context.

- `SSHIdentityPassphraseConfigTests.test_loader_rejects_batch_mode_with_identity_passphrase` (function/method, line 218): Regression assertion: loader rejects batch mode with identity passphrase. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `SSHIdentityPassphraseConfigTests` to use its existing endpoint, state or callback context.

## `tests/test_startup_session.py`

**Role:** Regression tests for 0.2.17: one SSH session starts a sync.

**Why:** Pins the single startup session (connection marker, source path checks, inventory) by running the real script through `sh` behind a fake SSH source, so no root, SSH or Btrfs is needed.

- `ScriptSource` (class, line 30): An SSH-looking source that runs each command locally with `sh` and counts it.

- `ScriptSource.__init__` (function/method, line 36): Optional banner text printed before the real output.

- `ScriptSource.run` (function/method, line 40): Run one command locally and record it.

- `StartupSessionTests` (class, line 46): The combined startup session with the real script and fake `btrfs`/`timeshift`.

- `StartupSessionTests.setUp` (function/method, line 47): Create Timeshift-like folders, the fakes and a config.

- `StartupSessionTests.write_fakes` (function/method, line 68): Write fake `btrfs` and `timeshift` that log calls and answer like the real tools.

- `StartupSessionTests.run_startup` (function/method, line 94): Run the startup session for the test config.

- `StartupSessionTests.test_connection_paths_and_inventory_in_one_session` (function/method, line 106): One session yields passing path checks and a full inventory.

- `StartupSessionTests.test_failed_path_check_stops_before_any_inventory_read` (function/method, line 122): A failed snapshot-root check stops the session before `timeshift --list` or any listing.

- `StartupSessionTests.test_login_banner_before_the_marker_is_reported` (function/method, line 138): Text before the marker raises a login-banner error.

- `StartupSessionTests.test_ssh_failure_is_a_command_error` (function/method, line 142): An SSH failure raises `CommandError` with its exit code and message.

- `SyncStartTests` (class, line 151): `sync_once` start sequence.

- `SyncStartTests.test_sync_uses_the_startup_session_instead_of_three` (function/method, line 152): `sync` never calls the connection test, opens one session, and passes its path results to the preflight.

## `tests/test_state_path_portability.py`

**Role:** Regression tests. Keeps test fixtures and assertions close to the behavior they verify so regressions can be reproduced without production data.

**Why:** Keeps test fixtures and assertions close to the behavior they verify so regressions can be reproduced without production data.

- `CurrentStatePathTests` (class, line 24): Groups CurrentStatePath regression cases and their isolated fixtures. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed.

- `CurrentStatePathTests._snapshot` (function/method, line 25): Test support: snapshot; prepares, simulates or formats the isolated data used by these regression cases. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `CurrentStatePathTests` to use its existing endpoint, state or callback context.

- `CurrentStatePathTests.test_cache_paths_are_written_in_current_relative_schema` (function/method, line 44): Regression assertion: cache paths are written in current relative schema. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `CurrentStatePathTests` to use its existing endpoint, state or callback context.

- `CurrentStatePathTests.test_received_send_source_records_received_uuid_not_local_uuid` (function/method, line 83): Regression assertion: received send source records received uuid not local uuid. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `CurrentStatePathTests` to use its existing endpoint, state or callback context.

- `CurrentStatePathTests.test_direct_timeshift_path_uses_explicit_current_kind` (function/method, line 123): Regression assertion: direct timeshift path uses explicit current kind. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `CurrentStatePathTests` to use its existing endpoint, state or callback context.

- `CurrentStatePathTests.test_loader_accepts_only_current_state_version` (function/method, line 148): Regression assertion: loader accepts only current state version. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `CurrentStatePathTests` to use its existing endpoint, state or callback context.

- `CurrentStatePathTests.test_loader_rejects_invalid_state_shapes` (function/method, line 157): Regression assertion: loader rejects invalid state shapes. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `CurrentStatePathTests` to use its existing endpoint, state or callback context.

- `CurrentStatePathTests.test_relative_state_rebases_under_current_cache_root` (function/method, line 167): Regression assertion: relative state rebases under current cache root. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `CurrentStatePathTests` to use its existing endpoint, state or callback context.

- `CurrentStatePathTests.test_missing_send_path_kind_is_rejected` (function/method, line 181): Regression assertion: missing send path kind is rejected. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `CurrentStatePathTests` to use its existing endpoint, state or callback context.

- `CurrentStatePathTests.test_writer_rejects_paths_outside_current_roots` (function/method, line 192): Regression assertion: writer rejects paths outside current roots. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `CurrentStatePathTests` to use its existing endpoint, state or callback context.

- `CurrentStatePathTests.test_prune_resolves_current_relative_cache_path` (function/method, line 210): Regression assertion: prune resolves current relative cache path. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `CurrentStatePathTests` to use its existing endpoint, state or callback context.

- `CurrentStatePathTests.test_parent_selection_rebases_current_relative_cache_path` (function/method, line 224): Regression assertion: parent selection rebases current relative cache path. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `CurrentStatePathTests` to use its existing endpoint, state or callback context.

- `CurrentStatePathTests.test_save_preserves_current_schema_version` (function/method, line 240): Regression assertion: save preserves current schema version. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `CurrentStatePathTests` to use its existing endpoint, state or callback context.

- `CurrentStatePathTests.test_relative_path_must_match_record_identity` (function/method, line 247): Regression assertion: relative path must match record identity. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `CurrentStatePathTests` to use its existing endpoint, state or callback context.

## `tests/test_sync_cleanup_summary.py`

**Role:** Regression tests. Keeps test fixtures and assertions close to the behavior they verify so regressions can be reproduced without production data.

**Why:** Keeps test fixtures and assertions close to the behavior they verify so regressions can be reproduced without production data.

- `SyncCleanupSummaryTests` (class, line 18): Groups SyncCleanupSummary regression cases and their isolated fixtures. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed.

- `SyncCleanupSummaryTests.test_cleanup_summary_is_present_when_prune_not_requested` (function/method, line 19): Regression assertion: cleanup summary is present when prune not requested. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `SyncCleanupSummaryTests` to use its existing endpoint, state or callback context.

- `SyncCleanupSummaryTests.test_cleanup_summary_reports_successful_zero_cleanup` (function/method, line 26): Regression assertion: cleanup summary reports successful zero cleanup. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `SyncCleanupSummaryTests` to use its existing endpoint, state or callback context.

- `SyncCleanupSummaryTests.test_cleanup_summary_reports_dry_run_zero_deletions` (function/method, line 37): Regression assertion: cleanup summary reports dry run zero deletions. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `SyncCleanupSummaryTests` to use its existing endpoint, state or callback context.

- `SyncCleanupSummaryTests._sample_sync` (function/method, line 49): Test support: sample sync; prepares, simulates or formats the isolated data used by these regression cases. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `SyncCleanupSummaryTests` to use its existing endpoint, state or callback context.

- `SyncCleanupSummaryTests.test_final_terminal_log_order_is_transfers_sync_cleanup` (function/method, line 70): Regression assertion: final terminal log order is transfers sync cleanup. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `SyncCleanupSummaryTests` to use its existing endpoint, state or callback context.

- `SyncCleanupSummaryTests.test_mail_success_text_replaces_intermediate_success_output_and_starts_with_name` (function/method, line 97): Regression assertion: mail success text replaces intermediate success output and starts with name. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `SyncCleanupSummaryTests` to use its existing endpoint, state or callback context.

- `SyncCleanupSummaryTests.test_sync_summary_includes_total_backup_time` (function/method, line 128): Regression assertion: sync summary includes total backup time. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `SyncCleanupSummaryTests` to use its existing endpoint, state or callback context.

- `SyncCleanupSummaryTests.test_duration_supports_days` (function/method, line 132): Regression assertion: duration supports days. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `SyncCleanupSummaryTests` to use its existing endpoint, state or callback context.

- `SyncCleanupSummaryTests.test_transfer_section_explains_what_is_listed` (function/method, line 135): Regression assertion: transfer section explains what is listed. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `SyncCleanupSummaryTests` to use its existing endpoint, state or callback context.

- `SyncCleanupSummaryTests.test_failed_sync_summary_format_is_not_used_for_completed_sync` (function/method, line 141): Regression assertion: failed sync summary format is not used for completed sync. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `SyncCleanupSummaryTests` to use its existing endpoint, state or callback context.

## `tests/test_timeshift_qgroup_workaround.py`

**Role:** Regression tests for 0.2.27: the workaround for Timeshift's qgroup bug when it deletes the app's own snapshots.

**Why:** Only Timeshift's exact qgroup-abort output is retried, at most one attempt per subvolume plus one, each verified; quotas off is a clean delete, quotas on or unknown a delete with one warning, still listed or any other error a real failure; the backup and cache copies go in the same run. The Timeshift output is taken from a real run.

- `attempt` (function/method, line 32): Timeshift's delete output for one attempt: a deleted subvolume with the qgroup failure, or the final folder removal.

- `listing` (function/method, line 47): The verification marker with Timeshift's exit status, followed by a `timeshift --list` with the given snapshots.

- `FakeSource` (class, line 53): Plays one scripted reply per delete attempt and answers `btrfs qgroup show`.

- `FakeSource.__init__` (function/method, line 56): Keep the replies, the quota reply and the commands run.

- `FakeSource.run` (function/method, line 61): Answer a quota query or the next delete attempt.

- `FakeSource.deletes` (function/method, line 69): Count the delete attempts run.

- `delete` (function/method, line 73): Run `delete_source_manual_snapshot` for two subvolumes with output captured.

- `PatternTests` (class, line 80): `timeshift_qgroup_abort`.

- `PatternTests.test_exact_qgroup_abort_is_recognised` (function/method, line 81): Regression assertion: the real output yields its qgroup.

- `PatternTests.test_anything_else_is_not` (function/method, line 84): Regression assertion: another qgroup id, another snapshot, an extra error line, no deleted subvolume, a missing remove line, a different failure and a busy Timeshift are not the pattern.

- `DeleteTests` (class, line 100): `delete_source_manual_snapshot` and its command.

- `DeleteTests.test_command_lists_timeshift_whatever_delete_returned` (function/method, line 101): Regression assertion: the list follows the delete whatever its exit status.

- `DeleteTests.test_three_attempts_finish_the_delete_with_quotas_off` (function/method, line 106): Regression assertion: three attempts, two failed qgroups, quotas off.

- `DeleteTests.test_quotas_on_is_reported_as_on` (function/method, line 114): Regression assertion: a working `btrfs qgroup show` reads as quotas on.

- `DeleteTests.test_a_clean_delete_needs_no_quota_check` (function/method, line 119): Regression assertion: one attempt and no quota query.

- `DeleteTests.test_still_listed_after_the_last_attempt_is_a_failure` (function/method, line 125): Regression assertion: three attempts, then a failure.

- `DeleteTests.test_any_other_error_fails_at_once_with_timeshifts_errors` (function/method, line 131): Regression assertion: a different error fails after one attempt and quotes Timeshift.

- `DeleteTests.test_a_non_zero_timeshift_exit_with_the_same_output_is_handled_the_same` (function/method, line 139): Regression assertion: a non-zero exit with the same output is worked around.

- `ClassificationTests` (class, line 144): `_delete_source_timeshift_snapshot_for_prune` classification.

- `ClassificationTests.setUp` (function/method, line 145): One synced app snapshot.

- `ClassificationTests._run` (function/method, line 150): Run the prune delete with a given Timeshift outcome.

- `ClassificationTests.test_quotas_off_is_a_clean_delete_with_a_note` (function/method, line 157): Regression assertion: deleted, noted, no warning.

- `ClassificationTests.test_quotas_on_deletes_with_one_warning` (function/method, line 163): Regression assertion: deleted with one warning naming the qgroups and `clear-stale`.

- `ClassificationTests.test_unknown_quota_state_is_treated_like_on` (function/method, line 170): Regression assertion: an unreadable quota state warns.

- `ClassificationTests.test_a_real_failure_keeps_everything` (function/method, line 175): Regression assertion: a failure keeps the snapshot and reports not deleted.

- `SameRunTests` (class, line 184): The backup copy in the same run.

- `SameRunTests.test_backup_and_cache_go_in_the_same_run` (function/method, line 185): Regression assertion: after a worked-around Timeshift delete, the backup copy and the state entry go in the same prune, with nothing held back.

## `tests/test_topology_safety.py`

**Role:** Regression tests. Keeps test fixtures and assertions close to the behavior they verify so regressions can be reproduced without production data.

**Why:** Keeps test fixtures and assertions close to the behavior they verify so regressions can be reproduced without production data.

- `TopologySafetyTests` (class, line 24): Groups TopologySafety regression cases and their isolated fixtures. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed.

- `TopologySafetyTests.test_sync_command_refuses_pull_restore_profile_before_work` (function/method, line 26): Regression assertion: sync command refuses pull restore profile before work. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `TopologySafetyTests` to use its existing endpoint, state or callback context.

- `TopologySafetyTests.test_pull_restore_profile_is_refused_for_sync` (function/method, line 32): Regression assertion: pull restore profile is refused for sync. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `TopologySafetyTests` to use its existing endpoint, state or callback context.

- `TopologySafetyTests.test_remote_roundtrip_profile_is_valid_for_sync_and_push_restore` (function/method, line 37): Regression assertion: remote roundtrip profile is valid for sync and push restore. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `TopologySafetyTests` to use its existing endpoint, state or callback context.

- `TopologySafetyTests.test_no_overlap_reason_reports_both_newest_physical_dates` (function/method, line 48): Regression assertion: no overlap reason reports both newest physical dates. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `TopologySafetyTests` to use its existing endpoint, state or callback context.

- `TopologySafetyTests.test_restore_pull_and_push_endpoint_descriptions_are_directional` (function/method, line 82): Regression assertion: restore pull and push endpoint descriptions are directional. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `TopologySafetyTests` to use its existing endpoint, state or callback context.

## `tests/test_transfer_accounting.py`

**Role:** Regression tests. Keeps test fixtures and assertions close to the behavior they verify so regressions can be reproduced without production data.

**Why:** Keeps test fixtures and assertions close to the behavior they verify so regressions can be reproduced without production data.

- `TransferAccountingTests` (class, line 10): Groups TransferAccounting regression cases and their isolated fixtures. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed.

- `TransferAccountingTests.test_parse_mbuffer_final_summary` (function/method, line 11): Regression assertion: parse mbuffer final summary. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `TransferAccountingTests` to use its existing endpoint, state or callback context.

- `TransferAccountingTests.test_parse_mbuffer_progress_total_fallback` (function/method, line 15): Regression assertion: parse mbuffer progress total fallback. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `TransferAccountingTests` to use its existing endpoint, state or callback context.

- `TransferAccountingTests.test_parse_mbuffer_multi_sender_summary` (function/method, line 20): Regression assertion: parse mbuffer multi sender summary. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `TransferAccountingTests` to use its existing endpoint, state or callback context.

- `TransferAccountingTests.test_middle_process_runs_without_controlling_terminal_for_capture` (function/method, line 24): Regression assertion: middle process runs without controlling terminal for capture. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `TransferAccountingTests` to use its existing endpoint, state or callback context.

- `TransferAccountingTests.test_successful_pipeline_returns_mbuffer_byte_total` (function/method, line 41): Regression assertion: successful pipeline returns mbuffer byte total. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `TransferAccountingTests` to use its existing endpoint, state or callback context.

- `TransferAccountingTests._summary` (function/method, line 56): Test support: summary; prepares, simulates or formats the isolated data used by these regression cases. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `TransferAccountingTests` to use its existing endpoint, state or callback context.

- `TransferAccountingTests.test_sync_summary_sums_all_successful_transfer_bytes` (function/method, line 82): Regression assertion: sync summary sums all successful transfer bytes. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `TransferAccountingTests` to use its existing endpoint, state or callback context.

- `TransferAccountingTests.test_sync_summary_uses_tb_when_large` (function/method, line 87): Regression assertion: sync summary uses tb when large. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `TransferAccountingTests` to use its existing endpoint, state or callback context.

- `TransferAccountingTests.test_sync_summary_reports_unavailable_when_any_actual_size_is_unknown` (function/method, line 90): Regression assertion: sync summary reports unavailable when any actual size is unknown. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `TransferAccountingTests` to use its existing endpoint, state or callback context.

## `tests/test_transfer_size_preflight.py`

**Role:** Regression tests. Keeps test fixtures and assertions close to the behavior they verify so regressions can be reproduced without production data.

**Why:** Keeps test fixtures and assertions close to the behavior they verify so regressions can be reproduced without production data.

- `TransferSizeParsingTests` (class, line 26): Groups TransferSizeParsing regression cases and their isolated fixtures. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed.

- `TransferSizeParsingTests.test_size_parser_uses_binary_suffixes` (function/method, line 27): Regression assertion: size parser uses binary suffixes. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `TransferSizeParsingTests` to use its existing endpoint, state or callback context.

- `TransferSizeParsingTests.test_btrfs_usage_prefers_minimum_free_estimate` (function/method, line 33): Regression assertion: btrfs usage prefers minimum free estimate. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `TransferSizeParsingTests` to use its existing endpoint, state or callback context.

- `TransferSizeParsingTests.test_estimate_summary_parser_reads_ascii_marker` (function/method, line 37): Regression assertion: estimate summary parser reads ascii marker. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `TransferSizeParsingTests` to use its existing endpoint, state or callback context.

- `TransferSizeParsingTests.test_estimate_summary_parser_requires_marker` (function/method, line 43): Regression assertion: estimate summary parser requires marker. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `TransferSizeParsingTests` to use its existing endpoint, state or callback context.

- `ExactTransferMeasurementTests` (class, line 48): Groups ExactTransferMeasurement regression cases and their isolated fixtures. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed.

- `ExactTransferMeasurementTests._ops` (function/method, line 49): Test support: ops; prepares, simulates or formats the isolated data used by these regression cases. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `ExactTransferMeasurementTests` to use its existing endpoint, state or callback context.

- `ExactTransferMeasurementTests.test_exact_measurement_counts_on_source_endpoint_with_real_send_options` (function/method, line 55): Regression assertion: exact measurement counts on source endpoint with real send options. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `ExactTransferMeasurementTests` to use its existing endpoint, state or callback context.

- `ExactTransferMeasurementTests.test_exact_measurement_does_not_hide_failed_btrfs_send_behind_wc` (function/method, line 77): Regression assertion: exact measurement does not hide failed btrfs send behind wc. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `ExactTransferMeasurementTests` to use its existing endpoint, state or callback context.

- `EstimatedTransferMeasurementTests` (class, line 88): Groups EstimatedTransferMeasurement regression cases and their isolated fixtures. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed.

- `EstimatedTransferMeasurementTests._ops` (function/method, line 89): Test support: ops; prepares, simulates or formats the isolated data used by these regression cases. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `EstimatedTransferMeasurementTests` to use its existing endpoint, state or callback context.

- `EstimatedTransferMeasurementTests.test_incremental_estimate_uses_parent_specific_no_data_send` (function/method, line 95): Regression assertion: incremental estimate uses parent specific no data send. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `EstimatedTransferMeasurementTests` to use its existing endpoint, state or callback context.

- `EstimatedTransferMeasurementTests.test_estimate_does_not_use_subvolume_exclusive_bytes` (function/method, line 124): Regression assertion: estimate does not use subvolume exclusive bytes. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `EstimatedTransferMeasurementTests` to use its existing endpoint, state or callback context.

- `EstimatedTransferMeasurementTests.test_estimate_does_not_hide_failed_send_behind_dump` (function/method, line 135): Regression assertion: estimate does not hide failed send behind dump. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `EstimatedTransferMeasurementTests` to use its existing endpoint, state or callback context.

- `EstimatedTransferMeasurementTests.test_estimate_reduces_non_utf8_stream_before_python_capture` (function/method, line 150): Regression assertion: estimate reduces non utf8 stream before python capture. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `EstimatedTransferMeasurementTests` to use its existing endpoint, state or callback context.

- `EstimatedTransferMeasurementTests.test_estimate_detects_failed_dump_stage` (function/method, line 176): Regression assertion: estimate detects failed dump stage. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `EstimatedTransferMeasurementTests` to use its existing endpoint, state or callback context.

- `EstimatedTransferMeasurementTests.test_destination_free_space_uses_btrfs_estimated_lower_bound` (function/method, line 190): Regression assertion: destination free space uses btrfs estimated lower bound. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `EstimatedTransferMeasurementTests` to use its existing endpoint, state or callback context.

- `TransferSizeConfigTests` (class, line 200): Groups TransferSizeConfig regression cases and their isolated fixtures. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed.

- `TransferSizeConfigTests._base_config` (function/method, line 201): Test support: base config; prepares, simulates or formats the isolated data used by these regression cases. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `TransferSizeConfigTests` to use its existing endpoint, state or callback context.

- `TransferSizeConfigTests.test_requested_transfer_size_options_load` (function/method, line 217): Regression assertion: requested transfer size options load. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `TransferSizeConfigTests` to use its existing endpoint, state or callback context.

- `TransferSizeConfigTests.test_transfer_size_defaults_are_disabled_and_estimate` (function/method, line 226): Regression assertion: transfer size defaults are disabled and estimate. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `TransferSizeConfigTests` to use its existing endpoint, state or callback context.

- `TransferSizeConfigTests.test_invalid_mode_is_rejected` (function/method, line 245): Regression assertion: invalid mode is rejected. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `TransferSizeConfigTests` to use its existing endpoint, state or callback context.

- `TransferSizeConfigTests.test_invalid_margin_is_rejected` (function/method, line 252): Regression assertion: invalid margin is rejected. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `TransferSizeConfigTests` to use its existing endpoint, state or callback context.

- `SyncCapacityGateTests` (class, line 260): Groups SyncCapacityGate regression cases and their isolated fixtures. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed.

- `SyncCapacityGateTests._config` (function/method, line 261): Test support: config; prepares, simulates or formats the isolated data used by these regression cases. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `SyncCapacityGateTests` to use its existing endpoint, state or callback context.

- `SyncCapacityGateTests.test_capacity_gate_allows_stream_plus_margin_that_fits` (function/method, line 272): Regression assertion: capacity gate allows stream plus margin that fits. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `SyncCapacityGateTests` to use its existing endpoint, state or callback context.

- `SyncCapacityGateTests.test_capacity_gate_refuses_before_receive_when_stream_plus_margin_does_not_fit` (function/method, line 293): Regression assertion: capacity gate refuses before receive when stream plus margin does not fit. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `SyncCapacityGateTests` to use its existing endpoint, state or callback context.

- `SyncCapacityGateTests.test_estimate_capacity_gate_refuses_when_changed_extents_plus_margin_do_not_fit` (function/method, line 315): Regression assertion: estimate capacity gate refuses when changed extents plus margin do not fit. **Why:** Preserves regression coverage for the stated behavior; fixtures simulate commands or use temporary data so production snapshots are not needed. Scoped within `SyncCapacityGateTests` to use its existing endpoint, state or callback context.

## `timeshift_btrfs_sync/__init__.py`

**Role:** Current source/build entry. Timeshift Btrfs sync package.

**Why:** Exposes the release version through a minimal package entry point.

No function or class definitions. The module exposes metadata or invokes the existing CLI entry point.

## `timeshift_btrfs_sync/__main__.py`

**Role:** Current source/build entry. Run the CLI with: python -m timeshift_btrfs_sync.

**Why:** Makes python -m timeshift_btrfs_sync invoke the same CLI as the installed ts-btrfs command.

No function or class definitions. The module exposes metadata or invokes the existing CLI entry point.

## `timeshift_btrfs_sync/btrfs_ops.py`

**Role:** Current source/build entry. Reusable Btrfs operations independent of workflow order.

**Why:** Centralizes Btrfs command syntax, exact-path metadata and numeric containment so local and SSH workflows apply the same UUID and deletion checks.

- `_ListedSubvolume` (class, line 24): One numeric containment record from ``btrfs subvolume list -a -p``. **Why:** Centralizes Btrfs command syntax, exact-path metadata and numeric containment so local and SSH workflows apply the same UUID and deletion checks.

- `_parse_listed_subvolumes` (function/method, line 32): Parse numeric ID, containing-parent ID, and raw path fields. **Why:** Centralizes Btrfs command syntax, exact-path metadata and numeric containment so local and SSH workflows apply the same UUID and deletion checks.

- `_descendant_list_paths` (function/method, line 56): Return only numeric descendants of ``root_id`` from one full list. **Why:** Centralizes Btrfs command syntax, exact-path metadata and numeric containment so local and SSH workflows apply the same UUID and deletion checks.

- `clean_uuid` (function/method, line 73): Strip whitespace and convert empty or dash UUID fields to None. **Why:** Centralizes Btrfs command syntax, exact-path metadata and numeric containment so local and SSH workflows apply the same UUID and deletion checks.

- `parse_subvolume_show` (function/method, line 78): Parse UUID and read-only fields from ``btrfs subvolume show``. **Why:** Centralizes Btrfs command syntax, exact-path metadata and numeric containment so local and SSH workflows apply the same UUID and deletion checks.

- `BtrfsOps` (class, line 104): Btrfs command facade for one local or source endpoint. **Why:** Centralizes Btrfs command syntax, exact-path metadata and numeric containment so local and SSH workflows apply the same UUID and deletion checks.

- `BtrfsOps.prefix` (property, line 112): Combine the configured sudo prefix with the Btrfs executable. **Why:** Centralizes Btrfs command syntax, exact-path metadata and numeric containment so local and SSH workflows apply the same UUID and deletion checks. Scoped within `BtrfsOps` to use its existing endpoint, state or callback context.

- `BtrfsOps.argv` (function/method, line 115): Append operation arguments to the common Btrfs command prefix. **Why:** Centralizes Btrfs command syntax, exact-path metadata and numeric containment so local and SSH workflows apply the same UUID and deletion checks. Scoped within `BtrfsOps` to use its existing endpoint, state or callback context.

- `BtrfsOps.run` (function/method, line 118): Execute Btrfs argv through the selected endpoint and propagate logging/check controls. **Why:** Centralizes Btrfs command syntax, exact-path metadata and numeric containment so local and SSH workflows apply the same UUID and deletion checks. Scoped within `BtrfsOps` to use its existing endpoint, state or callback context.

- `BtrfsOps.meta` (function/method, line 133): Return exact-path subvolume metadata or ``None`` for an optional miss. **Why:** Centralizes Btrfs command syntax, exact-path metadata and numeric containment so local and SSH workflows apply the same UUID and deletion checks. Scoped within `BtrfsOps` to use its existing endpoint, state or callback context.

- `BtrfsOps.list_children` (function/method, line 152): Return all descendants selected from one Btrfs containment graph. **Why:** Centralizes Btrfs command syntax, exact-path metadata and numeric containment so local and SSH workflows apply the same UUID and deletion checks. Scoped within `BtrfsOps` to use its existing endpoint, state or callback context.

- `BtrfsOps.create` (function/method, line 171): Create a Btrfs subvolume at the exact requested path. **Why:** Centralizes Btrfs command syntax, exact-path metadata and numeric containment so local and SSH workflows apply the same UUID and deletion checks. Scoped within `BtrfsOps` to use its existing endpoint, state or callback context.

- `BtrfsOps.snapshot` (function/method, line 174): Create one exact writable or read-only Btrfs snapshot. **Why:** Centralizes Btrfs command syntax, exact-path metadata and numeric containment so local and SSH workflows apply the same UUID and deletion checks. Scoped within `BtrfsOps` to use its existing endpoint, state or callback context.

- `BtrfsOps.delete` (function/method, line 190): Delete one exact Btrfs subvolume through the common command wrapper. **Why:** Centralizes Btrfs command syntax, exact-path metadata and numeric containment so local and SSH workflows apply the same UUID and deletion checks. Scoped within `BtrfsOps` to use its existing endpoint, state or callback context.

- `BtrfsOps.send_argv` (function/method, line 205): Return source-endpoint argv for one full or incremental Btrfs send. **Why:** Centralizes Btrfs command syntax, exact-path metadata and numeric containment so local and SSH workflows apply the same UUID and deletion checks. Scoped within `BtrfsOps` to use its existing endpoint, state or callback context.

- `BtrfsOps.send_command` (function/method, line 228): Return local process argv that executes one send on this endpoint. **Why:** Centralizes Btrfs command syntax, exact-path metadata and numeric containment so local and SSH workflows apply the same UUID and deletion checks. Scoped within `BtrfsOps` to use its existing endpoint, state or callback context.

- `BtrfsOps.receive_command` (function/method, line 249): Build endpoint process argv for Btrfs receive, including optional verbosity. **Why:** Centralizes Btrfs command syntax, exact-path metadata and numeric containment so local and SSH workflows apply the same UUID and deletion checks. Scoped within `BtrfsOps` to use its existing endpoint, state or callback context.

- `BtrfsOps.set_readonly` (function/method, line 256): Set the Btrfs subvolume read-only property explicitly. **Why:** Centralizes Btrfs command syntax, exact-path metadata and numeric containment so local and SSH workflows apply the same UUID and deletion checks. Scoped within `BtrfsOps` to use its existing endpoint, state or callback context.

- `BtrfsOps.batch_delete` (function/method, line 261): Delete exact paths in one endpoint command and validate confirmations. **Why:** Centralizes Btrfs command syntax, exact-path metadata and numeric containment so local and SSH workflows apply the same UUID and deletion checks. Scoped within `BtrfsOps` to use its existing endpoint, state or callback context.

## `timeshift_btrfs_sync/cache_ops.py`

**Role:** Current source/build entry. Single source send-cache operation used by sync and recovery.

**Why:** Keeps cache ownership, read-only status and Parent UUID proof together so writable Timeshift originals can be sent without being changed or creating nested cache snapshots.

- `_safe_name` (function/method, line 14): Reject empty names, dot components and slashes before joining cache path components. **Why:** Keeps cache ownership, read-only status and Parent UUID proof together so writable Timeshift originals can be sent without being changed or creating nested cache snapshots.

- `cache_parent_path` (function/method, line 20): Join a validated snapshot name below the configured cache root. **Why:** Keeps cache ownership, read-only status and Parent UUID proof together so writable Timeshift originals can be sent without being changed or creating nested cache snapshots.

- `cache_child_path` (function/method, line 24): Join a validated subvolume name below its cache date. **Why:** Keeps cache ownership, read-only status and Parent UUID proof together so writable Timeshift originals can be sent without being changed or creating nested cache snapshots.

- `validate_cache_snapshot` (function/method, line 28): Prove an exact cache child is a safe read-only snapshot of ``original``. **Why:** Keeps cache ownership, read-only status and Parent UUID proof together so writable Timeshift originals can be sent without being changed or creating nested cache snapshots.

- `CacheManager` (class, line 61): Ensure exact reusable send snapshots without nested cache creation. **Why:** Keeps cache ownership, read-only status and Parent UUID proof together so writable Timeshift originals can be sent without being changed or creating nested cache snapshots.

- `CacheManager.__init__` (function/method, line 64): Store the shared Btrfs endpoint, cache root and cache-creation policy. **Why:** Keeps cache ownership, read-only status and Parent UUID proof together so writable Timeshift originals can be sent without being changed or creating nested cache snapshots. Scoped within `CacheManager` to use its existing endpoint, state or callback context.

- `CacheManager._ensure_subvolume` (function/method, line 69): Reuse indexed or exact-probed cache containers, create absent Btrfs containers, and reject existing ordinary paths. **Why:** Keeps cache ownership, read-only status and Parent UUID proof together so writable Timeshift originals can be sent without being changed or creating nested cache snapshots. Scoped within `CacheManager` to use its existing endpoint, state or callback context. **0.2.16:** show, create when absent and verify run in one endpoint command (one SSH session) instead of three; a date created here is added to `children_proven`, because it is empty. **0.2.18:** also accepts the index's `root_meta` for the cache root itself.

- `CacheManager._probe_existing_from_parent` (function/method, line 145): Find one exact cache child from an authoritative parent-scoped list. **Why:** Keeps cache ownership, read-only status and Parent UUID proof together so writable Timeshift originals can be sent without being changed or creating nested cache snapshots. Scoped within `CacheManager` to use its existing endpoint, state or callback context.

- `CacheManager._probe_create_verify` (function/method, line 241): Probe, create if absent, and verify exact cache path in one command. **Why:** Keeps cache ownership, read-only status and Parent UUID proof together so writable Timeshift originals can be sent without being changed or creating nested cache snapshots. Scoped within `CacheManager` to use its existing endpoint, state or callback context.

- `CacheManager._probe_create_verify.meta` (function/method, line 321): Parse a framed probe result into exact cache metadata, or return None when the probe failed. **Why:** Keeps cache ownership, read-only status and Parent UUID proof together so writable Timeshift originals can be sent without being changed or creating nested cache snapshots. Scoped within `CacheManager._probe_create_verify` to use its existing endpoint, state or callback context.

- `CacheManager.ensure_send_snapshot` (function/method, line 354): Return original read-only source or create/reuse one exact cache child. **Why:** Keeps cache ownership, read-only status and Parent UUID proof together so writable Timeshift originals can be sent without being changed or creating nested cache snapshots. Scoped within `CacheManager` to use its existing endpoint, state or callback context. **0.2.16:** skips the scoped parent probe only when the cache index has proven every child of that date; `_probe_create_verify` still shows the exact path and refuses an existing one before creating.

## `timeshift_btrfs_sync/cli.py`

**Role:** Current source/build entry. Command-line interface for timeshift-btrfs-sync.

**Why:** Connects user flags to existing workflow functions, logging and explicit confirmation gates before real operations.

- `add_version_arg` (function/method, line 43): Expose the installed package version from the top level and every subcommand. **Why:** Runs the existing guarded handlers and exposes complete help; records CLI-start time before config/path work so live runtime includes all job phases.

- `new_subparser` (function/method, line 54): Create one self-contained command parser with version and troubleshooting help. **Why:** Runs the existing guarded handlers and exposes complete help; records CLI-start time before config/path work so live runtime includes all job phases.

- `add_config_arg` (function/method, line 77): Add the required TOML --config/-c option consistently to config-based commands. **Why:** Runs the existing guarded handlers and exposes complete help; records CLI-start time before config/path work so live runtime includes all job phases.

- `add_run_mode_args` (function/method, line 91): Add mutually exclusive --dry-run and --run options with command-specific help. **Why:** Runs the existing guarded handlers and exposes complete help; records CLI-start time before config/path work so live runtime includes all job phases.

- `add_yes_delete_arg` (function/method, line 97): Add the separate retention deletion authorization flag. **Why:** Runs the existing guarded handlers and exposes complete help; records CLI-start time before config/path work so live runtime includes all job phases.

- `_load_config_state` (function/method, line 101): Load state and resolve all root-relative paths against this config. **Why:** Runs the existing guarded handlers and exposes complete help; records CLI-start time before config/path work so live runtime includes all job phases.

- `_failure_exit_code` (function/method, line 107): Return a stable CLI exit code for failure notifications. **Why:** Runs the existing guarded handlers and exposes complete help; records CLI-start time before config/path work so live runtime includes all job phases.

- `_stderr_tail_for_exception` (function/method, line 123): Return the best available recent stderr text for failure notifications. **Why:** Runs the existing guarded handlers and exposes complete help; records CLI-start time before config/path work so live runtime includes all job phases.

- `_send_notifications` (function/method, line 174): Send optional MQTT/email status without changing the command exit code. **Why:** Runs the existing guarded handlers and exposes complete help; records CLI-start time before config/path work so live runtime includes all job phases. **0.2.20:** takes `state` (success/warning/failure) and `warnings`; returns the failed channels, reports each on the terminal and in the run log, and through the other channel (mail carries an MQTT failure, a mail failure is published again on MQTT).

- `_notification_wanted` (function/method, line 133): Whether a channel sends this state; a warning is sent when either success or failure notifications are on.

- `_report_notification_failure` (function/method, line 143): Put a failed notification on the terminal and once each in `.err` and `.log`. **Why:** A notification failure is a bug to report, not something to swallow. **0.2.23:** the terminal line bypasses the stderr tee (it had written the line to `.err` twice and never to `.log`), then `logger.err` and `logger.info` write it once each.

- `_with_warning_block` (function/method, line 165): Return a summary followed by the `COMPLETED WITH WARNINGS` block for the given items. **Why:** One block lists the held-back items and any failed notifications. **0.2.23:** new.

- `_mail_attachment_paths` (function/method, line 237): Return current run log paths for optional email attachment. **Why:** Runs the existing guarded handlers and exposes complete help; records CLI-start time before config/path work so live runtime includes all job phases.

- `_safe_destroy_log_dir` (function/method, line 247): Return a log directory that will survive a destructive cleanup. **Why:** Runs the existing guarded handlers and exposes complete help; records CLI-start time before config/path work so live runtime includes all job phases.

- `_with_logging` (function/method, line 288): Run a command with optional logging, notifications, and final summary. **Why:** Runs the existing guarded handlers and exposes complete help; records CLI-start time before config/path work so live runtime includes all job phases. **0.2.20:** resets the held-back list (plus `initial_warnings` found before the run started), turns exit 0 into 4 when items were held back or a notification failed, appends the `COMPLETED WITH WARNINGS` block to the summaries and includes the items in failure notifications too. **0.2.23:** a failed notification is added to the same warning block also when the run already ends with exit code 4, and the final `.log`/`.succes` summary is staged again with it.

- `_with_logging._summary_text` (function/method, line 317): Call the terminal finalizer safely and report formatting failures without hiding the original outcome. **Why:** Runs the existing guarded handlers and exposes complete help; records CLI-start time before config/path work so live runtime includes all job phases.

- `_with_logging._mail_summary_text` (function/method, line 326): Call the mail finalizer safely, falling back to the normal summary. **Why:** Runs the existing guarded handlers and exposes complete help; records CLI-start time before config/path work so live runtime includes all job phases.

- `_with_logging._stage` (function/method, line 335): Stage nonempty final summaries in the log and success-mail streams. **Why:** Runs the existing guarded handlers and exposes complete help; records CLI-start time before config/path work so live runtime includes all job phases.

- `_with_logging._emit_terminal` (function/method, line 339): Emit the final terminal summary after notification handling. **Why:** Runs the existing guarded handlers and exposes complete help; records CLI-start time before config/path work so live runtime includes all job phases.

- `_resolve_dry_run` (function/method, line 421): Prefer explicit --dry-run or --run and otherwise use config.default_dry_run. **Why:** Runs the existing guarded handlers and exposes complete help; records CLI-start time before config/path work so live runtime includes all job phases.

- `cmd_init_config` (function/method, line 429): Write the selected packaged config profile; refuse overwriting an existing file without --force. **Why:** Runs the existing guarded handlers and exposes complete help; records CLI-start time before config/path work so live runtime includes all job phases.

- `cmd_test_source` (function/method, line 444): Load config and run source connectivity, Timeshift listing and Btrfs version checks with logging. **Why:** Runs the existing guarded handlers and exposes complete help; records CLI-start time before config/path work so live runtime includes all job phases.

- `cmd_test_source._run` (function/method, line 447): Test SSH when selected, then run source Timeshift listing and Btrfs version through configured privilege. **Why:** Runs the existing guarded handlers and exposes complete help; records CLI-start time before config/path work so live runtime includes all job phases.

- `_refresh_state_metadata_from_timeshift` (function/method, line 465): Refresh mutable state metadata and return the same current Timeshift index. **Why:** Runs the existing guarded handlers and exposes complete help; records CLI-start time before config/path work so live runtime includes all job phases.

- `cmd_list_snapshots` (function/method, line 474): Report repositories and pair differences using configured storage readers without state writes. **Why:** Runs the existing guarded handlers and exposes complete help; records CLI-start time before config/path work so live runtime includes all job phases.

- `cmd_list_source` (function/method, line 488): List snapshots on the source machine. **Why:** Runs the existing guarded handlers and exposes complete help; records CLI-start time before config/path work so live runtime includes all job phases.

- `cmd_list_source._run` (function/method, line 498): Discover and print source snapshots with the requested optional Btrfs verification. **Why:** Runs the existing guarded handlers and exposes complete help; records CLI-start time before config/path work so live runtime includes all job phases.

- `_format_cleanup_summary` (function/method, line 511): Return overall retention and separate destination/cache cleanup summaries. **Why:** Runs the existing guarded handlers and exposes complete help; records CLI-start time before config/path work so live runtime includes all job phases.

- `_format_failed_sync_summary` (function/method, line 581): Return a final sync block when sync failed before a normal summary existed. **Why:** Runs the existing guarded handlers and exposes complete help; records CLI-start time before config/path work so live runtime includes all job phases.

- `cmd_sync` (function/method, line 598): Reject invalid sync topology, resolve run mode, coordinate the local lock and run shared sync/optional retention with final summaries. **Why:** Runs the existing guarded handlers and exposes complete help; records CLI-start time before config/path work so live runtime includes all job phases. A real run that finishes with clock-skew-skipped snapshots raises `SyncError` after any requested cleanup, so exit code, logs, mail and MQTT report failure instead of success.

- `cmd_sync._final_blocks` (function/method, line 619): Finalize elapsed time and produce transfer, sync and cleanup blocks, including early failures. **Why:** Runs the existing guarded handlers and exposes complete help; records CLI-start time before config/path work so live runtime includes all job phases.

- `cmd_sync._finalize` (function/method, line 645): Join final terminal blocks in transfer-list, sync-summary, cleanup-summary order. **Why:** Runs the existing guarded handlers and exposes complete help; records CLI-start time before config/path work so live runtime includes all job phases.

- `cmd_sync._mail_finalize` (function/method, line 649): Place the configured job name and sync/cleanup summaries before the transfer list in mail. **Why:** Runs the existing guarded handlers and exposes complete help; records CLI-start time before config/path work so live runtime includes all job phases.

- `cmd_sync._run_dry` (function/method, line 663): Run sync and optional retention previews using in-memory state without acquiring a mutation lock. **Why:** Runs the existing guarded handlers and exposes complete help; records CLI-start time before config/path work so live runtime includes all job phases.

- `cmd_sync._run_locked` (function/method, line 679): Run real sync and requested retention against state while the caller holds the local lock. **Why:** Runs the existing guarded handlers and exposes complete help; records CLI-start time before config/path work so live runtime includes all job phases.

- `cmd_prune` (function/method, line 736): Refresh current source metadata and apply shared retention under the real-run lock or in preview. **Why:** Runs the existing guarded handlers and exposes complete help; records CLI-start time before config/path work so live runtime includes all job phases.

- `cmd_prune._run_dry` (function/method, line 740): Refresh state metadata in memory and preview retention without saving or deleting. **Why:** Runs the existing guarded handlers and exposes complete help; records CLI-start time before config/path work so live runtime includes all job phases.

- `cmd_prune._run_locked` (function/method, line 753): Prepare helper paths, refresh state metadata and execute authorized retention under the local lock. **Why:** Runs the existing guarded handlers and exposes complete help; records CLI-start time before config/path work so live runtime includes all job phases.

- `cmd_restore` (function/method, line 792): Restore one snapshot or the complete post-common backup chain into Timeshift. **Why:** Runs the existing guarded handlers and exposes complete help; records CLI-start time before config/path work so live runtime includes all job phases.

- `cmd_restore._run` (function/method, line 798): Pass selection, direction and explicit safety choices to the shared restore_backups workflow. **Why:** Runs the existing guarded handlers and exposes complete help; records CLI-start time before config/path work so live runtime includes all job phases.

- `cmd_create_manual` (function/method, line 828): Verify source paths, identity and parent viability before requesting an on-demand Timeshift snapshot. **Why:** Runs the existing guarded handlers and exposes complete help; records CLI-start time before config/path work so live runtime includes all job phases.

- `cmd_create_manual._run` (function/method, line 831): Check source connectivity/paths and identity, then call the existing manual-snapshot creator. **Why:** Runs the existing guarded handlers and exposes complete help; records CLI-start time before config/path work so live runtime includes all job phases.

- `cmd_clear_state` (function/method, line 857): Guardedly remove the configured state_file with normal run logging. **Why:** Runs the existing guarded handlers and exposes complete help; records CLI-start time before config/path work so live runtime includes all job phases.

- `cmd_clear_state._run` (function/method, line 863): Preview state removal, or hold the existing lock while confirmed state-file removal runs. **Why:** Runs the existing guarded handlers and exposes complete help; records CLI-start time before config/path work so live runtime includes all job phases.

- `cmd_delete_lock` (function/method, line 885): Guardedly remove the configured lock_file if it is stale, with logging. **Why:** Runs the existing guarded handlers and exposes complete help; records CLI-start time before config/path work so live runtime includes all job phases.

- `cmd_delete_lock._run` (function/method, line 891): Call guarded stale-lock removal with the selected preview and danger confirmation. **Why:** Runs the existing guarded handlers and exposes complete help; records CLI-start time before config/path work so live runtime includes all job phases.

- `cmd_destroy_leftovers` (function/method, line 902): Destroy configured leftovers with normal run logging enabled. **Why:** Runs the existing guarded handlers and exposes complete help; records CLI-start time before config/path work so live runtime includes all job phases.

- `cmd_destroy_leftovers._run` (function/method, line 916): Call the shared retirement workflow for only the selected source-cache/destination roots. **Why:** Runs the existing guarded handlers and exposes complete help; records CLI-start time before config/path work so live runtime includes all job phases.

- `cmd_show_state` (function/method, line 928): Print validated state as JSON or a compact snapshot/tag/subvolume table. **Why:** Runs the existing guarded handlers and exposes complete help; records CLI-start time before config/path work so live runtime includes all job phases.

- `cmd_show_state._run` (function/method, line 931): Load validated state and print JSON, a compact table or an empty-state message. **Why:** Runs the existing guarded handlers and exposes complete help; records CLI-start time before config/path work so live runtime includes all job phases.

- `build_parser` (function/method, line 997): Create the argparse parser and complete command-specific flag help. **Why:** Runs the existing guarded handlers and exposes complete help; records CLI-start time before config/path work so live runtime includes all job phases.

- `main` (function/method, line 1503): Parse and dispatch CLI arguments; translate configuration, lock, runtime and interruption errors to documented exit codes. **Why:** Runs the existing guarded handlers and exposes complete help; records CLI-start time before config/path work so live runtime includes all job phases. Installs SIGTERM/SIGHUP handlers for the command and restores them afterwards; a termination returns 128+signal (143 for SIGTERM, 129 for SIGHUP).

- `TerminationRequested` (class, line 1473): KeyboardInterrupt subclass raised for SIGTERM/SIGHUP. **Why:** Python's default SIGTERM ends the process immediately, leaving `ssh`/`mbuffer`/`btrfs receive` children writing after the lock is released; reusing the Ctrl+C path runs pipeline termination, monitor status and lock release.

- `TerminationRequested.__init__` (function/method, line 1482): Keep the signal number for the exit code and message.

- `_raise_termination` (function/method, line 1487): Signal handler that raises `TerminationRequested`.

- `_install_termination_handlers` (function/method, line 1491): Route SIGTERM/SIGHUP to `TerminationRequested` and return the previous handlers so `main` restores them.

## `timeshift_btrfs_sync/commands.py`

**Role:** Current source/build entry. Shared subprocess helpers.

**Why:** Owns subprocess execution, stream routing, captured diagnostics and successful byte accounting so workflows can distinguish source, buffer and receiver failures.

- `CommandError` (class, line 24): Raised when an external command exits with a non-zero status. **Why:** Preserves the exact binary send/receive stream while measuring actual bytes without a second file read; observers remain non-authoritative, and stage/relay failures and cancellation cannot masquerade as successful replication.

- `CommandError.__init__` (function/method, line 27): Retain argv, return code, captured output and individual pipeline-stage diagnostics in one exception. **Why:** Preserves the exact binary send/receive stream while measuring actual bytes without a second file read; observers remain non-authoritative, and stage/relay failures and cancellation cannot masquerade as successful replication.

- `Completed` (class, line 53): Captured exit status and text streams for one command. **Why:** Preserves the exact binary send/receive stream while measuring actual bytes without a second file read; observers remain non-authoritative, and stage/relay failures and cancellation cannot masquerade as successful replication.

- `PipelineResult` (class, line 62): Successful streaming-pipeline statistics needed by higher-level summaries. **Why:** Preserves the exact binary send/receive stream while measuring actual bytes without a second file read; observers remain non-authoritative, and stage/relay failures and cancellation cannot masquerade as successful replication.

- `parse_mbuffer_transferred_bytes` (function/method, line 69): Return the successful byte total reported by mbuffer, when available. **Why:** Preserves the exact binary send/receive stream while measuring actual bytes without a second file read; observers remain non-authoritative, and stage/relay failures and cancellation cannot masquerade as successful replication.

- `parse_mbuffer_transferred_bytes.convert` (function/method, line 93): Convert a recognized mbuffer numeric size and unit to bytes; return None for invalid input. **Why:** Preserves the exact binary send/receive stream while measuring actual bytes without a second file read; observers remain non-authoritative, and stage/relay failures and cancellation cannot masquerade as successful replication.

- `sudo_prefix` (function/method, line 121): Split a configured sudo prefix into argv parts. **Why:** Preserves the exact binary send/receive stream while measuring actual bytes without a second file read; observers remain non-authoritative, and stage/relay failures and cancellation cannot masquerade as successful replication.

- `quote_join` (function/method, line 129): Quote argv parts into one safe remote-shell command string. **Why:** Preserves the exact binary send/receive stream while measuring actual bytes without a second file read; observers remain non-authoritative, and stage/relay failures and cancellation cannot masquerade as successful replication.

- `remote_double_quote` (function/method, line 135): Return a shell-safe double-quoted argument for a remote shell command. **Why:** Preserves the exact binary send/receive stream while measuring actual bytes without a second file read; observers remain non-authoritative, and stage/relay failures and cancellation cannot masquerade as successful replication.

- `_merged_env` (function/method, line 158): Merge optional child-process environment variables. **Why:** Preserves the exact binary send/receive stream while measuring actual bytes without a second file read; observers remain non-authoritative, and stage/relay failures and cancellation cannot masquerade as successful replication.

- `run_local` (function/method, line 168): Run a local command and capture stdout/stderr. **Why:** Preserves the exact binary send/receive stream while measuring actual bytes without a second file read; observers remain non-authoritative, and stage/relay failures and cancellation cannot masquerade as successful replication. Children get `stdin=/dev/null` unless `input_text` is supplied, so `ssh` can never swallow typed or piped confirmations meant for the app's prompts.

- `_start_pipeline_readers` (function/method, line 228): Start tee readers from compact stream routing specs. **Why:** Preserves the exact binary send/receive stream while measuring actual bytes without a second file read; observers remain non-authoritative, and stage/relay failures and cancellation cannot masquerade as successful replication.

- `_failed_stderr` (function/method, line 247): Return captured pipeline stderr for streams that belong in failures. **Why:** Preserves the exact binary send/receive stream while measuring actual bytes without a second file read; observers remain non-authoritative, and stage/relay failures and cancellation cannot masquerade as successful replication.

- `_log_failed_streams` (function/method, line 253): Copy captured failed pipeline streams to .err. **Why:** Preserves the exact binary send/receive stream while measuring actual bytes without a second file read; observers remain non-authoritative, and stage/relay failures and cancellation cannot masquerade as successful replication.

- `stream_pipeline` (function/method, line 329): Stream left command into optional middle command, then right command. **Why:** Preserves the exact binary send/receive stream while measuring actual bytes without a second file read; observers remain non-authoritative, and stage/relay failures and cancellation cannot masquerade as successful replication. The sending process also gets `/dev/null` as stdin. On any interruption, including SIGTERM/SIGHUP delivered as `TerminationRequested`, every child including the separate-session `mbuffer` is terminated and reaped before the exception propagates. If the stream buffer itself cannot start, the already-running sender is terminated and reaped before the error propagates.


- `_StreamMeter` (class, line 265): Forward the actual send/mbuffer stream and count bytes handed to receive. **Why:** Preserves the exact binary send/receive stream while measuring actual bytes without a second file read; observers remain non-authoritative, and stage/relay failures and cancellation cannot masquerade as successful replication.

- `_StreamMeter.__init__` (function/method, line 273): Capture the stream pipe handles, callback interval and cumulative counters before relaying data. **Why:** Preserves the exact binary send/receive stream while measuring actual bytes without a second file read; observers remain non-authoritative, and stage/relay failures and cancellation cannot masquerade as successful replication.

- `_StreamMeter._report` (function/method, line 279): Send cumulative per-attempt bytes without making monitoring authoritative. **Why:** Preserves the exact binary send/receive stream while measuring actual bytes without a second file read; observers remain non-authoritative, and stage/relay failures and cancellation cannot masquerade as successful replication.

- `_StreamMeter._run` (function/method, line 286): Relay exact bytes, retain transport failures and close owned pipe ends. **Why:** Preserves the exact binary send/receive stream while measuring actual bytes without a second file read; observers remain non-authoritative, and stage/relay failures and cancellation cannot masquerade as successful replication.
## `timeshift_btrfs_sync/config.py`

**Role:** Current source/build entry. TOML configuration loading and validation.

**Why:** Validates the TOML schema before commands interpret paths, credentials or cleanup settings; rejects unknown or incompatible configuration.

- `_reject_unknown_keys` (function/method, line 55): Reject configuration entries that are not part of the current schema. **Why:** Validates the complete strict schema, including opt-in monitoring with actual stream measurement and a positive callback interval, before commands can use unsafe or mistyped settings.

- `ManualSnapshotConfig` (class, line 63): Optional source-side Timeshift on-demand snapshot creation and cleanup. **Why:** Validates the complete strict schema, including opt-in monitoring with actual stream measurement and a positive callback interval, before commands can use unsafe or mistyped settings.

- `SourceConfig` (class, line 99): Timeshift source/restore-target paths that always share one endpoint. **Why:** Validates the complete strict schema, including opt-in monitoring with actual stream measurement and a positive callback interval, before commands can use unsafe or mistyped settings.

- `DestinationConfig` (class, line 150): Backup repository and normal local receive settings. **Why:** Validates the complete strict schema, including opt-in monitoring with actual stream measurement and a positive callback interval, before commands can use unsafe or mistyped settings.

- `StreamConfig` (class, line 167): Optional pipeline display/buffering settings. **Why:** Validates the complete strict schema, including opt-in monitoring with actual stream measurement and a positive callback interval, before commands can use unsafe or mistyped settings.

- `StreamConfig.command` (function/method, line 195): Return mbuffer command argv or None when disabled. **Why:** Validates the complete strict schema, including opt-in monitoring with actual stream measurement and a positive callback interval, before commands can use unsafe or mistyped settings.

- `RetentionConfig` (class, line 209): Backup retention counts by Timeshift tag. **Why:** Validates the complete strict schema, including opt-in monitoring with actual stream measurement and a positive callback interval, before commands can use unsafe or mistyped settings. **0.2.21:** `timeshift_age_rule` and `keep_commented` (both default true). **0.2.25:** `follow_autosnap_apt` (default true) and `autosnap_apt_marker` (default `{timeshift-autosnap-apt}`). **0.2.26:** `follow_removed_ondemand` (default true).

- `RetentionConfig.counts_by_tag` (function/method, line 247): Return retention counts keyed by Timeshift tag letters. **Why:** Validates the complete strict schema, including opt-in monitoring with actual stream measurement and a positive callback interval, before commands can use unsafe or mistyped settings.

- `RestoreConfig` (class, line 253): Restore-only transport direction. **Why:** Validates the complete strict schema, including opt-in monitoring with actual stream measurement and a positive callback interval, before commands can use unsafe or mistyped settings.

- `RestoreConfig.backup_uses_ssh` (function/method, line 263): Return True when restore reads the backup repository over SSH. **Why:** Validates the complete strict schema, including opt-in monitoring with actual stream measurement and a positive callback interval, before commands can use unsafe or mistyped settings.

- `RestoreConfig.timeshift_uses_ssh` (function/method, line 269): Return True when snapshot_root and cache_root are on the SSH Timeshift host. **Why:** Validates the complete strict schema, including opt-in monitoring with actual stream measurement and a positive callback interval, before commands can use unsafe or mistyped settings.

- `AppConfig` (class, line 276): Complete validated app configuration. **Why:** Validates the complete strict schema, including opt-in monitoring with actual stream measurement and a positive callback interval, before commands can use unsafe or mistyped settings.

- `ConfigError` (class, line 296): Raised when the TOML config is invalid. **Why:** Validates the complete strict schema, including opt-in monitoring with actual stream measurement and a positive callback interval, before commands can use unsafe or mistyped settings.

- `_table` (function/method, line 299): Read a config section or an empty default and reject values that are not TOML tables. **Why:** Validates the complete strict schema, including opt-in monitoring with actual stream measurement and a positive callback interval, before commands can use unsafe or mistyped settings.

- `_optional_str` (function/method, line 305): Return a nonempty string option or None for an absent/blank/non-string optional value. **Why:** Validates the complete strict schema, including opt-in monitoring with actual stream measurement and a positive callback interval, before commands can use unsafe or mistyped settings.

- `_positive_int` (function/method, line 308): Accept a positive integer or default and reject nonpositive/invalid values. **Why:** Validates the complete strict schema, including opt-in monitoring with actual stream measurement and a positive callback interval, before commands can use unsafe or mistyped settings.

- `_stripped` (function/method, line 315): Read an option/default as stripped text for normalized config handling. **Why:** Validates the complete strict schema, including opt-in monitoring with actual stream measurement and a positive callback interval, before commands can use unsafe or mistyped settings.

- `_bool` (function/method, line 318): Validate a section boolean through the shared typed boolean helper. **Why:** Validates the complete strict schema, including opt-in monitoring with actual stream measurement and a positive callback interval, before commands can use unsafe or mistyped settings.

- `_int` (function/method, line 321): Validate a section count through the shared nonnegative integer helper. **Why:** Validates the complete strict schema, including opt-in monitoring with actual stream measurement and a positive callback interval, before commands can use unsafe or mistyped settings.

- `_as_str` (function/method, line 324): Require a nonempty string and include the field name in validation errors. **Why:** Validates the complete strict schema, including opt-in monitoring with actual stream measurement and a positive callback interval, before commands can use unsafe or mistyped settings.

- `_as_path` (function/method, line 329): Validate nonempty path text and expand the local user-home shortcut. **Why:** Validates the complete strict schema, including opt-in monitoring with actual stream measurement and a positive callback interval, before commands can use unsafe or mistyped settings.

- `_as_bool` (function/method, line 332): Use the default for None and otherwise require an actual boolean. **Why:** Validates the complete strict schema, including opt-in monitoring with actual stream measurement and a positive callback interval, before commands can use unsafe or mistyped settings.

- `_as_int` (function/method, line 339): Use the default for None and otherwise require a nonnegative integer. **Why:** Validates the complete strict schema, including opt-in monitoring with actual stream measurement and a positive callback interval, before commands can use unsafe or mistyped settings.

- `_string_list` (function/method, line 346): Require a list of nonempty strings, or return an empty list when absent. **Why:** Validates the complete strict schema, including opt-in monitoring with actual stream measurement and a positive callback interval, before commands can use unsafe or mistyped settings.

- `load_config` (function/method, line 354): Read and validate the current TOML configuration. **Why:** Validates the complete strict schema, including opt-in monitoring with actual stream measurement and a positive callback interval, before commands can use unsafe or mistyped settings. `source.snapshot_root`, `source.cache_root` and `destination.target_root` must be absolute; `source.snapshot_root` may not be inside `source.cache_root`; with `source.mode = "local"` the target root may not overlap the snapshot or cache root in either direction. Integer settings reject TOML booleans. `mail.tls_ca_file`, when set, must be an existing file.

- `load_config._source_paths_nest` (function/method, line 448): True when one source-side path is the same as or below another. **Why:** SSH source paths are compared as text (the deletion engine resolves them on the source host later); with `source.mode = "local"` they are also compared after resolving symlinks and `..`, so a symlinked cache, snapshot or target root cannot hide an overlap.

## `timeshift_btrfs_sync/destroy.py`

**Role:** Current source/build entry. Destructive setup retirement using the shared Btrfs tree engine.

**Why:** Retires selected app-owned roots through the shared tree engine while protecting broad paths and requiring explicit confirmations.

- `DestroyResult` (class, line 26): Named wrapper around the shared tree-deletion result. **Why:** Retires selected app-owned roots through the shared tree engine while protecting broad paths and requiring explicit confirmations.

- `_safe_cleanup_path` (function/method, line 33): Require an absolute sufficiently specific path and reject configured broad system roots. **Why:** Retires selected app-owned roots through the shared tree engine while protecting broad paths and requiring explicit confirmations.

- `_confirm_or_raise` (function/method, line 46): Require the exact typed phrase; abort cleanup when it differs. **Why:** Retires selected app-owned roots through the shared tree engine while protecting broad paths and requiring explicit confirmations.

- `_mode_text` (function/method, line 51): Return the exact confirmation phrase for source, destination or combined deletion. **Why:** Retires selected app-owned roots through the shared tree engine while protecting broad paths and requiring explicit confirmations.

- `_load_payload_state` (function/method, line 57): Load optional validated state for payload reporting; return None if it cannot be loaded. **Why:** Retires selected app-owned roots through the shared tree engine while protecting broad paths and requiring explicit confirmations.

- `_result_by_label` (function/method, line 64): Find an existing deletion target result by its endpoint label. **Why:** Retires selected app-owned roots through the shared tree engine while protecting broad paths and requiring explicit confirmations.

- `_print_payload_match` (function/method, line 68): Compare app-cache/direct-send and destination payload counts for combined cleanup reporting. **Why:** Retires selected app-owned roots through the shared tree engine while protecting broad paths and requiring explicit confirmations.

- `_print_result` (function/method, line 87): Print planned or verified cleanup results, remaining paths and errors; real completion requires root-absence proof. **Why:** Retires selected app-owned roots through the shared tree engine while protecting broad paths and requiring explicit confirmations.

- `destroy_leftovers` (function/method, line 118): Plan and execute selected source/destination tree retirement. **Why:** Retires selected app-owned roots through the shared tree engine while protecting broad paths and requiring explicit confirmations. Source cleanup refuses a cache root that overlaps the snapshot root in either direction. In local source mode, destination retirement also protects `source.snapshot_root` and `source.cache_root`.

- `destroy_leftovers.handle` (function/method, line 173): Dispatch each planned destroy action to its shared Btrfs tree operation and collect the named result. **Why:** Retires selected app-owned roots through the shared tree engine while protecting broad paths and requiring explicit confirmations. Scoped within `destroy_leftovers` to use its existing endpoint, state or callback context.

## `timeshift_btrfs_sync/endpoint.py`

**Role:** Current source/build entry. Unified command endpoints for local, Timeshift, and backup operations.

**Why:** Keeps transport selection independent of backup policy so callers reuse identical command operations locally and over SSH.

- `CommandEndpoint` (class, line 19): Execute commands on one local or transported endpoint. **Why:** Keeps transport selection independent of backup policy so callers reuse identical command operations locally and over SSH.

- `CommandEndpoint.for_source` (function/method, line 30): Wrap an existing local/SSH SourceRunner and label the endpoint by its location. **Why:** Keeps transport selection independent of backup policy so callers reuse identical command operations locally and over SSH. Scoped within `CommandEndpoint` to use its existing endpoint, state or callback context.

- `CommandEndpoint.local` (function/method, line 34): Create a direct local command endpoint with a caller-selected label. **Why:** Keeps transport selection independent of backup policy so callers reuse identical command operations locally and over SSH. Scoped within `CommandEndpoint` to use its existing endpoint, state or callback context.

- `CommandEndpoint.location` (property, line 38): Expose the wrapped runner location or local for a direct endpoint. **Why:** Keeps transport selection independent of backup policy so callers reuse identical command operations locally and over SSH. Scoped within `CommandEndpoint` to use its existing endpoint, state or callback context.

- `CommandEndpoint.shell_command` (function/method, line 41): Return a safely quoted shell command for this endpoint. **Why:** Keeps transport selection independent of backup policy so callers reuse identical command operations locally and over SSH. Scoped within `CommandEndpoint` to use its existing endpoint, state or callback context.

- `CommandEndpoint.command` (function/method, line 46): Return process argv for a command executed on this endpoint. **Why:** Keeps transport selection independent of backup policy so callers reuse identical command operations locally and over SSH. Scoped within `CommandEndpoint` to use its existing endpoint, state or callback context.

- `CommandEndpoint.run_argv` (function/method, line 54): Execute one argv command through the endpoint transport. **Why:** Keeps transport selection independent of backup policy so callers reuse identical command operations locally and over SSH. Scoped within `CommandEndpoint` to use its existing endpoint, state or callback context.

- `CommandEndpoint.run_shell` (function/method, line 82): Execute one shell script through the endpoint transport. **Why:** Keeps transport selection independent of backup policy so callers reuse identical command operations locally and over SSH. Scoped within `CommandEndpoint` to use its existing endpoint, state or callback context.

## `timeshift_btrfs_sync/executor.py`

**Role:** Current source/build entry. Generic ordered workflow action executor.

**Why:** Runs ordered pure plans through registered handlers and keeps preview mode from invoking mutation handlers.

- `WorkflowExecutor` (class, line 14): Execute or preview a plan using one handler per action kind. **Why:** Runs ordered pure plans through registered handlers and keeps preview mode from invoking mutation handlers.

- `WorkflowExecutor.execute` (function/method, line 22): Preview ordered actions without calling handlers, or run each registered handler and collect results. **Why:** Runs ordered pure plans through registered handlers and keeps preview mode from invoking mutation handlers. Scoped within `WorkflowExecutor` to use its existing endpoint, state or callback context.

## `timeshift_btrfs_sync/filesystem_identity.py`

**Role:** Current source/build entry. Filesystem type, UUID, mountpoint and device for any path, without sudo.

**Why:** `btrfs filesystem show` accepts only a mountpoint, so on the usual configured roots (folders or subvolumes below a mountpoint) it failed, which silently disabled the Timeshift UUID check and pushed `list-snapshots` into a sudo `filesystem usage` fallback. `findmnt --target` resolves any path to its mounted filesystem as the login user.

- `FILESYSTEM_IDENTITY_SCRIPT` (constant): Shell script taking the path, then the configured Btrfs `filesystem show` argv. Prints `TSBTRFS_FS_*` marker lines from four `findmnt -n -o COLUMN --target` reads; when `findmnt` gives no UUID on Btrfs, runs the Btrfs argv on the mountpoint `findmnt` found. Always exits 0; a missing `findmnt` is reported as `TSBTRFS_FS_UNAVAILABLE`. **Why:** One unprivileged read that works on any path; the only sudo part is the narrow Btrfs fallback, and only on a mountpoint where it can succeed.

- `FilesystemIdentity` (class, line 54): Parsed result: `fstype`, `uuid`, `mount`, `device`, `uuid_source`, `note`. **Why:** `None` fields mean "not proven"; callers never compare an unknown UUID.

- `filesystem_identity_command` (function/method, line 65): Build the argv `sh -c SCRIPT sh ROOT <btrfs filesystem show argv>`. **Why:** Lets the same read run alone, inside a batched listing session, or inside the source inventory script.

- `parse_filesystem_identity` (function/method, line 75): Parse the marker lines; accept only a well-formed UUID; strip findmnt's `[/subvol]` suffix from the device; take a UUID from the Btrfs fallback block only when findmnt had none; set `note` when nothing could be proven. **Why:** Fails closed to "unknown" rather than guessing, so a mismatch check never compares an invented value.

- `TIMESHIFT_UUID_RE` (constant): Matches the `UUID : value` line of `timeshift --list`.

- `timeshift_filesystem_uuid` (function/method, line 124): Return the well-formed UUID `timeshift --list` reports, or None. **Why:** Every release from 24.01.1 to 26.11.2 prints `UUID   : <uuid>` with an untranslated label whenever it has a snapshot device (checked in the Timeshift source); a missing line means no device.

- `require_timeshift_filesystem_match` (function/method, line 139): Raise unless the Timeshift UUID and the `snapshot_root` UUID are both known and equal. **Why:** Reconciliation, deletion and restore must prove `snapshot_root` is Timeshift's own folder; an unknown value is an error, never a skip.

## `timeshift_btrfs_sync/inventory.py`

**Role:** Current source/build entry. Per-run Btrfs subvolume indexes for fewer SSH calls.

**Why:** Builds coherent Timeshift, info.json and Btrfs views in bulk so UUID checks and source-change recovery use a consistent per-run inventory.

- `BtrfsIndex` (class, line 31): In-memory index of Btrfs subvolumes below one root path. **Why:** Builds coherent Timeshift, info.json and Btrfs views in bulk so UUID checks and source-change recovery use a consistent per-run inventory. **0.2.16:** `children_proven` lists direct children whose own child subvolumes are all known (proven by the one-listing tree read, or created empty in this run); `tree_complete` marks an index from that read with nothing left unproven, so callers can skip a repeated discovery or a per-date probe. **0.2.18:** `root_meta` keeps the root's own metadata when an index is held in scoped form without the root in `by_path`.

- `BtrfsIndex.add` (function/method, line 52): Add or replace one indexed subvolume. **Why:** Builds coherent Timeshift, info.json and Btrfs views in bulk so UUID checks and source-change recovery use a consistent per-run inventory. Scoped within `BtrfsIndex` to use its existing endpoint, state or callback context.

- `BtrfsIndex.discard` (function/method, line 65): Remove one path and any known UUID lookup entries for it. **Why:** Builds coherent Timeshift, info.json and Btrfs views in bulk so UUID checks and source-change recovery use a consistent per-run inventory. Scoped within `BtrfsIndex` to use its existing endpoint, state or callback context.

- `BtrfsIndex.contains` (function/method, line 77): Return True when ``path`` is an indexed subvolume. **Why:** Builds coherent Timeshift, info.json and Btrfs views in bulk so UUID checks and source-change recovery use a consistent per-run inventory. Scoped within `BtrfsIndex` to use its existing endpoint, state or callback context.

- `BtrfsIndex.meta` (function/method, line 82): Return metadata for ``path`` if it was indexed. **Why:** Builds coherent Timeshift, info.json and Btrfs views in bulk so UUID checks and source-change recovery use a consistent per-run inventory. Scoped within `BtrfsIndex` to use its existing endpoint, state or callback context.

- `BtrfsIndex.find_send_uuid` (function/method, line 87): Return a subvolume whose Btrfs send-stream identity equals ``uuid``. **Why:** Builds coherent Timeshift, info.json and Btrfs views in bulk so UUID checks and source-change recovery use a consistent per-run inventory. Scoped within `BtrfsIndex` to use its existing endpoint, state or callback context.

- `BtrfsIndex.remove_tree` (function/method, line 103): Remove a deleted path and all indexed descendants. **Why:** Builds coherent Timeshift, info.json and Btrfs views in bulk so UUID checks and source-change recovery use a consistent per-run inventory. Scoped within `BtrfsIndex` to use its existing endpoint, state or callback context.

- `SourceInventory` (class, line 113): One coherent source-side Timeshift/Btrfs inventory. **Why:** Builds coherent Timeshift, info.json and Btrfs views in bulk so UUID checks and source-change recovery use a consistent per-run inventory. **0.2.19:** `snapshot_filesystem` carries the snapshot root's `FilesystemIdentity`, read in the same SSH session; `None` in local mode, where reconciliation reads it itself.

- `SourceInventory.snapshot_names` (property, line 122): Return Timeshift timestamp names in sorted order. **Why:** Builds coherent Timeshift, info.json and Btrfs views in bulk so UUID checks and source-change recovery use a consistent per-run inventory. Scoped within `SourceInventory` to use its existing endpoint, state or callback context.

- `SourceInventory.meta` (function/method, line 143): Return source metadata from cache first, then snapshot-root index. **Why:** Builds coherent Timeshift, info.json and Btrfs views in bulk so UUID checks and source-change recovery use a consistent per-run inventory. Scoped within `SourceInventory` to use its existing endpoint, state or callback context.

- `_clean_uuid` (function/method, line 154): Normalize Btrfs UUID fields from list/show output. **Why:** Builds coherent Timeshift, info.json and Btrfs views in bulk so UUID checks and source-change recovery use a consistent per-run inventory.

- `parse_subvolume_list` (function/method, line 163): Parse ``btrfs subvolume list -u -q -R`` output for one root. **Why:** Builds coherent Timeshift, info.json and Btrfs views in bulk so UUID checks and source-change recovery use a consistent per-run inventory.

- `parse_subvolume_paths` (function/method, line 194): Return root-scoped absolute paths from ``btrfs subvolume list`` output. **Why:** Builds coherent Timeshift, info.json and Btrfs views in bulk so UUID checks and source-change recovery use a consistent per-run inventory.

- `parse_parented_subvolume_list` (function/method, line 224): Parse one whole-filesystem `btrfs subvolume list -p -u -q -R` into `{id: (parent_id, printed_path, meta)}`. **Why:** printed paths are kept as Btrfs printed them; within one listing a nested subvolume's printed path always extends its parent's, which lets one listing map every level exactly.

- `parse_readonly_ids` (function/method, line 261): Return subvolume IDs from one whole-filesystem `btrfs subvolume list -r`. **Why:** read-only flags are matched by ID, because whole-filesystem printed paths are relative to the calling subvolume and must not be mapped by suffix.

- `apply_tree_listing` (function/method, line 272): Add payloads nested in direct-child subvolumes from one whole-filesystem listing (by parent ID and printed-path prefix), and read-only flags by ID. **Why:** replaces one `list -o` per date. A child is used only when its ID and UUID match the index and its printed path extends its parent's; otherwise the date is returned as unproven for a scoped fallback. Sets `children_proven` and `tree_complete`.

- `_mark_readonly_from_list` (function/method, line 208): Mark indexed paths read-only using one ``btrfs subvolume list -r`` result. **Why:** Builds coherent Timeshift, info.json and Btrfs views in bulk so UUID checks and source-change recovery use a consistent per-run inventory.

- `_add_local_scoped_list` (function/method, line 347): Run one local `subvolume list -u -q -R -o ROOT` level, add the parsed subvolumes (optionally only those inside the overall index root) and mark read-only flags from `list -r -o ROOT`; returns the newly indexed paths. **Why:** Shared by the root level and the one extra child level of `build_local_btrfs_index`. **0.2.16:** `mark_readonly=False` skips its path-scoped read-only list when the whole-filesystem read-only list (by ID) is used instead.

- `build_local_btrfs_index` (function/method, line 388): Build a local Btrfs index with bulk list commands. **Why:** Builds coherent Timeshift, info.json and Btrfs views in bulk so UUID checks and source-change recovery use a consistent per-run inventory. Real `btrfs subvolume list -o` stops at the first nested subvolume, so the builder also lists each existing direct child subvolume once (depth 1, e.g. `snapshots/<date>` and `<cache_root>/<date>`). Payloads such as `<date>/@` are therefore indexed with UUIDs and read-only flags; without this, backup-complete proofs for app on-demand retention always failed on real Btrfs. **0.2.16:** three Btrfs listings per root, however many dates: `list -o ROOT`, one whole-filesystem `list -p` and one `list -r` (optionally shared through `shared_lists` with another root on the same filesystem). The per-date `list -o` pair added in 0.2.12 is now only a fallback for a child the listing could not prove.

- `_remote_bulk_index_script` (function/method, line 453): Return a POSIX shell script that bulk-lists source Btrfs metadata. **Why:** Builds coherent Timeshift, info.json and Btrfs views in bulk so UUID checks and source-change recovery use a consistent per-run inventory. **0.2.16:** adds one whole-filesystem `list -p` (payloads nested in date subvolumes) and makes the read-only list whole-filesystem (matched by ID); `include_root=False` skips the root `show`, `whole_filesystem_lists=False` leaves both listings to another section on the same filesystem.

- `build_source_btrfs_index` (function/method, line 510): Build a source Btrfs index in SSH or local mode. **Why:** Builds coherent Timeshift, info.json and Btrfs views in bulk so UUID checks and source-change recovery use a consistent per-run inventory.

- `build_remote_btrfs_index` (function/method, line 542): Build a remote source index using one SSH command. **Why:** Builds coherent Timeshift, info.json and Btrfs views in bulk so UUID checks and source-change recovery use a consistent per-run inventory.

- `_parse_remote_btrfs_index_result` (function/method, line 574): Parse one remote bulk-index section into a :class:`BtrfsIndex`. **Why:** Builds coherent Timeshift, info.json and Btrfs views in bulk so UUID checks and source-change recovery use a consistent per-run inventory. **0.2.16:** reads the tree and whole-filesystem read-only sections and applies them with `apply_tree_listing`; `shared_lists` passes them from the snapshot section to the cache section.

- `_parse_remote_btrfs_index_result.flush_list` (function/method, line 618): Parse accumulated Btrfs list records into the index and clear the framing buffer. **Why:** Builds coherent Timeshift, info.json and Btrfs views in bulk so UUID checks and source-change recovery use a consistent per-run inventory. Scoped within `_parse_remote_btrfs_index_result` to use its existing endpoint, state or callback context.

- `_parse_remote_btrfs_index_result.flush_readonly` (function/method, line 626): Apply the accumulated read-only list to indexed metadata and clear the framing buffer. **Why:** Builds coherent Timeshift, info.json and Btrfs views in bulk so UUID checks and source-change recovery use a consistent per-run inventory. Scoped within `_parse_remote_btrfs_index_result` to use its existing endpoint, state or callback context.

- `_remote_source_inventory_script` (function/method, line 713): Return one remote script for Timeshift, info.json, and both Btrfs roots. **Why:** Builds coherent Timeshift, info.json and Btrfs views in bulk so UUID checks and source-change recovery use a consistent per-run inventory. **0.2.16:** the cache section reuses the snapshot section's whole-filesystem listings (one `list -p` and one `list -r` for both roots in the one SSH session). **0.2.19:** also prints a `TSBTRFS_FS_IDENTITY_BEGIN/END` block with the snapshot root's filesystem identity (findmnt, no sudo), so the Timeshift UUID check needs no separate SSH session.

- `_extract_snapshot_info_json_frames` (function/method, line 807): Remove and parse the ``cat`` payloads from combined SSH output. **Why:** Builds coherent Timeshift, info.json and Btrfs views in bulk so UUID checks and source-change recovery use a consistent per-run inventory.

- `_extract_snapshot_info_json_frames.replace` (function/method, line 824): Capture exact successful metadata frames or per-date errors while removing frames from the remaining output. **Why:** Builds coherent Timeshift, info.json and Btrfs views in bulk so UUID checks and source-change recovery use a consistent per-run inventory. Scoped within `_extract_snapshot_info_json_frames` to use its existing endpoint, state or callback context.

- `_split_remote_source_inventory_output` (function/method, line 841): Split combined output into identity, Timeshift, info.json, and Btrfs sections. **Why:** Builds coherent Timeshift, info.json and Btrfs views in bulk so UUID checks and source-change recovery use a consistent per-run inventory.

- `_current_process_identity` (function/method, line 914): Return the effective local account name and UID used to read metadata. **Why:** Builds coherent Timeshift, info.json and Btrfs views in bulk so UUID checks and source-change recovery use a consistent per-run inventory.

- `_read_local_snapshot_info_json` (function/method, line 925): Read all local Timeshift control files without spawning commands. **Why:** Builds coherent Timeshift, info.json and Btrfs views in bulk so UUID checks and source-change recovery use a consistent per-run inventory.

- `_record_missing_info_json_errors` (function/method, line 952): Record listed Timeshift dates that had no readable control file. **Why:** Builds coherent Timeshift, info.json and Btrfs views in bulk so UUID checks and source-change recovery use a consistent per-run inventory.

- `build_source_inventory` (function/method, line 966): Rebuild every source view after waiting for a busy local/SSH Timeshift. **Why:** Builds coherent Timeshift, info.json and Btrfs views in bulk so UUID checks and source-change recovery use a consistent per-run inventory.

- `_build_source_inventory_once` (function/method, line 994): Build one coherent Timeshift/snapshot/cache source inventory. **Why:** Builds coherent Timeshift, info.json and Btrfs views in bulk so UUID checks and source-change recovery use a consistent per-run inventory. **0.2.17:** the SSH branch parses through `_parse_remote_source_inventory`, shared with the startup session.

- `_parse_remote_source_inventory` (function/method, line 1085): Parse the output of the remote inventory script into a `SourceInventory`. **Why:** one parser for the normal inventory and for the inventory part of the SSH startup session. **0.2.19:** removes and parses the identity block first (`_extract_filesystem_identity_block`).

- `_extract_filesystem_identity_block` (function/method, line 1150): Remove the first `TSBTRFS_FS_IDENTITY_BEGIN/END` block from the inventory output and parse it; return the output unchanged and `None` when absent. **Why:** The block precedes every `info.json` frame, so file contents cannot imitate it, and the existing section parser sees the same output as before.

- `SourceStartupRead` (class, line 1164): Result of the single SSH session that starts a `sync`: raw source path-check output and status, and the inventory (`None` when a path check failed and the inventory part did not run).

- `_source_startup_script` (function/method, line 1177): Compose connection marker, source path preflight and source inventory into one shell. **Why:** the marker printed first replaces `printf connected` (missing: no connection; text before it: login banner or shell startup output); the inventory runs only when no path check failed, so nothing is read from a root that did not pass its checks.

- `build_source_inventory_with_startup_checks` (function/method, line 1204): SSH mode: verify the connection, run the source path checks and read the source inventory in one session. **Why:** replaces three SSH sessions at the start of every `sync` with one while keeping each check and its specific error; retried as a whole while Timeshift is busy (the path checks are safe to repeat).

- `build_source_inventory_with_startup_checks.run_once` (function/method, line 1237): Run the session once and split its output: marker check (banner/connection errors raise `CommandError`), framed path-check output, then the inventory part when present.

- `describe_source_inventory_changes` (function/method, line 1276): Return concise human-readable differences between two inventories. **Why:** Builds coherent Timeshift, info.json and Btrfs views in bulk so UUID checks and source-change recovery use a consistent per-run inventory.

- `describe_source_inventory_changes.compare_index` (function/method, line 1289): Compare old/new paths and UUID identities and append labeled inventory differences. **Why:** Builds coherent Timeshift, info.json and Btrfs views in bulk so UUID checks and source-change recovery use a consistent per-run inventory. Scoped within `describe_source_inventory_changes` to use its existing endpoint, state or callback context.

- `refresh_path` (function/method, line 1328): Refresh one exact path through the shared Btrfs operation layer. **Why:** Builds coherent Timeshift, info.json and Btrfs views in bulk so UUID checks and source-change recovery use a consistent per-run inventory.

## `timeshift_btrfs_sync/listing.py`

**Role:** Current source/build entry. Read-only inventory using the configured restricted Btrfs/Timeshift privileges.

**Why:** Reports ordered Timeshift/cache/target observations with the existing restricted Btrfs/Timeshift sudo readers; ordinary JSON/df readers remain unprivileged, fallback origins are labeled and unknown/incomplete results never fabricate transfer or restore safety.

- `SnapshotListingRow` (class, line 27): One physical date, retaining incomplete or inaccessible payloads visibly. **Why:** Reports ordered Timeshift/cache/target observations with the existing restricted Btrfs/Timeshift sudo readers; ordinary JSON/df readers remain unprivileged, fallback origins are labeled and unknown/incomplete results never fabricate transfer or restore safety.

- `SnapshotPairComparison` (class, line 42): Report observed cache/receiver differences without authorizing deletion. **Why:** Reports ordered Timeshift/cache/target observations with the existing restricted Btrfs/Timeshift sudo readers; ordinary JSON/df readers remain unprivileged, fallback origins are labeled and unknown/incomplete results never fabricate transfer or restore safety.

- `SnapshotPairComparison.parity_confirmed` (function/method, line 58): Require enabled, complete inventories and matching UUIDs for every observed date. **Why:** Reports ordered Timeshift/cache/target observations with the existing restricted Btrfs/Timeshift sudo readers; ordinary JSON/df readers remain unprivileged, fallback origins are labeled and unknown/incomplete results never fabricate transfer or restore safety. Scoped within `SnapshotPairComparison` to use its existing endpoint, state or callback context.

- `SnapshotListingSection` (class, line 66): Independent endpoint outcome so one failed side cannot hide the other. **Why:** Reports ordered Timeshift/cache/target observations with the existing restricted Btrfs/Timeshift sudo readers; ordinary JSON/df readers remain unprivileged, fallback origins are labeled and unknown/incomplete results never fabricate transfer or restore safety.

- `_terminal_text` (function/method, line 81): Remove terminal controls and collapse lines in untrusted remote metadata. **Why:** Reports ordered Timeshift/cache/target observations with the existing restricted Btrfs/Timeshift sudo readers; ordinary JSON/df readers remain unprivileged, fallback origins are labeled and unknown/incomplete results never fabricate transfer or restore safety.

- `_snapshot_description` (function/method, line 87): Decode Timeshift's named retention tags without misreading 'hourly' as O/H. **Why:** Reports ordered Timeshift/cache/target observations with the existing restricted Btrfs/Timeshift sudo readers; ordinary JSON/df readers remain unprivileged, fallback origins are labeled and unknown/incomplete results never fabricate transfer or restore safety.

- `_filesystem_space` (function/method, line 121): Read GNU df's available filesystem space without mounting or using sudo. **Why:** Reports ordered Timeshift/cache/target observations with the existing restricted Btrfs/Timeshift sudo readers; ordinary JSON/df readers remain unprivileged, fallback origins are labeled and unknown/incomplete results never fabricate transfer or restore safety. **0.2.19:** accepts a df `result` already read in a combined session; tolerates merged stderr by using the one record after the header.

- `_scan_unprivileged` (function/method, line 148): Reuse ordinary physical discovery, optionally skipping JSON already supplied by Timeshift. **Why:** Reports ordered Timeshift/cache/target observations with the existing restricted Btrfs/Timeshift sudo readers; ordinary JSON/df readers remain unprivileged, fallback origins are labeled and unknown/incomplete results never fabricate transfer or restore safety. **0.2.19:** accepts the scan `result` from a combined session and parses it with `restore.parse_snapshot_scan`.

- `_run_batched_commands` (function/method, line 167): Batch captured reads with bounded shell arguments and per-command failure framing. **Why:** Reports ordered Timeshift/cache/target observations with the existing restricted Btrfs/Timeshift sudo readers; ordinary JSON/df readers remain unprivileged, fallback origins are labeled and unknown/incomplete results never fabricate transfer or restore safety. **0.2.19:** `max_script_bytes` (default 16000) and `partial`: with `partial`, a lost or broken session turns every unframed read into a failed result carrying the session error instead of raising.

- `_run_keyed` (function/method, line 225): Run named reads through `_run_batched_commands(partial=True)` and return them by name; a read without a result becomes a failed `Completed`. **Why:** One combined session for several sections, while each section still reports only its own failures.

- `_repository_commands` (function/method, line 241): The Btrfs reads of one root: `children`, `children_ro`, `identity` (findmnt), and with `whole_filesystem` the `tree`/`tree_ro` pair. **Why:** A fixed set per root, independent of the number of dates; two roots on one filesystem need the pair once.

- `_section_commands` (function/method, line 262): `_repository_commands` plus the unprivileged directory `scan` and `df`. **Why:** Everything one listing section needs, in one session.

- `_read_section` (function/method, line 295): Run `_section_commands` for one root in one session on its endpoint. **Why:** The single session of a section read on its own (the backup repository); also the seam unit tests mock when they mock every individual reader.

- `_probe_payloads` (function/method, line 275): Read exact subvolume flags through the same configured Btrfs privilege prefix. **Why:** Reports ordered Timeshift/cache/target observations with the existing restricted Btrfs/Timeshift sudo readers; ordinary JSON/df readers remain unprivileged, fallback origins are labeled and unknown/incomplete results never fabricate transfer or restore safety.

- `_add_listing_index` (function/method, line 282): Reuse scoped Btrfs parsers and preserve unknown flags when readonly listing fails. **Why:** Reports ordered Timeshift/cache/target observations with the existing restricted Btrfs/Timeshift sudo readers; ordinary JSON/df readers remain unprivileged, fallback origins are labeled and unknown/incomplete results never fabricate transfer or restore safety.

- `_discover_repository` (function/method, line 301): Discover protected dates and nested payloads using only sudo-authorized Btrfs reads. **Why:** Reports ordered Timeshift/cache/target observations with the existing restricted Btrfs/Timeshift sudo readers; ordinary JSON/df readers remain unprivileged, fallback origins are labeled and unknown/incomplete results never fabricate transfer or restore safety. **0.2.16:** one batch of five reads for the whole repository (direct children, read-only, filesystem identity, whole-filesystem tree, whole-filesystem read-only); the per-date pair runs only for dates the tree listing could not prove. **0.2.19:** takes pre-read `reads` and a `shared_tree` pair from another root; applies the shared pair by ID+UUID, reads its own pair once only when the shared one proves nothing for this root, and returns the UUID/device from the findmnt identity.

- `records_from_index` (function/method, line 368): Derive date records and their payload entries from an index's subvolume paths. **Why:** shared by repository discovery and by reconciliation when it reuses an index already read in the run.

- `_read_listing_metadata` (function/method, line 385): Read regular info.json as the login user, excluding dates already supplied by Timeshift; never sudo a file reader. **Why:** Reports ordered Timeshift/cache/target observations with the existing restricted Btrfs/Timeshift sudo readers; ordinary JSON/df readers remain unprivileged, fallback origins are labeled and unknown/incomplete results never fabricate transfer or restore safety. **0.2.19:** skips dates whose `info.json` the directory scan already tried (they carry its `info_error`), which removed the always-failing cache read.

- `_space_with_btrfs_fallback` (function/method, line 415): Keep ordinary df space; use native Btrfs evidence for denied reads or unknown types. **Why:** Reports ordered Timeshift/cache/target observations with the existing restricted Btrfs/Timeshift sudo readers; ordinary JSON/df readers remain unprivileged, fallback origins are labeled and unknown/incomplete results never fabricate transfer or restore safety. **0.2.19:** takes the findmnt `identity` and a pre-read `df_result`; when df prints `-` for a subvolume, findmnt supplies type, mountpoint and device, so the sudo usage reader runs only when df fails or nothing names the filesystem.

- `_collect_section` (function/method, line 458): Combine Btrfs-authorized discovery with ordinary JSON reads without requiring sudo ls/cat. **Why:** Reports ordered Timeshift/cache/target observations with the existing restricted Btrfs/Timeshift sudo readers; ordinary JSON/df readers remain unprivileged, fallback origins are labeled and unknown/incomplete results never fabricate transfer or restore safety. **0.2.19:** takes `reads` from a combined session (or reads its own section in one session via `_read_section`), `shared_tree` for the cache, and `space_reads` for a disabled cache; follow-up reads run only for what those could not settle.

- `_set_listing_metadata` (function/method, line 615): Apply a labeled live metadata observation, retaining other diagnostics. **Why:** Reports ordered Timeshift/cache/target observations with the existing restricted Btrfs/Timeshift sudo readers; ordinary JSON/df readers remain unprivileged, fallback origins are labeled and unknown/incomplete results never fabricate transfer or restore safety.

- `_matching_listing_payloads` (function/method, line 622): Require all configured live RO payloads to share send/received UUIDs before borrowing metadata. **Why:** Reports ordered Timeshift/cache/target observations with the existing restricted Btrfs/Timeshift sudo readers; ordinary JSON/df readers remain unprivileged, fallback origins are labeled and unknown/incomplete results never fabricate transfer or restore safety.

- `compare_snapshot_listings` (function/method, line 635): Compare every observed date and reuse full readonly send/Received UUID proof. **Why:** Reports ordered Timeshift/cache/target observations with the existing restricted Btrfs/Timeshift sudo readers; ordinary JSON/df readers remain unprivileged, fallback origins are labeled and unknown/incomplete results never fabricate transfer or restore safety.

- `_format_pair_comparison` (function/method, line 656): Make unequal repositories and unproven pairs visible, without claiming cleanup eligibility. **Why:** Reports ordered Timeshift/cache/target observations with the existing restricted Btrfs/Timeshift sudo readers; ordinary JSON/df readers remain unprivileged, fallback origins are labeled and unknown/incomplete results never fabricate transfer or restore safety.

- `collect_snapshot_listings` (function/method, line 701): Report Timeshift, cache and backup in order using their actual configured local/SSH hosts. **Why:** Reports ordered Timeshift/cache/target observations with the existing restricted Btrfs/Timeshift sudo readers; ordinary JSON/df readers remain unprivileged, fallback origins are labeled and unknown/incomplete results never fabricate transfer or restore safety. **0.2.19:** one session on the Timeshift side for `timeshift --list`, the snapshot root and the cache root (which reuses the snapshot root's whole-filesystem lists); the backup repository side is its own single session.

- `format_snapshot_listings` (function/method, line 814): Render Timeshift-style name/tag/description tables and independent df summaries. **Why:** Reports ordered Timeshift/cache/target observations with the existing restricted Btrfs/Timeshift sudo readers; ordinary JSON/df readers remain unprivileged, fallback origins are labeled and unknown/incomplete results never fabricate transfer or restore safety.

## `timeshift_btrfs_sync/lock.py`

**Role:** Current source/build entry. Local advisory file locking for coordinated operations.

**Why:** Coordinates operations on the configured local lock with nonblocking flock so concurrent local workflows cannot proceed together.

- `FileLock` (class, line 10): flock() based non-blocking exclusive lock on the local machine. **Why:** Coordinates operations on the configured local lock with nonblocking flock so concurrent local workflows cannot proceed together.

- `FileLock.__init__` (function/method, line 13): Store the local lock path and initialize its unopened handle. **Why:** Coordinates operations on the configured local lock with nonblocking flock so concurrent local workflows cannot proceed together. Scoped within `FileLock` to use its existing endpoint, state or callback context.

- `FileLock.__enter__` (function/method, line 17): Require the parent directory, open the lock file and acquire nonblocking exclusive flock before marking it locked. **Why:** Coordinates operations on the configured local lock with nonblocking flock so concurrent local workflows cannot proceed together. Scoped within `FileLock` to use its existing endpoint, state or callback context. If `flock` fails (lock held elsewhere or interrupted), the opened handle is closed before the error propagates.

- `FileLock.__exit__` (function/method, line 35): Release the advisory lock and close its handle when leaving the context. **Why:** Coordinates operations on the configured local lock with nonblocking flock so concurrent local workflows cannot proceed together. Scoped within `FileLock` to use its existing endpoint, state or callback context.

## `timeshift_btrfs_sync/log.py`

**Role:** Current source/build entry. Split run logging for timeshift-btrfs-sync.

**Why:** Routes normal output, errors, Btrfs/mbuffer streams and final summaries to separate files without changing the workflow result.

- `_compact_field` (function/method, line 45): Replace one base64 field longer than `LONG_FIELD_CHARS` (4096) with its decoded size; keep any other field. **Why:** The app's probe lines carry whole-filesystem subvolume lists as base64; `subvolume show` payloads (UUIDs) stay below the threshold and are kept. **0.2.23:** new.

- `compact_command_output` (function/method, line 58): Return command stdout for `.log` with runs of more than 4 `btrfs subvolume list` lines replaced by one count line and long base64 probe fields by their size. **Why:** A real run's `.log` was 9.2 MB (too large to mail), 8.5 MB of it repeated listings; the same output compacts to 0.73 MB. The app still parses the full output. **0.2.23:** new.

- `compact_command_output.end_listing` (function/method, line 72): Close a run of listing lines: a count line when longer than `SUBVOLUME_LIST_RUN_KEEP`, else the lines themselves.

- `RunLogger` (class, line 93): Owns the split log files for one run. **Why:** Routes normal output, errors, Btrfs/mbuffer streams and final summaries to separate files without changing the workflow result.

- `RunLogger.__post_init__` (function/method, line 99): Create the log directory and open the run log files. **Why:** Routes normal output, errors, Btrfs/mbuffer streams and final summaries to separate files without changing the workflow result. Scoped within `RunLogger` to use its existing endpoint, state or callback context.

- `RunLogger.close` (function/method, line 133): Close all log files, leaving any queued final summary last in .log. **Why:** Routes normal output, errors, Btrfs/mbuffer streams and final summaries to separate files without changing the workflow result. Scoped within `RunLogger` to use its existing endpoint, state or callback context.

- `RunLogger.attachment_paths` (function/method, line 145): Return run log files in the order useful for mail attachments. **Why:** Routes normal output, errors, Btrfs/mbuffer streams and final summaries to separate files without changing the workflow result. Scoped within `RunLogger` to use its existing endpoint, state or callback context.

- `RunLogger._write` (function/method, line 155): Write text safely from possible stream-reader threads. **Why:** Routes normal output, errors, Btrfs/mbuffer streams and final summaries to separate files without changing the workflow result. Scoped within `RunLogger` to use its existing endpoint, state or callback context.

- `RunLogger._remember_stderr` (function/method, line 162): Keep a small tail of stderr for failure notifications. **Why:** Routes normal output, errors, Btrfs/mbuffer streams and final summaries to separate files without changing the workflow result. Scoped within `RunLogger` to use its existing endpoint, state or callback context.

- `RunLogger.last_stderr_tail` (function/method, line 170): Return the newest stderr text remembered for MQTT/error reports. **Why:** Routes normal output, errors, Btrfs/mbuffer streams and final summaries to separate files without changing the workflow result. Scoped within `RunLogger` to use its existing endpoint, state or callback context.

- `RunLogger._line` (function/method, line 176): Write exactly one logical line. **Why:** Routes normal output, errors, Btrfs/mbuffer streams and final summaries to separate files without changing the workflow result. Scoped within `RunLogger` to use its existing endpoint, state or callback context.

- `RunLogger.info` (function/method, line 183): Write a normal status line to .log. **Why:** Routes normal output, errors, Btrfs/mbuffer streams and final summaries to separate files without changing the workflow result. Scoped within `RunLogger` to use its existing endpoint, state or callback context.

- `RunLogger.mbuffer` (function/method, line 188): Write one line to the .mbuffer transfer-progress log. **Why:** Routes normal output, errors, Btrfs/mbuffer streams and final summaries to separate files without changing the workflow result. Scoped within `RunLogger` to use its existing endpoint, state or callback context.

- `RunLogger.btrfs_out` (function/method, line 193): Write one line to the .btrfs Btrfs verbose-output log. **Why:** Routes normal output, errors, Btrfs/mbuffer streams and final summaries to separate files without changing the workflow result. Scoped within `RunLogger` to use its existing endpoint, state or callback context.

- `RunLogger.success` (function/method, line 198): Write one line to the .succes human-readable summary log. **Why:** Routes normal output, errors, Btrfs/mbuffer streams and final summaries to separate files without changing the workflow result. Scoped within `RunLogger` to use its existing endpoint, state or callback context.

- `RunLogger.success_text` (function/method, line 203): Write a preformatted block to the .succes summary log. **Why:** Routes normal output, errors, Btrfs/mbuffer streams and final summaries to separate files without changing the workflow result. Scoped within `RunLogger` to use its existing endpoint, state or callback context.

- `RunLogger.set_success_text` (function/method, line 210): Replace .succes with the final mail-friendly run summary. **Why:** Routes normal output, errors, Btrfs/mbuffer streams and final summaries to separate files without changing the workflow result. Scoped within `RunLogger` to use its existing endpoint, state or callback context.

- `RunLogger.log_text` (function/method, line 226): Write a preformatted block to the normal .log file. **Why:** Routes normal output, errors, Btrfs/mbuffer streams and final summaries to separate files without changing the workflow result. Scoped within `RunLogger` to use its existing endpoint, state or callback context.

- `RunLogger.queue_final_log_summary` (function/method, line 233): Queue the final sync/cleanup summary so it is last in .log. **Why:** Routes normal output, errors, Btrfs/mbuffer streams and final summaries to separate files without changing the workflow result. Scoped within `RunLogger` to use its existing endpoint, state or callback context.

- `RunLogger.err` (function/method, line 240): Write an error/stderr line to .err and remember its tail. **Why:** Routes normal output, errors, Btrfs/mbuffer streams and final summaries to separate files without changing the workflow result. Scoped within `RunLogger` to use its existing endpoint, state or callback context.

- `RunLogger.command` (function/method, line 247): Record a command that is about to run. **Why:** Routes normal output, errors, Btrfs/mbuffer streams and final summaries to separate files without changing the workflow result. Scoped within `RunLogger` to use its existing endpoint, state or callback context.

- `RunLogger.completed` (function/method, line 270): Record the output from a normal captured command. **Why:** Routes normal output, errors, Btrfs/mbuffer streams and final summaries to separate files without changing the workflow result. Scoped within `RunLogger` to use its existing endpoint, state or callback context. **0.2.23:** stdout goes to `.log` through `compact_command_output`.

- `RunLogger.pipeline_commands` (function/method, line 302): Record send/buffer/receive commands to the appropriate logs. **Why:** Routes normal output, errors, Btrfs/mbuffer streams and final summaries to separate files without changing the workflow result. Scoped within `RunLogger` to use its existing endpoint, state or callback context.

- `RunLogger.pipeline_summary` (function/method, line 313): Record final pipeline status. **Why:** Routes normal output, errors, Btrfs/mbuffer streams and final summaries to separate files without changing the workflow result. Scoped within `RunLogger` to use its existing endpoint, state or callback context.

- `RunLogger.stream_text` (function/method, line 321): Write live pipeline text to terminal and/or split log files. **Why:** Routes normal output, errors, Btrfs/mbuffer streams and final summaries to separate files without changing the workflow result. Scoped within `RunLogger` to use its existing endpoint, state or callback context.

- `emit_success_summary` (function/method, line 349): Write a readable summary to the real terminal and .succes only. **Why:** Routes normal output, errors, Btrfs/mbuffer streams and final summaries to separate files without changing the workflow result.

- `stage_final_run_summary` (function/method, line 365): Stage final terminal/log text and optional mail-body text before notification. **Why:** Routes normal output, errors, Btrfs/mbuffer streams and final summaries to separate files without changing the workflow result.

- `emit_final_terminal_summary` (function/method, line 386): Print the staged final summary after notifications have completed. **Why:** Routes normal output, errors, Btrfs/mbuffer streams and final summaries to separate files without changing the workflow result.

- `TeeTextIO` (class, line 395): Terminal stream wrapper that also writes normal app output to run logs. **Why:** Routes normal output, errors, Btrfs/mbuffer streams and final summaries to separate files without changing the workflow result.

- `TeeTextIO.__init__` (function/method, line 408): Store the original stream and logger while preserving encoding/error attributes. **Why:** Routes normal output, errors, Btrfs/mbuffer streams and final summaries to separate files without changing the workflow result. Scoped within `TeeTextIO` to use its existing endpoint, state or callback context.

- `TeeTextIO.write` (function/method, line 415): Mirror text to the terminal and the selected normal/error log stream. **Why:** Routes normal output, errors, Btrfs/mbuffer streams and final summaries to separate files without changing the workflow result. Scoped within `TeeTextIO` to use its existing endpoint, state or callback context.

- `TeeTextIO.flush` (function/method, line 428): Flush the underlying terminal stream. **Why:** Routes normal output, errors, Btrfs/mbuffer streams and final summaries to separate files without changing the workflow result. Scoped within `TeeTextIO` to use its existing endpoint, state or callback context.

- `TeeTextIO.isatty` (function/method, line 431): Forward terminal detection to the underlying stream. **Why:** Routes normal output, errors, Btrfs/mbuffer streams and final summaries to separate files without changing the workflow result. Scoped within `TeeTextIO` to use its existing endpoint, state or callback context.

- `TeeTextIO.fileno` (function/method, line 434): Expose the original stream file descriptor for compatible consumers. **Why:** Routes normal output, errors, Btrfs/mbuffer streams and final summaries to separate files without changing the workflow result. Scoped within `TeeTextIO` to use its existing endpoint, state or callback context.

- `TeeTextIO.writable` (function/method, line 437): Advertise that the tee wrapper accepts text writes. **Why:** Routes normal output, errors, Btrfs/mbuffer streams and final summaries to separate files without changing the workflow result. Scoped within `TeeTextIO` to use its existing endpoint, state or callback context.

- `TeeTextIO.__getattr__` (function/method, line 440): Delegate other stream attributes to the original stream. **Why:** Routes normal output, errors, Btrfs/mbuffer streams and final summaries to separate files without changing the workflow result. Scoped within `TeeTextIO` to use its existing endpoint, state or callback context.

- `terminal_stdout` (function/method, line 448): Return the real terminal stdout, bypassing the run-log tee wrapper. **Why:** Routes normal output, errors, Btrfs/mbuffer streams and final summaries to separate files without changing the workflow result.

- `terminal_stderr` (function/method, line 454): Return the real terminal stderr, bypassing the run-log tee wrapper. **Why:** Routes normal output, errors, Btrfs/mbuffer streams and final summaries to separate files without changing the workflow result.

- `get_logger` (function/method, line 462): Return the active logger, if file logging is enabled. **Why:** Routes normal output, errors, Btrfs/mbuffer streams and final summaries to separate files without changing the workflow result.

- `active_logger` (function/method, line 469): Temporarily install a run logger and tee app output to files. **Why:** Routes normal output, errors, Btrfs/mbuffer streams and final summaries to separate files without changing the workflow result.

- `create_run_logger` (function/method, line 505): Create a logger when log_dir is configured; otherwise return None. **Why:** Routes normal output, errors, Btrfs/mbuffer streams and final summaries to separate files without changing the workflow result.

- `tee_pipe_to_log` (function/method, line 527): Start a thread that reads bytes from a process pipe and logs them live. **Why:** Routes normal output, errors, Btrfs/mbuffer streams and final summaries to separate files without changing the workflow result.

- `tee_pipe_to_log._reader` (function/method, line 546): Read pipe chunks in a background thread, capture/log them and optionally mirror them without blocking the streaming pipeline. **Why:** Routes normal output, errors, Btrfs/mbuffer streams and final summaries to separate files without changing the workflow result. Scoped within `tee_pipe_to_log` to use its existing endpoint, state or callback context.

## `timeshift_btrfs_sync/mail.py`

**Role:** Current source/build entry. Optional email notifications for timeshift-btrfs-sync.

**Why:** Formats and sends optional status mail with bounded attachments while preserving the underlying backup outcome.

- `MailConfig` (class, line 23): SMTP or local mailx settings for optional email notifications. **Why:** Formats and sends optional status mail with bounded attachments while preserving the underlying backup outcome. **0.2.23:** `max_attachment_bytes` defaults to 5000000.

- `MailConfig.resolved_password` (function/method, line 63): Return password from config value or password_file. **Why:** Formats and sends optional status mail with bounded attachments while preserving the underlying backup outcome. Scoped within `MailConfig` to use its existing endpoint, state or callback context.

- `_subject` (function/method, line 72): Create a short readable subject line. **Why:** Formats and sends optional status mail with bounded attachments while preserving the underlying backup outcome. **0.2.20:** `WARNING` for the warning state.

- `_held_back_lines` (function/method, line 83): Lines for held-back items and failed notification channels. **Why:** The fallback body and the summary-file body both show them.

- `_body` (function/method, line 96): Create a fallback plain-text email body from the status payload. **Why:** Formats and sends optional status mail with bounded attachments while preserving the underlying backup outcome.

- `_success_body_from_paths` (function/method, line 128): Return the text content of the non-empty .succes file, if present. **Why:** Formats and sends optional status mail with bounded attachments while preserving the underlying backup outcome.

- `_filter_attachments` (function/method, line 145): Return existing attachment paths and human-readable skipped reasons. **Why:** Formats and sends optional status mail with bounded attachments while preserving the underlying backup outcome.

- `_attach_file` (function/method, line 175): Attach one file to an EmailMessage. **Why:** Formats and sends optional status mail with bounded attachments while preserving the underlying backup outcome.

- `send_status` (function/method, line 243): Send one optional status email through the selected SMTP or local mailx backend. **Why:** Formats and sends optional status mail with bounded attachments while preserving the underlying backup outcome. Implicit TLS and STARTTLS always use `ssl.create_default_context()` (certificate and host-name verification on); `mail.tls_ca_file` only adds a trusted private CA. Without an explicit context, smtplib would not verify the server, exposing the password and attached logs. **0.2.20:** puts notification problems before a summary-file body, because they happen after that file was written.


- `MailConfig.recipients` (function/method, line 59): Use an explicit single recipient, otherwise preserve the existing recipient list. **Why:** Keeps mail transport selection explicit, preserves shared notification content, and handles local utility failures without changing the backup result.

- `validate_mailx_address` (function/method, line 186): Accept plain mailboxes/local users, excluding mailx file, pipe and option syntax. **Why:** Keeps mail transport selection explicit, preserves shared notification content, and handles local utility failures without changing the backup result.

- `_mailx_flavor` (function/method, line 192): Identify attachment syntax without sending a message or opening a mailbox. **Why:** Keeps mail transport selection explicit, preserves shared notification content, and handles local utility failures without changing the backup result.

- `_send_mailx` (function/method, line 205): Submit one notification through local mailx/mail; never retry via another transport. **Why:** Keeps mail transport selection explicit, preserves shared notification content, and handles local utility failures without changing the backup result.
## `timeshift_btrfs_sync/maintenance.py`

**Role:** Current source/build entry. Guarded maintenance commands for state and lock files.

**Why:** Restricts state/lock cleanup to exact configured files, verifies their shape and requires confirmations before removal.

- `_confirm_or_raise` (function/method, line 21): Require an exact typed confirmation before destructive maintenance. **Why:** Restricts state/lock cleanup to exact configured files, verifies their shape and requires confirmations before removal.

- `_safe_configured_file` (function/method, line 29): Return a normalized configured file path or raise for unsafe targets. **Why:** Restricts state/lock cleanup to exact configured files, verifies their shape and requires confirmations before removal.

- `_looks_like_state_file` (function/method, line 44): Return True when an existing file appears to be ts-btrfs state. **Why:** Restricts state/lock cleanup to exact configured files, verifies their shape and requires confirmations before removal.

- `_looks_like_lock_file` (function/method, line 63): Return True when an existing file looks like this app's simple lock file. **Why:** Restricts state/lock cleanup to exact configured files, verifies their shape and requires confirmations before removal.

- `_print_header` (function/method, line 77): Print the common maintenance command warning block. **Why:** Restricts state/lock cleanup to exact configured files, verifies their shape and requires confirmations before removal.

- `_require_real_confirmation` (function/method, line 90): Require real-mode flags and typed confirmations. **Why:** Restricts state/lock cleanup to exact configured files, verifies their shape and requires confirmations before removal.

- `clear_state_file` (function/method, line 110): Remove the configured state.json file after explicit confirmation. **Why:** Restricts state/lock cleanup to exact configured files, verifies their shape and requires confirmations before removal.

- `delete_lock_file` (function/method, line 160): Delete the configured lock file when no running process holds it. **Why:** Restricts state/lock cleanup to exact configured files, verifies their shape and requires confirmations before removal.

## `timeshift_btrfs_sync/models.py`

**Role:** Current source/build entry. Shared dataclasses for snapshots and subvolumes.

**Why:** Provides shared snapshot identities and tag formatting so inventory, state, planning and workflows interpret the same data.

- `SubvolumeMeta` (class, line 9): Metadata for one Btrfs subvolume inside one Timeshift snapshot. **Why:** Provides shared snapshot identities and tag formatting so inventory, state, planning and workflows interpret the same data.

- `send_stream_uuid` (function/method, line 21): Return the UUID identity carried when ``meta`` is sent by Btrfs. **Why:** Provides shared snapshot identities and tag formatting so inventory, state, planning and workflows interpret the same data.

- `SnapshotMeta` (class, line 35): Metadata for one Timeshift snapshot. **Why:** Provides shared snapshot identities and tag formatting so inventory, state, planning and workflows interpret the same data.

- `SnapshotMeta.sort_key` (function/method, line 45): Timeshift timestamp names sort oldest-to-newest lexically. **Why:** Provides shared snapshot identities and tag formatting so inventory, state, planning and workflows interpret the same data. Scoped within `SnapshotMeta` to use its existing endpoint, state or callback context.

- `tags_text` (function/method, line 51): Return compact human text for Timeshift tags. **Why:** Provides shared snapshot identities and tag formatting so inventory, state, planning and workflows interpret the same data.

## `timeshift_btrfs_sync/monitor.py`

**Role:** Current source/build entry. Optional per-config MQTT monitoring and honest snapshot-date progress.

**Why:** Counts complete snapshot dates and replans remaining work without resetting completed history; publishes per-config MQTT/HA telemetry on a daemon worker after flock succeeds, with bounded final drain and duplicate-only events.

- `MonitorConfig` (class, line 25): Independent live status options; broker/auth/QoS come from [mqtt]. **Why:** Combines the existing complete-date plan with cumulative real traffic and whole-CLI runtime, keeps MQTT work asynchronous, and preserves last-success history independently from later failed runs.

- `utc_now` (function/method, line 42): Return an offset-aware UTC timestamp for consumers in any timezone. **Why:** Combines the existing complete-date plan with cumulative real traffic and whole-CLI runtime, keeps MQTT work asynchronous, and preserves last-success history independently from later failed runs.

- `backup_identity` (function/method, line 47): Hash hostname plus canonical config path so equal filenames stay distinct. **Why:** Combines the existing complete-date plan with cumulative real traffic and whole-CLI runtime, keeps MQTT work asynchronous, and preserves last-success history independently from later failed runs.

- `SnapshotProgress` (class, line 54): Track completed dates plus the current remaining plan, without byte probes. **Why:** Combines the existing complete-date plan with cumulative real traffic and whole-CLI runtime, keeps MQTT work asynchronous, and preserves last-success history independently from later failed runs.

- `SnapshotProgress.__init__` (function/method, line 57): Start with an unknown total until the existing inventory/plan is ready. **Why:** Combines the existing complete-date plan with cumulative real traffic and whole-CLI runtime, keeps MQTT work asynchronous, and preserves last-success history independently from later failed runs.

- `SnapshotProgress.replan` (function/method, line 68): Replace only remaining work; changed tags cannot erase completed dates. **Why:** Combines the existing complete-date plan with cumulative real traffic and whole-CLI runtime, keeps MQTT work asynchronous, and preserves last-success history independently from later failed runs.

- `SnapshotProgress.current` (function/method, line 74): Expose the active date/payload while a long send is running. **Why:** Combines the existing complete-date plan with cumulative real traffic and whole-CLI runtime, keeps MQTT work asynchronous, and preserves last-success history independently from later failed runs.

- `SnapshotProgress.payload_done` (function/method, line 79): Count confirmed payload bytes once; a partial date is not completed. **Why:** Combines the existing complete-date plan with cumulative real traffic and whole-CLI runtime, keeps MQTT work asynchronous, and preserves last-success history independently from later failed runs.

- `SnapshotProgress.complete` (function/method, line 84): Count a date only after all configured payloads and info.json succeed. **Why:** Combines the existing complete-date plan with cumulative real traffic and whole-CLI runtime, keeps MQTT work asynchronous, and preserves last-success history independently from later failed runs.

- `SnapshotProgress.drop` (function/method, line 91): Record a source-unavailable/skipped date without pretending it transferred. **Why:** Combines the existing complete-date plan with cumulative real traffic and whole-CLI runtime, keeps MQTT work asynchronous, and preserves last-success history independently from later failed runs.

- `SnapshotProgress.invalidate` (function/method, line 99): Remove a failed whole-date version before existing recovery retries it. **Why:** Combines the existing complete-date plan with cumulative real traffic and whole-CLI runtime, keeps MQTT work asynchronous, and preserves last-success history independently from later failed runs.

- `SnapshotProgress.view` (function/method, line 105): Build the same immutable counter view for CLI, heartbeat and last result. **Why:** Combines the existing complete-date plan with cumulative real traffic and whole-CLI runtime, keeps MQTT work asynchronous, and preserves last-success history independently from later failed runs.

- `SnapshotProgress._emit` (function/method, line 119): Observers cannot turn monitoring problems into failed backup operations. **Why:** Combines the existing complete-date plan with cumulative real traffic and whole-CLI runtime, keeps MQTT work asynchronous, and preserves last-success history independently from later failed runs.

- `report_progress` (function/method, line 245): Forward main-thread progress to its active per-run monitor, when enabled. **Why:** Combines the existing complete-date plan with cumulative real traffic and whole-CLI runtime, keeps MQTT work asynchronous, and preserves last-success history independently from later failed runs.

- `report_phase` (function/method, line 252): Keep heartbeats alive during inventory, Timeshift waiting and cleanup. **Why:** Combines the existing complete-date plan with cumulative real traffic and whole-CLI runtime, keeps MQTT work asynchronous, and preserves last-success history independently from later failed runs.

- `discovery_messages` (function/method, line 265): Describe one HA device per backup, with expiring live and durable result sensors. **Why:** Combines the existing complete-date plan with cumulative real traffic and whole-CLI runtime, keeps MQTT work asynchronous, and preserves last-success history independently from later failed runs.

- `LiveMonitor` (class, line 311): Publish status asynchronously; flock and backup success never depend on MQTT. **Why:** Combines the existing complete-date plan with cumulative real traffic and whole-CLI runtime, keeps MQTT work asynchronous, and preserves last-success history independently from later failed runs.

- `LiveMonitor.__init__` (function/method, line 314): Capture public identity and metrics without connecting on the backup thread. **Why:** Combines the existing complete-date plan with cumulative real traffic and whole-CLI runtime, keeps MQTT work asynchronous, and preserves last-success history independently from later failed runs.

- `LiveMonitor.payload` (function/method, line 341): Snapshot public metrics under the lock without including config secrets/paths. **Why:** Combines the existing complete-date plan with cumulative real traffic and whole-CLI runtime, keeps MQTT work asynchronous, and preserves last-success history independently from later failed runs.

- `LiveMonitor.update` (function/method, line 378): Coalesce progress immediately; socket work stays on one bounded worker. **Why:** Combines the existing complete-date plan with cumulative real traffic and whole-CLI runtime, keeps MQTT work asynchronous, and preserves last-success history independently from later failed runs.

- `LiveMonitor.event` (function/method, line 384): Queue a non-retained lifecycle event, independently from notifications. **Why:** Combines the existing complete-date plan with cumulative real traffic and whole-CLI runtime, keeps MQTT work asynchronous, and preserves last-success history independently from later failed runs.

- `LiveMonitor.__enter__` (function/method, line 393): Activate only after the real sync lock has been acquired. **Why:** Combines the existing complete-date plan with cumulative real traffic and whole-CLI runtime, keeps MQTT work asynchronous, and preserves last-success history independently from later failed runs. **0.2.20:** clears the held-back list, because a real run starts here before the logging wrapper.

- `LiveMonitor._start_worker` (function/method, line 406): Launch at most one daemon; missing paho/broker access cannot block sync. **Why:** Combines the existing complete-date plan with cumulative real traffic and whole-CLI runtime, keeps MQTT work asynchronous, and preserves last-success history independently from later failed runs. **0.2.20:** a worker that cannot start is held back.

- `LiveMonitor.__exit__` (function/method, line 416): Publish the truthful terminal result and bound final drain to one second. **Why:** Combines the existing complete-date plan with cumulative real traffic and whole-CLI runtime, keeps MQTT work asynchronous, and preserves last-success history independently from later failed runs. **0.2.20:** a run with held-back items publishes `status: warning`, `warnings`, exit code 4 and the event `completed_with_warnings`.

- `LiveMonitor._worker` (function/method, line 454): Emit heartbeat/changes with retryable, rate-limited broker failures. **Why:** Combines the existing complete-date plan with cumulative real traffic and whole-CLI runtime, keeps MQTT work asynchronous, and preserves last-success history independently from later failed runs.

- `duplicate_event` (function/method, line 491): Report a refused launch on events only; never overwrite its live owner/result. **Why:** Combines the existing complete-date plan with cumulative real traffic and whole-CLI runtime, keeps MQTT work asynchronous, and preserves last-success history independently from later failed runs.


- `transfer_reporter` (function/method, line 257): Bind this run's byte observer before relaying one real send stream. **Why:** Combines the existing complete-date plan with cumulative real traffic and whole-CLI runtime, keeps MQTT work asynchronous, and preserves last-success history independently from later failed runs.

- `LiveMonitor.begin_transfer` (function/method, line 363): Count every actual attempted byte once, including failed/retried streams. **Why:** Combines the existing complete-date plan with cumulative real traffic and whole-CLI runtime, keeps MQTT work asynchronous, and preserves last-success history independently from later failed runs.

- `LiveMonitor.begin_transfer.observe` (function/method, line 369): Coalesce cumulative per-attempt measurements without resetting prior traffic. **Why:** Combines the existing complete-date plan with cumulative real traffic and whole-CLI runtime, keeps MQTT work asynchronous, and preserves last-success history independently from later failed runs.

- `CleanupProgress` (class, line 127): Count confirmed date cleanup jobs; paired sides together form one job. **Why:** Keeps optional reporting separate from deletion authorization, retains confirmed history across changed inventories, and exposes honest whole-date work counts.

- `CleanupProgress.__init__` (function/method, line 132): Keep unknown groups unknown until inventory supplies their candidates. **Why:** Keeps optional reporting separate from deletion authorization, retains confirmed history across changed inventories, and exposes honest whole-date work counts.

- `CleanupProgress.configure` (function/method, line 146): Declare requested cleanup before transfers, without authorizing deletion. **Why:** Keeps optional reporting separate from deletion authorization, retains confirmed history across changed inventories, and exposes honest whole-date work counts.

- `CleanupProgress.plan` (function/method, line 152): Replace one remaining group while retaining confirmed completed history. **Why:** Keeps optional reporting separate from deletion authorization, retains confirmed history across changed inventories, and exposes honest whole-date work counts.

- `CleanupProgress.current` (function/method, line 162): Expose the currently evaluated date even when a guard refuses deletion. **Why:** Keeps optional reporting separate from deletion authorization, retains confirmed history across changed inventories, and exposes honest whole-date work counts.

- `CleanupProgress.complete` (function/method, line 167): Advance only after all required actions are confirmed; retain blocked work. **Why:** Keeps optional reporting separate from deletion authorization, retains confirmed history across changed inventories, and exposes honest whole-date work counts.

- `CleanupProgress.finish` (function/method, line 180): Finish reporting without converting remaining or unknown work into success. **Why:** Keeps optional reporting separate from deletion authorization, retains confirmed history across changed inventories, and exposes honest whole-date work counts.

- `CleanupProgress.view` (function/method, line 186): Return aggregate and per-group counters without claiming physical subvolume counts. **Why:** Keeps optional reporting separate from deletion authorization, retains confirmed history across changed inventories, and exposes honest whole-date work counts.

- `CleanupProgress._emit` (function/method, line 214): Keep optional observers outside the backup's success and safety decisions. **Why:** Keeps optional reporting separate from deletion authorization, retains confirmed history across changed inventories, and exposes honest whole-date work counts.

- `cleanup_progress` (function/method, line 228): Return this run's optional main-thread tracker, with no MQTT or inventory I/O. **Why:** Keeps optional reporting separate from deletion authorization, retains confirmed history across changed inventories, and exposes honest whole-date work counts.

- `configure_run` (function/method, line 234): Initialize work metrics after the existing real-run lock is held. **Why:** Keeps optional reporting separate from deletion authorization, retains confirmed history across changed inventories, and exposes honest whole-date work counts.
## `timeshift_btrfs_sync/mqtt.py`

**Role:** Current source/build entry. Shared optional MQTT notification and live-monitor batch publishing.

**Why:** Publishes optional JSON status through a lazily imported MQTT dependency so installations without MQTT remain usable.

- `MQTTConfig` (class, line 17): MQTT broker and publish settings. **Why:** Publishes optional JSON status through a lazily imported MQTT dependency so installations without MQTT remain usable.

- `MQTTConfig.resolved_password` (function/method, line 39): Return password from config value or password_file. **Why:** Publishes optional JSON status through a lazily imported MQTT dependency so installations without MQTT remain usable. Scoped within `MQTTConfig` to use its existing endpoint, state or callback context.

- `publish_status` (function/method, line 49): Publish one JSON MQTT status message. **Why:** Publishes optional JSON status through a lazily imported MQTT dependency so installations without MQTT remain usable.

- `publish_messages` (function/method, line 62): Publish a batch through one broker connection with its network loop active. **Why:** Publishes optional JSON status through a lazily imported MQTT dependency so installations without MQTT remain usable.

## `timeshift_btrfs_sync/notify.py`

**Role:** Current source/build entry. Shared notification payload helpers.

**Why:** Builds a consistent status payload for both mail and MQTT so outcome reporting cannot drift between channels.

- `utc_timestamp` (function/method, line 10): Return a compact ISO-8601 UTC timestamp for notifications. **Why:** Builds a consistent status payload for both mail and MQTT so outcome reporting cannot drift between channels.

- `build_notification_payload` (function/method, line 16): Build the shared status payload used by MQTT and email. **Why:** Builds a consistent status payload for both mail and MQTT so outcome reporting cannot drift between channels.

## `timeshift_btrfs_sync/paths.py`

**Role:** Current source/build entry. Canonical path normalization and containment rules.

**Why:** Centralizes POSIX normalization, symlink-aware local containment and mount-aware Btrfs path mapping to keep ownership guards consistent.

- `normalize_source_path` (function/method, line 13): Normalize POSIX path text while preserving an intentionally empty value. **Why:** Centralizes POSIX normalization, symlink-aware local containment and mount-aware Btrfs path mapping to keep ownership guards consistent.

- `is_same_or_under` (function/method, line 23): Return true when ``path`` equals ``root`` or is below it. **Why:** Centralizes POSIX normalization, symlink-aware local containment and mount-aware Btrfs path mapping to keep ownership guards consistent.

- `is_local_same_or_under` (function/method, line 35): Return true when one local path resolves to ``root`` or below it. **Why:** Centralizes POSIX normalization, symlink-aware local containment and mount-aware Btrfs path mapping to keep ownership guards consistent.

- `is_under` (function/method, line 55): Return true only when ``path`` is strictly below ``root``. **Why:** Centralizes POSIX normalization, symlink-aware local containment and mount-aware Btrfs path mapping to keep ownership guards consistent.

- `listed_path_to_absolute` (function/method, line 67): Resolve one Btrfs-list path below a mounted root. **Why:** Centralizes POSIX normalization, symlink-aware local containment and mount-aware Btrfs path mapping to keep ownership guards consistent.

- `sort_deepest_first` (function/method, line 115): Deduplicate and order paths for child-before-parent deletion. **Why:** Centralizes POSIX normalization, symlink-aware local containment and mount-aware Btrfs path mapping to keep ownership guards consistent.

## `timeshift_btrfs_sync/payload_stats.py`

**Role:** Current source/build entry. Normalized source/destination payload statistics for Btrfs snapshot trees.

**Why:** Compares source-cache/direct-send and destination payload inventories so destructive cleanup reports explain what the selected trees contain.

- `PayloadTreeStats` (class, line 30): Normalized payload/container counts for one source or destination tree. **Why:** Compares source-cache/direct-send and destination payload inventories so destructive cleanup reports explain what the selected trees contain.

- `PayloadTreeStats.total_payload` (property, line 47): Return the number of real cached/received payload subvolumes. **Why:** Compares source-cache/direct-send and destination payload inventories so destructive cleanup reports explain what the selected trees contain. Scoped within `PayloadTreeStats` to use its existing endpoint, state or callback context.

- `PayloadTreeStats.total_cache_payload` (property, line 53): Return how many source payloads came from app-owned source cache. **Why:** Compares source-cache/direct-send and destination payload inventories so destructive cleanup reports explain what the selected trees contain. Scoped within `PayloadTreeStats` to use its existing endpoint, state or callback context.

- `PayloadTreeStats.total_direct_payload` (property, line 59): Return how many source payloads came from protected Timeshift originals. **Why:** Compares source-cache/direct-send and destination payload inventories so destructive cleanup reports explain what the selected trees contain. Scoped within `PayloadTreeStats` to use its existing endpoint, state or callback context.

- `normalize_path` (function/method, line 65): Normalize paths so source/destination comparisons ignore trailing slashes. **Why:** Compares source-cache/direct-send and destination payload inventories so destructive cleanup reports explain what the selected trees contain.

- `_relative_parts` (function/method, line 71): Return path parts relative to root, or None if path is outside root. **Why:** Compares source-cache/direct-send and destination payload inventories so destructive cleanup reports explain what the selected trees contain.

- `_recount_payload` (function/method, line 85): Rebuild per-subvolume counters from the normalized payload set. **Why:** Compares source-cache/direct-send and destination payload inventories so destructive cleanup reports explain what the selected trees contain.

- `_add_payload` (function/method, line 93): Add a payload entry when relative parts end in a configured subvolume name. **Why:** Compares source-cache/direct-send and destination payload inventories so destructive cleanup reports explain what the selected trees contain.

- `source_send_cache_stats` (function/method, line 106): Classify source send-cache subvolumes into payload and helper counts. **Why:** Compares source-cache/direct-send and destination payload inventories so destructive cleanup reports explain what the selected trees contain.

- `destination_payload_stats` (function/method, line 129): Classify destination target subvolumes into received payload counts. **Why:** Compares source-cache/direct-send and destination payload inventories so destructive cleanup reports explain what the selected trees contain.

- `direct_send_payload_stats` (function/method, line 152): Return payload entries streamed directly from protected Timeshift originals. **Why:** Compares source-cache/direct-send and destination payload inventories so destructive cleanup reports explain what the selected trees contain.

- `merge_source_payload_stats` (function/method, line 184): Merge app-cache and protected direct-send payload into one source view. **Why:** Compares source-cache/direct-send and destination payload inventories so destructive cleanup reports explain what the selected trees contain.

- `PayloadMatchStats` (class, line 207): Comparison between source send payload and destination received payload. **Why:** Compares source-cache/direct-send and destination payload inventories so destructive cleanup reports explain what the selected trees contain.

- `PayloadMatchStats.source_only` (property, line 214): Return source payload entries not present on the destination. **Why:** Compares source-cache/direct-send and destination payload inventories so destructive cleanup reports explain what the selected trees contain. Scoped within `PayloadMatchStats` to use its existing endpoint, state or callback context.

- `PayloadMatchStats.destination_only` (property, line 220): Return destination payload entries not present on the source side. **Why:** Compares source-cache/direct-send and destination payload inventories so destructive cleanup reports explain what the selected trees contain. Scoped within `PayloadMatchStats` to use its existing endpoint, state or callback context.

- `PayloadMatchStats.ok` (property, line 226): Return True when source send payload and destination payload match. **Why:** Compares source-cache/direct-send and destination payload inventories so destructive cleanup reports explain what the selected trees contain. Scoped within `PayloadMatchStats` to use its existing endpoint, state or callback context.

- `compare_payloads` (function/method, line 232): Return normalized source/destination payload comparison stats. **Why:** Compares source-cache/direct-send and destination payload inventories so destructive cleanup reports explain what the selected trees contain.

- `_format_count_line` (function/method, line 238): Return an aligned summary line. **Why:** Compares source-cache/direct-send and destination payload inventories so destructive cleanup reports explain what the selected trees contain.

- `render_payload_match` (function/method, line 244): Render the source/destination payload comparison block. **Why:** Compares source-cache/direct-send and destination payload inventories so destructive cleanup reports explain what the selected trees contain.

## `timeshift_btrfs_sync/planning.py`

**Role:** Current source/build entry. Pure workflow planning from a combined backup inventory.

**Why:** Describes workflow intent without executing commands, preserving chronological transfer and safe source/destination/cache/state action order.

- `ActionKind` (class, line 17): Enumerate supported workflow operations so plans and handler dispatch agree on action identity. **Why:** Describes workflow intent without executing commands, preserving chronological transfer and safe source/destination/cache/state action order.

- `WorkflowAction` (class, line 29): Represent one immutable action with its kind, snapshot/subvolume identity and operation payload. **Why:** Describes workflow intent without executing commands, preserving chronological transfer and safe source/destination/cache/state action order.

- `WorkflowPlan` (class, line 37): Collect the named ordered action queue used by real execution or preview. **Why:** Describes workflow intent without executing commands, preserving chronological transfer and safe source/destination/cache/state action order.

- `WorkflowPlan.add` (function/method, line 41): Append one typed action with snapshot/subvolume identity and payload and return that action. **Why:** Describes workflow intent without executing commands, preserving chronological transfer and safe source/destination/cache/state action order. Scoped within `WorkflowPlan` to use its existing endpoint, state or callback context.

- `plan_sync_queue` (function/method, line 53): Plan the oldest-to-newest sync queue without executing operations. **Why:** Describes workflow intent without executing commands, preserving chronological transfer and safe source/destination/cache/state action order.

- `plan_snapshot_recovery` (function/method, line 80): Plan one whole-date recovery in cache, destination, then state order. **Why:** Describes workflow intent without executing commands, preserving chronological transfer and safe source/destination/cache/state action order.

- `plan_prune_snapshot` (function/method, line 90): Plan one retention deletion in source/destination/cache/state order. **Why:** Describes workflow intent without executing commands, preserving chronological transfer and safe source/destination/cache/state action order.

- `plan_destroy_targets` (function/method, line 118): Plan named endpoint/root destruction in the caller-provided order. **Why:** Describes workflow intent without executing commands, preserving chronological transfer and safe source/destination/cache/state action order.

## `timeshift_btrfs_sync/preflight.py`

**Role:** Current source/build entry. Sync path preflight checks.

**Why:** Checks protected Timeshift paths, managed Btrfs roots and helper/lock paths before mutation while keeping strict sync previews from creating them.

- `PathPreflightError` (class, line 44): Raised before any destructive/creating sync work when required paths fail. **Why:** Checks protected Timeshift paths, managed Btrfs roots and helper/lock paths before mutation while keeping strict sync previews from creating them.

- `PathCheck` (class, line 49): One configured path availability result. **Why:** Checks protected Timeshift paths, managed Btrfs roots and helper/lock paths before mutation while keeping strict sync previews from creating them.

- `_shell_words` (function/method, line 60): Return a shell-safe string for configured command-prefix words. **Why:** Checks protected Timeshift paths, managed Btrfs roots and helper/lock paths before mutation while keeping strict sync previews from creating them.

- `_parse_path_check_output` (function/method, line 66): Parse source-path preflight sentinel lines into structured checks. **Why:** Checks protected Timeshift paths, managed Btrfs roots and helper/lock paths before mutation while keeping strict sync previews from creating them.

- `_source_snapshot_root_script` (function/method, line 99): Build a source script that validates Timeshift-owned source.snapshot_root. **Why:** Checks protected Timeshift paths, managed Btrfs roots and helper/lock paths before mutation while keeping strict sync previews from creating them.

- `_cache_root_check_script` (function/method, line 167): Build a source script that validates or creates source.cache_root. **Why:** Checks protected Timeshift paths, managed Btrfs roots and helper/lock paths before mutation while keeping strict sync previews from creating them.

- `_combined_source_path_check_script` (function/method, line 243): Run both source-root preflight checks inside one source command. **Why:** Checks protected Timeshift paths, managed Btrfs roots and helper/lock paths before mutation while keeping strict sync previews from creating them.

- `_source_path_checks` (function/method, line 367): Check/create both source roots with at most one SSH command. **Why:** Checks protected Timeshift paths, managed Btrfs roots and helper/lock paths before mutation while keeping strict sync previews from creating them. **0.2.17:** composed from `source_path_check_script` and `parse_source_path_checks`; behaviour unchanged for `test-source` and `preflight`.

- `source_path_check_script` (function/method, line 275): Return the combined source-root check script and whether `cache_root` is invalid by configuration. **Why:** lets `sync` embed the exact same checks in its single SSH startup session.

- `parse_source_path_checks` (function/method, line 312): Turn the check script's output, status and stderr into path checks, adding failures for a missing snapshot result, a non-zero status or an invalid cache path. **Why:** the same interpretation whether the checks ran alone or inside the startup session.

- `_parent_of_path` (function/method, line 383): Return the immediate parent path used for exact-path creation checks. **Why:** Checks protected Timeshift paths, managed Btrfs roots and helper/lock paths before mutation while keeping strict sync previews from creating them.

- `_local_btrfs_result` (function/method, line 390): Run one local destination sudo+btrfs command for preflight checks. **Why:** Checks protected Timeshift paths, managed Btrfs roots and helper/lock paths before mutation while keeping strict sync previews from creating them.

- `_compact_process_error` (function/method, line 403): Return compact stderr/stdout text from a failed subprocess. **Why:** Checks protected Timeshift paths, managed Btrfs roots and helper/lock paths before mutation while keeping strict sync previews from creating them.

- `_compact_os_error` (function/method, line 410): Return compact text for local filesystem creation errors. **Why:** Checks protected Timeshift paths, managed Btrfs roots and helper/lock paths before mutation while keeping strict sync previews from creating them.

- `_print_check_block` (function/method, line 416): Print one human-readable preflight result block. **Why:** Checks protected Timeshift paths, managed Btrfs roots and helper/lock paths before mutation while keeping strict sync previews from creating them.

- `_raise_for_failed_checks` (function/method, line 431): Raise a hard preflight error when any check failed. **Why:** Checks protected Timeshift paths, managed Btrfs roots and helper/lock paths before mutation while keeping strict sync previews from creating them.

- `ensure_local_helper_dir` (function/method, line 441): Ensure one local helper directory exists. **Why:** Checks protected Timeshift paths, managed Btrfs roots and helper/lock paths before mutation while keeping strict sync previews from creating them.

- `prepare_lock_path` (function/method, line 595): Create/verify the lock directory before other sync/prune directories. **Why:** Checks protected Timeshift paths, managed Btrfs roots and helper/lock paths before mutation while keeping strict sync previews from creating them.

- `prepare_destination_helper_paths` (function/method, line 627): Create/verify local destination helper folders used by sync/prune. **Why:** Checks protected Timeshift paths, managed Btrfs roots and helper/lock paths before mutation while keeping strict sync previews from creating them.

- `_local_target_path_check` (function/method, line 674): Check/create destination.target_root locally. **Why:** Checks protected Timeshift paths, managed Btrfs roots and helper/lock paths before mutation while keeping strict sync previews from creating them.

- `check_required_sync_paths` (function/method, line 816): Verify/create required configured roots before manual snapshot creation or send. **Why:** Checks protected Timeshift paths, managed Btrfs roots and helper/lock paths before mutation while keeping strict sync previews from creating them. **0.2.17:** `source_results` takes source checks already run in the SSH startup session; only the local destination checks run here then.

## `timeshift_btrfs_sync/reconciliation.py`

**Role:** Current source/build entry. Reconcile proven pairs and retire authorized one-sided cache/destination leftovers.

**Why:** Repairs complete missing UUID-proven repository pairs before source cache and destination-only cleanup with a newest-confirmed upper limit and no lower date bound; dedicated managed roots, live identities, counterpart absence, confirmed state upper limit, protected dates, dry-run and explicit deletion consent keep ambiguous or active data intact.

- `ReconciliationContext` (class, line 28): One validated inventory generation shared by recovery and bounded cleanup. **Why:** Repairs complete missing UUID-proven repository pairs before source cache and destination-only cleanup with a newest-confirmed upper limit and no lower date bound; dedicated managed roots, live identities, counterpart absence, confirmed state upper limit, protected dates, dry-run and explicit deletion consent keep ambiguous or active data intact.

- `RedundantCacheResult` (class, line 39): Keep one-sided repository cleanup outcomes separate from paired/state deletion. **Why:** Repairs complete missing UUID-proven repository pairs before source cache and destination-only cleanup with a newest-confirmed upper limit and no lower date bound; dedicated managed roots, live identities, counterpart absence, confirmed state upper limit, protected dates, dry-run and explicit deletion consent keep ambiguous or active data intact.

- `refresh_repository_indexes` (function/method, line 72): Reuse scoped discovery so date-container children cannot be missing from reconciliation indexes. **Why:** Repairs complete missing UUID-proven repository pairs before source cache and destination-only cleanup with a newest-confirmed upper limit and no lower date bound; dedicated managed roots, live identities, counterpart absence, confirmed state upper limit, protected dates, dry-run and explicit deletion consent keep ambiguous or active data intact. With `dry_run=True` only, a cache root or destination `snapshots` root that an exact `test -e` proves absent is represented as an empty `root_missing` index, so a first-time `sync --dry-run --prune` preview succeeds; real runs still fail closed. **0.2.16:** reuses complete inventory indexes (`tree_complete`) for both source roots, reading only `btrfs filesystem show` for the Timeshift UUID check, and reuses the run's destination index when given; the full discovery remains the fallback. **0.2.19:** the UUID comes from the inventory's `snapshot_filesystem` (findmnt, same session) or one findmnt read when absent, instead of `btrfs filesystem show <snapshot_root>`, which failed on non-mountpoints and silently skipped the check; a check that cannot run is now printed. **0.2.20:** uses `require_timeshift_filesystem_match`: an unknown UUID on either side is an error, as a mismatch is.

- `_reusable_inventory_index` (function/method, line 49): True when an inventory index is tree-complete, error-free and its root exists. **Why:** only then does a second full discovery add nothing.

- `_without_root_entry` (function/method, line 55): Copy an index without the root's own metadata. **Why:** scoped discovery never returns the root itself; reused indexes must look the same to retention and cleanup. **0.2.18:** the removed root entry is kept as `root_meta`, so the send cache does not read the root again over SSH.

- `_dry_run_repository_not_created` (function/method, line 391): Return True when a dry-run preview has already proven the cache or destination root absent. **Why:** One-sided cleanup previews skip with a clear reason instead of failing while rediscovering a root that does not exist yet.

- `prepare_reconciliation` (function/method, line 150): Load complete scoped Btrfs views and recover missing pairs before retention decisions. **Why:** Repairs complete missing UUID-proven repository pairs before source cache and destination-only cleanup with a newest-confirmed upper limit and no lower date bound; dedicated managed roots, live identities, counterpart absence, confirmed state upper limit, protected dates, dry-run and explicit deletion consent keep ambiguous or active data intact.

- `_destination_date_absent` (function/method, line 173): Prove date absence with ordinary traversal; denied access is never interpreted as absence. **Why:** Repairs complete missing UUID-proven repository pairs before source cache and destination-only cleanup with a newest-confirmed upper limit and no lower date bound; dedicated managed roots, live identities, counterpart absence, confirmed state upper limit, protected dates, dry-run and explicit deletion consent keep ambiguous or active data intact.

- `_protected_cache_dates` (function/method, line 185): Protect tracked dates, explicit exclusions and parents of incomplete transfers. **Why:** Repairs complete missing UUID-proven repository pairs before source cache and destination-only cleanup with a newest-confirmed upper limit and no lower date bound; dedicated managed roots, live identities, counterpart absence, confirmed state upper limit, protected dates, dry-run and explicit deletion consent keep ambiguous or active data intact. **0.2.21:** tracked dates are protected from the untracked-date cleanups; retention decides about them.

- `_confirmed_window` (function/method, line 207): Bound cleanup by state dates that still have complete immutable UUID-confirmed pairs. **Why:** Repairs complete missing UUID-proven repository pairs before source cache and destination-only cleanup with a newest-confirmed upper limit and no lower date bound; dedicated managed roots, live identities, counterpart absence, confirmed state upper limit, protected dates, dry-run and explicit deletion consent keep ambiguous or active data intact.

- `_verified_managed_cache_root` (function/method, line 227): Anchor a dedicated native cache to canonical state paths and complete received UUID pairs. **Why:** Repairs complete missing UUID-proven repository pairs before source cache and destination-only cleanup with a newest-confirmed upper limit and no lower date bound; dedicated managed roots, live identities, counterpart absence, confirmed state upper limit, protected dates, dry-run and explicit deletion consent keep ambiguous or active data intact.

- `_native_identity_matches` (function/method, line 278): Require stable UUID, native ID, readonly state and lineage for either repository side. **Why:** Repairs complete missing UUID-proven repository pairs before source cache and destination-only cleanup with a newest-confirmed upper limit and no lower date bound; dedicated managed roots, live identities, counterpart absence, confirmed state upper limit, protected dates, dry-run and explicit deletion consent keep ambiguous or active data intact.

- `_safe_native_cache_date` (function/method, line 286): Accept a dated RO snapshot or native container of RO snapshots, including partial legacy caches. **Why:** Repairs complete missing UUID-proven repository pairs before source cache and destination-only cleanup with a newest-confirmed upper limit and no lower date bound; dedicated managed roots, live identities, counterpart absence, confirmed state upper limit, protected dates, dry-run and explicit deletion consent keep ambiguous or active data intact.

- `_safe_cache_date` (function/method, line 311): Recheck exact cache UUIDs, native snapshot layout and ordinary entries before deletion. **Why:** Repairs complete missing UUID-proven repository pairs before source cache and destination-only cleanup with a newest-confirmed upper limit and no lower date bound; dedicated managed roots, live identities, counterpart absence, confirmed state upper limit, protected dates, dry-run and explicit deletion consent keep ambiguous or active data intact.

- `cleanup_redundant_cache` (function/method, line 402): After successful sync, delete proven stale native cache dates no newer than the latest pair. **Why:** Repairs complete missing UUID-proven repository pairs before source cache and destination-only cleanup with a newest-confirmed upper limit and no lower date bound; dedicated managed roots, live identities, counterpart absence, confirmed state upper limit, protected dates, dry-run and explicit deletion consent keep ambiguous or active data intact.

- `_verified_destination_root` (function/method, line 502): Anchor destination containment and fresh receiver identities to the verified cache/state job. **Why:** Repairs complete missing UUID-proven repository pairs before source cache and destination-only cleanup with a newest-confirmed upper limit and no lower date bound; dedicated managed roots, live identities, counterpart absence, confirmed state upper limit, protected dates, dry-run and explicit deletion consent keep ambiguous or active data intact.

- `_safe_native_destination_date` (function/method, line 542): Require unchanged native date trees containing only readonly snapshot payloads. **Why:** Repairs complete missing UUID-proven repository pairs before source cache and destination-only cleanup with a newest-confirmed upper limit and no lower date bound; dedicated managed roots, live identities, counterpart absence, confirmed state upper limit, protected dates, dry-run and explicit deletion consent keep ambiguous or active data intact.

- `_refresh_absent_cache_date` (function/method, line 566): Re-prove complete cache inventory and stable root before accepting native date absence. **Why:** Repairs complete missing UUID-proven repository pairs before source cache and destination-only cleanup with a newest-confirmed upper limit and no lower date bound; dedicated managed roots, live identities, counterpart absence, confirmed state upper limit, protected dates, dry-run and explicit deletion consent keep ambiguous or active data intact.

- `cleanup_redundant_destination` (function/method, line 584): After successful sync, remove untracked destination-only RO dates no newer than the newest proven pair. **Why:** Repairs complete missing UUID-proven repository pairs before source cache and destination-only cleanup with a newest-confirmed upper limit and no lower date bound; dedicated managed roots, live identities, counterpart absence, confirmed state upper limit, protected dates, dry-run and explicit deletion consent keep ambiguous or active data intact.


- `cache_cleanup_candidates` (function/method, line 359): Select bounded untracked cache dates; live ownership/absence proofs still follow. **Why:** Keeps optional reporting separate from deletion authorization, retains confirmed history across changed inventories, and exposes honest whole-date work counts.

- `destination_cleanup_candidates` (function/method, line 370): Select bounded receiver-only dates using the existing counterpart and date rules. **Why:** Keeps optional reporting separate from deletion authorization, retains confirmed history across changed inventories, and exposes honest whole-date work counts.
## `timeshift_btrfs_sync/restore.py`

**Role:** Current source/build entry. Restore backed-up snapshots into Timeshift's native Btrfs layout.

**Why:** Validates physical backup dates, metadata, provenance and payload UUIDs before constructing a hidden read-only receive chain and exposing writable Timeshift snapshots.

- `RestoreError` (class, line 52): Raised when backups cannot be imported safely into Timeshift. **Why:** Validates physical backup dates, metadata, provenance and payload UUIDs before constructing a hidden read-only receive chain and exposing writable Timeshift snapshots.

- `TimeshiftOsIdentity` (class, line 57): Timeshift ``info.json`` provenance metadata for one snapshot. **Why:** Validates physical backup dates, metadata, provenance and payload UUIDs before constructing a hidden read-only receive chain and exposing writable Timeshift snapshots.

- `BackupSnapshot` (class, line 66): One validated local or SSH backup snapshot available for restore. **Why:** Validates physical backup dates, metadata, provenance and payload UUIDs before constructing a hidden read-only receive chain and exposing writable Timeshift snapshots.

- `BackupDirectoryRecord` (class, line 77): Ordinary filesystem facts for one backup timestamp directory. **Why:** Validates physical backup dates, metadata, provenance and payload UUIDs before constructing a hidden read-only receive chain and exposing writable Timeshift snapshots.

- `BackupRepository` (class, line 88): Access one local or SSH backup repository through one transport layer. **Why:** Validates physical backup dates, metadata, provenance and payload UUIDs before constructing a hidden read-only receive chain and exposing writable Timeshift snapshots.

- `BackupRepository.from_config` (function/method, line 97): Create the backup endpoint selected by restore.mode. **Why:** Validates physical backup dates, metadata, provenance and payload UUIDs before constructing a hidden read-only receive chain and exposing writable Timeshift snapshots. Scoped within `BackupRepository` to use its existing endpoint, state or callback context.

- `BackupRepository.root` (property, line 109): Resolve the configured backup root as POSIX path text on its selected endpoint. **Why:** Validates physical backup dates, metadata, provenance and payload UUIDs before constructing a hidden read-only receive chain and exposing writable Timeshift snapshots. Scoped within `BackupRepository` to use its existing endpoint, state or callback context.

- `BackupRepository.snapshots_root` (property, line 113): Locate the physical snapshots child below the backup root. **Why:** Validates physical backup dates, metadata, provenance and payload UUIDs before constructing a hidden read-only receive chain and exposing writable Timeshift snapshots. Scoped within `BackupRepository` to use its existing endpoint, state or callback context.

- `BackupRepository.environment` (property, line 117): Return the backup runner child-process authentication environment. **Why:** Validates physical backup dates, metadata, provenance and payload UUIDs before constructing a hidden read-only receive chain and exposing writable Timeshift snapshots. Scoped within `BackupRepository` to use its existing endpoint, state or callback context.

- `BackupRepository.location_label` (property, line 121): Label whether restore reads a local or remote SSH backup. **Why:** Validates physical backup dates, metadata, provenance and payload UUIDs before constructing a hidden read-only receive chain and exposing writable Timeshift snapshots. Scoped within `BackupRepository` to use its existing endpoint, state or callback context.

- `BackupRepository.load_state` (function/method, line 126): Read and validate state.json from the same endpoint as the backup. **Why:** Validates physical backup dates, metadata, provenance and payload UUIDs before constructing a hidden read-only receive chain and exposing writable Timeshift snapshots. Scoped within `BackupRepository` to use its existing endpoint, state or callback context.

- `BackupRepository.scan_directories` (function/method, line 148): Read direct date entries and all info.json files with backup privilege. **Why:** Validates physical backup dates, metadata, provenance and payload UUIDs before constructing a hidden read-only receive chain and exposing writable Timeshift snapshots. Scoped within `BackupRepository` to use its existing endpoint, state or callback context.

- `BackupRepository.btrfs_index` (function/method, line 158): Build one local or SSH Btrfs index for the complete backup tree. **Why:** Validates physical backup dates, metadata, provenance and payload UUIDs before constructing a hidden read-only receive chain and exposing writable Timeshift snapshots. Scoped within `BackupRepository` to use its existing endpoint, state or callback context.

- `_scan_snapshot_directories` (function/method, line 176): Scan physical Timeshift-style date directories and their control files. **Why:** Validates physical backup dates, metadata, provenance and payload UUIDs before constructing a hidden read-only receive chain and exposing writable Timeshift snapshots. **0.2.16:** reads folders and `info.json` directly when this account can read and enter them (normal for Timeshift and backup trees) and uses the privilege prefix only for a refused folder or file, one call each; before, every entry test ran through `sudo`. **0.2.19:** now composed of `snapshot_scan_script` and `parse_snapshot_scan`; behaviour unchanged.

- `snapshot_scan_script` (function/method, line 204): Return the read-only directory scan script for one root, privilege prefix and `read_info` flag. **Why:** Lets `list-snapshots` run the same scan inside its combined session.

- `parse_snapshot_scan` (function/method, line 284): Parse the scan's marker lines into `BackupDirectoryRecord`s; a missing root is detected among the lines, so stderr merged into a combined read is ignored. **Why:** One parser for the standalone and the combined scan.

- `_read_privileged_file` (function/method, line 318): Read one regular non-symlink file through individually privileged commands. **Why:** Validates physical backup dates, metadata, provenance and payload UUIDs before constructing a hidden read-only receive chain and exposing writable Timeshift snapshots. **0.2.16:** reads directly when the containing folder and file are readable; otherwise through the privilege prefix as before.

- `_effective_send_uuid` (function/method, line 398): Return the UUID identity carried by a Btrfs send stream. **Why:** Validates physical backup dates, metadata, provenance and payload UUIDs before constructing a hidden read-only receive chain and exposing writable Timeshift snapshots.

- `_info_os_identity` (function/method, line 412): Return Timeshift provenance identity while ignoring mutable fields. **Why:** Validates physical backup dates, metadata, provenance and payload UUIDs before constructing a hidden read-only receive chain and exposing writable Timeshift snapshots.

- `_parse_info_json` (function/method, line 434): Parse one Timeshift control file and extract its provenance identity. **Why:** Validates physical backup dates, metadata, provenance and payload UUIDs before constructing a hidden read-only receive chain and exposing writable Timeshift snapshots.

- `_same_os_identity` (function/method, line 446): Return whether two Timeshift control files have matching provenance. **Why:** Validates physical backup dates, metadata, provenance and payload UUIDs before constructing a hidden read-only receive chain and exposing writable Timeshift snapshots.

- `_consistent_backup_identity` (function/method, line 457): Require one non-conflicting provenance identity across the backup set. **Why:** Validates physical backup dates, metadata, provenance and payload UUIDs before constructing a hidden read-only receive chain and exposing writable Timeshift snapshots.

- `_timeshift_info_identities` (function/method, line 484): Parse provenance identities from the coherent source info.json inventory. **Why:** Validates physical backup dates, metadata, provenance and payload UUIDs before constructing a hidden read-only receive chain and exposing writable Timeshift snapshots.

- `_timeshift_info_diagnostic` (function/method, line 497): Return a concise reason when source ``info.json`` provenance is unavailable. **Why:** Validates physical backup dates, metadata, provenance and payload UUIDs before constructing a hidden read-only receive chain and exposing writable Timeshift snapshots.

- `_compare_repository_os_identity` (function/method, line 523): Compare backup provenance with currently readable Timeshift control files. **Why:** Validates physical backup dates, metadata, provenance and payload UUIDs before constructing a hidden read-only receive chain and exposing writable Timeshift snapshots.

- `RestorePlan` (class, line 556): A side-effect-free single or chain restore plan. **Why:** Validates physical backup dates, metadata, provenance and payload UUIDs before constructing a hidden read-only receive chain and exposing writable Timeshift snapshots.

- `RestorePlan.seed_name` (property, line 530): Return the first chain date that must be full-seeded, or None for an empty plan. **Why:** Validates physical backup dates, metadata, provenance and payload UUIDs before constructing a hidden read-only receive chain and exposing writable Timeshift snapshots. Scoped within `RestorePlan` to use its existing endpoint, state or callback context.

- `_source_path_exists` (function/method, line 575): Check one Timeshift-side path through the configured source privilege. **Why:** Validates physical backup dates, metadata, provenance and payload UUIDs before constructing a hidden read-only receive chain and exposing writable Timeshift snapshots.

- `_privileged_argv` (function/method, line 595): Prefix Timeshift-side utility arguments with the configured source privilege command. **Why:** Validates physical backup dates, metadata, provenance and payload UUIDs before constructing a hidden read-only receive chain and exposing writable Timeshift snapshots.

- `_write_source_info_json` (function/method, line 599): Write exact captured metadata through the configured source privilege prefix. **Why:** Validates physical backup dates, metadata, provenance and payload UUIDs before constructing a hidden read-only receive chain and exposing writable Timeshift snapshots.

- `_validate_backup_snapshot` (function/method, line 640): Validate one backup date, payload set, metadata file, and Btrfs identity. **Why:** Validates physical backup dates, metadata, provenance and payload UUIDs before constructing a hidden read-only receive chain and exposing writable Timeshift snapshots.

- `_discover_backups` (function/method, line 718): Return selected or all valid backups ordered by Timeshift timestamp. **Why:** Validates physical backup dates, metadata, provenance and payload UUIDs before constructing a hidden read-only receive chain and exposing writable Timeshift snapshots.

- `_timeshift_snapshots` (function/method, line 743): Read one coherent Timeshift repository/cache/info inventory. **Why:** Validates physical backup dates, metadata, provenance and payload UUIDs before constructing a hidden read-only receive chain and exposing writable Timeshift snapshots. **0.2.20:** proves the Timeshift device is the filesystem of `snapshot_root` (same-session findmnt identity, or one read) before anything else; a restore on another or unknown filesystem is refused before any change.

- `_exact_timeshift_payload_meta` (function/method, line 836): Return exact live metadata for one Timeshift payload. **Why:** Validates physical backup dates, metadata, provenance and payload UUIDs before constructing a hidden read-only receive chain and exposing writable Timeshift snapshots.

- `_state_payload_proof` (function/method, line 859): Check the two UUID links recorded for one completed transfer. **Why:** Validates physical backup dates, metadata, provenance and payload UUIDs before constructing a hidden read-only receive chain and exposing writable Timeshift snapshots.

- `_live_payload_proof` (function/method, line 889): Prove one payload directly from current Btrfs metadata. **Why:** Validates physical backup dates, metadata, provenance and payload UUIDs before constructing a hidden read-only receive chain and exposing writable Timeshift snapshots.

- `_find_latest_common_parent` (function/method, line 951): Find the newest safely confirmed timestamp present in both repositories. **Why:** Validates physical backup dates, metadata, provenance and payload UUIDs before constructing a hidden read-only receive chain and exposing writable Timeshift snapshots.

- `_build_restore_plan` (function/method, line 1130): Build a single or complete-chain restore plan without changing either side. **Why:** Validates physical backup dates, metadata, provenance and payload UUIDs before constructing a hidden read-only receive chain and exposing writable Timeshift snapshots.

- `_remove_restore_directory` (function/method, line 1264): Remove one exact app-created ordinary restore directory and its payloads. **Why:** Validates physical backup dates, metadata, provenance and payload UUIDs before constructing a hidden read-only receive chain and exposing writable Timeshift snapshots.

- `_cleanup_restore_attempt` (function/method, line 1352): Roll back only directories created by the current restore attempt. **Why:** Validates physical backup dates, metadata, provenance and payload UUIDs before constructing a hidden read-only receive chain and exposing writable Timeshift snapshots.

- `_create_pre_restore_snapshot` (function/method, line 1412): Create and verify one safety snapshot on the Timeshift restore target. **Why:** Validates physical backup dates, metadata, provenance and payload UUIDs before constructing a hidden read-only receive chain and exposing writable Timeshift snapshots.

- `_print_restored_snapshot_retention_warning` (function/method, line 1509): Explain that restored Timeshift tags remain subject to normal retention. **Why:** Validates physical backup dates, metadata, provenance and payload UUIDs before constructing a hidden read-only receive chain and exposing writable Timeshift snapshots.

- `_print_restore_plan` (function/method, line 1526): Print endpoint ownership, selected dates, common-parent/provenance proofs and restore/retention warnings before execution. **Why:** Validates physical backup dates, metadata, provenance and payload UUIDs before constructing a hidden read-only receive chain and exposing writable Timeshift snapshots.

- `_is_missing_incremental_parent_error` (function/method, line 1595): Return whether Btrfs failed because a parent/clone UUID was unavailable. **Why:** Validates physical backup dates, metadata, provenance and payload UUIDs before constructing a hidden read-only receive chain and exposing writable Timeshift snapshots.

- `_remove_partial_received_payload` (function/method, line 1615): Delete only a failed receive's exact partial Btrfs child before retry. **Why:** Validates physical backup dates, metadata, provenance and payload UUIDs before constructing a hidden read-only receive chain and exposing writable Timeshift snapshots.

- `_run_restore_stream` (function/method, line 1641): Run one topology-independent backup-send to Timeshift-receive stream. **Why:** Validates physical backup dates, metadata, provenance and payload UUIDs before constructing a hidden read-only receive chain and exposing writable Timeshift snapshots.

- `_receive_restore_payload` (function/method, line 1672): Receive and verify one hidden-chain payload for every restore topology. **Why:** Validates physical backup dates, metadata, provenance and payload UUIDs before constructing a hidden read-only receive chain and exposing writable Timeshift snapshots.

- `restore_backups` (function/method, line 1765): Restore one snapshot or a complete backup chain into Timeshift. **Why:** Validates physical backup dates, metadata, provenance and payload UUIDs before constructing a hidden read-only receive chain and exposing writable Timeshift snapshots. Immediately before each commit it re-proves the final date directory is absent and renames with `mv -T`, so a same-name directory that appeared during a long receive is never entered and never rolled back. Rollback also runs on Ctrl+C and SIGTERM/SIGHUP (it catches `BaseException`), so hidden receive directories never block a retry; the interruption itself is re-raised and keeps its exit code. **0.2.20:** an unreadable UUID in the restored payload's lineage check stops the restore; every stop prints `_print_restore_stop_report` (received/staged/committed counts and the rollback result). `chain_received` counts fully received dates.

- `_print_restore_stop_report` (function/method, line 1318): Print `RESTORE STOPPED`: the error, how many dates were received, staged and committed, whether the rollback removed everything or which leftovers remain, and the pre-restore safety snapshot. **Why:** A stopped restore must say how far it got and in which state it left Timeshift.

## `timeshift_btrfs_sync/retention.py`

**Role:** Current source/build entry. Paired destination and app-created source Timeshift retention/pruning logic.

**Why:** Separates user on-demand snapshots from app-created ones, proves backup coverage before source deletion and removes state only after required cleanup succeeds.

- `PrunePlan` (class, line 36): Dry-run friendly prune plan. **Why:** Separates user on-demand snapshots from app-created ones, proves backup coverage before source deletion and removes state only after required cleanup succeeds. **0.2.21:** `delete_tracked` holds tracked dates outside the rules.

- `PrunePlan.add_keep` (function/method, line 46): Mark a snapshot as kept and remember the human reason. **Why:** Separates user on-demand snapshots from app-created ones, proves backup coverage before source deletion and removes state only after required cleanup succeeds. Scoped within `PrunePlan` to use its existing endpoint, state or callback context.

- `PrunePlan.add_delete` (function/method, line 53): Mark a snapshot as deletable only when it is not already protected. **Why:** Separates user on-demand snapshots from app-created ones, proves backup coverage before source deletion and removes state only after required cleanup succeeds. Scoped within `PrunePlan` to use its existing endpoint, state or callback context.

- `PruneResult` (class, line 62): Retention outcome used by the final sync cleanup summary. **Why:** Separates user on-demand snapshots from app-created ones, proves backup coverage before source deletion and removes state only after required cleanup succeeds. **0.2.20:** `redundant_cache_blocked_items` / `redundant_destination_blocked_items` keep the blocked reasons for that report.

- `PruneResult.cleaned_snapshots` (property, line 86): Return snapshot-level cleanup successes, not subvolume delete count. **Why:** Separates user on-demand snapshots from app-created ones, proves backup coverage before source deletion and removes state only after required cleanup succeeds. Scoped within `PruneResult` to use its existing endpoint, state or callback context.

- `PruneResult.retry_destination_state_items` (property, line 92): Return paired/state candidates that could not complete cleanup. **Why:** Separates user on-demand snapshots from app-created ones, proves backup coverage before source deletion and removes state only after required cleanup succeeds. Scoped within `PruneResult` to use its existing endpoint, state or callback context.

- `PruneResult.blocked_source_candidates` (property, line 98): Return current source app-snapshot candidates not authorized now. **Why:** Separates user on-demand snapshots from app-created ones, proves backup coverage before source deletion and removes state only after required cleanup succeeds. Scoped within `PruneResult` to use its existing endpoint, state or callback context.

- `format_prune_cleanup_summaries` (function/method, line 111): Report retention outcomes separately for destination and app-owned cache. **Why:** Separates user on-demand snapshots from app-created ones, proves backup coverage before source deletion and removes state only after required cleanup succeeds.

- `format_prune_cleanup_summaries.block` (function/method, line 123): Render one cleanup side without inferring success from paired state. **Why:** Separates user on-demand snapshots from app-created ones, proves backup coverage before source deletion and removes state only after required cleanup succeeds. Scoped within `format_prune_cleanup_summaries` to use its existing endpoint, state or callback context.

- `_is_app_created_ondemand` (function/method, line 193): Return true when a state entry is a tag O snapshot with the app marker. **Why:** Separates user on-demand snapshots from app-created ones, proves backup coverage before source deletion and removes state only after required cleanup succeeds.

- `_is_current_source_app_created_ondemand` (function/method, line 204): Re-prove app ownership from the current Timeshift listing before deletion. **Why:** Separates user on-demand snapshots from app-created ones, proves backup coverage before source deletion and removes state only after required cleanup succeeds.

- `_delete_reason_for_snapshot` (function/method, line 214): Explain why a snapshot is outside the active retention rules. **Why:** Separates user on-demand snapshots from app-created ones, proves backup coverage before source deletion and removes state only after required cleanup succeeds. **0.2.21:** explains a date with no tag source and the Timeshift age rule.

- `_delete_reasons` (function/method, line 256): Return delete reasons without the internal prefix. **Why:** Separates user on-demand snapshots from app-created ones, proves backup coverage before source deletion and removes state only after required cleanup succeeds.

- `_source_cache_delete_paths` (function/method, line 265): Return app-owned source send-cache paths for a prune decision. **Why:** Separates user on-demand snapshots from app-created ones, proves backup coverage before source deletion and removes state only after required cleanup succeeds.

- `_protected_timeshift_send_paths` (function/method, line 311): Return direct Timeshift send paths that prune must never delete. **Why:** Separates user on-demand snapshots from app-created ones, proves backup coverage before source deletion and removes state only after required cleanup succeeds.

- `_destination_delete_paths` (function/method, line 341): Return tracked destination subvolume paths for a prune decision. **Why:** Separates user on-demand snapshots from app-created ones, proves backup coverage before source deletion and removes state only after required cleanup succeeds.

- `source_snapshot_state` (function/method, line 352): Return temporary state-like data from source Timeshift snapshots. **Why:** Separates user on-demand snapshots from app-created ones, proves backup coverage before source deletion and removes state only after required cleanup succeeds.

- `initial_sync_keep_names` (function/method, line 377): Return retention-selected source names for a fresh or incremental backup. **Why:** Separates user on-demand snapshots from app-created ones, proves backup coverage before source deletion and removes state only after required cleanup succeeds.

- `_cleanup_source_cache_for_pruned_snapshot` (function/method, line 388): Delete one pruned snapshot's app-owned cache through the shared tree engine. **Why:** Separates user on-demand snapshots from app-created ones, proves backup coverage before source deletion and removes state only after required cleanup succeeds.

- `_load_source_timeshift_index` (function/method, line 437): Read one current Timeshift list for destructive source-retention checks. **Why:** Separates user on-demand snapshots from app-created ones, proves backup coverage before source deletion and removes state only after required cleanup succeeds.

- `_delete_source_timeshift_snapshot_for_prune` (function/method, line 452): Delete one old app-created source O snapshot through Timeshift only. **Why:** Separates user on-demand snapshots from app-created ones, proves backup coverage before source deletion and removes state only after required cleanup succeeds. **0.2.27:** passes `btrfs_command` and the subvolume count, and classifies a qgroup workaround through `_report_timeshift_qgroup_workaround`.

- `_report_timeshift_qgroup_workaround` (function/method, line 507): Note a worked-around delete when quotas are off; hold back one warning naming the qgroup and `sudo btrfs qgroup clear-stale /` when quotas are on or unreadable. **Why:** The snapshot is deleted either way; only quota accounting may need attention. **0.2.27:** new.

- `_destination_snapshot_is_proven_complete` (function/method, line 535): Prove that state and the live destination contain every configured payload. **Why:** Separates user on-demand snapshots from app-created ones, proves backup coverage before source deletion and removes state only after required cleanup succeeds.

- `_source_app_retention_delete_names` (function/method, line 552): Return current app-created source O snapshots outside the same retention rules. **Why:** Separates user on-demand snapshots from app-created ones, proves backup coverage before source deletion and removes state only after required cleanup succeeds. **0.2.23:** takes `state` and `backup_plan`; a date in state is a candidate exactly when the backup plan deletes it (a second plan from Timeshift's list had kept it, so it was held back on every run); dates not in state still follow Timeshift's list; tracked dates are never candidates. **0.2.24:** count only: the app's own Timeshift snapshots beyond the newest `retention_count` are candidates whatever their tags; the backup plan is no longer consulted; tracked and `protected_snapshots` dates are excluded.

- `_authorized_source_timeshift_delete_names` (function/method, line 587): Authorize source deletion from direct backup proof or a backed retained window. **Why:** Separates user on-demand snapshots from app-created ones, proves backup coverage before source deletion and removes state only after required cleanup succeeds.

- `_LEVEL_UNITS` (constant): H/D/W/M to hours/days/weeks/months.

- `_snapshot_time` (function/method, line 633): Parse a snapshot name to a datetime, or None.

- `_minus_units` (function/method, line 640): Subtract hours/days/weeks/months; months clamp the day like GLib's `add_months`. **Why:** Same limit Timeshift computes.

- `_retention_now` (function/method, line 656): Age reference: the current time, or the newest snapshot when its name is later. **Why:** A source clock that runs ahead must not make every snapshot look young or old by accident; also matches a faked lab clock.

- `timeshift_level_survivors` (function/method, line 664): Which snapshots keep one H/D/W/M tag under Timeshift's `SnapshotRepo.auto_remove` (oldest first, only while more than N remain and only when older than N units; commented ones skipped but counted). **Why:** The backup keeps what Timeshift would keep with the configured counts; checked against the Timeshift source 24.01.1 to 26.11.2.

- `retention_records` (function/method, line 691): Tracked dates plus proven pairs (pairs win). **Why:** Retention decides about every date the app holds.

- `is_autosnap_apt` (function/method, line 697): True when the saved Timeshift comment contains the autosnap-apt marker. **Why:** timeshift-autosnap-apt has no tag of its own; its comment is the only mark. **0.2.25:** new.

- `autosnap_apt_removed` (function/method, line 703): Autosnap-apt dates Timeshift no longer lists; empty when the option is off or Timeshift's list was not read or is empty. **Why:** An unread or empty list proves nothing about what autosnap-apt removed. **0.2.25:** new.

- `removed_ondemand` (function/method, line 717): Your own on-demand dates (not app-created, not autosnap-apt) that `state.json` records, as proven pairs or tracked dates, and that a read, non-empty Timeshift list no longer shows. **Why:** A snapshot you deleted in Timeshift should not linger anywhere: its copies go wherever they are, a backup-only last copy included; `protected_snapshots` keeps one. **0.2.26:** new.

- `build_prune_plan` (function/method, line 747): Build retention plan from state without deleting anything. **Why:** Separates user on-demand snapshots from app-created ones, proves backup coverage before source deletion and removes state only after required cleanup succeeds. **0.2.21:** covers proven pairs and tracked dates (`retention_records`); H/D/W/M use Timeshift's rule (`timeshift_level_survivors`) unless `timeshift_age_rule = false`; commented snapshots keep their H/D/W/M tags (`keep_commented`, app-created excluded); a tracked backup with unreadable tags is kept; keep_latest and the common parent come only from proven pairs; tracked dates outside the rules go to `delete_tracked`. **0.2.25:** takes `timeshift_names`; a timeshift-autosnap-apt date Timeshift no longer lists is deleted whatever its tags, except protected, newest-synced and common-parent dates. **0.2.26:** your own on-demand snapshot Timeshift no longer lists is deleted wherever its copies are.

- `_delete_destination_snapshot_for_prune` (function/method, line 905): Delete one destination date through the shared tree engine. **Why:** Separates user on-demand snapshots from app-created ones, proves backup coverage before source deletion and removes state only after required cleanup succeeds.

- `_delete_prune_item` (function/method, line 931): Execute one prune item and remove state only after every required side is gone. **Why:** Separates user on-demand snapshots from app-created ones, proves backup coverage before source deletion and removes state only after required cleanup succeeds. **0.2.24:** takes `source_timeshift_delete_candidates`; an app date the backup retires but whose Timeshift original is within the count loses only its backup and cache copies (`Timeshift: original kept`).

- `_delete_prune_item.delete_source_timeshift_action` (function/method, line 999): Delete only freshly authorized app-created Timeshift snapshots before removing their proven backups. **Why:** Separates user on-demand snapshots from app-created ones, proves backup coverage before source deletion and removes state only after required cleanup succeeds. Scoped within `_delete_prune_item` to use its existing endpoint, state or callback context.

- `_delete_prune_item.delete_destination` (function/method, line 1016): Delete the exact managed backup date using the shared Btrfs-only tree workflow. **Why:** Separates user on-demand snapshots from app-created ones, proves backup coverage before source deletion and removes state only after required cleanup succeeds. Scoped within `_delete_prune_item` to use its existing endpoint, state or callback context.

- `_delete_prune_item.delete_cache_action` (function/method, line 1029): Delete the matching app-owned cache date after destination removal succeeds. **Why:** Separates user on-demand snapshots from app-created ones, proves backup coverage before source deletion and removes state only after required cleanup succeeds. Scoped within `_delete_prune_item` to use its existing endpoint, state or callback context.

- `_delete_prune_item.remove_state` (function/method, line 1050): Remove the state record only after preceding required deletion actions complete. **Why:** Separates user on-demand snapshots from app-created ones, proves backup coverage before source deletion and removes state only after required cleanup succeeds. Scoped within `_delete_prune_item` to use its existing endpoint, state or callback context.

- `print_prune_plan` (function/method, line 1069): Write an easy-to-read retention summary to terminal and .succes. **Why:** Separates user on-demand snapshots from app-created ones, proves backup coverage before source deletion and removes state only after required cleanup succeeds. **0.2.21:** counts tracked dates and lists tracked deletions with their backup/cache paths, tag source and why they are not a proven pair.

- `_tracked_places` (function/method, line 1136): "in the backup and in the send cache" style text for a tracked date.

- `_delete_tracked_date` (function/method, line 1141): Delete a tracked date's backup copy (paired-deletion checks), then its cache copy (below cache_root, never below snapshot_root), then its state entry; a failed step keeps the entry with the remaining places. **Why:** Everything in the cache or backup stays in state.json until it is gone from both. **0.2.23:** withdraws the run's `state-date` and `unknown-tags` warnings for the date once it is gone from both places.

- `_report_autosnap_apt_follow` (function/method, line 1194): Hold back a warning when `follow_autosnap_apt` cannot be applied in a prune (Timeshift's list unread or empty) while autosnap-apt dates exist. **Why:** The rule is never skipped silently. **0.2.25:** new.

- `_report_removed_ondemand_follow` (function/method, line 1215): Hold back a warning when `follow_removed_ondemand` cannot be applied (Timeshift's list unread or empty) while your own on-demand dates exist. **Why:** The rule is never skipped silently. **0.2.26:** new.

- `_confirmed_prune_parent` (function/method, line 1238): Prove a complete live send/receive anchor before pruning its siblings. **Why:** Separates user on-demand snapshots from app-created ones, proves backup coverage before source deletion and removes state only after required cleanup succeeds.

- `prune` (function/method, line 1319): Apply paired retention; CLI callers enable inventory reconciliation and bounded extra cache cleanup. **Why:** Separates user on-demand snapshots from app-created ones, proves backup coverage before source deletion and removes state only after required cleanup succeeds. **0.2.20:** after a real prune, every date outside the rules that was not deleted (paired, legacy source-only, untracked cache/backup) is held back, so the run ends as completed with warnings. **0.2.21:** deletes tracked dates outside the rules after the paired items, opens the source connection when a tracked cache copy must go, and reports tracked backups with unreadable tags.

- `_apply_redundant_cache_cleanup` (function/method, line 1608): Merge cache-only counters without falsely increasing paired destination/state deletions. **Why:** Separates user on-demand snapshots from app-created ones, proves backup coverage before source deletion and removes state only after required cleanup succeeds.

- `_apply_redundant_destination_cleanup` (function/method, line 1624): Merge receiver-only counts without changing paired retention/state deletion totals. **Why:** Separates user on-demand snapshots from app-created ones, proves backup coverage before source deletion and removes state only after required cleanup succeeds.


- `forecast_cleanup` (function/method, line 1280): Estimate post-send date jobs from existing inventory; never probe, authorize or delete. **Why:** Keeps optional reporting separate from deletion authorization, retains confirmed history across changed inventories, and exposes honest whole-date work counts.
## `timeshift_btrfs_sync/run_status.py`

**Role:** Current source/build entry. Items a run held back for a retry or that need checking, so the run never ends as a plain success.

**Why:** A run that finishes its work but leaves something undone (a deletion outside the retention rules, an unproven backup date, a failed notification) must be visible to schedulers, mail and MQTT. Failures that make the result unsafe still raise; this module is only for deliberately kept work.

- `WARNING_EXIT_CODE` (constant): 4. **Why:** Non-zero so schedulers never show the run as green, and distinct from 1 (failure), 2 (configuration) and 3 (lock busy).

- `reset` (function/method, line 22): Start a run with no held-back items. **Why:** Called by the logging wrapper and when live monitoring starts, so items never leak into the next run.

- `held_back` (function/method, line 28): Record one item, once; an optional `key` lets a later step withdraw it. **Why:** One place for every kind of held-back work.

- `resolve` (function/method, line 42): Withdraw an item recorded with a key. **Why:** A backup date that could not be adopted into state.json because its receive was interrupted, and that the same run then transfers completely, must not leave a false warning (found in the real-Timeshift lab).

- `collected` (function/method, line 48): The current run's items, in order.

- `format_block` (function/method, line 54): The `COMPLETED WITH WARNINGS` summary block. **Why:** Same text in the terminal, `.log`, `.succes` and mail.

## `timeshift_btrfs_sync/source.py`

**Role:** Current source/build entry. Command runner for local or SSH Timeshift and backup endpoints.

**Why:** Selects a local or SSH transport for the intended endpoint without duplicating Timeshift or Btrfs operations.

- `SourceRunner` (class, line 12): Run commands through one local or SSH endpoint. **Why:** Selects a local or SSH transport for the intended endpoint without duplicating Timeshift or Btrfs operations.

- `SourceRunner.from_mode` (function/method, line 24): Create a local or SSH command runner from one validated mode. **Why:** Selects a local or SSH transport for the intended endpoint without duplicating Timeshift or Btrfs operations. Scoped within `SourceRunner` to use its existing endpoint, state or callback context.

- `SourceRunner.from_config` (function/method, line 36): Create the configured Timeshift source runner. **Why:** Selects a local or SSH transport for the intended endpoint without duplicating Timeshift or Btrfs operations. Scoped within `SourceRunner` to use its existing endpoint, state or callback context.

- `SourceRunner.uses_ssh` (property, line 42): Return True when source commands are executed through SSH. **Why:** Selects a local or SSH transport for the intended endpoint without duplicating Timeshift or Btrfs operations. Scoped within `SourceRunner` to use its existing endpoint, state or callback context.

- `SourceRunner.location` (property, line 48): Return the metadata location label used by Btrfs helpers. **Why:** Selects a local or SSH transport for the intended endpoint without duplicating Timeshift or Btrfs operations. Scoped within `SourceRunner` to use its existing endpoint, state or callback context.

- `SourceRunner.command` (function/method, line 53): Return argv that runs one source-side shell command. **Why:** Selects a local or SSH transport for the intended endpoint without duplicating Timeshift or Btrfs operations. Scoped within `SourceRunner` to use its existing endpoint, state or callback context.

- `SourceRunner.run` (function/method, line 60): Run one source-side command and capture stdout/stderr. **Why:** Selects a local or SSH transport for the intended endpoint without duplicating Timeshift or Btrfs operations. Scoped within `SourceRunner` to use its existing endpoint, state or callback context.

- `SourceRunner.environment` (function/method, line 87): Return environment needed for streaming source commands. **Why:** Selects a local or SSH transport for the intended endpoint without duplicating Timeshift or Btrfs operations. Scoped within `SourceRunner` to use its existing endpoint, state or callback context.

- `SourceRunner.test` (function/method, line 94): Verify that the source command endpoint is usable. **Why:** Selects a local or SSH transport for the intended endpoint without duplicating Timeshift or Btrfs operations. Scoped within `SourceRunner` to use its existing endpoint, state or callback context.

## `timeshift_btrfs_sync/ssh.py`

**Role:** Current source/build entry. SSH command construction.

**Why:** Constructs SSH transport and private prompt helpers, validates control sockets and refuses unknown prompts rather than approving host-key questions.

- `_is_relative_to` (function/method, line 46): Return True when path is root or below root without broad string matching. **Why:** Constructs SSH transport and private prompt helpers, validates control sockets and refuses unknown prompts rather than approving host-key questions.

- `_cleanup_askpass_helper` (function/method, line 56): Remove the process-private askpass helper directory at normal exit. **Why:** Constructs SSH transport and private prompt helpers, validates control sockets and refuses unknown prompts rather than approving host-key questions.

- `_ensure_askpass_helper` (function/method, line 67): Create and return one private prompt-dispatch helper for this process. **Why:** Constructs SSH transport and private prompt helpers, validates control sockets and refuses unknown prompts rather than approving host-key questions.

- `validate_control_path_safety` (function/method, line 102): Create and validate a private SSH ControlPath socket directory. **Why:** Constructs SSH transport and private prompt helpers, validates control sockets and refuses unknown prompts rather than approving host-key questions.

- `SSHConfig` (class, line 172): Connection and SSH transport settings. **Why:** Constructs SSH transport and private prompt helpers, validates control sockets and refuses unknown prompts rather than approving host-key questions.

- `SSHConfig.target` (property, line 191): Return host or user@host. **Why:** Constructs SSH transport and private prompt helpers, validates control sockets and refuses unknown prompts rather than approving host-key questions. Scoped within `SSHConfig` to use its existing endpoint, state or callback context.

- `SSHConfig.uses_password_auth` (property, line 197): Return True when a remote SSH account password is configured. **Why:** Constructs SSH transport and private prompt helpers, validates control sockets and refuses unknown prompts rather than approving host-key questions. Scoped within `SSHConfig` to use its existing endpoint, state or callback context.

- `SSHConfig.uses_identity_passphrase` (property, line 203): Return True when the configured private key needs an app-supplied passphrase. **Why:** Constructs SSH transport and private prompt helpers, validates control sockets and refuses unknown prompts rather than approving host-key questions. Scoped within `SSHConfig` to use its existing endpoint, state or callback context.

- `SSHConfig.uses_askpass` (property, line 209): Return True when prompt-aware OpenSSH askpass dispatch is required. **Why:** Constructs SSH transport and private prompt helpers, validates control sockets and refuses unknown prompts rather than approving host-key questions. Scoped within `SSHConfig` to use its existing endpoint, state or callback context.

- `SSHConfig._read_secret` (function/method, line 215): Read one configured secret and reject an empty direct value or file. **Why:** Constructs SSH transport and private prompt helpers, validates control sockets and refuses unknown prompts rather than approving host-key questions. Scoped within `SSHConfig` to use its existing endpoint, state or callback context.

- `SSHConfig._read_password` (function/method, line 228): Read the remote SSH account password from TOML or password_file. **Why:** Constructs SSH transport and private prompt helpers, validates control sockets and refuses unknown prompts rather than approving host-key questions. Scoped within `SSHConfig` to use its existing endpoint, state or callback context.

- `SSHConfig._read_identity_passphrase` (function/method, line 233): Read the private-key passphrase from TOML or identity_passphrase_file. **Why:** Constructs SSH transport and private prompt helpers, validates control sockets and refuses unknown prompts rather than approving host-key questions. Scoped within `SSHConfig` to use its existing endpoint, state or callback context.

- `SSHConfig.environment` (function/method, line 242): Return authentication environment for sshpass or OpenSSH askpass. **Why:** Constructs SSH transport and private prompt helpers, validates control sockets and refuses unknown prompts rather than approving host-key questions. Scoped within `SSHConfig` to use its existing endpoint, state or callback context.

- `SSHConfig.base_command` (function/method, line 267): Build base SSH argv; remote command is appended later. **Why:** Constructs SSH transport and private prompt helpers, validates control sockets and refuses unknown prompts rather than approving host-key questions. Scoped within `SSHConfig` to use its existing endpoint, state or callback context.

- `SSHRunner` (class, line 295): Run remote commands through SSH. **Why:** Constructs SSH transport and private prompt helpers, validates control sockets and refuses unknown prompts rather than approving host-key questions.

- `SSHRunner.__init__` (function/method, line 298): Store the SSH connection configuration for command and environment construction. **Why:** Constructs SSH transport and private prompt helpers, validates control sockets and refuses unknown prompts rather than approving host-key questions. Scoped within `SSHRunner` to use its existing endpoint, state or callback context.

- `SSHRunner.command` (function/method, line 301): Return argv for one SSH remote command. **Why:** Constructs SSH transport and private prompt helpers, validates control sockets and refuses unknown prompts rather than approving host-key questions. Scoped within `SSHRunner` to use its existing endpoint, state or callback context.

- `SSHRunner.run` (function/method, line 306): Run a remote command and capture stdout/stderr. **Why:** Constructs SSH transport and private prompt helpers, validates control sockets and refuses unknown prompts rather than approving host-key questions. Scoped within `SSHRunner` to use its existing endpoint, state or callback context.

- `SSHRunner.environment` (function/method, line 332): Return SSH environment for streaming pipeline calls. **Why:** Constructs SSH transport and private prompt helpers, validates control sockets and refuses unknown prompts rather than approving host-key questions. Scoped within `SSHRunner` to use its existing endpoint, state or callback context.

- `SSHRunner.test` (function/method, line 337): Verify SSH works and stdout is not polluted by banners. **Why:** Constructs SSH transport and private prompt helpers, validates control sockets and refuses unknown prompts rather than approving host-key questions. Scoped within `SSHRunner` to use its existing endpoint, state or callback context.

## `timeshift_btrfs_sync/state.py`

**Role:** Current source/build entry. Persistent local state for completed transfers.

**Why:** Validates and atomically records completed transfers with relocatable root-relative paths and explicit send-path ownership for later UUID proof.

- `empty_state` (function/method, line 40): Return a new empty state document. **Why:** Validates and atomically records completed transfers with relocatable root-relative paths and explicit send-path ownership for later UUID proof.

- `_safe_relative_path` (function/method, line 46): Return a normalized destination-relative path or raise ValueError. **Why:** Validates and atomically records completed transfers with relocatable root-relative paths and explicit send-path ownership for later UUID proof.

- `_safe_source_relative_path` (function/method, line 58): Return a normalized safe POSIX path relative to a configured source root. **Why:** Validates and atomically records completed transfers with relocatable root-relative paths and explicit send-path ownership for later UUID proof.

- `_normalize_source_root` (function/method, line 77): Return one normalized absolute-style POSIX source root. **Why:** Validates and atomically records completed transfers with relocatable root-relative paths and explicit send-path ownership for later UUID proof.

- `_source_path_relative_to_root` (function/method, line 84): Return ``path`` relative to ``root`` when it is currently below that root. **Why:** Validates and atomically records completed transfers with relocatable root-relative paths and explicit send-path ownership for later UUID proof.

- `_expected_snapshot_relative_path` (function/method, line 102): Return the canonical ``<snapshot>/<subvolume>`` source-relative path. **Why:** Validates and atomically records completed transfers with relocatable root-relative paths and explicit send-path ownership for later UUID proof.

- `source_path_to_relative` (function/method, line 110): Convert a current source path to canonical configured-root-relative state form. **Why:** Validates and atomically records completed transfers with relocatable root-relative paths and explicit send-path ownership for later UUID proof.

- `resolve_source_path` (function/method, line 136): Resolve a current root-relative state path under its configured source root. **Why:** Validates and atomically records completed transfers with relocatable root-relative paths and explicit send-path ownership for later UUID proof.

- `destination_path_to_relative` (function/method, line 155): Convert a current destination path to target-root-relative state form. **Why:** Validates and atomically records completed transfers with relocatable root-relative paths and explicit send-path ownership for later UUID proof.

- `resolve_destination_path` (function/method, line 167): Resolve a current target-root-relative state destination path. **Why:** Validates and atomically records completed transfers with relocatable root-relative paths and explicit send-path ownership for later UUID proof.

- `send_path_kind_for_state_subvolume` (function/method, line 172): Return the explicitly stored current send-path ownership kind. **Why:** Validates and atomically records completed transfers with relocatable root-relative paths and explicit send-path ownership for later UUID proof.

- `_source_root_for_kind` (function/method, line 180): Return the configured source root used by one stored send-path kind. **Why:** Validates and atomically records completed transfers with relocatable root-relative paths and explicit send-path ownership for later UUID proof.

- `resolve_state_send_path` (function/method, line 192): Resolve stored ``send_path`` under its current configured source root. **Why:** Validates and atomically records completed transfers with relocatable root-relative paths and explicit send-path ownership for later UUID proof.

- `_reject_unknown_state_keys` (function/method, line 225): Reject state fields outside the current schema before workflows trust persisted identities. **Why:** Validates and atomically records completed transfers with relocatable root-relative paths and explicit send-path ownership for later UUID proof.

- `validate_state_document` (function/method, line 231): Validate the complete current state schema before any workflow uses it. **Why:** Validates and atomically records completed transfers with relocatable root-relative paths and explicit send-path ownership for later UUID proof. **0.2.21:** accepts version 3 or 4 and validates `tracked_dates`.

- `_validate_tracked_dates` (function/method, line 310): Each tracked date: valid name, not also a proven pair, known fields only, tags, comment/created, `tags_source`, present in the backup and/or cache, reason. **Why:** A malformed entry must not steer retention.

- `load_state` (function/method, line 343): Load and validate the current state document, or return an empty one when absent. **Why:** Validates and atomically records completed transfers with relocatable root-relative paths and explicit send-path ownership for later UUID proof. **0.2.21:** upgrades a version 3 document to 4 in memory.

- `_fsync_directory` (function/method, line 360): Fsync a directory after a rename; best effort where unsupported. **Why:** Makes the atomic `state.json` replacement durable across power loss.

- `save_state` (function/method, line 375): Validate and atomically write the current state document. **Why:** Validates and atomically records completed transfers with relocatable root-relative paths and explicit send-path ownership for later UUID proof. The temporary file is flushed and fsynced before `os.replace`, then the directory is fsynced.

- `refresh_snapshot_metadata_from_source` (function/method, line 399): Refresh mutable Timeshift metadata for already-known snapshots. **Why:** Validates and atomically records completed transfers with relocatable root-relative paths and explicit send-path ownership for later UUID proof.

- `snapshot_is_synced` (function/method, line 426): Return True when a snapshot is recorded as fully synced. **Why:** Validates and atomically records completed transfers with relocatable root-relative paths and explicit send-path ownership for later UUID proof.

- `_kind_for_absolute_source_path` (function/method, line 438): Classify a current absolute source path by configured ownership root. **Why:** Validates and atomically records completed transfers with relocatable root-relative paths and explicit send-path ownership for later UUID proof.

- `mark_subvolume_synced` (function/method, line 455): Record one successful send/receive using only root-relative state paths. **Why:** Validates and atomically records completed transfers with relocatable root-relative paths and explicit send-path ownership for later UUID proof. **0.2.21:** removes the date from `tracked_dates`; it is now a proven record.

- `state_send_path_is_app_cache` (function/method, line 573): Return True when the stored send path belongs to the app cache. **Why:** Validates and atomically records completed transfers with relocatable root-relative paths and explicit send-path ownership for later UUID proof.

- `state_send_path_is_protected_timeshift_original` (function/method, line 578): Return True when the stored send path belongs to Timeshift. **Why:** Validates and atomically records completed transfers with relocatable root-relative paths and explicit send-path ownership for later UUID proof.

- `remove_snapshot_from_state` (function/method, line 583): Remove a pruned snapshot from state. **Why:** Validates and atomically records completed transfers with relocatable root-relative paths and explicit send-path ownership for later UUID proof.

- `refresh_state_metadata_and_report` (function/method, line 589): Refresh only Timeshift tags/comment/created/path, report, and save. **Why:** Validates and atomically records completed transfers with relocatable root-relative paths and explicit send-path ownership for later UUID proof.

- `latest_synced_before` (function/method, line 613): Return newest older synced parent candidate. **Why:** Validates and atomically records completed transfers with relocatable root-relative paths and explicit send-path ownership for later UUID proof.

## `timeshift_btrfs_sync/sync.py`

**Role:** Current source/build entry. Main destination-pull sync workflow.

**Why:** Orchestrates oldest-to-newest backup, run-start full-seed authorization, UUID-proven incremental parents, metadata completion and bounded relevant-source recovery.

- `SyncError` (class, line 58): Raised for sync safety errors. **Why:** Reuses the existing UUID-proven transfer, inventory/recovery and retention plan; binds optional live byte measurement without changing parent, destination or deletion authorization.

- `_local_meta` (function/method, line 62): Read optional exact local Btrfs metadata through the destination command endpoint. **Why:** Reuses the existing UUID-proven transfer, inventory/recovery and retention plan; binds optional live byte measurement without changing parent, destination or deletion authorization.

- `_source_meta` (function/method, line 68): Return source metadata, preferring bulk indexes over one-off probes. **Why:** Reuses the existing UUID-proven transfer, inventory/recovery and retention plan; binds optional live byte measurement without changing parent, destination or deletion authorization.

- `_human_blank` (function/method, line 92): Print one blank line to separate human-readable status blocks. **Why:** Reuses the existing UUID-proven transfer, inventory/recovery and retention plan; binds optional live byte measurement without changing parent, destination or deletion authorization.

- `_human_rule` (function/method, line 98): Print a visual separator with blank lines around it. **Why:** Reuses the existing UUID-proven transfer, inventory/recovery and retention plan; binds optional live byte measurement without changing parent, destination or deletion authorization.

- `_transfer_size_preflight` (function/method, line 106): Measure one planned send and refuse it when Btrfs free space is too small. **Why:** Reuses the existing UUID-proven transfer, inventory/recovery and retention plan; binds optional live byte measurement without changing parent, destination or deletion authorization.

- `_record_sync_event` (function/method, line 194): Add one planned or completed transfer to the run summary. **Why:** Reuses the existing UUID-proven transfer, inventory/recovery and retention plan; binds optional live byte measurement without changing parent, destination or deletion authorization.

- `SyncRunSummary` (class, line 228): Completed sync statistics retained until the final end-of-run report. **Why:** Reuses the existing UUID-proven transfer, inventory/recovery and retention plan; binds optional live byte measurement without changing parent, destination or deletion authorization. `clock_skew_skipped` lists newer snapshots left below the floor; `format_sync_summary` prints them as NOT backed up.

- `format_duration` (function/method, line 240): Format a monotonic elapsed duration as human-readable wall time. **Why:** Reuses the existing UUID-proven transfer, inventory/recovery and retention plan; binds optional live byte measurement without changing parent, destination or deletion authorization.

- `format_transferred_snapshots` (function/method, line 252): Return the transfer list that must be third-from-last in sync output. **Why:** Reuses the existing UUID-proven transfer, inventory/recovery and retention plan; binds optional live byte measurement without changing parent, destination or deletion authorization.

- `format_transferred_bytes_total` (function/method, line 282): Format an actual successful-transfer total as MB, GB, or TB. **Why:** Reuses the existing UUID-proven transfer, inventory/recovery and retention plan; binds optional live byte measurement without changing parent, destination or deletion authorization.

- `_summary_transferred_bytes` (function/method, line 298): Return known bytes, known transfer count, and unknown transfer count. **Why:** Reuses the existing UUID-proven transfer, inventory/recovery and retention plan; binds optional live byte measurement without changing parent, destination or deletion authorization.

- `format_sync_summary` (function/method, line 307): Return the compact sync summary that is second-from-last in sync output. **Why:** Reuses the existing UUID-proven transfer, inventory/recovery and retention plan; binds optional live byte measurement without changing parent, destination or deletion authorization.

- `prepare_destination` (function/method, line 352): Create/validate destination helper folders before writes. **Why:** Reuses the existing UUID-proven transfer, inventory/recovery and retention plan; binds optional live byte measurement without changing parent, destination or deletion authorization.

- `list_source_snapshots` (function/method, line 372): Discover source Timeshift snapshots. **Why:** Reuses the existing UUID-proven transfer, inventory/recovery and retention plan; binds optional live byte measurement without changing parent, destination or deletion authorization.

- `source_snapshot_index` (function/method, line 395): Index discovered Timeshift snapshots by timestamp name for shared workflow lookups. **Why:** Reuses the existing UUID-proven transfer, inventory/recovery and retention plan; binds optional live byte measurement without changing parent, destination or deletion authorization.

- `_snapshots_from_source_inventory` (function/method, line 399): Build Timeshift snapshot objects from one coherent source inventory. **Why:** Reuses the existing UUID-proven transfer, inventory/recovery and retention plan; binds optional live byte measurement without changing parent, destination or deletion authorization.

- `_required_pipeline_source_changes` (function/method, line 417): Return identity changes to source paths required by current work. **Why:** Reuses the existing UUID-proven transfer, inventory/recovery and retention plan; binds optional live byte measurement without changing parent, destination or deletion authorization.

- `_terminal_destination_receive_failure_reason` (function/method, line 464): Return a clear destination-side reason that must not be source-retried. **Why:** Reuses the existing UUID-proven transfer, inventory/recovery and retention plan; binds optional live byte measurement without changing parent, destination or deletion authorization.

- `_revalidate_missing_required_pipeline_paths` (function/method, line 483): Exact-probe required source paths omitted by the refreshed bulk index. **Why:** Reuses the existing UUID-proven transfer, inventory/recovery and retention plan; binds optional live byte measurement without changing parent, destination or deletion authorization.

- `confirm_source_identity_before_manual_snapshot` (function/method, line 551): Print and enforce the shared manual-snapshot source identity guard. **Why:** Reuses the existing UUID-proven transfer, inventory/recovery and retention plan; binds optional live byte measurement without changing parent, destination or deletion authorization.

- `_is_app_manual_snapshot` (function/method, line 603): Return True for source Timeshift O snapshots created by this app. **Why:** Reuses the existing UUID-proven transfer, inventory/recovery and retention plan; binds optional live byte measurement without changing parent, destination or deletion authorization.

- `_pending_app_manual_snapshots` (function/method, line 619): Return app-created on-demand snapshots that still need syncing. **Why:** Reuses the existing UUID-proven transfer, inventory/recovery and retention plan; binds optional live byte measurement without changing parent, destination or deletion authorization.

- `_maybe_create_manual_snapshot` (function/method, line 644): Optionally create a source Timeshift tag O snapshot before sync. **Why:** Reuses the existing UUID-proven transfer, inventory/recovery and retention plan; binds optional live byte measurement without changing parent, destination or deletion authorization.

- `MANUAL_SNAPSHOT_VERIFY_CHECKS` / `MANUAL_SNAPSHOT_VERIFY_WAIT_SECONDS` (constants): 4 reads, 30 s apart, for the new manual snapshot.

- `_new_manual_snapshot_names` (function/method, line 739): New snapshots since the create that carry tag O and the app comment (the marker when the comment contains it). **Why:** The snapshot Timeshift reported as created must be identified, not just any new name.

- `_snapshots_in_sync_order` (function/method, line 760): Return source snapshots oldest-to-newest for Btrfs send. **Why:** Reuses the existing UUID-proven transfer, inventory/recovery and retention plan; binds optional live byte measurement without changing parent, destination or deletion authorization.

- `_select_initial_sync_snapshots` (function/method, line 766): Select retained snapshots for any sync, plus completed metadata refreshes. **Why:** Reuses the existing UUID-proven transfer, inventory/recovery and retention plan; binds optional live byte measurement without changing parent, destination or deletion authorization.

- `print_snapshot_table` (function/method, line 803): Print source snapshots in table form. **Why:** Reuses the existing UUID-proven transfer, inventory/recovery and retention plan; binds optional live byte measurement without changing parent, destination or deletion authorization.

- `_dest_subvolume_path` (function/method, line 814): Return the final local path for one received subvolume. **Why:** Reuses the existing UUID-proven transfer, inventory/recovery and retention plan; binds optional live byte measurement without changing parent, destination or deletion authorization.

- `_target_snapshot_dir` (function/method, line 824): Return the managed destination date subvolume passed to `btrfs receive`. **Why:** Reuses the existing UUID-proven transfer, inventory/recovery and retention plan; binds optional live byte measurement without changing parent, destination or deletion authorization.

- `_destination_info_json_path` (function/method, line 834): Return the destination Timeshift control-file path for one snapshot. **Why:** Reuses the existing UUID-proven transfer, inventory/recovery and retention plan; binds optional live byte measurement without changing parent, destination or deletion authorization.

- `_ensure_destination_snapshot_subvolume` (function/method, line 840): Create or validate one managed destination date subvolume. **Why:** Reuses the existing UUID-proven transfer, inventory/recovery and retention plan; binds optional live byte measurement without changing parent, destination or deletion authorization.

- `_validate_destination_snapshot_layout` (function/method, line 890): Refuse ordinary/symlinked date entries after exact Btrfs verification. **Why:** Reuses the existing UUID-proven transfer, inventory/recovery and retention plan; binds optional live byte measurement without changing parent, destination or deletion authorization.

- `_atomic_write_snapshot_info_json` (function/method, line 951): Atomically write one captured Timeshift ``info.json`` file. **Why:** Reuses the existing UUID-proven transfer, inventory/recovery and retention plan; binds optional live byte measurement without changing parent, destination or deletion authorization.

- `_received_payload_problem` (function/method, line 1157): Return why a just-received payload is not proven complete (missing metadata, not read-only, no Received UUID, or Received UUID different from the send-stream UUID), or None. **Why:** `sync_once` records a payload as synced only after this proof; a zero pipeline exit status alone is not accepted. **0.2.20:** an unreadable send side (with the read error) or a send side without UUID is "not verified"; 0.2.19 skipped the comparison and recorded the payload.

- `RECEIVE_VERIFY_ATTEMPTS` (constant): 2: an unproven receive is cleaned up and sent once more in the same run.

- `_read_meta_with_one_retry` (function/method, line 1140): Run a metadata read, retrying once after an error; return the result or the error. **Why:** A transient SSH/sudo hiccup does not fail the item, and a persistent one is reported instead of hidden.

- `_clock_skew_unsynced_snapshots` (function/method, line 2508): Return floor-skipped dates that were never backed up but were created (by Btrfs subvolume ID) after a backed-up date with a later name. **Why:** A source clock that was ahead makes later snapshots fall below the sync floor; without this, they would never be backed up while the run reports success. Genuinely old snapshots are created before every later-named one and are never reported.

- `_clock_skew_unsynced_snapshots.creation_ids` (function/method, line 2532): Return creation-order IDs for one date from its originals, or from its cache copies when the originals are gone (more conservative).

- `_print_clock_skew_warning` (function/method, line 2564): Print the affected dates, the cause and the `sync --run --snapshot DATE` recovery command.

- `_require_snapshot_info_json` (function/method, line 984): Return captured control-file content or raise a precise sync error. **Why:** Reuses the existing UUID-proven transfer, inventory/recovery and retention plan; binds optional live byte measurement without changing parent, destination or deletion authorization.

- `_sync_snapshot_info_json` (function/method, line 1018): Create or refresh destination ``info.json`` for one complete snapshot. **Why:** Reuses the existing UUID-proven transfer, inventory/recovery and retention plan; binds optional live byte measurement without changing parent, destination or deletion authorization.

- `_destination_has_existing_snapshots` (function/method, line 1058): Return true only when a date directory contains a configured payload subvolume. **Why:** Reuses the existing UUID-proven transfer, inventory/recovery and retention plan; binds optional live byte measurement without changing parent, destination or deletion authorization.

- `_snapshot_destination_paths_exist` (function/method, line 1079): Return True only when every expected destination subvolume path exists. **Why:** Reuses the existing UUID-proven transfer, inventory/recovery and retention plan; binds optional live byte measurement without changing parent, destination or deletion authorization.

- `_preview_send_path` (function/method, line 1084): Return the send path that would be used, without creating cache snapshots. **Why:** Reuses the existing UUID-proven transfer, inventory/recovery and retention plan; binds optional live byte measurement without changing parent, destination or deletion authorization.

- `_send_path_kind_text` (function/method, line 1098): Return human text explaining who owns the selected send path. **Why:** Reuses the existing UUID-proven transfer, inventory/recovery and retention plan; binds optional live byte measurement without changing parent, destination or deletion authorization.

- `_ensure_source_send_path` (function/method, line 1108): Resolve one real send path through the shared cache operation. **Why:** Reuses the existing UUID-proven transfer, inventory/recovery and retention plan; binds optional live byte measurement without changing parent, destination or deletion authorization.

- `_cleanup_incomplete_destination_receive` (function/method, line 1184): Delete one exact incomplete destination Btrfs child before retrying. **Why:** Reuses the existing UUID-proven transfer, inventory/recovery and retention plan; binds optional live byte measurement without changing parent, destination or deletion authorization.

- `_cleanup_source_cache_snapshot_version` (function/method, line 1214): Delete one app-owned cache date through the shared tree engine. **Why:** Reuses the existing UUID-proven transfer, inventory/recovery and retention plan; binds optional live byte measurement without changing parent, destination or deletion authorization.

- `_cleanup_destination_snapshot_version` (function/method, line 1245): Delete one destination date through the shared tree engine. **Why:** Reuses the existing UUID-proven transfer, inventory/recovery and retention plan; binds optional live byte measurement without changing parent, destination or deletion authorization.

- `_refresh_snapshot_source_subvolumes_live` (function/method, line 1274): Return configured source subvolumes, preferring the bulk index. **Why:** Reuses the existing UUID-proven transfer, inventory/recovery and retention plan; binds optional live byte measurement without changing parent, destination or deletion authorization.

- `_snapshot_destination_has_any_path` (function/method, line 1303): Return True when the destination date folder or configured children exist. **Why:** Reuses the existing UUID-proven transfer, inventory/recovery and retention plan; binds optional live byte measurement without changing parent, destination or deletion authorization.

- `_snapshot_state_is_complete_with_destination` (function/method, line 1312): Return True only when state and destination contain every configured subvolume. **Why:** Reuses the existing UUID-proven transfer, inventory/recovery and retention plan; binds optional live byte measurement without changing parent, destination or deletion authorization.

- `_recover_snapshot_version` (function/method, line 1319): Remove stale current-version traces from cache, destination, and state. **Why:** Reuses the existing UUID-proven transfer, inventory/recovery and retention plan; binds optional live byte measurement without changing parent, destination or deletion authorization.

- `_recover_snapshot_version.handle` (function/method, line 1352): Dispatch cache, destination and state recovery actions in the planned whole-date order. **Why:** Reuses the existing UUID-proven transfer, inventory/recovery and retention plan; binds optional live byte measurement without changing parent, destination or deletion authorization.

- `_prepare_snapshot_for_transfer_or_recover` (function/method, line 1374): Return True when a snapshot can be transferred, False when skipped. **Why:** Reuses the existing UUID-proven transfer, inventory/recovery and retention plan; binds optional live byte measurement without changing parent, destination or deletion authorization.

- `_recover_stale_state_snapshots_missing_from_source` (function/method, line 1448): Clean incomplete state entries whose Timeshift source name is gone. **Why:** Reuses the existing UUID-proven transfer, inventory/recovery and retention plan; binds optional live byte measurement without changing parent, destination or deletion authorization.

- `_read_local_destination_parent_metadata` (function/method, line 1480): Read metadata for the destination snapshot that would be the receiver parent. **Why:** Reuses the existing UUID-proven transfer, inventory/recovery and retention plan; binds optional live byte measurement without changing parent, destination or deletion authorization.

- `_match_source_path_to_destination_received_uuid` (function/method, line 1502): Check whether a source send-stream UUID matches destination identity. **Why:** Reuses the existing UUID-proven transfer, inventory/recovery and retention plan; binds optional live byte measurement without changing parent, destination or deletion authorization.

- `_select_verified_parent_send_path` (function/method, line 1564): Select a safe source parent path for incremental send without recreating it. **Why:** Reuses the existing UUID-proven transfer, inventory/recovery and retention plan; binds optional live byte measurement without changing parent, destination or deletion authorization.

- `_select_verified_parent_send_path.add_candidate` (function/method, line 1593): Add distinct candidate send paths with metadata and an origin label before exact parent UUID validation. **Why:** Reuses the existing UUID-proven transfer, inventory/recovery and retention plan; binds optional live byte measurement without changing parent, destination or deletion authorization.

- `_state_uuid_values_for_path` (function/method, line 1671): Return a saved UUID hint for a candidate; never authorize receiver identity. **Why:** Reuses the existing UUID-proven transfer, inventory/recovery and retention plan; binds optional live byte measurement without changing parent, destination or deletion authorization.

- `_find_confirmed_sync_floor` (function/method, line 1688): Return the newest complete state date with a proven immutable shared parent. **Why:** Reuses the existing UUID-proven transfer, inventory/recovery and retention plan; binds optional live byte measurement without changing parent, destination or deletion authorization.

- `_destination_snapshot_names` (function/method, line 1791): Return destination snapshot folder names sorted oldest-to-newest. **Why:** Reuses the existing UUID-proven transfer, inventory/recovery and retention plan; binds optional live byte measurement without changing parent, destination or deletion authorization.

- `_expected_original_source_path` (function/method, line 1800): Return the Timeshift-owned original source path for one snapshot/subvolume. **Why:** Reuses the existing UUID-proven transfer, inventory/recovery and retention plan; binds optional live byte measurement without changing parent, destination or deletion authorization.

- `_source_cache_meta_by_uuid` (function/method, line 1806): Return indexed read-only source-cache metadata for one send UUID. **Why:** Reuses the existing UUID-proven transfer, inventory/recovery and retention plan; binds optional live byte measurement without changing parent, destination or deletion authorization.

- `_match_existing_destination_to_source` (function/method, line 1825): Match one existing destination subvolume to an exact source/cache UUID. **Why:** Reuses the existing UUID-proven transfer, inventory/recovery and retention plan; binds optional live byte measurement without changing parent, destination or deletion authorization. **0.2.20:** when Timeshift lists the date, its original must be readable (one retry) and a Btrfs subvolume with a UUID; otherwise the date is not adopted, with the reason.

- `_recover_state_from_existing_destination` (function/method, line 1913): Merge missing complete UUID-proven dates into empty or populated state without inventing parents. **Why:** Reuses the existing UUID-proven transfer, inventory/recovery and retention plan; binds optional live byte measurement without changing parent, destination or deletion authorization. **0.2.20:** a listed date whose original could not be proven is skipped; each skipped date is held back with key `state-date:<date>`, withdrawn if the same run then completes that date. **0.2.21:** now runs `_adopt_proven_destination_dates`, then `_track_repository_dates`, and saves when the tracked map changed.

- `_repository_dates` (function/method, line 1951): Snapshot-date names directly below a root in a Btrfs index.

- `_track_repository_dates` (function/method, line 1970): Record every cache/backup date that is not a proven pair in `tracked_dates`, with tags from Timeshift, else the backup's info.json, else unknown; drop dates gone from both places or now proven; report newly tracked dates once (withdrawn if the run completes them); print `TRACKED DATES`. **Why:** Nothing the app holds may be outside state.json and retention.

- `_adopt_proven_destination_dates` (function/method, line 2069): The previous adoption of complete UUID-proven pairs; returns its skip reasons for tracking instead of warning. **Why:** Proven pairs and tracked dates are kept apart.

- `_filesystem_parent_candidates` (function/method, line 2204): Find local destination parent candidates by matching snapshot names. **Why:** Reuses the existing UUID-proven transfer, inventory/recovery and retention plan; binds optional live byte measurement without changing parent, destination or deletion authorization.

- `_select_parent` (function/method, line 2228): Choose the newest valid incremental parent. **Why:** Reuses the existing UUID-proven transfer, inventory/recovery and retention plan; binds optional live byte measurement without changing parent, destination or deletion authorization.

- `_verify_sync_viability_before_manual_snapshot` (function/method, line 2380): Prove sync can start before asking Timeshift to create a snapshot. **Why:** Reuses the existing UUID-proven transfer, inventory/recovery and retention plan; binds optional live byte measurement without changing parent, destination or deletion authorization.

- `_verify_sync_viability_before_manual_snapshot.verify_parent_for` (function/method, line 2437): Verify a pending or future manual snapshot can use a safe incremental parent; abort source creation on failure. **Why:** Reuses the existing UUID-proven transfer, inventory/recovery and retention plan; binds optional live byte measurement without changing parent, destination or deletion authorization.

- `sync_once` (function/method, line 2581): Run one sync pass. **Why:** Reuses the existing UUID-proven transfer, inventory/recovery and retention plan; binds optional live byte measurement without changing parent, destination or deletion authorization. At the end it reports clock-skew-skipped dates through `_clock_skew_unsynced_snapshots` and `_print_clock_skew_warning` and returns them in the summary. **0.2.17:** in SSH mode one startup session replaces `source.test()`, the source path preflight session and the first inventory session; local mode is unchanged. **0.2.20:** after a manual snapshot the new one must be listed with tag O and the app comment (up to `MANUAL_SNAPSHOT_VERIFY_CHECKS` reads), or the run fails; an unproven receive goes through `recover_from_unverified_receive`; a completed date resolves its held-back `state-date` item.

- `sync_once.load_source_inventory` (function/method, line 2647): Build and report one coherent source inventory generation. **Why:** Reuses the existing UUID-proven transfer, inventory/recovery and retention plan; binds optional live byte measurement without changing parent, destination or deletion authorization. **0.2.17:** the first call returns the inventory already read in the SSH startup session instead of reading again.

- `sync_once.pending_snapshot_names` (function/method, line 2838): Count only dates needing sends, respecting floor, completed work and limit. **Why:** Reuses the existing UUID-proven transfer, inventory/recovery and retention plan; binds optional live byte measurement without changing parent, destination or deletion authorization.

- `sync_once.build_snapshot_queue` (function/method, line 2860): Build one pure oldest-to-newest sync plan, then return its snapshot queue. **Why:** Reuses the existing UUID-proven transfer, inventory/recovery and retention plan; binds optional live byte measurement without changing parent, destination or deletion authorization.

- `sync_once.recover_from_source_inventory_change` (function/method, line 2909): Recover one failed snapshot version and rebuild all source lists. **Why:** Reuses the existing UUID-proven transfer, inventory/recovery and retention plan; binds optional live byte measurement without changing parent, destination or deletion authorization. **0.2.20:** the cleanup/rebuild/restart part moved to `restart_snapshot_version`, shared with unverified receives.

- `sync_once.restart_snapshot_version` (function/method, line 2979): Remove one snapshot version's cache/destination/state traces, correct in-run accounting, reload the source inventory and rebuild the queue. **Why:** One recovery path for source changes and unverified receives.

- `sync_once.recover_from_unverified_receive` (function/method, line 3049): Print `RECEIVED PAYLOAD NOT VERIFIED`, then clean up and send again, or stop after `RECEIVE_VERIFY_ATTEMPTS`. **Why:** Nothing is recorded as synced without a proven Received UUID.

- `sync_once._read_send_meta` (function/method, line 3531): Read the send-side metadata from the cache index or the source. **Why:** Wrapped by `_read_meta_with_one_retry` for the receive check.

## `timeshift_btrfs_sync/timeshift.py`

**Role:** Current source/build entry. Timeshift command wrappers and parser for `timeshift --list`.

**Why:** Wraps Timeshift listing/creation and verified deletion; retries only startup lock denial every minute so busy scheduling preserves fresh discovery without replaying destructive compound commands.

- `TimeshiftBusyError` (class, line 29): Signal Timeshift's startup lock denial, before any command work occurs. **Why:** Wraps Timeshift listing/creation and verified deletion; retries only startup lock denial every minute so busy scheduling preserves fresh discovery without replaying destructive compound commands.

- `TimeshiftBusyError.__init__` (function/method, line 32): Retain the reported PID solely for the normal wait message. **Why:** Wraps Timeshift listing/creation and verified deletion; retries only startup lock denial every minute so busy scheduling preserves fresh discovery without replaying destructive compound commands. Scoped within `TimeshiftBusyError` to use its existing endpoint, state or callback context.

- `raise_if_timeshift_busy` (function/method, line 39): Recognize only exit-1 startup lock denial; transport/other errors stay fatal. **Why:** Wraps Timeshift listing/creation and verified deletion; retries only startup lock denial every minute so busy scheduling preserves fresh discovery without replaying destructive compound commands.

- `wait_for_timeshift` (function/method, line 53): Retry a complete operation every minute only after startup lock denial. **Why:** Wraps Timeshift listing/creation and verified deletion; retries only startup lock denial every minute so busy scheduling preserves fresh discovery without replaying destructive compound commands.

- `run_source_timeshift_command` (function/method, line 79): Wait for a single list/create command denied at Timeshift startup. **Why:** Wraps Timeshift listing/creation and verified deletion; retries only startup lock denial every minute so busy scheduling preserves fresh discovery without replaying destructive compound commands.

- `run_source_timeshift_command.attempt` (function/method, line 86): Capture one startup result and reject every non-busy command failure. **Why:** Wraps Timeshift listing/creation and verified deletion; retries only startup lock denial every minute so busy scheduling preserves fresh discovery without replaying destructive compound commands. Scoped within `run_source_timeshift_command` to use its existing endpoint, state or callback context.

- `timeshift_cmd` (function/method, line 98): Build a source-side shell command that invokes sudo+timeshift. **Why:** Wraps Timeshift listing/creation and verified deletion; retries only startup lock denial every minute so busy scheduling preserves fresh discovery without replaying destructive compound commands.

- `normalize_tags` (function/method, line 104): Return unique Timeshift tag letters found in text. **Why:** Wraps Timeshift listing/creation and verified deletion; retries only startup lock denial every minute so busy scheduling preserves fresh discovery without replaying destructive compound commands.

- `TIMESHIFT_HEADER_RE` (module constant): Matches the `Num … Name … Tags … Description` header of `timeshift --list`. **Why:** The header's column offsets are the only unambiguous boundary between the Tags and Description columns.

- `_is_tag_token` (function/method, line 117): Return True for one token made only of distinct Timeshift tag letters. **Why:** Shared strict test for header-less tag tokens; duplicate letters such as `OO` are not tags.

- `_split_tags_by_tokens` (function/method, line 124): Split header-less `TAGS DESCRIPTION` text using only two accepted tag shapes: a run of single letters (`O B D`) or one compact first token (`DWM`). **Why:** Prevents a description word made of tag letters, such as `DB` in `O DB migration`, from becoming tags D and B.

- `parse_timeshift_list` (function/method, line 146): Parse Timeshift snapshot names and tag/comment text. When the `Num Name Tags Description` header is present, its column offsets split Tags from Description; otherwise `_split_tags_by_tokens` applies conservative token rules. A description starting with tag letters (for example `DB migration`) can no longer add D/B tags and take a retention slot from a real daily/boot snapshot. **Why:** Wraps Timeshift listing/creation and verified deletion; retries only startup lock denial every minute so busy scheduling preserves fresh discovery without replaying destructive compound commands.

- `list_source_snapshots` (function/method, line 188): Discover source snapshots through SSH or local source commands. **Why:** Wraps Timeshift listing/creation and verified deletion; retries only startup lock denial every minute so busy scheduling preserves fresh discovery without replaying destructive compound commands.

- `create_remote_manual_snapshot_cmd` (function/method, line 229): Build the Timeshift manual/on-demand snapshot create command. **Why:** Wraps Timeshift listing/creation and verified deletion; retries only startup lock denial every minute so busy scheduling preserves fresh discovery without replaying destructive compound commands.

- `create_source_manual_snapshot` (function/method, line 255): Create a source Timeshift on-demand snapshot through SSH or locally. **Why:** Wraps Timeshift listing/creation and verified deletion; retries only startup lock denial every minute so busy scheduling preserves fresh discovery without replaying destructive compound commands. **0.2.20:** Timeshift's "snapshots are currently paused" refusal (26.11 and later) becomes `TimeshiftSnapshotsPausedError` with a clear explanation.

- `TimeshiftSnapshotsPausedError` (class, line 248): Timeshift refused a scripted snapshot because snapshots are paused. **Why:** A specific, actionable error instead of a generic command failure.

- `TIMESHIFT_PAUSED_RE` (constant): Matches Timeshift's paused message.

- `delete_remote_manual_snapshot_cmd` (function/method, line 275): Build one Timeshift delete command with an in-command verification list. **Why:** Wraps Timeshift listing/creation and verified deletion; retries only startup lock denial every minute so busy scheduling preserves fresh discovery without replaying destructive compound commands. **0.2.27:** the list runs whatever `timeshift --delete` returned (`; rc=$?;`), and its exit status is printed after the marker; some Timeshift releases exit 0 after a failed removal and others may not.

- `timeshift_qgroup_abort` (function/method, line 314): Return the qgroup `0/N` when Timeshift's output is exactly `Deleted subvolume: <name> (Id:N)`, then `E: Failed to destroy qgroup: '0/N'` for that same N, then `E: Failed to remove snapshot: <snapshot>`, with no other `E:` line; else None. **Why:** Only Timeshift's known qgroup bug may be retried; every other error stays a failure. **0.2.27:** new.

- `TimeshiftDeleteResult` (class, line 351): Attempts, qgroups Timeshift failed to destroy, and the source quota state of a confirmed delete. **Why:** The caller classifies a worked-around delete by quota state. **0.2.27:** new.

- `_delete_once` (function/method, line 361): Run one delete-and-list; return Timeshift's delete output and whether it still lists the snapshot. **Why:** Every attempt is verified against Timeshift's own list. **0.2.27:** new.

- `source_quota_state` (function/method, line 378): Return `off`, `on` or `unknown` from `btrfs qgroup show` on the source snapshot root. **Why:** Quotas off makes the qgroup failure meaningless; quotas on leaves a possible stale qgroup worth a warning; an unreadable state is never guessed. **0.2.27:** new.

- `delete_source_manual_snapshot` (function/method, line 392): Delete one app-created source snapshot through Timeshift and verify it is gone. **Why:** Wraps Timeshift listing/creation and verified deletion; retries only startup lock denial every minute so busy scheduling preserves fresh discovery without replaying destructive compound commands. **0.2.27:** returns `TimeshiftDeleteResult`; on exactly Timeshift's qgroup abort it repeats `timeshift --delete` (at most one attempt per subvolume plus one), verifies each, and reads the source quota state; any other outcome raises with Timeshift's `E:` lines.

## `timeshift_btrfs_sync/topology.py`

**Role:** Current source/build entry. Command topology descriptions and safety checks.

**Why:** Makes endpoint ownership explicit and refuses pull-restore configurations for sync because sync always writes its destination locally.

- `TopologyError` (class, line 21): Raised when a command/config combination would use unintended hosts. **Why:** Makes endpoint ownership explicit and refuses pull-restore configurations for sync because sync always writes its destination locally.

- `TopologyDescription` (class, line 26): Human-readable endpoint ownership for one command. **Why:** Makes endpoint ownership explicit and refuses pull-restore configurations for sync because sync always writes its destination locally.

- `_ssh_target` (function/method, line 34): Format the configured user/host for topology diagnostics or report an unconfigured SSH endpoint. **Why:** Makes endpoint ownership explicit and refuses pull-restore configurations for sync because sync always writes its destination locally.

- `describe_sync_topology` (function/method, line 42): Return the endpoints actually used by ``sync``. **Why:** Makes endpoint ownership explicit and refuses pull-restore configurations for sync because sync always writes its destination locally.

- `describe_restore_topology` (function/method, line 57): Return the endpoints actually used by ``restore``. **Why:** Makes endpoint ownership explicit and refuses pull-restore configurations for sync because sync always writes its destination locally.

- `reject_pull_restore_profile_for_sync` (function/method, line 79): Refuse ``sync`` with a profile whose restore backup lives over SSH. **Why:** Makes endpoint ownership explicit and refuses pull-restore configurations for sync because sync always writes its destination locally.

## `timeshift_btrfs_sync/transfer_size.py`

**Role:** Current source/build entry. Btrfs send-stream size measurement and destination-capacity checks.

**Why:** Measures or estimates the exact planned send and compares conservative Btrfs free space plus margin before receive; estimates remain distinct from actual transferred bytes.

- `TransferSizeError` (class, line 28): Raised when send-size measurement or destination-space probing fails. **Why:** Measures or estimates the exact planned send and compares conservative Btrfs free space plus margin before receive; estimates remain distinct from actual transferred bytes.

- `TransferSizeMeasurement` (class, line 33): One measured or estimated Btrfs send-stream size. **Why:** Measures or estimates the exact planned send and compares conservative Btrfs free space plus margin before receive; estimates remain distinct from actual transferred bytes.

- `parse_size_bytes` (function/method, line 41): Parse a binary K/M/G/T/P/E size string into bytes. **Why:** Measures or estimates the exact planned send and compares conservative Btrfs free space plus margin before receive; estimates remain distinct from actual transferred bytes.

- `format_bytes` (function/method, line 66): Format bytes as a compact IEC value plus the exact byte count. **Why:** Measures or estimates the exact planned send and compares conservative Btrfs free space plus margin before receive; estimates remain distinct from actual transferred bytes.

- `parse_btrfs_usage_free_bytes` (function/method, line 81): Return the conservative ``Free (estimated)`` value from raw Btrfs usage. **Why:** Measures or estimates the exact planned send and compares conservative Btrfs free space plus margin before receive; estimates remain distinct from actual transferred bytes.

- `parse_estimate_changed_bytes` (function/method, line 96): Parse the source-side ASCII estimate summary into bytes. **Why:** Measures or estimates the exact planned send and compares conservative Btrfs free space plus margin before receive; estimates remain distinct from actual transferred bytes.

- `exact_send_stream_size` (function/method, line 115): Generate and count the real send stream entirely on the source endpoint. **Why:** Measures or estimates the exact planned send and compares conservative Btrfs free space plus margin before receive; estimates remain distinct from actual transferred bytes.

- `estimated_send_stream_size` (function/method, line 185): Return a fast parent-specific changed-data estimate without file payload. **Why:** Measures or estimates the exact planned send and compares conservative Btrfs free space plus margin before receive; estimates remain distinct from actual transferred bytes.

- `destination_free_bytes` (function/method, line 305): Return conservative Btrfs estimated free bytes for the destination filesystem. **Why:** Measures or estimates the exact planned send and compares conservative Btrfs free space plus margin before receive; estimates remain distinct from actual transferred bytes.

## `timeshift_btrfs_sync/tree_ops.py`

**Role:** Current source/build entry. Single Btrfs tree discovery, deletion, and post-verification engine.

**Why:** Uses one deepest-first Btrfs deletion engine with protected-root checks, exact confirmations and final absence proof; ordinary non-empty roots are refused.

- `TreeDeleteResult` (class, line 18): Record planned, confirmed and remaining paths plus errors and final root-absence proof for one cleanup. **Why:** Uses one deepest-first Btrfs deletion engine with protected-root checks, exact confirmations and final absence proof; ordinary non-empty roots are refused.

- `TreeDeleteResult.success` (property, line 27): Report success only when there are no errors and the configured root is independently verified absent. **Why:** Uses one deepest-first Btrfs deletion engine with protected-root checks, exact confirmations and final absence proof; ordinary non-empty roots are refused. Scoped within `TreeDeleteResult` to use its existing endpoint, state or callback context.

- `NativeCacheDeletionProof` (class, line 34): Exact native identities below a repository root anchored to state/cache/receiver pairs. **Why:** Uses one deepest-first Btrfs deletion engine with protected-root checks, exact confirmations and final absence proof; ordinary non-empty roots are refused.

- `_native_cache_view` (function/method, line 44): Check the surviving repository identity and read live IDs without ordinary directory access. **Why:** Uses one deepest-first Btrfs deletion engine with protected-root checks, exact confirmations and final absence proof; ordinary non-empty roots are refused.

- `_path_exists` (function/method, line 82): Probe endpoint path existence and distinguish absent paths from command errors. **Why:** Uses one deepest-first Btrfs deletion engine with protected-root checks, exact confirmations and final absence proof; ordinary non-empty roots are refused.

- `discover_subvolume_tree` (function/method, line 93): Discover a complete nested Btrfs tree in one endpoint list command. **Why:** Uses one deepest-first Btrfs deletion engine with protected-root checks, exact confirmations and final absence proof; ordinary non-empty roots are refused. **0.2.16:** with `probe`, reuses that probe's `show` and parent graph instead of reading them again.

- `list_direct_entries` (function/method, line 130): List exact direct children with shell built-ins on either endpoint. **Why:** Uses one deepest-first Btrfs deletion engine with protected-root checks, exact confirmations and final absence proof; ordinary non-empty roots are refused.

- `_validate_confirmations` (function/method, line 146): Compare planned and confirmed exact paths and record missing or unexpected deletion confirmations. **Why:** Uses one deepest-first Btrfs deletion engine with protected-root checks, exact confirmations and final absence proof; ordinary non-empty roots are refused.

- `_verify_absent` (function/method, line 163): Independently prove the configured root is gone and inventory any surviving subvolumes. **Why:** Uses one deepest-first Btrfs deletion engine with protected-root checks, exact confirmations and final absence proof; ordinary non-empty roots are refused.

- `delete_subvolume_tree` (function/method, line 356): Delete one managed tree deepest-first and prove the root is absent. **Why:** Uses one deepest-first Btrfs deletion engine with protected-root checks, exact confirmations and final absence proof; ordinary non-empty roots are refused. A protected root is refused in both directions: the tree may not be inside a protected root, and it may not contain one (deleting an ancestor would delete the protected tree as descendants). Both checks run before any command, first on the path text and then on the physical paths (symlinks and `..` resolved on the endpoint that owns the paths). If the physical paths cannot be resolved, deletion is refused. **0.2.16:** the ordinary path reads the tree once through `_probe_tree` (one SSH session remotely) and verifies through `_verify_absent_probed`; native ID-based deletion keeps its exact previous reads and never uses ordinary path readers.

- `_resolve_physical_paths` (function/method, line 180): Resolve the deletion root and protected roots to physical paths. **Why:** Path text cannot prove separation: an ancestor symlink can make an apparently separate path point into Timeshift snapshots. Local paths use `os.path.realpath`; remote paths use one unprivileged `realpath -m --` on their own host (no new sudo rule). Any failure, wrong line count or newline in a path returns `None`, so the caller fails closed.

- `_protected_root_error` (function/method, line 345): Return the refusal message when a root is, is inside, or contains a protected root, by text or by physical path. **Why:** Keeps the lexical and physical checks identical in both directions.

- `_TreeProbe` (class, line 205): Results of the read-only probes for one tree: existence, physical paths, `show`, descendants and direct entries. **Why:** lets the deletion logic stay unchanged while the reads are combined.

- `_probe_tree_individually` (function/method, line 228): Local endpoint: the same reads through the individual helpers. **Why:** no SSH to save locally, and existing behaviour and checks stay identical.

- `_probe_tree` (function/method, line 241): Run all read-only probes for a tree in one endpoint shell over SSH, each result framed and base64-encoded. **Why:** replaces one SSH session per read (about 9 per deleted date). `realpath -m` runs unprivileged, only when protected roots apply; the parent graph only when `show` succeeded.

- `_discover_from_probe` (function/method, line 309): The same plan as `discover_subvolume_tree`, from a probe. **Why:** no second `show` and parent-graph read.

- `_verify_absent_probed` (function/method, line 324): `_verify_absent` with existence, `show` and the remaining tree in one SSH call; local endpoints use `_verify_absent`. **Why:** fewer SSH sessions per deletion with the same proof of absence.

## `tools/pyinstaller_entry.py`

**Role:** Current source/build entry. Small PyInstaller entry point for building the ts-btrfs executable.

**Why:** Invokes the real CLI through a normal script so PyInstaller can package the same command behavior.

No function or class definitions. The module exposes metadata or invokes the existing CLI entry point.

## Application commands

### `init-config` → `cli.cmd_init_config`

Write one packaged complete TOML profile. This command does not need --config.
The generated file contains every supported configuration key with comments.

Profiles (backup direction and restore direction are independent):
  sync: SSH Timeshift source -> local backup; local restore default
  restore-pull: SSH backup -> local Timeshift restore
  remote-roundtrip: SSH Timeshift -> local backup -> SSH Timeshift restore
  local-backup: local Timeshift -> local backup
  remote-pull: SSH Timeshift -> local backup
  local-restore: local backup -> local Timeshift restore
  remote-push-restore: local backup -> SSH Timeshift restore
  remote-pull-restore: SSH backup -> local Timeshift restore

Examples:
  ts-btrfs init-config --profile local-backup --path ./local-backup.toml
  ts-btrfs init-config --profile remote-push-restore --path ./restore.toml
  ts-btrfs init-config --profile sync --path ./config.toml --force

An existing file is preserved unless --force is supplied. Edit all host/path settings before use.

### `list-snapshots` → `cli.cmd_list_snapshots`

Print Timeshift snapshots, cache_root snapshots, then target_root snapshots, with space on each side.
Use configured source/destination sudo prefixes only for Btrfs/Timeshift reads.
Timeshift --list supplies source tags/descriptions; omitted dates use ordinary JSON reads.
Btrfs lists discover protected paths and nested payloads without requiring sudo ls/cat.
Always compare cache/destination dates and full readonly send/Received UUID pairs.
No sudo shell/file-reader/df, app locks/state/log writes, notifications, transfers,
snapshot creation or cleanup are performed. Timeshift --list can mount its normal repository.
Permission/tool failures remain visible and exit 1 after reporting the other side.
Pair differences are warnings by default; --check-pairs also makes them exit 1.

Auto uses restore rules if restore.mode is ssh or ssh-target, otherwise backup rules.
Backup: source.mode chooses the Timeshift/cache host; destination is always local.
Restore: restore.mode chooses both hosts exactly as the restore command does.
Source/destination headings always identify Timeshift/cache and backup repositories,
even when data would flow from backup to Timeshift during restore.

Examples:
  ts-btrfs list-snapshots --config ./config.toml
  ts-btrfs list-snapshots --config ./restore.toml --workflow restore --include-timeshift

Rows are physical dates plus Timeshift-listed dates not confirmed below snapshot_root.
Metadata origins are labeled; missing originals may use an existing target copy only
when all configured live readonly payload UUIDs match. No state metadata is invented.
Free space prefers ordinary df; native Btrfs reads resolve denied reads/unknown types.
Cache/target own info.json is read without sudo; unresolved metadata remains unknown.

### `test-source` → `cli.cmd_test_source`

Test the configured source command endpoint without sending or deleting snapshots.
SSH mode first verifies the SSH connection; local mode skips SSH. The command then
runs Timeshift --list and Btrfs --version through the configured source sudo/commands.

Example:
  ts-btrfs test-source --config ./config.toml

If it fails, the failing SSH/Timeshift/Btrfs command is the item to repair. This command does not test destination capacity or perform a backup.

### `list-source` → `cli.cmd_list_source`

List Timeshift snapshots found on the configured source.
Fast mode is the default: Timeshift metadata is parsed and expected payload paths are constructed.
Add --verify-btrfs when you need slower per-payload Btrfs verification.

Examples:
  ts-btrfs list-source --config ./config.toml
  ts-btrfs list-source --config ./config.toml --verify-btrfs

Use --verify-btrfs when diagnosing a wrong snapshot_root, missing @/@home payload, or unexpected Btrfs layout. Omit it for normal quick inventory.

### `sync` → `cli.cmd_sync`

Back up Timeshift snapshot payloads from the configured source into the local destination.target_root.
source.mode selects local versus SSH source. Normal sync never writes a remote backup destination.
If source Timeshift reports its startup lock is busy, retry every 60 seconds and refresh the complete source inventory before planning transfers. Ctrl+C cancels the wait.
Real sync refreshes the inventory between completed snapshot dates and recalculates completed + remaining progress. Optional [mqtt_monitor] publishes live status and Home Assistant discovery. Dry-run does not publish live monitoring.
Without --run or --dry-run, config.default_dry_run selects preview versus real execution.

Flag relationships:
  --dry-run and --run are mutually exclusive. If neither is used, default_dry_run from FILE decides.
  --snapshot DATE restricts discovery/transfer to that Timeshift timestamp and skips automatic manual-snapshot creation for other dates.
  --resend bypasses only the state.json 'already synced' skip; it does not bypass UUID lineage, existing-path, topology, or receive safety checks.
  --prune enables retention after sync even when prune_after_sync=false. prune_after_sync=true enables it without --prune.
  --yes-delete authorizes deletion only when pruning is actually requested and the command is in real-run mode.

Examples:
  ts-btrfs sync --config ./config.toml --dry-run
  ts-btrfs sync --config ./config.toml --run --limit 1
  ts-btrfs sync --config ./config.toml --snapshot 2026-08-14_16-33-59 --run
  ts-btrfs sync --config ./config.toml --run --prune --yes-delete

Troubleshooting:
  If a pull-restore profile is refused, normal remote-source backup needs source.mode=ssh and a local destination; do not use restore.mode=ssh for the same sync profile.
  If transfer-size preflight refuses space, adjust destination capacity or the [stream] transfer-size settings in FILE; --resend does not override capacity safety.

### `prune` → `cli.cmd_prune`

Reconcile complete missing repository pairs, then apply retention without transferring snapshots.
App-created tag O snapshots can also be retired from Timeshift only when they still match
manual_snapshot.marker and their required backup payloads are proven complete.
source.delete_redundant_snapshots (default true) previews proven stale readonly cache dates.
destination.delete_redundant_snapshots (default true) previews destination-only readonly dates
no newer than the latest confirmed state pair, including older leftovers; cache absence and UUID ownership are required.
Real redundant cache/destination deletion runs only after successful sync; standalone prune does not delete extras.

Flag relationships:
  --dry-run and --run are mutually exclusive. If neither is supplied, config.default_dry_run decides.
  A real run may calculate a delete plan, but no retention delete is allowed without --yes-delete.
  --yes-delete does not bypass protected snapshots, keep_latest/common-parent rules, backup proof, or Timeshift marker checks.

Examples:
  ts-btrfs prune --config ./config.toml --dry-run
  ts-btrfs prune --config ./config.toml --run --yes-delete

If the command says 'Refusing to delete without --yes-delete', review the printed plan and rerun with both --run and --yes-delete only if the plan is correct.

### `restore` → `cli.cmd_restore`

Restore backup payloads into source.snapshot_root in Timeshift's native layout.
[restore].mode selects transport: local = local backup -> local Timeshift; ssh = SSH backup -> local Timeshift;
ssh-target = local backup -> SSH Timeshift. source.mode does not select restore direction.
Exactly one of --snapshot DATE or --all is required.

Flag relationships and safety:
  --snapshot DATE performs one full restore and is mutually exclusive with --all.
  --all restores the proven chain newer than the newest safely confirmed shared timestamp.
  --allow-no-common-parent is valid only with --all and is needed only when --all cannot prove a common timestamp; real execution adds stronger typed confirmations.
  --allow-os-identity-mismatch is needed only when identity cannot be proven; real execution requires an additional exact typed acknowledgement.
  --create-pre-restore-snapshot creates one tag O safety snapshot on the Timeshift restore target, never on the backup repository.
  --run requires --i-understand-this-modifies-timeshift; the command still asks for the documented typed retention-risk confirmation before receive.
  --dry-run and --run are mutually exclusive; if neither is supplied, config.default_dry_run decides.

Examples:
  ts-btrfs restore --config ./config.toml --snapshot 2026-08-14_16-33-59 --dry-run
  ts-btrfs restore --config ./config.toml --all --dry-run
  ts-btrfs restore --config ./config.toml --all --run --i-understand-this-modifies-timeshift
  ts-btrfs restore --config ./config.toml --all --allow-no-common-parent --allow-os-identity-mismatch --run --i-understand-this-modifies-timeshift

When a guard refuses a real restore, read the refusal literally: add a danger override only after independently verifying the condition named by that refusal.

### `create-manual` → `cli.cmd_create_manual`

Ask the configured source Timeshift endpoint to create one on-demand snapshot (tag O).
Before creation the command validates source/destination paths and, when backups already exist,
requires UUID-confirmed source/destination continuity so a stray manual snapshot is not created on the wrong source.

Example:
  ts-btrfs create-manual --config ./config.toml --comment 'before kernel upgrade'

This command is always real; it has no --dry-run/--run pair. The supplied comment is passed to Timeshift. Automatic app-created snapshot recognition during retention additionally depends on your configured manual_snapshot.marker.

### `destroy-leftovers` → `cli.cmd_destroy_leftovers`

Permanently destroy selected app-owned Btrfs trees. This ignores state.json and retention rules.
source.snapshot_root is never a target. Dry-run is the default for this maintenance command.

Selection (exactly one is required):
  --delete-source       source.cache_root only
  --delete-destination  destination.target_root only
  --delete-both         both of the above; still never source.snapshot_root

Real deletion requires ALL of: a delete selection, --run, --i-understand-this-destroys-data, and the command's typed confirmations.
--dry-run is optional because preview is already the default when --run is absent. Ordinary non-empty roots are refused; the app does not fall back to recursive ordinary-file removal.

Examples:
  ts-btrfs destroy-leftovers --config ./config.toml --delete-destination --dry-run
  ts-btrfs destroy-leftovers --config ./config.toml --delete-both --run --i-understand-this-destroys-data

### `clear-state` → `cli.cmd_clear_state`

Remove only the configured state_file; snapshots are not deleted. Dry-run is the default.
A real run acquires the existing app lock so state cannot be cleared while sync/prune is active.
After clearing, later sync can recover only entries it can prove again from exact live Btrfs UUID relationships.

Real removal requires BOTH --run and --i-understand-this-clears-state, followed by guarded typed confirmations.
--dry-run is optional because preview is already the default when --run is absent. The command does not create missing destination/helper folders merely to clear state.

Examples:
  ts-btrfs clear-state --config ./config.toml --dry-run
  ts-btrfs clear-state --config ./config.toml --run --i-understand-this-clears-state

### `delete-lock` → `cli.cmd_delete_lock`

Remove only the configured lock_file when it is stale. Dry-run is the default.
This command is not a way to stop or bypass a running ts-btrfs process; if the lock is held, stop the process normally instead.

Real removal requires BOTH --run and --i-understand-this-deletes-lock, followed by guarded typed confirmations.
--dry-run is optional because preview is already the default when --run is absent.

Examples:
  ts-btrfs delete-lock --config ./config.toml --dry-run
  ts-btrfs delete-lock --config ./config.toml --run --i-understand-this-deletes-lock

### `show-state` → `cli.cmd_show_state`

Read the configured local state.json that records completed payloads, source/send UUID identity,
destination Received UUID relationships, and incremental-parent metadata. This command does not modify state.

Examples:
  ts-btrfs show-state --config ./config.toml
  ts-btrfs show-state --config ./config.toml --json

Use --json when you need the complete stored structure for diagnosis or automation. The default table is a compact human-readable summary.

## Standalone shell helper

`delete-btrfs-tree.sh` is preserved as an independent tool. Its safety policy is broader than managed application cleanup: it removes ordinary leftovers after subvolume deletion. The Python runtime never calls it.

- `usage`: print flags, modes and destination-preservation rules so a user can preview before opting into deletion.
- `die`: report a fatal error and stop before subsequent cleanup phases.
- `require_command`: verify each external dependency before examining a destination.
- `discover_outermost_subvolumes`: use NUL-separated inode-256 candidates and prune traversal at outer subvolumes, for native recursive Btrfs deletion and final verification.
- `discover_all_subvolumes_deepest_first`: discover child-before-parent candidates for older Btrfs tools without recursive deletion support.
- Argument parsing: `--help` and `--version` exit without mutation; `--dry-run` is default; `--yes-delete` enables permanent removal; exactly one destination is required.
- `realpath`: resolve the existing destination before refusing `/` and validating its filesystem.
- `findmnt`: require writable Btrfs and reject nested mounts so ordinary cleanup cannot cross a mount boundary.
- `btrfs subvolume show`: prove every inode candidate is an actual subvolume before deletion.
- `btrfs --dry-run subvolume delete --recursive`: show native recursive deletion when supported; older tools print the planned deepest-first order.
- `btrfs subvolume delete [--recursive] --commit-after`: remove validated candidates; a failure stops ordinary cleanup.
- `find`: rediscover remaining subvolumes before ordinary-file removal, and check the destination is empty afterward.
- `rm -rf --`: used only by this original independent helper to remove ordinary leftovers after all subvolumes are gone; this is absent from managed Python tree deletion.

## Real-Timeshift integration lab (`tests/integration`)

Opt-in, root-only scripts that test the app against real Timeshift 24.01 on a virtual Ubuntu-on-Btrfs system reached over SSH. They are kept apart from the unit suite, which needs none of this. See `tests/integration/README.md` for requirements and host changes.

- `lab_common.sh`: shared, environment-overridable settings (`TS_LAB_DIR`, `TS_LAB_ROOT`, ports, suite, mirror, disk sizes) and helpers. `lab_require_opt_in` refuses with exit 2 unless `TS_BTRFS_INTEGRATION=1`; `lab_require_root`; `lab_require_commands`; `lab_load_state`/`lab_record` read and append the lab's own resource record (`lab-state.env`) so teardown touches only what setup created; `lab_chroot`; `lab_app` runs this checkout on the host (SSH-source and backup-host role); `lab_guest_app` runs the copy inside the virtual system (local mode and pull restore).
- `setup_timeshift_lab.sh`: removes a previous lab, optionally installs host packages, builds and caches a guest system with `debootstrap` (Timeshift, OpenSSH, sudo, faketime, mbuffer; build-host SSH keys removed), adds a zram udev probe rule because Timeshift reads disks through `lsblk`, creates two zram system disks (Timeshift ignores loop devices as system disk; RAID1 metadata so it has free space), mounts the guest with `rslave` binds so later unmounting cannot reach the host's `/dev` or `/sys`, writes `timeshift.json` with H/D/W/M schedules, creates the restricted `ts-btrfs-sync-user` with the project's `sudoers/source-minimal.example` plus the README's restore rights, generates lab-only SSH keys, starts the guest sshd and a separate host sshd that reads only lab files, and writes the host SSH config.
- `run_timeshift_scenarios.sh`: one PASS/FAIL line per check and `RESULT: N passed, M failed`; exit 0 only if all passed. Refuses to run twice on one lab. Covers real `--create --tags` snapshots with every tag and a tag-like comment, SSH full/incremental sync with byte-level verification, state tags against Timeshift's `info.json`, refusal after a lost send cache, incremental sync with prune, app on-demand retention, Timeshift's own `--check` scheduler under `faketime` over about six weeks, read counts (a `sync` with nothing new: one SSH session, no command naming a date, Timeshift UUID check not skipped; `list-snapshots`: one SSH session, three complete tables, no Btrfs `filesystem usage`/`show`), clock skew detection and recovery, SIGTERM during a throttled transfer, push, pull and local restore, local-mode sync, final integrity of both repositories and absence of key material. Helpers: `ts_dates`/`ts_count` (Timeshift's listing), `info_tags` (Timeshift's tag words to letters), `create` (change data, then `timeshift --create`, optionally under `faketime`), `derive_config`, `state_tags_match_timeshift`, `restore_input` (piped confirmations), `common_dates`.
- `verify_backup.sh`: per payload an `rsync --checksum` dry-run (content, permissions, owners, devices, ACLs, xattrs), read-only flag and Received UUID; identical `info.json`. Only the payload root's own mtime is ignored (a known `btrfs receive` property).
- `teardown_timeshift_lab.sh`: refuses an unsafe `TS_LAB_DIR`, runs `lab_release_resources` and exits 1 if anything is left; with `--purge` it then runs `lab_purge_dir`. Keeps `TS_LAB_DIR` (cached guest system, outputs, logs) without `--purge`.
- `lab_common.sh` path safety and teardown helpers: `lab_unsafe_reason` resolves a path with `realpath -m` and refuses relative paths, `/` and top-level paths, system directories, shared directories such as `/var/tmp`, and a bare home folder or mounted disk (`/home/example_user`, `/mnt/data`, `/media/disk`), so spellings like `/tmp/`, `//tmp`, `/tmp/.` or `/home/example_user/..` cannot pass. `lab_mounted_at_or_below` reads `/proc/mounts`. `lab_check_dirs_for_setup` accepts only a new, empty or lab-marked `TS_LAB_DIR` and a new or empty, unmounted `TS_LAB_ROOT` that does not contain the lab folder; `lab_mark_dir` writes the `.ts-btrfs-lab-dir` marker. `lab_purge_dir` deletes only a safe, marked folder with no recorded resources and nothing mounted below it, and checks the folder is gone. `lab_release_resources` stops only live `sshd` processes named in the lab pid files, unmounts, detaches only loop devices still backed by lab images, resets only zram disks labelled `ts-lab-system`, removes the udev rule it added, and then verifies each item; the record is deleted only when everything is gone, otherwise the leftovers are listed and it returns 1.
- `check_unit_tests_portable.sh`: no root needed. Puts failing stub commands for sudo, btrfs, timeshift, ssh, mosquitto and faketime first on `PATH`, runs the unit suite without `tests/integration`, and fails if any unit test reached one of those tools or the suite failed.

## Systemd, sudoers and Home Assistant commands

- `systemd/ts-btrfs-sync.service` invokes `ts-btrfs sync --config … --run --prune --yes-delete` to run backup and authorized retention; its configured path must be adapted before enabling.
- `home-assistant/dashboard.yaml` defines built-in Markdown/entity cards: replace BACKUP_ID with the stable identity command output, repeat cards per job, and use retained last_result when live state expires.
- `home-assistant/automations.yaml` has disabled heartbeat-loss and runtime examples. persistent_notification.create makes a local HA notice only after their state/template conditions; normal post-success idle expiry does not alert.
- `systemd/ts-btrfs-sync.timer` schedules the service hourly, randomizes by up to ten minutes and catches missed runs with Persistent=true.
- `sudoers/source-minimal.example` permits only configured Btrfs/Timeshift source commands; ordinary info.json reading uses normal user permissions.
- The supplied Home Assistant queue (sanitized example; every machine, entity, device ID, topic and payload is a placeholder) uses time/MQTT triggers, switch.turn_on for power, connectivity waits, mqtt.publish for job start, MQTT result waits, status parsing, Pushover notifications and script calls. Each configured machine has its own status handling and continuation after timeout/failure. These are external integration examples; none is invoked by the CLI.

## Distributed artifacts

- No prebuilt executable is distributed. `scripts/build_pyinstaller.py` builds `dist/ts-btrfs` locally; `dist/` is ignored by Git and excluded from the project ZIP.
- The older nested project and its duplicate docs/tests/helpers were removed in an earlier release. Root documents describe current usage.

Coverage: 718 current source/build symbols; 1310 test symbols (unit suite and the opt-in integration wrapper).

## Python environment installation

- `python3 -m venv .venv`: creates an isolated Python environment for the project.
- `. .venv/bin/activate`: selects that environment for the current shell.
- `python -m pip install -r requirements.txt`: reads the root requirements file; its `-e .[mqtt,pyinstaller]` entry installs the existing project/CLI, MQTT support and executable builder with their dependencies from pyproject.toml. Run from the project root.
- `python -m pip check`: verifies declared Python dependency compatibility in the environment.
- `python -m pip install -e '.[mqtt]'`: installs optional MQTT publishing support from the existing project extra.
- `deactivate`: restores the shell environment after venv activation.

- `python -c "import paho.mqtt.client; import PyInstaller"`: verifies the full environment contains both required feature modules before building.
- `python3 scripts/build_pyinstaller.py --mode onefile --with-mqtt`: packages the existing CLI with all config templates and the lazy MQTT import into a one-file executable.

## Automatic manufacturer Markdown card

`home-assistant/manufacturer-monitor.yaml` is one built-in Markdown card. It uses the shared live monitor and the new stream measurements/retained last-success sensor. No dashboard code authorizes transfers or deletion. `states.sensor` enumerates devices, `device_id` associates entities, `device_attr` checks the configured manufacturer group and readable name, and `device_entities` locates status/result sensors through suffixes or friendly labels. A `seen` namespace avoids one record per metric sensor. Run IDs and parsed started_at determine whether a retained result resolves live data; unavailable unfinished newer runs stay unknown/heartbeat-lost. `state_attr` reads the actual Timeshift field names, `states` reads availability/status, and date formatting renders ended_at locally. Counts use whole snapshot dates and the existing refreshed remaining plan. With measurement enabled, byte averages use cumulative actual stream traffic, including active/retried attempts, divided by whole CLI elapsed time; a retained last-success sensor preserves successful history across later failures. Missing values remain unknown and zero totals do not create a fake percentage. These choices keep the overview useful without authorizing any backup or deletion operation.

## Complete CLI option explanations

These flags are registered by `cli.build_parser`, using the shared config, run-mode, deletion-consent and version helpers. They expose the existing workflow handlers described above. Command help also explains the required combinations and why explicit confirmations protect data.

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

## Release documentation

`VERSIONING.md` contains the complete change ledger. `COMMENTED_CODE_MAP.md` contains the function and command explanations, including this option index. Release checks are performed before packaging and reported with each delivery; internal audit, verification and manifest reports are not distributed. No release tooling is added to the runtime.

## `tests/test_manufacturer_dashboard.py`

**Role:** Offline regression rendering of the automatic manufacturer card. Jinja2 is optional for this test module; it is not an application dependency.

- `datetime_value` (function/method, line 17): Model HA datetime conversion without an installed HA server. **Why:** Exercises the shipped template through isolated HA-style registries so live/retained selection and truthful measurements can be checked without a production broker or HA installation.

- `timestamp` (function/method, line 25): Convert valid timestamps while retaining unknown input as unknown. **Why:** Exercises the shipped template through isolated HA-style registries so live/retained selection and truthful measurements can be checked without a production broker or HA installation.

- `ManufacturerDashboardTests` (class, line 32): Verify actual template counters, metrics and live/retained run selection. **Why:** Exercises the shipped template through isolated HA-style registries so live/retained selection and truthful measurements can be checked without a production broker or HA installation.

- `ManufacturerDashboardTests.setUp` (function/method, line 35): Create isolated registries and load the actual packaged template. **Why:** Exercises the shipped template through isolated HA-style registries so live/retained selection and truthful measurements can be checked without a production broker or HA installation.

- `ManufacturerDashboardTests.job` (function/method, line 41): Add one discovered job and its status/result/metric fixture entities. **Why:** Exercises the shipped template through isolated HA-style registries so live/retained selection and truthful measurements can be checked without a production broker or HA installation.

- `ManufacturerDashboardTests.render` (function/method, line 62): Execute the actual Jinja card through the HA APIs it references. **Why:** Exercises the shipped template through isolated HA-style registries so live/retained selection and truthful measurements can be checked without a production broker or HA installation.

- `ManufacturerDashboardTests.render.States` (class, line 65): Provide both states.sensor iteration and callable state lookup. **Why:** Exercises the shipped template through isolated HA-style registries so live/retained selection and truthful measurements can be checked without a production broker or HA installation.

- `ManufacturerDashboardTests.render.States.__call__` (function/method, line 68): Return unknown for absent entities, matching HA state lookup. **Why:** Exercises the shipped template through isolated HA-style registries so live/retained selection and truthful measurements can be checked without a production broker or HA installation.

- `ManufacturerDashboardTests.render.device_id` (function/method, line 71): Resolve the registered device independently of the entity name. **Why:** Exercises the shipped template through isolated HA-style registries so live/retained selection and truthful measurements can be checked without a production broker or HA installation.

- `ManufacturerDashboardTests.render.device_attr` (function/method, line 74): Read device metadata for either a device ID or entity ID. **Why:** Exercises the shipped template through isolated HA-style registries so live/retained selection and truthful measurements can be checked without a production broker or HA installation.

- `ManufacturerDashboardTests.render.device_entities` (function/method, line 78): Return every fixture entity associated with a discovered job. **Why:** Exercises the shipped template through isolated HA-style registries so live/retained selection and truthful measurements can be checked without a production broker or HA installation.

- `ManufacturerDashboardTests.render.state_attr` (function/method, line 81): Read real fixture attributes without inventing zero metrics. **Why:** Exercises the shipped template through isolated HA-style registries so live/retained selection and truthful measurements can be checked without a production broker or HA installation.

- `ManufacturerDashboardTests.test_manufacturer_filter_and_device_deduplication` (function/method, line 90): Include each Timeshift config once and exclude unrelated manufacturers. **Why:** Exercises the shipped template through isolated HA-style registries so live/retained selection and truthful measurements can be checked without a production broker or HA installation.

- `ManufacturerDashboardTests.test_summary_counts` (function/method, line 98): Count active, retained success/failure and unknown jobs separately. **Why:** Exercises the shipped template through isolated HA-style registries so live/retained selection and truthful measurements can be checked without a production broker or HA installation.

- `ManufacturerDashboardTests.test_first_run_without_retained_entity` (function/method, line 104): Show a first live run before its result entity is present. **Why:** Exercises the shipped template through isolated HA-style registries so live/retained selection and truthful measurements can be checked without a production broker or HA installation.

- `ManufacturerDashboardTests.test_renamed_entity_ids` (function/method, line 109): Find renamed entities through their default friendly labels. **Why:** Exercises the shipped template through isolated HA-style registries so live/retained selection and truthful measurements can be checked without a production broker or HA installation.

- `ManufacturerDashboardTests.test_current_run_beats_prior_success` (function/method, line 114): Do not show an older completed result as the active run's outcome. **Why:** Exercises the shipped template through isolated HA-style registries so live/retained selection and truthful measurements can be checked without a production broker or HA installation.

- `ManufacturerDashboardTests.test_matching_result_beats_stale_running` (function/method, line 119): Handle a completion received before its live terminal update. **Why:** Exercises the shipped template through isolated HA-style registries so live/retained selection and truthful measurements can be checked without a production broker or HA installation.

- `ManufacturerDashboardTests.test_newer_result_beats_older_live_run` (function/method, line 124): Use the later retained run instead of a delayed older live packet. **Why:** Exercises the shipped template through isolated HA-style registries so live/retained selection and truthful measurements can be checked without a production broker or HA installation.

- `ManufacturerDashboardTests.test_expired_unfinished_run_remains_unknown` (function/method, line 129): A lost newer heartbeat cannot inherit the old run's success. **Why:** Exercises the shipped template through isolated HA-style registries so live/retained selection and truthful measurements can be checked without a production broker or HA installation.

- `ManufacturerDashboardTests.test_normal_idle_expiry_uses_matching_result` (function/method, line 137): Preserve a matching completed result through normal live expiry. **Why:** Exercises the shipped template through isolated HA-style registries so live/retained selection and truthful measurements can be checked without a production broker or HA installation.

- `ManufacturerDashboardTests.test_unfinished_statuses_remain_distinct` (function/method, line 145): Keep incomplete/interrupted outcomes distinct from successful completion. **Why:** Exercises the shipped template through isolated HA-style registries so live/retained selection and truthful measurements can be checked without a production broker or HA installation.

- `ManufacturerDashboardTests.test_unknown_metrics` (function/method, line 152): Display missing progress, byte and time measurements as unknown. **Why:** Exercises the shipped template through isolated HA-style registries so live/retained selection and truthful measurements can be checked without a production broker or HA installation.

- `ManufacturerDashboardTests.test_zero_total_has_no_invented_percentage` (function/method, line 161): Represent a no-op as zero selected transfers instead of fake 100 percent. **Why:** Exercises the shipped template through isolated HA-style registries so live/retained selection and truthful measurements can be checked without a production broker or HA installation.

- `ManufacturerDashboardTests.test_snapshot_payload_and_partial_byte_metrics` (function/method, line 168): Read native Timeshift fields and explicitly label partial confirmed bytes. **Why:** Exercises the shipped template through isolated HA-style registries so live/retained selection and truthful measurements can be checked without a production broker or HA installation.

- `ManufacturerDashboardTests.test_zero_runtime_average_is_unknown` (function/method, line 177): Avoid dividing by zero at the start of a run. **Why:** Exercises the shipped template through isolated HA-style registries so live/retained selection and truthful measurements can be checked without a production broker or HA installation.

- `ManufacturerDashboardTests.test_actual_error_and_finish_fields` (function/method, line 182): Format ended_at and exit code while escaping HTML in error text. **Why:** Exercises the shipped template through isolated HA-style registries so live/retained selection and truthful measurements can be checked without a production broker or HA installation.

- `ManufacturerDashboardTests.test_user_device_name` (function/method, line 191): Respect the user's HA device name while grouping by manufacturer. **Why:** Exercises the shipped template through isolated HA-style registries so live/retained selection and truthful measurements can be checked without a production broker or HA installation.

- `ManufacturerDashboardTests.test_empty_dashboard_setup_hint` (function/method, line 196): Explain the monitoring/discovery requirements when no jobs are present. **Why:** Exercises the shipped template through isolated HA-style registries so live/retained selection and truthful measurements can be checked without a production broker or HA installation.


- `ManufacturerDashboardTests.test_last_success_remains_visible_during_later_failure` (function/method, line 203): Use the independent retained success sensor after a newer run fails. **Why:** Verifies truthful live accounting, run/result selection and lifecycle behavior in isolation so production snapshots and external notification services are not needed.

- `ManufacturerDashboardTests.test_actual_stream_measurement_labels` (function/method, line 213): Distinguish active cumulative byte measurement from legacy confirmed totals. **Why:** Verifies truthful live accounting, run/result selection and lifecycle behavior in isolation so production snapshots and external notification services are not needed.

- `ManufacturerDashboardTests.test_last_success_fallback_to_existing_successful_result` (function/method, line 220): Show an existing retained success before the new success entity has data. **Why:** Verifies truthful live accounting, run/result selection and lifecycle behavior in isolation so production snapshots and external notification services are not needed.

- `ManufacturerDashboardTests.test_only_manufacturer_variable_selects_multiple_jobs` (function/method, line 225): One card value selects all jobs in a custom group without leaking other groups. **Why:** Protects truthful run/byte/result accounting through isolated real-pipe or HA-style fixtures without production snapshots or an external broker.

- `ManufacturerDashboardTests.test_explicit_roles_survive_fully_renamed_entities` (function/method, line 242): Find roles even after both entity IDs and friendly names are user-renamed. **Why:** Protects truthful run/byte/result accounting through isolated real-pipe or HA-style fixtures without production snapshots or an external broker.

- `ManufacturerDashboardTests.test_role_metadata_takes_priority_over_suffix_lookalike` (function/method, line 252): Do not let a similarly named unrelated metric replace explicit status data. **Why:** Protects truthful run/byte/result accounting through isolated real-pipe or HA-style fixtures without production snapshots or an external broker.

- `ManufacturerDashboardTests.test_manufacturer_match_is_exact_and_uses_device_registry` (function/method, line 260): A payload claiming another manufacturer cannot cross the registry filter. **Why:** Protects truthful run/byte/result accounting through isolated real-pipe or HA-style fixtures without production snapshots or an external broker.

- `ManufacturerDashboardTests.test_compatible_dataset_script_uses_its_own_metrics` (function/method, line 266): Read a grouped dataset-style job without editing fields in the card. **Why:** Protects truthful run/byte/result accounting through isolated real-pipe or HA-style fixtures without production snapshots or an external broker.

- `ManufacturerDashboardTests.test_compatible_generic_job_uses_its_own_units_and_time` (function/method, line 279): Render generic task metrics and finished_at from compatible external scripts. **Why:** Protects truthful run/byte/result accounting through isolated real-pipe or HA-style fixtures without production snapshots or an external broker.

- `ManufacturerDashboardTests.test_discovery_role_templates_preserve_metric_attributes` (function/method, line 291): Inject stable HA roles while retaining every incoming measurement field. **Why:** Protects truthful run/byte/result accounting through isolated real-pipe or HA-style fixtures without production snapshots or an external broker.

- `ManufacturerDashboardTests.test_cleanup_and_overall_bars_read_native_counters` (function/method, line 308): Display the actual cleanup date, ordinal, confirmed counts and combined steps. **Why:** Exercises changed inventories, guarded deletion outcomes, truthful progress and actual card rendering using isolated storage/HA fixtures without production data.

- `ManufacturerDashboardTests.test_cleanup_estimate_and_changed_total_are_explicit` (function/method, line 320): Keep the first estimate visible beside a changed current expectation. **Why:** Exercises changed inventories, guarded deletion outcomes, truthful progress and actual card rendering using isolated storage/HA fixtures without production data.

- `ManufacturerDashboardTests.test_cleanup_unknown_and_noop_have_no_invented_completion` (function/method, line 331): Unknown plans and known empty plans have separate truthful representations. **Why:** Exercises changed inventories, guarded deletion outcomes, truthful progress and actual card rendering using isolated storage/HA fixtures without production data.

- `ManufacturerDashboardTests.test_disabled_cleanup_and_older_scripts_are_supported` (function/method, line 344): The same manufacturer card remains usable when cleanup metrics are absent. **Why:** Exercises changed inventories, guarded deletion outcomes, truthful progress and actual card rendering using isolated storage/HA fixtures without production data.

- `ManufacturerDashboardTests.test_fractional_progress_never_rounds_incomplete_work_to_100` (function/method, line 352): Large queues cannot show full bars while their last item is still pending. **Why:** Exercises changed inventories, guarded deletion outcomes, truthful progress and actual card rendering using isolated storage/HA fixtures without production data.

- `ManufacturerDashboardTests.test_retained_cleanup_result_displays_after_live_expiry` (function/method, line 361): Finished cleanup and overall counters are read from the durable run result. **Why:** Exercises changed inventories, guarded deletion outcomes, truthful progress and actual card rendering using isolated storage/HA fixtures without production data.
## `tests/test_live_transfer_metrics.py`

**Role:** Isolated live monitoring/dashboard regression checks. Test-only helpers use real local subprocesses or simulated HA registries and no production storage/broker.


- `StreamMeasurementTests` (class, line 22): Check binary preservation, live updates, failure and cancellation with real pipes. **Why:** Verifies truthful live accounting, run/result selection and lifecycle behavior in isolation so production snapshots and external notification services are not needed.

- `StreamMeasurementTests.producer` (function/method, line 24): Emit a known binary Btrfs-stream stand-in, optionally in delayed blocks. **Why:** Verifies truthful live accounting, run/result selection and lifecycle behavior in isolation so production snapshots and external notification services are not needed.

- `StreamMeasurementTests.receiver` (function/method, line 30): Verify every received byte through a SHA-256 assertion in the child. **Why:** Verifies truthful live accounting, run/result selection and lifecycle behavior in isolation so production snapshots and external notification services are not needed.

- `StreamMeasurementTests.test_direct_send_reports_active_exact_bytes` (function/method, line 34): Measure an active Btrfs-send-style stdout stream before its producer exits. **Why:** Verifies truthful live accounting, run/result selection and lifecycle behavior in isolation so production snapshots and external notification services are not needed.

- `StreamMeasurementTests.test_mbuffer_output_counts_stream_not_rounded_diagnostics` (function/method, line 44): Count actual buffer output even when stderr totals are rounded or absent. **Why:** Verifies truthful live accounting, run/result selection and lifecycle behavior in isolation so production snapshots and external notification services are not needed.

- `StreamMeasurementTests.test_installed_mbuffer_binary_stream` (function/method, line 53): Exercise the installed optional buffer with a real binary producer/consumer. **Why:** Verifies truthful live accounting, run/result selection and lifecycle behavior in isolation so production snapshots and external notification services are not needed.

- `StreamMeasurementTests.test_copy_fallback_preserves_binary_stream` (function/method, line 59): Retain exact bytes where kernel splice is unavailable. **Why:** Verifies truthful live accounting, run/result selection and lifecycle behavior in isolation so production snapshots and external notification services are not needed.

- `StreamMeasurementTests.test_observer_failure_cannot_break_transfer` (function/method, line 66): Monitoring callbacks remain non-authoritative for successful storage I/O. **Why:** Verifies truthful live accounting, run/result selection and lifecycle behavior in isolation so production snapshots and external notification services are not needed.

- `StreamMeasurementTests.test_observer_failure_cannot_break_transfer.broken` (function/method, line 68): Model an unavailable observer while leaving the actual stream intact. **Why:** Verifies truthful live accounting, run/result selection and lifecycle behavior in isolation so production snapshots and external notification services are not needed.

- `StreamMeasurementTests.test_zero_byte_stream` (function/method, line 74): Distinguish a measured empty stream from missing measurement. **Why:** Verifies truthful live accounting, run/result selection and lifecycle behavior in isolation so production snapshots and external notification services are not needed.

- `StreamMeasurementTests.test_receive_failure_keeps_storage_diagnostic` (function/method, line 81): Keep existing ENOSPC refusal/recovery semantics while metering a stream. **Why:** Verifies truthful live accounting, run/result selection and lifecycle behavior in isolation so production snapshots and external notification services are not needed.

- `StreamMeasurementTests.test_early_receiver_exit_cannot_be_successful_truncation` (function/method, line 89): Fail if a consumer closes its pipe before the measured stream is relayed. **Why:** Verifies truthful live accounting, run/result selection and lifecycle behavior in isolation so production snapshots and external notification services are not needed.

- `StreamMeasurementTests.test_interrupt_reaps_all_pipeline_processes` (function/method, line 95): Cancellation closes the relay and reaps producer, buffer and receiver. **Why:** Verifies truthful live accounting, run/result selection and lifecycle behavior in isolation so production snapshots and external notification services are not needed.

- `StreamMeasurementTests.test_interrupt_reaps_all_pipeline_processes.record` (function/method, line 98): Track actual process objects for post-interruption cleanup assertions. **Why:** Verifies truthful live accounting, run/result selection and lifecycle behavior in isolation so production snapshots and external notification services are not needed.

- `WholeRunMeasurementTests` (class, line 110): Check cumulative physical traffic, wall runtime and durable last-success results. **Why:** Verifies truthful live accounting, run/result selection and lifecycle behavior in isolation so production snapshots and external notification services are not needed.

- `WholeRunMeasurementTests.setUp` (function/method, line 112): Use the real validated profile without connecting to any external service. **Why:** Verifies truthful live accounting, run/result selection and lifecycle behavior in isolation so production snapshots and external notification services are not needed.

- `WholeRunMeasurementTests.test_retries_accumulate_and_snapshot_updates_do_not_reset_bytes` (function/method, line 118): Count attempted bytes once even when a snapshot retry invalidates completion. **Why:** Verifies truthful live accounting, run/result selection and lifecycle behavior in isolation so production snapshots and external notification services are not needed.

- `WholeRunMeasurementTests.test_average_uses_whole_cli_elapsed_and_updates_each_heartbeat` (function/method, line 131): Divide total stream bytes by elapsed startup/inventory/transfer/cleanup time. **Why:** Verifies truthful live accounting, run/result selection and lifecycle behavior in isolation so production snapshots and external notification services are not needed.

- `WholeRunMeasurementTests.test_last_success_survives_a_later_failure` (function/method, line 143): Only successful final runs replace the retained success topic. **Why:** Verifies truthful live accounting, run/result selection and lifecycle behavior in isolation so production snapshots and external notification services are not needed.

- `WholeRunMeasurementTests.test_last_success_survives_a_later_failure.publish` (function/method, line 146): Model retained broker storage without any socket connection. **Why:** Verifies truthful live accounting, run/result selection and lifecycle behavior in isolation so production snapshots and external notification services are not needed.

- `WholeRunMeasurementTests.test_last_success_sensor_is_retained_and_does_not_expire` (function/method, line 164): Expose a stable timestamp/attributes sensor for every discovered backup job. **Why:** Verifies truthful live accounting, run/result selection and lifecycle behavior in isolation so production snapshots and external notification services are not needed.

- `WholeRunMeasurementTests.test_disabled_byte_measurement_preserves_legacy_totals` (function/method, line 172): Allow monitoring without inserting a stream meter into the pipeline. **Why:** Verifies truthful live accounting, run/result selection and lifecycle behavior in isolation so production snapshots and external notification services are not needed.


- `WholeRunMeasurementTests.test_new_measurement_options_are_strict` (function/method, line 184): Reject mistyped enablement and nonpositive/noninteger callback intervals. **Why:** Protects truthful run/byte/result accounting through isolated real-pipe or HA-style fixtures without production snapshots or an external broker.

- `WholeRunMeasurementTests.test_cli_runtime_includes_config_and_final_notifications` (function/method, line 195): Measure from CLI entry, not just monitor creation or snapshot sends. **Why:** Protects truthful run/byte/result accounting through isolated real-pipe or HA-style fixtures without production snapshots or an external broker.

- `WholeRunMeasurementTests.test_cli_runtime_includes_config_and_final_notifications.load` (function/method, line 201): Model setup work that occurs before lock and monitor acquisition. **Why:** Protects truthful run/byte/result accounting through isolated real-pipe or HA-style fixtures without production snapshots or an external broker.

- `WholeRunMeasurementTests.test_cli_runtime_includes_config_and_final_notifications.work` (function/method, line 205): Model backup work under the actual local lock. **Why:** Protects truthful run/byte/result accounting through isolated real-pipe or HA-style fixtures without production snapshots or an external broker.

- `WholeRunMeasurementTests.test_cli_runtime_includes_config_and_final_notifications.notify` (function/method, line 209): Model completion-notification time after backup work returns. **Why:** Protects truthful run/byte/result accounting through isolated real-pipe or HA-style fixtures without production snapshots or an external broker.

- `WholeRunMeasurementTests.test_cli_runtime_includes_config_and_final_notifications.publish` (function/method, line 212): Capture actual monitor payloads without connecting to a broker. **Why:** Protects truthful run/byte/result accounting through isolated real-pipe or HA-style fixtures without production snapshots or an external broker.
## Live measurement and durable success design

`commands._StreamMeter` forwards the existing binary Btrfs/mbuffer output with kernel splice or bounded copies and reports only successfully forwarded bytes. `monitor.transfer_reporter` binds the active real-run context before forwarding starts. `LiveMonitor.begin_transfer` adds each attempt once, independent of SnapshotProgress version invalidation. `payload` derives average speed from actual cumulative bytes and whole CLI elapsed time. `__exit__` freezes runtime/result after job cleanup/notifications; `_worker` retains last_result always and last_success only on success. `discovery_messages` preserves previous IDs while adding average speed and a last-success timestamp entity. The manufacturer card uses the current snapshot-date counters and independent success record; no fallback invents progress or treats lost heartbeat as a confirmed failure.

## Manufacturer grouping and sensor roles

`MonitorConfig.manufacturer` is a group label with a backward-compatible default; `load_config` validates a nonempty string without control characters and trims surrounding whitespace. `discovery_messages` places it in every existing device record while retaining per-config identifiers and topics. Its JSON attribute templates add live_preview_role for status/last_result/last_success while preserving every incoming value. The Markdown card uses exact device_attr manufacturer matching and role metadata first, then compatibility suffixes/labels. Its one manufacturer variable drives the title and group selection; per-device attributes supply all job values. Snapshot/dataset/generic aliases normalize compatible producers without inventing missing data. No grouping operation authorizes a transfer, modifies native storage or merges distinct job identities.

## `tests/test_cleanup_progress.py`

**Role:** Isolated regression checks using temporary files/processes or simulated HA/broker boundaries.


- `tracked` (function/method, line 17): Run the actual monitor lifecycle with networking disabled at its worker boundary. **Why:** Exercises changed inventories, guarded deletion outcomes, truthful progress and actual card rendering using isolated storage/HA fixtures without production data.

- `plan_groups` (function/method, line 26): Supply one complete inventory generation to all four cleanup groups. **Why:** Exercises changed inventories, guarded deletion outcomes, truthful progress and actual card rendering using isolated storage/HA fixtures without production data.

- `CleanupModelTests` (class, line 32): Prevent shrinking, growing and incomplete plans from falsifying success. **Why:** Exercises changed inventories, guarded deletion outcomes, truthful progress and actual card rendering using isolated storage/HA fixtures without production data.

- `CleanupModelTests.test_requested_starts_unknown_and_disabled_is_zero` (function/method, line 35): Distinguish absent cleanup from inventory that has not been read yet. **Why:** Exercises changed inventories, guarded deletion outcomes, truthful progress and actual card rendering using isolated storage/HA fixtures without production data.

- `CleanupModelTests.test_completed_history_survives_shrink_and_growth` (function/method, line 41): Retain completed jobs when new inventory replaces only pending work. **Why:** Exercises changed inventories, guarded deletion outcomes, truthful progress and actual card rendering using isolated storage/HA fixtures without production data.

- `CleanupModelTests.test_repeated_plans_and_completion_do_not_double_count` (function/method, line 53): Two payloads/sides and repeated observer updates still complete one date job. **Why:** Exercises changed inventories, guarded deletion outcomes, truthful progress and actual card rendering using isolated storage/HA fixtures without production data.

- `CleanupModelTests.test_same_date_in_distinct_cleanup_groups_is_distinct_work` (function/method, line 61): Per-side leftovers retain their identities independently of a paired job. **Why:** Exercises changed inventories, guarded deletion outcomes, truthful progress and actual card rendering using isolated storage/HA fixtures without production data.

- `CleanupModelTests.test_blocked_work_remains_pending_and_later_success_clears_it` (function/method, line 68): Evaluated/refused is not confirmed deleted and cannot finish the bar. **Why:** Exercises changed inventories, guarded deletion outcomes, truthful progress and actual card rendering using isolated storage/HA fixtures without production data.

- `CleanupModelTests.test_current_number_advances_after_completed_and_blocked_dates` (function/method, line 77): Show which evaluated item has been reached without counting it as deleted. **Why:** Exercises changed inventories, guarded deletion outcomes, truthful progress and actual card rendering using isolated storage/HA fixtures without production data.

- `CleanupModelTests.test_unverified_inventory_and_leftover_estimates_stay_unverified` (function/method, line 84): Never convert an unread stage or a forecast into a confirmed empty plan. **Why:** Exercises changed inventories, guarded deletion outcomes, truthful progress and actual card rendering using isolated storage/HA fixtures without production data.

- `CleanupModelTests.test_authoritative_plan_clears_estimate_and_obsolete_blocked_work` (function/method, line 92): A fresh plan may remove ineligible pending dates while retaining successes. **Why:** Exercises changed inventories, guarded deletion outcomes, truthful progress and actual card rendering using isolated storage/HA fixtures without production data.

- `CleanupModelTests.test_broken_observer_does_not_block_cleanup_accounting` (function/method, line 100): Monitoring errors remain isolated from guarded deletion work. **Why:** Exercises changed inventories, guarded deletion outcomes, truthful progress and actual card rendering using isolated storage/HA fixtures without production data.

- `ForecastTests` (class, line 107): Reuse retention and repository selectors without extra probes or state writes. **Why:** Exercises changed inventories, guarded deletion outcomes, truthful progress and actual card rendering using isolated storage/HA fixtures without production data.

- `ForecastTests.setUp` (function/method, line 110): Model two daily backups and a future daily send under one-day retention. **Why:** Exercises changed inventories, guarded deletion outcomes, truthful progress and actual card rendering using isolated storage/HA fixtures without production data.

- `ForecastTests.test_project_pending_transfers_without_mutating_state_or_reading_disk` (function/method, line 124): An upcoming newest date changes expected retention before it is sent. **Why:** Exercises changed inventories, guarded deletion outcomes, truthful progress and actual card rendering using isolated storage/HA fixtures without production data.

- `ForecastTests.test_tag_change_replans_existing_dates_from_current_metadata` (function/method, line 134): Refresh retention tags of already stored dates in the disposable projection. **Why:** Exercises changed inventories, guarded deletion outcomes, truthful progress and actual card rendering using isolated storage/HA fixtures without production data.

- `ForecastTests.test_source_disappearance_changes_forecast_for_pending_sends` (function/method, line 144): An unsent future date disappearing can shrink the initial cleanup estimate. **Why:** Exercises changed inventories, guarded deletion outcomes, truthful progress and actual card rendering using isolated storage/HA fixtures without production data.

- `ForecastTests.test_disabled_cleanup_never_invokes_planner` (function/method, line 152): No new inventory or planning is added to runs without requested monitoring/cleanup. **Why:** Exercises changed inventories, guarded deletion outcomes, truthful progress and actual card rendering using isolated storage/HA fixtures without production data.

- `ForecastTests.test_failed_forecast_is_unknown_and_does_not_fail_backup` (function/method, line 158): Optional planning errors cannot authorize or interrupt the actual workflow. **Why:** Exercises changed inventories, guarded deletion outcomes, truthful progress and actual card rendering using isolated storage/HA fixtures without production data.

- `ForecastTests.test_extra_estimate_reuses_selectors_and_avoids_paired_double_count` (function/method, line 164): Existing cache-only and receiver-only dates contribute separate date jobs. **Why:** Exercises changed inventories, guarded deletion outcomes, truthful progress and actual card rendering using isolated storage/HA fixtures without production data.

- `CleanupLifecycleTests` (class, line 182): Connect real prune decisions and final monitor outcomes through isolated boundaries. **Why:** Exercises changed inventories, guarded deletion outcomes, truthful progress and actual card rendering using isolated storage/HA fixtures without production data.

- `CleanupLifecycleTests.test_overall_combines_both_dynamic_plans_and_keeps_completed_history` (function/method, line 185): Changing either denominator updates the same combined total immediately. **Why:** Exercises changed inventories, guarded deletion outcomes, truthful progress and actual card rendering using isolated storage/HA fixtures without production data.

- `CleanupLifecycleTests.test_unverified_cleanup_is_incomplete_even_after_all_transfers` (function/method, line 198): A normal CLI return cannot silently declare an unknown cleanup stage successful. **Why:** Exercises changed inventories, guarded deletion outcomes, truthful progress and actual card rendering using isolated storage/HA fixtures without production data.

- `CleanupLifecycleTests.test_prune_requires_yes_delete_and_never_uses_estimate_as_consent` (function/method, line 205): Live planning must leave the existing destructive authorization guard intact. **Why:** Exercises changed inventories, guarded deletion outcomes, truthful progress and actual card rendering using isolated storage/HA fixtures without production data.

- `CleanupLifecycleTests.test_real_prune_reports_partial_paired_failure_and_retains_state` (function/method, line 214): A successful destination delete followed by failed cache cleanup completes no job. **Why:** Exercises changed inventories, guarded deletion outcomes, truthful progress and actual card rendering using isolated storage/HA fixtures without production data.

- `CleanupLifecycleTests.test_real_prune_advances_after_required_sides_and_exposes_current_date` (function/method, line 224): The active item stays visible during deletion and completes only with state removal. **Why:** Exercises changed inventories, guarded deletion outcomes, truthful progress and actual card rendering using isolated storage/HA fixtures without production data.

- `CleanupLifecycleTests.test_real_prune_advances_after_required_sides_and_exposes_current_date.destination` (function/method, line 229): Inspect the active date while the original delete handler is running. **Why:** Exercises changed inventories, guarded deletion outcomes, truthful progress and actual card rendering using isolated storage/HA fixtures without production data.

- `CleanupLifecycleTests.test_interrupt_marks_current_cleanup_unconfirmed_without_transfer_failure` (function/method, line 240): Ctrl+C preserves partial cleanup progress and the existing exit 130 behavior. **Why:** Exercises changed inventories, guarded deletion outcomes, truthful progress and actual card rendering using isolated storage/HA fixtures without production data.

- `CleanupLifecycleTests.test_prune_cli_dry_run_does_not_activate_monitor` (function/method, line 249): Standalone prune keeps the original no-lock/no-live dry-run boundary. **Why:** Exercises changed inventories, guarded deletion outcomes, truthful progress and actual card rendering using isolated storage/HA fixtures without production data.

- `CleanupLifecycleTests.test_prune_cli_live_metrics_only_start_while_lock_owned` (function/method, line 286): Standalone cleanup uses the same exclusive-lock ownership as real sync monitoring. **Why:** Exercises changed inventories, guarded deletion outcomes, truthful progress and actual card rendering using isolated storage/HA fixtures without production data.

- `CleanupLifecycleTests.test_prune_cli_live_metrics_only_start_while_lock_owned.prune` (function/method, line 293): Verify real flock exclusion at the actual prune command boundary. **Why:** Exercises changed inventories, guarded deletion outcomes, truthful progress and actual card rendering using isolated storage/HA fixtures without production data.

- `ExtraCleanupProgressTests` (class, line 308): Reuse repository safety fixtures to observe actual one-sided cleanup paths. **Why:** Exercises changed inventories, guarded deletion outcomes, truthful progress and actual card rendering using isolated storage/HA fixtures without production data.

- `ExtraCleanupProgressTests.cache_fixture` (function/method, line 311): Prepare proven bounds and one untracked cache-only date in temporary storage. **Why:** Exercises changed inventories, guarded deletion outcomes, truthful progress and actual card rendering using isolated storage/HA fixtures without production data.

- `ExtraCleanupProgressTests.destination_fixture` (function/method, line 319): Prepare a receiver-only date with the existing native-root proof fixtures. **Why:** Exercises changed inventories, guarded deletion outcomes, truthful progress and actual card rendering using isolated storage/HA fixtures without production data.

- `ExtraCleanupProgressTests.test_cache_success_replaces_forecast_with_fresh_candidates` (function/method, line 327): Refresh a stale two-item estimate and count one confirmed real cache deletion. **Why:** Exercises changed inventories, guarded deletion outcomes, truthful progress and actual card rendering using isolated storage/HA fixtures without production data.

- `ExtraCleanupProgressTests.test_cache_absence_race_is_blocked_and_never_completes` (function/method, line 337): A newly appearing receiver keeps the original race guard and remains unconfirmed. **Why:** Exercises changed inventories, guarded deletion outcomes, truthful progress and actual card rendering using isolated storage/HA fixtures without production data.

- `ExtraCleanupProgressTests.test_cache_delete_failure_retains_pending_job` (function/method, line 346): A failed shared tree deletion advances evaluated count but not completion. **Why:** Exercises changed inventories, guarded deletion outcomes, truthful progress and actual card rendering using isolated storage/HA fixtures without production data.

- `ExtraCleanupProgressTests.test_cache_incomplete_inventory_remains_unknown` (function/method, line 354): Fresh inventory errors replace stale estimates with unknown totals. **Why:** Exercises changed inventories, guarded deletion outcomes, truthful progress and actual card rendering using isolated storage/HA fixtures without production data.

- `ExtraCleanupProgressTests.test_standalone_extra_stage_keeps_successful_sync_guard` (function/method, line 363): Standalone prune reports no authorized extra work and performs no deletion. **Why:** Exercises changed inventories, guarded deletion outcomes, truthful progress and actual card rendering using isolated storage/HA fixtures without production data.

- `ExtraCleanupProgressTests.test_destination_success_and_failure_have_separate_confirmed_counts` (function/method, line 373): Receiver-only deletion uses its own group and counts only verified absence. **Why:** Exercises changed inventories, guarded deletion outcomes, truthful progress and actual card rendering using isolated storage/HA fixtures without production data.

- `CleanupLifecycleTests.test_legacy_source_progress_respects_current_backup_authorization` (function/method, line 257): Count only confirmed app-created source-only deletions; preserve blocked proof cases. **Why:** Exercises changed inventories, guarded deletion outcomes, truthful progress and actual card rendering using isolated storage/HA fixtures without production data.

- `CleanupLifecycleTests.test_cleanup_start_replaces_old_estimate_before_first_delete` (function/method, line 271): Display a changed initial/current count at the first actual cleanup operation. **Why:** Exercises changed inventories, guarded deletion outcomes, truthful progress and actual card rendering using isolated storage/HA fixtures without production data.

- `CleanupLifecycleTests.test_cleanup_start_replaces_old_estimate_before_first_delete.destination` (function/method, line 277): Check the fresh plan while the first guarded delete is active. **Why:** Exercises changed inventories, guarded deletion outcomes, truthful progress and actual card rendering using isolated storage/HA fixtures without production data.

## `tests/test_mail_transports.py`

**Role:** Isolated regression checks using temporary files/processes or simulated HA/broker boundaries.


- `MailConfigurationTests` (class, line 22): Keep old SMTP validation while allowing recipient-only local utility mode. **Why:** Verifies SMTP compatibility and local utility config, MIME, recipient and failure behavior with isolated fixtures and no real mail delivery.

- `MailConfigurationTests.load` (function/method, line 25): Parse a minimal ordinary config without touching backup endpoints. **Why:** Verifies SMTP compatibility and local utility config, MIME, recipient and failure behavior with isolated fixtures and no real mail delivery.

- `MailConfigurationTests.test_old_config_retains_smtp_default` (function/method, line 32): Omitted new fields preserve disabled mail and existing SMTP defaults. **Why:** Verifies SMTP compatibility and local utility config, MIME, recipient and failure behavior with isolated fixtures and no real mail delivery.

- `MailConfigurationTests.test_mailx_requires_only_enabled_flag_and_recipient` (function/method, line 37): Local utility delivery needs no app SMTP host, sender or credentials. **Why:** Verifies SMTP compatibility and local utility config, MIME, recipient and failure behavior with isolated fixtures and no real mail delivery.

- `MailConfigurationTests.test_single_recipient_overrides_old_list` (function/method, line 43): Adding to_addr to a generated template cannot also mail its example recipients. **Why:** Verifies SMTP compatibility and local utility config, MIME, recipient and failure behavior with isolated fixtures and no real mail delivery.

- `MailConfigurationTests.test_blank_single_recipient_uses_existing_list` (function/method, line 48): Existing multiple-recipient configs keep working with either transport. **Why:** Verifies SMTP compatibility and local utility config, MIME, recipient and failure behavior with isolated fixtures and no real mail delivery.

- `MailConfigurationTests.test_smtp_still_requires_host_sender_and_recipient` (function/method, line 53): The default backend retains its original mandatory settings. **Why:** Verifies SMTP compatibility and local utility config, MIME, recipient and failure behavior with isolated fixtures and no real mail delivery.

- `MailConfigurationTests.test_smtp_accepts_single_recipient_alias` (function/method, line 60): to_addr works consistently when switching back to Python SMTP. **Why:** Verifies SMTP compatibility and local utility config, MIME, recipient and failure behavior with isolated fixtures and no real mail delivery.

- `MailConfigurationTests.test_ignored_smtp_credentials_and_tls_do_not_block_mailx` (function/method, line 65): Old SMTP settings need not be removed or resolved when mailx is selected. **Why:** Verifies SMTP compatibility and local utility config, MIME, recipient and failure behavior with isolated fixtures and no real mail delivery.

- `MailConfigurationTests.test_smtp_still_rejects_password_and_tls_conflicts` (function/method, line 70): Backend selection does not weaken existing SMTP configuration checks. **Why:** Verifies SMTP compatibility and local utility config, MIME, recipient and failure behavior with isolated fixtures and no real mail delivery.

- `MailConfigurationTests.test_new_options_are_strict_types` (function/method, line 75): Reject strings pretending to be booleans and non-string single recipients. **Why:** Verifies SMTP compatibility and local utility config, MIME, recipient and failure behavior with isolated fixtures and no real mail delivery.

- `MailConfigurationTests.test_mailx_rejects_special_destinations_and_option_injection` (function/method, line 80): A mailx recipient must never select a pipe command, file or command option. **Why:** Verifies SMTP compatibility and local utility config, MIME, recipient and failure behavior with isolated fixtures and no real mail delivery.

- `MailConfigurationTests.test_mailx_accepts_plain_remote_and_local_recipients` (function/method, line 87): Normal local users and common plus-addressed mailboxes remain usable. **Why:** Verifies SMTP compatibility and local utility config, MIME, recipient and failure behavior with isolated fixtures and no real mail delivery.

- `MailConfigurationTests.test_mailx_validates_optional_sender` (function/method, line 93): Reject header/option/file syntax in a supplied local utility sender. **Why:** Verifies SMTP compatibility and local utility config, MIME, recipient and failure behavior with isolated fixtures and no real mail delivery.

- `MailTransportTests` (class, line 99): Verify formatting, arguments, error reporting and unchanged SMTP behavior. **Why:** Verifies SMTP compatibility and local utility config, MIME, recipient and failure behavior with isolated fixtures and no real mail delivery.

- `MailTransportTests.options` (function/method, line 102): Create enabled mailx options without SMTP credentials. **Why:** Verifies SMTP compatibility and local utility config, MIME, recipient and failure behavior with isolated fixtures and no real mail delivery.

- `MailTransportTests.run_mailx` (function/method, line 106): Capture utility argv/stdin while prohibiting SMTP and credential resolution. **Why:** Verifies SMTP compatibility and local utility config, MIME, recipient and failure behavior with isolated fixtures and no real mail delivery.

- `MailTransportTests.test_mailx_sends_plain_body_with_single_recipient_and_no_sender` (function/method, line 114): The minimal feature invokes local mailx with shared subject/body via stdin. **Why:** Verifies SMTP compatibility and local utility config, MIME, recipient and failure behavior with isolated fixtures and no real mail delivery.

- `MailTransportTests.test_gnu_attachments_keep_success_body_filtering_and_size_cap` (function/method, line 123): Reuse .succes text, de-duplicate files and omit empty/oversized/missing logs. **Why:** Verifies SMTP compatibility and local utility config, MIME, recipient and failure behavior with isolated fixtures and no real mail delivery.

- `MailTransportTests.test_optional_sender_and_recipient_list` (function/method, line 134): Pass configured sender while preserving existing recipient-list delivery. **Why:** Verifies SMTP compatibility and local utility config, MIME, recipient and failure behavior with isolated fixtures and no real mail delivery.

- `MailTransportTests.test_s_nail_uses_attachment_flag_and_waits_for_mta` (function/method, line 140): Avoid GNU -a/header confusion and s-nail asynchronous false successes. **Why:** Verifies SMTP compatibility and local utility config, MIME, recipient and failure behavior with isolated fixtures and no real mail delivery.

- `MailTransportTests.test_unknown_mailx_can_send_without_attachments` (function/method, line 147): Keep basic POSIX-style utilities usable when no MIME files are selected. **Why:** Verifies SMTP compatibility and local utility config, MIME, recipient and failure behavior with isolated fixtures and no real mail delivery.

- `MailTransportTests.test_unknown_attachment_syntax_is_refused_before_submission` (function/method, line 151): Never silently lose attachments or reinterpret their names as mail headers. **Why:** Verifies SMTP compatibility and local utility config, MIME, recipient and failure behavior with isolated fixtures and no real mail delivery.

- `MailTransportTests.test_missing_utility_reports_setup_and_never_falls_back_to_smtp` (function/method, line 160): A missing installation gives an actionable error without trying a second transport. **Why:** Verifies SMTP compatibility and local utility config, MIME, recipient and failure behavior with isolated fixtures and no real mail delivery.

- `MailTransportTests.test_mail_command_fallback_when_mailx_name_is_absent` (function/method, line 166): A GNU installation exposing only mail is discovered automatically. **Why:** Verifies SMTP compatibility and local utility config, MIME, recipient and failure behavior with isolated fixtures and no real mail delivery.

- `MailTransportTests.test_disabled_mail_does_not_probe_or_send` (function/method, line 172): Turning email off performs neither subprocess nor SMTP I/O. **Why:** Verifies SMTP compatibility and local utility config, MIME, recipient and failure behavior with isolated fixtures and no real mail delivery.

- `MailTransportTests.test_mailx_failure_is_reported_without_retry` (function/method, line 178): Nonzero utility status remains a notification error rather than triggering duplicates. **Why:** Verifies SMTP compatibility and local utility config, MIME, recipient and failure behavior with isolated fixtures and no real mail delivery.

- `MailTransportTests.test_mailx_timeout_and_os_error_are_reported` (function/method, line 183): Detection/submission failures stay bounded and do not initiate another send. **Why:** Verifies SMTP compatibility and local utility config, MIME, recipient and failure behavior with isolated fixtures and no real mail delivery.

- `MailTransportTests.test_direct_mailx_call_rejects_injected_subject_and_recipient` (function/method, line 190): Direct library users receive the same guards as TOML callers. **Why:** Verifies SMTP compatibility and local utility config, MIME, recipient and failure behavior with isolated fixtures and no real mail delivery.

- `MailTransportTests.test_smtp_tls_auth_body_and_mime_attachment_are_preserved` (function/method, line 198): Default SMTP still uses the same MIME helpers and password resolver. **Why:** Verifies SMTP compatibility and local utility config, MIME, recipient and failure behavior with isolated fixtures and no real mail delivery.

- `MailTransportTests.test_smtp_ssl_single_recipient_and_optional_auth` (function/method, line 212): The new singular recipient works with SSL without forcing SMTP login. **Why:** Verifies SMTP compatibility and local utility config, MIME, recipient and failure behavior with isolated fixtures and no real mail delivery.

- `MailTransportTests.test_notification_failure_is_warning_and_existing_filters_still_apply` (function/method, line 221): Neither backend can alter backup exit handling or bypass success/failure preferences. **Why:** Verifies SMTP compatibility and local utility config, MIME, recipient and failure behavior with isolated fixtures and no real mail delivery.

- `InstalledGNUUtilityTests` (class, line 231): Exercise real GNU MIME composition using an isolated fake MTA, never Postfix delivery. **Why:** Verifies SMTP compatibility and local utility config, MIME, recipient and failure behavior with isolated fixtures and no real mail delivery.

- `InstalledGNUUtilityTests.test_real_mailx_preserves_unicode_body_and_binary_attachment` (function/method, line 234): Run the installed utility but capture its complete message in a temporary local file. **Why:** Verifies SMTP compatibility and local utility config, MIME, recipient and failure behavior with isolated fixtures and no real mail delivery. Skips when the installed Mailutils build lacks the `--mailer` option needed to force the isolated capture MTA (for example Mailutils 3.17 on Ubuntu 24.04).

- `InstalledGNUUtilityTests.test_real_mailx_preserves_unicode_body_and_binary_attachment.isolated` (function/method, line 250): Force real GNU mail to an isolated capture MTA and empty mail configuration. **Why:** Verifies SMTP compatibility and local utility config, MIME, recipient and failure behavior with isolated fixtures and no real mail delivery.

## `tests/test_command_count_regressions.py`

**Role:** Regression tests for 0.2.16: reads do not grow with the number of snapshots.

**Why:** Pins one combined read per root (local and SSH), restore scans without per-entry sudo, index reuse within a run, one-call cache date creation and one-call deletion probes, using real btrfs-progs output as fixtures and fakes that count commands.

- `synthetic_listing` (function/method, line 56): Direct, tree and read-only listings for N dates in the real btrfs-progs format.

- `RecordingLocalEndpoint` (class, line 71): Local endpoint stand-in that answers Btrfs list commands and records them.

- `RecordingLocalEndpoint.__init__` (function/method, line 77): Store canned answers.

- `RecordingLocalEndpoint.run_argv` (function/method, line 82): Answer one Btrfs list command and record it.

- `build_index` (function/method, line 95): Build a local index through the recording endpoint.

- `OneListingTreeTests` (class, line 102): One-listing tree read for the local index.

- `OneListingTreeTests.test_real_listing_maps_nested_payloads_exactly` (function/method, line 103): Real btrfs-progs output maps nested payloads exactly and keeps unrelated subvolumes out.

- `OneListingTreeTests.test_command_count_does_not_grow_with_dates` (function/method, line 116): 3 and 60 dates need the same three commands; none names a date.

- `OneListingTreeTests.test_unavailable_tree_listing_falls_back_per_date` (function/method, line 129): Without the tree listing, the scoped per-date fallback still finds payloads.

- `OneListingTreeTests.test_listing_from_another_filesystem_is_never_applied` (function/method, line 136): A UUID mismatch is never applied; only that date falls back.

- `RemoteInventoryScriptTests` (class, line 146): The one-SSH source inventory script.

- `RemoteInventoryScriptTests.test_one_session_and_one_whole_filesystem_listing_for_both_roots` (function/method, line 147): One `list -p` and one `list -r` for both roots, no per-date loop.

- `RemoteInventoryScriptTests.test_cache_section_reuses_the_snapshot_section_listing` (function/method, line 157): The cache section uses the snapshot section's listings.

- `RepositoryListingTests` (class, line 180): Repository discovery for listing and reconciliation.

- `RepositoryListingTests.test_repository_discovery_is_one_batch_without_per_date_commands` (function/method, line 181): 40 dates need five reads in one batch.

- `RepositoryListingTests.test_repository_discovery_is_one_batch_without_per_date_commands.batch` (function/method, line 185): Answer the batched reads.

- `RestoreScanPrivilegeTests` (class, line 208): Restore directory scan privilege use.

- `RestoreScanPrivilegeTests.run_scan` (function/method, line 211): Run the real scan script with a logging privilege prefix.

- `RestoreScanPrivilegeTests.make_tree` (function/method, line 230): Create Timeshift-like date folders with payloads and `info.json`.

- `RestoreScanPrivilegeTests.test_readable_tree_needs_no_privileged_call` (function/method, line 239): A readable tree of 25 dates needs no privileged call.

- `RestoreScanPrivilegeTests.test_only_a_refused_folder_uses_the_privilege_prefix` (function/method, line 249): As a non-root user, only the refused folder uses the prefix.

- `CacheStepTests` (class, line 262): Send-cache steps.

- `CacheStepTests.make_manager` (function/method, line 263): A cache manager on a remote-looking endpoint with canned script output.

- `CacheStepTests.test_date_creation_is_one_endpoint_call_and_proves_the_date_empty` (function/method, line 271): Show, create and verify are one call; the new date is proven empty.

- `CacheStepTests.test_scoped_parent_probe_is_skipped_only_for_proven_dates` (function/method, line 284): The parent probe runs unless the date is proven.

- `ReconciliationReuseTests` (class, line 303): Index reuse in reconciliation.

- `ReconciliationReuseTests.test_complete_inventory_indexes_are_reused_without_a_second_discovery` (function/method, line 304): Complete indexes are reused; only the filesystem identity is read. Also: the reused cache index keeps its root, and ensuring the cache root runs no command. **0.2.19:** without an identity in the inventory, exactly one unprivileged findmnt read and no Btrfs `run`.

- `InventoryFilesystemIdentityTests` (class, line 349): The Timeshift UUID check uses the identity read in the inventory session.

- `InventoryFilesystemIdentityTests._built` (function/method, line 352): Build an inventory with a Timeshift UUID line and the given identity.

- `InventoryFilesystemIdentityTests._config` (function/method, line 359): Minimal config without a cache root.

- `InventoryFilesystemIdentityTests._refresh` (function/method, line 368): Run reconciliation with a complete destination index and return the mocked source endpoint.

- `InventoryFilesystemIdentityTests.test_matching_identity_from_the_session_needs_no_read` (function/method, line 375): A matching UUID from the session runs no command.

- `InventoryFilesystemIdentityTests.test_different_filesystem_refuses_reconciliation` (function/method, line 381): A different UUID stops reconciliation.

- `InventoryFilesystemIdentityTests.test_unknown_snapshot_root_uuid_refuses_reconciliation` (function/method, line 386): An unknown snapshot_root UUID stops reconciliation (0.2.19 printed a note).

- `InventoryFilesystemIdentityTests.test_missing_timeshift_uuid_refuses_reconciliation` (function/method, line 392): Timeshift output without a UUID line ("Not Selected") stops reconciliation.

- `RemoteTreeProbeTests` (class, line 401): The real deletion probe script behind a remote-looking endpoint and a fake `btrfs`.

- `RemoteTreeProbeTests.setUp` (function/method, line 404): Create the tree, the fake `btrfs` and the endpoint.

- `RemoteTreeProbeTests.setUp.run_shell` (function/method, line 435): Run one script locally and count it.

- `RemoteTreeProbeTests.test_dry_run_reads_the_whole_tree_in_one_call` (function/method, line 443): A dry-run plan needs one call.

- `RemoteTreeProbeTests.test_real_deletion_uses_three_calls_and_proves_absence` (function/method, line 450): A real deletion needs three calls and proves absence.

## `tests/test_config_profile_contract.py`

**Role:** Isolated regression checks using temporary files/processes or simulated HA/broker boundaries.


- `schema` (function/method, line 39): Reuse the loader registries and their runtime dataclasses as independent coverage checks. **Why:** Checks complete section-qualified config examples and their actual parser/CLI/endpoint behavior without contacting backup machines.

- `option_examples` (function/method, line 56): Parse actual/commented assignments by table; prose mentions cannot satisfy coverage. **Why:** Checks complete section-qualified config examples and their actual parser/CLI/endpoint behavior without contacting backup machines.

- `config_text` (function/method, line 72): Encode the scalar/list/table types used by these templates for isolated loader checks. **Why:** Checks complete section-qualified config examples and their actual parser/CLI/endpoint behavior without contacting backup machines.

- `ConfigProfileContractTests` (class, line 82): Keep generated and packaged configs complete, consistent and safe to start editing. **Why:** Checks complete section-qualified config examples and their actual parser/CLI/endpoint behavior without contacting backup machines.

- `ConfigProfileContractTests.profiles` (function/method, line 85): Read the actual profile registry instead of maintaining another filename list. **Why:** Checks complete section-qualified config examples and their actual parser/CLI/endpoint behavior without contacting backup machines.

- `ConfigProfileContractTests.test_registry_matches_runtime_fields` (function/method, line 91): An omitted registry key or stale runtime field cannot hide from the template audit. **Why:** Checks complete section-qualified config examples and their actual parser/CLI/endpoint behavior without contacting backup machines.

- `ConfigProfileContractTests.test_all_templates_are_registered_and_all_profiles_have_a_contract` (function/method, line 99): Adding another template requires an explicit supported workflow and audit expectation. **Why:** Checks complete section-qualified config examples and their actual parser/CLI/endpoint behavior without contacting backup machines.

- `ConfigProfileContractTests.test_each_supported_key_has_a_parseable_assignment_in_every_template` (function/method, line 104): Check section-specific active/optional settings, including every mail and monitor option. **Why:** Checks complete section-qualified config examples and their actual parser/CLI/endpoint behavior without contacting backup machines.

- `ConfigProfileContractTests.test_optional_examples_load_one_at_a_time_with_coherent_credentials` (function/method, line 115): Exercise optional values through the real parser without activating conflicting examples. **Why:** Checks complete section-qualified config examples and their actual parser/CLI/endpoint behavior without contacting backup machines.

- `ConfigProfileContractTests.test_workflow_modes_and_ssh_host_role_match_profile_names` (function/method, line 142): Local backup/restore, SSH pull and SSH push select the intended hosts. **Why:** Checks complete section-qualified config examples and their actual parser/CLI/endpoint behavior without contacting backup machines.

- `ConfigProfileContractTests.test_real_endpoint_constructors_agree_with_the_profile_topology` (function/method, line 155): Use actual endpoint factories without running SSH, Btrfs or Timeshift commands. **Why:** Checks complete section-qualified config examples and their actual parser/CLI/endpoint behavior without contacting backup machines.

- `ConfigProfileContractTests.test_pull_restore_profiles_still_refuse_sync` (function/method, line 168): A remote-backup restore example cannot silently create the wrong local repository. **Why:** Checks complete section-qualified config examples and their actual parser/CLI/endpoint behavior without contacting backup machines.

- `ConfigProfileContractTests.test_all_path_examples_are_absolute_and_metadata_stays_with_backup` (function/method, line 176): Match state to its backup repository while preserving local lock/log examples. **Why:** Checks complete section-qualified config examples and their actual parser/CLI/endpoint behavior without contacting backup machines.

- `ConfigProfileContractTests.test_backup_and_restore_lock_examples_match_the_running_host_role` (function/method, line 191): Backup locks follow local backup metadata; restore-only configs use explicit local locks. **Why:** Checks complete section-qualified config examples and their actual parser/CLI/endpoint behavior without contacting backup machines.

- `ConfigProfileContractTests.test_safety_and_notification_defaults_remain_consistent` (function/method, line 202): Completeness does not activate real runs, new alerts or unsafe deletion options. **Why:** Checks complete section-qualified config examples and their actual parser/CLI/endpoint behavior without contacting backup machines.

- `ConfigProfileContractTests.test_credentials_stay_optional_and_disabled_ssh_examples_are_coherent` (function/method, line 218): No template activates secrets or incompatible password/BatchMode/ControlMaster settings. **Why:** Checks complete section-qualified config examples and their actual parser/CLI/endpoint behavior without contacting backup machines.

- `ConfigProfileContractTests.test_headers_and_flag_comments_match_actual_settings` (function/method, line 229): Make profiles and mail setting locations visible, with no inverted enabled semantics. **Why:** Checks complete section-qualified config examples and their actual parser/CLI/endpoint behavior without contacting backup machines.

- `ConfigProfileContractTests.test_default_and_all_generated_profiles_match_current_packaged_resources` (function/method, line 240): Both default config.example generation and every named profile receive all current settings. **Why:** Checks complete section-qualified config examples and their actual parser/CLI/endpoint behavior without contacting backup machines.

## `tests/test_script_launcher.py`

**Role:** Isolated regression checks using temporary files/processes or simulated HA/broker boundaries.


- `ScriptLauncherTests` (class, line 22): Protect shared CLI behavior, relative paths and complete-project import resolution. **Why:** Exercises the direct-source launcher, shared CLI/resources and safety refusals with site packages disabled and isolated files, without live backup endpoints.

- `ScriptLauncherTests.run_script` (function/method, line 25): Run a real script process with site packages and user Python path disabled. **Why:** Exercises the direct-source launcher, shared CLI/resources and safety refusals with site packages disabled and isolated files, without live backup endpoints.

- `ScriptLauncherTests.test_global_and_every_command_help_version_share_the_cli` (function/method, line 35): All 26 help/version routes work with no installed Python dependencies. **Why:** Exercises the direct-source launcher, shared CLI/resources and safety refusals with site packages disabled and isolated files, without live backup endpoints.

- `ScriptLauncherTests.test_default_and_all_profiles_are_generated_from_another_directory` (function/method, line 45): The script finds bundled resources and leaves relative output paths in the caller's cwd. **Why:** Exercises the direct-source launcher, shared CLI/resources and safety refusals with site packages disabled and isolated files, without live backup endpoints.

- `ScriptLauncherTests.test_relative_config_and_state_paths_keep_caller_directory` (function/method, line 57): Reading state and safe maintenance must not silently chdir to the launcher's directory. **Why:** Exercises the direct-source launcher, shared CLI/resources and safety refusals with site packages disabled and isolated files, without live backup endpoints.

- `ScriptLauncherTests.test_existing_config_is_preserved_without_force` (function/method, line 75): The launcher cannot weaken init-config's existing overwrite refusal. **Why:** Exercises the direct-source launcher, shared CLI/resources and safety refusals with site packages disabled and isolated files, without live backup endpoints.

- `ScriptLauncherTests.test_argument_and_configuration_refusals_keep_exit_codes` (function/method, line 83): Normal parser/config errors still exit 2 through the shared main function. **Why:** Exercises the direct-source launcher, shared CLI/resources and safety refusals with site packages disabled and isolated files, without live backup endpoints.

- `ScriptLauncherTests.test_exact_return_code_from_shared_main_is_forwarded` (function/method, line 92): No new dispatcher or error translation can hide the existing CLI's result. **Why:** Exercises the direct-source launcher, shared CLI/resources and safety refusals with site packages disabled and isolated files, without live backup endpoints.

- `ScriptLauncherTests.test_importing_launcher_does_not_dispatch_commands` (function/method, line 99): Treat the file like a normal Python script with a guarded main entry point. **Why:** Exercises the direct-source launcher, shared CLI/resources and safety refusals with site packages disabled and isolated files, without live backup endpoints.

- `ScriptLauncherTests.test_package_import_wins_over_same_named_script` (function/method, line 105): The adjacent package remains importable despite the matching launcher filename. **Why:** Exercises the direct-source launcher, shared CLI/resources and safety refusals with site packages disabled and isolated files, without live backup endpoints.

- `ScriptLauncherTests.test_missing_adjacent_package_gives_clear_instructions` (function/method, line 114): Copying the launcher alone reports the full-project requirement instead of recursive imports. **Why:** Exercises the direct-source launcher, shared CLI/resources and safety refusals with site packages disabled and isolated files, without live backup endpoints.

- `ScriptLauncherTests.test_python_version_guard_runs_before_cli_import` (function/method, line 124): Unsupported interpreters receive the required version before tomllib/import failures. **Why:** Exercises the direct-source launcher, shared CLI/resources and safety refusals with site packages disabled and isolated files, without live backup endpoints.

- `ScriptLauncherTests.test_executable_shebang_launch` (function/method, line 131): The source script also runs directly when the archive executable bit is preserved. **Why:** Exercises the direct-source launcher, shared CLI/resources and safety refusals with site packages disabled and isolated files, without live backup endpoints.

## `tests/test_listing_one_session.py`

**Role:** Regression tests for 0.2.19: `list-snapshots` reads each host in one session, and filesystem identity comes from findmnt.

**Why:** The real combined shell script runs against logging fake `sudo`, `btrfs`, `findmnt`, `df` and `timeshift` tools on PATH, so the session count, the order of reads and the absence of fallback reads are checked without root, Btrfs, Timeshift or SSH.

- `FakeHost` (class, line 127): Temporary snapshot, cache and backup roots with date subvolumes, payloads and `info.json`, a JSON spec of subvolumes/filesystems, and the fake tools.
- `FakeHost.__init__` (function/method, line 130): Create the roots (cache optionally on another filesystem, findmnt UUID optionally blanked) and install the fake tools.
- `FakeHost.environment` (function/method, line 175): PATH with the fake tools first, plus spec/log paths and the UUID Timeshift reports.
- `FakeHost.config` (function/method, line 183): The shared test config pointed at the temporary roots with `sudo -n`.
- `FakeHost.calls` (function/method, line 192): Every logged fake tool call, in order.
- `OneSessionListingTests` (class, line 196): Session and read counts of a whole `list-snapshots` run.
- `OneSessionListingTests.setUp` (function/method, line 197): Temporary directory per test.
- `OneSessionListingTests._run` (function/method, line 202): Run `collect_snapshot_listings`, counting every `run_shell` session; any unbatched `run_argv` fails the test.
- `OneSessionListingTests._run.counting` (function/method, line 206): Record the endpoint and script of each session, then run it.
- `OneSessionListingTests.test_each_endpoint_is_read_in_one_session_without_fallback_reads` (function/method, line 216): One source session (Timeshift, then snapshot root, then cache) and one backup session; no `filesystem show`/`usage`, no `property get`, one whole-filesystem tree per filesystem; findmnt fills df's `-` for the cache; tags reach every table.
- `OneSessionListingTests.test_mismatched_timeshift_filesystem_is_reported` (function/method, line 252): A Timeshift UUID that differs from findmnt's is reported and the snapshot root's own `info.json` is read once.
- `OneSessionListingTests.test_missing_findmnt_uuid_reads_btrfs_show_on_the_mountpoint` (function/method, line 260): Without a findmnt UUID, `filesystem show` runs only on the mountpoint and supplies the UUID.
- `OneSessionListingTests.test_cache_on_another_filesystem_reads_its_own_tree_once` (function/method, line 270): The shared tree proves nothing for a cache on another filesystem; one extra read of its own pair, never a per-date listing.
- `OneSessionListingTests.test_a_lost_session_fails_every_section_on_that_host_visibly` (function/method, line 279): A refused SSH session marks both source sections incomplete with the error; the backup table stays complete.
- `OneSessionListingTests.test_a_lost_session_fails_every_section_on_that_host_visibly.broken` (function/method, line 283): Fail the source session, run others normally.
- `FilesystemIdentityTests` (class, line 296): Parser and script of `filesystem_identity`.
- `FilesystemIdentityTests.test_parser_strips_mounted_subvolume_from_device_and_rejects_bad_uuid` (function/method, line 297): Device suffix stripped, invalid UUID ignored, missing findmnt reported.
- `FilesystemIdentityTests.test_script_needs_no_privilege_and_handles_a_missing_findmnt` (function/method, line 306): The script has no sudo of its own and exits 0 with a note when findmnt is absent.
- `FilesystemIdentityTests.test_inventory_session_carries_the_snapshot_root_identity` (function/method, line 318): The inventory script contains the identity block and the parser removes it cleanly.
- `MetadataReadTests` (class, line 332): `info.json` follow-up reads.
- `MetadataReadTests.test_dates_the_scan_already_tried_are_not_read_again` (function/method, line 333): Only dates the scan did not try are read; nothing to read means no session.

## `tests/test_fail_closed_regressions.py`

**Role:** Regression tests for 0.2.20: no safety check is skipped because a value is unknown, and held-back work ends as completed with warnings.

**Why:** 0.2.19 could record an unproven receive, skip the Timeshift UUID check, adopt a date on the cache alone, skip a restore lineage check, end with 0 while leaving retention work, and treat a missing manual snapshot or a failed notification as a stderr line. These run without root, Btrfs, Timeshift or SSH.

- `ident` (function/method, line 51): Deterministic UUID for a date/payload.
- `SyncHarness` (class, line 55): Runs the real `sync_once` against fake source/destination reads, counting transfers, inventory reads and recoveries.
- `SyncHarness.__init__` (function/method, line 58): Config with temporary target and state; controllable Received UUID, send-side read failures and manual-snapshot result.
- `SyncHarness.scan` (function/method, line 79): Next source inventory generation, with a real Timeshift `UUID :` line and same-session identity.
- `SyncHarness.meta` (function/method, line 92): Btrfs metadata: received payloads carry the configured Received UUID.
- `SyncHarness.receive` (function/method, line 100): Fake send/receive that creates the received folder.
- `SyncHarness.ensure` (function/method, line 107): Create the destination date folder.
- `SyncHarness.recover` (function/method, line 112): Like the real recovery: remove the whole date version and its state entry; record the reason.
- `SyncHarness.source_meta` (function/method, line 122): Source metadata read that can fail while chosen transfers run.
- `SyncHarness.run` (function/method, line 127): Run `sync_once` with every patch in place.
- `UnverifiedReceiveTests` (class, line 159): #1: an unproven receive is never recorded.
- `UnverifiedReceiveTests.setUp` (function/method, line 162): Fresh held-back list.
- `UnverifiedReceiveTests.test_mismatched_received_uuid_is_cleaned_and_sent_again` (function/method, line 165): A mismatch triggers one cleanup and a second send, then the payload is recorded.
- `UnverifiedReceiveTests.test_unreadable_send_side_is_retried_then_cleaned_and_sent_again` (function/method, line 178): A send-side read failure is retried once, then the version is cleaned and sent again.
- `UnverifiedReceiveTests.test_a_second_unproven_receive_stops_without_recording` (function/method, line 188): Two unproven receives stop the run with nothing recorded.
- `ManualSnapshotVerificationTests` (class, line 201): #7: the snapshot Timeshift created must be listed.
- `ManualSnapshotVerificationTests.setUp` (function/method, line 204): Fresh held-back list.
- `ManualSnapshotVerificationTests.test_missing_new_snapshot_is_an_error_after_repeated_checks` (function/method, line 207): No new O snapshot after all checks fails the run before any send.
- `ManualSnapshotVerificationTests.test_snapshot_appearing_on_a_later_check_is_confirmed` (function/method, line 216): A snapshot listed on the second read is confirmed.
- `ManualSnapshotVerificationTests.test_new_snapshot_must_carry_tag_o_and_the_app_comment` (function/method, line 230): Tag O and the app comment (or marker) identify it.
- `ManualSnapshotVerificationTests.test_paused_timeshift_is_reported_clearly` (function/method, line 243): Timeshift's paused refusal becomes its own error; other failures stay command errors.
- `TimeshiftUuidTests` (class, line 252): #2: Timeshift UUID parsing and the both-known-and-equal rule.
- `TimeshiftUuidTests.test_real_timeshift_header_formats` (function/method, line 255): Real `print_status` formats, translated labels, Not Selected, empty and malformed values.
- `TimeshiftUuidTests.test_unknown_on_either_side_is_an_error` (function/method, line 264): Missing Timeshift UUID, unknown snapshot_root UUID and mismatch all raise.
- `TimeshiftUuidTests.test_restore_refuses_before_any_change_on_another_filesystem` (function/method, line 273): Restore refuses before scanning or changing anything.
- `StateRebuildProofTests` (class, line 285): #3: adoption needs the listed Timeshift original.
- `StateRebuildProofTests._match` (function/method, line 288): Call the adoption matcher with a cache match and a given original read.
- `StateRebuildProofTests.test_unreadable_listed_original_blocks_adoption` (function/method, line 304): An unreadable original blocks adoption with the reason.
- `StateRebuildProofTests.test_listed_original_that_is_not_a_subvolume_blocks_adoption` (function/method, line 309): A listed date without a readable subvolume blocks adoption.
- `StateRebuildProofTests.test_one_failed_read_is_retried` (function/method, line 314): One failed read is retried and the cache is then proven against the original.
- `StateRebuildProofTests.test_one_failed_read_is_retried.source_meta` (function/method, line 317): Fail once, then return the original.
- `RestoreStopReportTests` (class, line 327): #4: the stop report.
- `RestoreStopReportTests.test_report_lists_progress_rollback_and_safety_snapshot` (function/method, line 330): Counts, complete rollback and the safety snapshot are named.
- `RestoreStopReportTests.test_incomplete_rollback_lists_leftovers` (function/method, line 344): Leftovers of an incomplete rollback are listed.
- `RetentionHeldBackTests` (class, line 355): #5: undeleted dates outside the rules are held back.
- `RetentionHeldBackTests.setUp` (function/method, line 358): Fresh held-back list.
- `RetentionHeldBackTests._prune` (function/method, line 361): Real prune with one date whose destination delete fails.
- `RetentionHeldBackTests.test_failed_deletion_is_held_back` (function/method, line 373): The date is named in the held-back item.
- `RetentionHeldBackTests.test_dry_run_holds_nothing_back` (function/method, line 380): A dry run records nothing.
- `WarningStatusTests` (class, line 389): Exit code 4, warning state and cross-reported notification failures through `_with_logging`.
- `WarningStatusTests.setUp` (function/method, line 392): Config with MQTT and mail enabled (example addresses).
- `WarningStatusTests._run` (function/method, line 402): Run `_with_logging` with recording or failing channels.
- `WarningStatusTests._run.publish` (function/method, line 405): Record or fail an MQTT publish.
- `WarningStatusTests._run.send` (function/method, line 410): Record or fail a mail.
- `WarningStatusTests.test_held_back_item_gives_exit_4_and_warning_state` (function/method, line 420): Held-back work gives exit 4 and state warning with the list.
- `WarningStatusTests.test_held_back_item_gives_exit_4_and_warning_state.work` (function/method, line 421): Hold one item back.
- `WarningStatusTests.test_clean_run_stays_success_and_items_do_not_leak_into_the_next_run` (function/method, line 430): A clean run stays 0 even after an earlier run's items.
- `WarningStatusTests.test_mqtt_failure_is_carried_by_mail_and_turns_success_into_warning` (function/method, line 436): MQTT failure appears in the mail and on stderr; exit 4.
- `WarningStatusTests.test_mqtt_failure_is_carried_by_mail_and_turns_success_into_warning.broken` (function/method, line 437): Failing broker.
- `WarningStatusTests.test_mail_failure_is_published_again_on_mqtt` (function/method, line 444): Mail failure is published again on MQTT; exit 4.
- `WarningStatusTests.test_mail_failure_is_published_again_on_mqtt.broken` (function/method, line 445): Failing mail server.
- `WarningStatusTests.test_failure_payload_still_lists_held_back_items` (function/method, line 452): A failure notification still lists held-back items.
- `WarningStatusTests.test_failure_payload_still_lists_held_back_items.work` (function/method, line 453): Hold one item back, then fail.
- `WarningStatusTests.test_mail_subject_and_body_name_the_warning` (function/method, line 464): Subject `WARNING` and both lists in the body.
- `HeldBackResolutionTests` (class, line 473): Items withdrawn when the same run finishes the work (found in the real lab after SIGTERM).
- `HeldBackResolutionTests.setUp` (function/method, line 477): Fresh held-back list.
- `HeldBackResolutionTests.test_resolved_item_is_withdrawn_and_others_stay` (function/method, line 480): Keyed resolve withdraws only its item.
- `HeldBackResolutionTests.test_completed_transfer_withdraws_its_state_date_item` (function/method, line 488): A completed transfer withdraws its `state-date` item.
- `LiveMonitorWarningTests` (class, line 498): Live monitor status for held-back runs.
- `LiveMonitorWarningTests.test_held_back_run_is_published_as_warning` (function/method, line 499): Status warning, exit 4, list and event; earlier items cleared at start.

## `tests/test_tracked_retention.py`

**Role:** Regression tests for 0.2.21: every cache/backup date is in state.json, and retention follows Timeshift's own rule.

**Why:** Dates that were not proven pairs were outside state.json and retention; the backup used counts only. These run without root, Btrfs, Timeshift or SSH.

- `name_at` (function/method, line 36): Snapshot name for a datetime.
- `hours_ago` (function/method, line 40): Snapshot name N hours before the fixed test time.
- `tracked` (function/method, line 44): A tracked_dates record.
- `proven` (function/method, line 49): A minimal proven-pair record for planning.
- `TimeshiftRuleTests` (class, line 53): Timeshift's SnapshotRepo.auto_remove, identical in 24.01.1 .. 26.11.2.
- `TimeshiftRuleTests.test_tag_is_dropped_only_when_over_count_and_older_than_count_units` (function/method, line 56): Tag is dropped only when over count and older than count units.
- `TimeshiftRuleTests.test_commented_snapshot_keeps_its_tag_and_still_counts` (function/method, line 62): Commented snapshot keeps its tag and still counts.
- `TimeshiftRuleTests.test_month_arithmetic_clamps_the_day_like_glib` (function/method, line 68): Month arithmetic clamps the day like glib.
- `TimeshiftRuleTests.test_age_is_measured_from_the_newest_snapshot_when_the_clock_is_behind` (function/method, line 72): Age is measured from the newest snapshot when the clock is behind.
- `PlanTests` (class, line 78): Plantests.
- `PlanTests._config` (function/method, line 79): Test config with retention overrides.
- `PlanTests.test_daily_rule_with_age_and_comment_protection` (function/method, line 85): Daily rule with age and comment protection.
- `PlanTests.test_count_only_when_the_age_rule_is_off` (function/method, line 95): Count only when the age rule is off.
- `PlanTests.test_app_created_snapshot_is_not_comment_protected` (function/method, line 102): App created snapshot is not comment protected.
- `PlanTests.test_tracked_dates_follow_the_same_rules` (function/method, line 114): Tracked dates follow the same rules.
- `PlanTests.test_tracked_newest_date_is_never_the_kept_latest_or_common_parent` (function/method, line 134): Tracked newest date is never the kept laor common parent.
- `TrackingTests` (class, line 144): Trackingtests.
- `TrackingTests.setUp` (function/method, line 145): Fresh held-back list, temporary backup root, cache root.
- `TrackingTests._indexes` (function/method, line 153): Backup and cache Btrfs indexes with the given dates.
- `TrackingTests._track` (function/method, line 162): Run `_track_repository_dates` quietly.
- `TrackingTests.test_every_unproven_cache_or_backup_date_is_recorded_with_its_tags` (function/method, line 169): Every unproven cache or backup date is recorded with its tags.
- `TrackingTests.test_a_date_gone_from_both_places_or_now_proven_leaves_the_tracked_map` (function/method, line 191): A date gone from both places or now proven leaves the tracked map.
- `TrackingTests.test_marking_a_payload_synced_turns_a_tracked_date_into_a_proven_record` (function/method, line 198): Marking a payload synced turns a tracked date into a proven record.
- `StateSchemaTests` (class, line 216): Stateschematests.
- `StateSchemaTests.test_version_3_is_read_and_upgraded` (function/method, line 217): Version 3 is read and upgraded.
- `StateSchemaTests.test_invalid_tracked_entries_are_rejected` (function/method, line 224): Invalid tracked entries are rejected.
- `TrackedDeletionTests` (class, line 238): Trackeddeletiontests.
- `TrackedDeletionTests.setUp` (function/method, line 239): Fresh held-back list.
- `TrackedDeletionTests._prune` (function/method, line 242): Real prune with one tracked date, faked backup/cache deletions.
- `TrackedDeletionTests.test_tracked_date_is_deleted_from_both_places_then_from_state` (function/method, line 256): Tracked date is deleted from both places then from state.
- `TrackedDeletionTests.test_failed_cache_deletion_keeps_the_date_and_is_held_back` (function/method, line 267): Failed cache deletion keeps the date and is held back.
