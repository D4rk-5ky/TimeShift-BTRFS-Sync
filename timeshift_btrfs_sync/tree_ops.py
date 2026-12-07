"""Single Btrfs tree discovery, deletion, and post-verification engine."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Iterable
import os
import shlex

from .btrfs_ops import BtrfsOps, _descendant_list_paths, _parse_listed_subvolumes, parse_subvolume_show
import base64
from .models import SubvolumeMeta
from .paths import is_same_or_under, listed_path_to_absolute, sort_deepest_first


@dataclass(slots=True)
class TreeDeleteResult:
    root: str
    endpoint: str
    existed: bool = False
    planned: list[str] = field(default_factory=list)
    confirmed: list[str] = field(default_factory=list)
    remaining: list[str] = field(default_factory=list)
    verified_root_absent: bool = False
    errors: list[str] = field(default_factory=list)

    @property
    def success(self) -> bool:
        return not self.errors and self.verified_root_absent


@dataclass(slots=True)
class NativeCacheDeletionProof:
    """Exact native identities below a repository root anchored to state/cache/receiver pairs.

    The historical cache field/API also carries a proven destination root.
    """

    cache_root: SubvolumeMeta
    subvolumes: dict[str, SubvolumeMeta]


def _native_cache_view(ops: BtrfsOps, proof: NativeCacheDeletionProof) -> tuple[set[int], str]:
    """Check the surviving repository identity and read live IDs without ordinary directory access."""

    anchor = proof.cache_root
    current = ops.meta(anchor.path, required=False)
    if (not current or not anchor.uuid or current.uuid != anchor.uuid or current.subvolume_id != anchor.subvolume_id
            or current.readonly != anchor.readonly or current.parent_uuid != anchor.parent_uuid
            or current.received_uuid != anchor.received_uuid):
        return set(), "native repository root identity changed or became unreadable"
    result = ops.run(["subvolume", "list", "-a", "-p", anchor.path], check=False, log_stderr=False, mirror_stderr=False)
    records = _parse_listed_subvolumes(result.stdout)
    ids = {record.subvolume_id for record in records}
    if (result.returncode or anchor.subvolume_id not in ids
            or len(records) != len([line for line in result.stdout.splitlines() if line.strip()])
            or len(ids) != len(records)):
        return set(), "complete native repository filesystem ID view unavailable"
    descendants = {anchor.subvolume_id}
    while True:
        expanded = descendants | {record.subvolume_id for record in records if record.parent_id in descendants}
        if expanded == descendants:
            break
        descendants = expanded
    if any(meta.subvolume_id in ids and meta.subvolume_id not in descendants for meta in proof.subvolumes.values()):
        return set(), "native repository subtree moved outside the anchored root"
    date_meta = min(proof.subvolumes.values(), key=lambda meta: len(Path(meta.path).parts))
    date_ids = {date_meta.subvolume_id}
    while True:
        expanded = date_ids | {record.subvolume_id for record in records if record.parent_id in date_ids}
        if expanded == date_ids:
            break
        date_ids = expanded
    expected_ids = {meta.subvolume_id for meta in proof.subvolumes.values()}
    if (date_ids & ids) - expected_ids or any(meta.subvolume_id in ids and meta.subvolume_id not in date_ids for meta in proof.subvolumes.values()):
        return set(), "native dated repository subtree changed after proof"
    return ids, ""



def _path_exists(ops: BtrfsOps, path: str) -> tuple[bool | None, str]:
    script = f"test -e {shlex.quote(path)}"
    result = ops.endpoint.run_shell(script, check=False, log_stderr=False, mirror_stderr=False)
    if result.returncode == 0:
        return True, ""
    if result.returncode == 1:
        return False, ""
    detail = result.stderr.strip() or result.stdout.strip() or f"return code {result.returncode}"
    return None, detail


def discover_subvolume_tree(
    ops: BtrfsOps, root: str, *, include_root: bool = True, probe: "_TreeProbe | None" = None,
) -> tuple[list[str], list[str]]:
    """Discover a complete nested Btrfs tree in one endpoint list command.

    The Btrfs facade requests the filesystem-wide ``-a -p`` view and follows
    numeric containing-parent IDs from the exact root subvolume ID. Every
    selected raw path is then resolved through the central mount-aware mapper.
    This includes payload grandchildren such
    as ``<date>/@`` and ``<date>/@home`` before parent deletion is planned.

    With ``probe`` (the deletion engine's one-call read of this root), its
    ``show`` and parent graph are reused instead of being read again.
    """

    if probe is not None:
        if not probe.descendants_read and probe.meta is not None and probe.meta.subvolume_id is not None:
            probe.descendants = ops.list_children(root, root_id=probe.meta.subvolume_id)
            probe.descendants_read = True
        planned, errors = _discover_from_probe(probe, root)
        return (planned if include_root else [path for path in planned if path != root]), errors
    root_meta = ops.meta(root, required=False)
    if root_meta is None:
        return [], []
    discovered: set[str] = {root} if include_root else set()
    listed = ops.list_children(root, root_id=root_meta.subvolume_id)
    if listed is None:
        return sort_deepest_first(list(discovered)), [f"could not list Btrfs children below {root}"]
    for raw in listed:
        absolute = listed_path_to_absolute(root, raw)
        if absolute != root and is_same_or_under(absolute, root):
            discovered.add(absolute)
    return sort_deepest_first(list(discovered)), []




def list_direct_entries(ops: BtrfsOps, root: str) -> tuple[list[str], str]:
    """List exact direct children with shell built-ins on either endpoint."""

    root_q = shlex.quote(root)
    script = f"""
for entry in {root_q}/* {root_q}/.[!.]* {root_q}/..?*; do
    [ -e "$entry" ] || continue
    printf '%s\n' "$entry"
done
""".strip()
    result = ops.endpoint.run_shell(script, check=False, log_stderr=False, mirror_stderr=False)
    if result.returncode != 0:
        detail = result.stderr.strip() or result.stdout.strip() or f"return code {result.returncode}"
        return [], detail
    return [line for line in result.stdout.splitlines() if line], ""

def _validate_confirmations(result: TreeDeleteResult) -> None:
    planned = list(dict.fromkeys(result.planned))
    confirmed = list(dict.fromkeys(result.confirmed))
    missing = [path for path in planned if path not in set(confirmed)]
    unexpected = [path for path in confirmed if path not in set(planned)]
    if not confirmed and planned:
        result.errors.append(f"no subvolume deletions were confirmed; planned {len(planned)}, confirmed 0")
    elif missing or unexpected:
        result.errors.append(
            f"not every planned subvolume deletion was confirmed; planned {len(planned)}, confirmed {len(confirmed)}"
        )
    if missing:
        result.errors.append("unconfirmed planned subvolume deletion(s): " + ", ".join(missing))
    if unexpected:
        result.errors.append("unexpected confirmed subvolume deletion(s): " + ", ".join(unexpected))


def _verify_absent(result: TreeDeleteResult, ops: BtrfsOps) -> None:
    exists, error = _path_exists(ops, result.root)
    root_meta = ops.meta(result.root, required=False)
    if exists is None:
        result.errors.append(f"final configured-root existence check failed: {error}")
        return
    if not exists and root_meta is None:
        result.verified_root_absent = True
        return
    result.errors.append(f"configured root still exists after deletion: {result.root}")
    remaining, errors = discover_subvolume_tree(ops, result.root, include_root=True)
    result.remaining = remaining
    result.errors.extend(errors)
    if remaining:
        result.errors.append(f"remaining Btrfs subvolumes: {len(remaining)}")


def _resolve_physical_paths(ops: BtrfsOps, paths: list[str]) -> tuple[list[str] | None, str]:
    """Resolve symlinks and ``..`` on the endpoint that owns the paths.

    Path text alone cannot prove separation: an ancestor symlink can make an
    apparently separate path point into protected Timeshift snapshots. Local
    paths resolve here; remote paths resolve on their own host with an
    unprivileged ``realpath -m`` (no sudo rule needed). Returns ``None`` with a
    reason when resolution is impossible, so callers fail closed.
    """

    if any("\n" in path for path in paths):
        return None, "a path contains a newline"
    if ops.endpoint.source is None:
        return [os.path.realpath(path) for path in paths], ""
    completed = ops.endpoint.run_argv(
        ["realpath", "-m", "--", *paths], check=False, log_stderr=False, mirror_stderr=False,
    )
    lines = completed.stdout.splitlines()
    if completed.returncode != 0 or len(lines) != len(paths) or not all(line.startswith("/") for line in lines):
        detail = completed.stderr.strip() or completed.stdout.strip() or f"return code {completed.returncode}"
        return None, detail
    return lines, ""


@dataclass(slots=True)
class _TreeProbe:
    """Everything the deletion engine reads about one tree, from ONE endpoint call.

    Before 0.2.16 each item was its own command (one SSH session each in SSH
    mode): existence, physical paths, ``subvolume show``, the parent graph and
    the direct entries. The probe runs the same read-only commands in one shell
    and returns each result framed and base64-encoded, so the deletion logic
    below is unchanged and only the number of endpoint calls drops.
    """

    exists: bool | None
    exists_error: str
    physical: list[str] | None
    physical_error: str
    meta: SubvolumeMeta | None
    descendants: list[str] | None
    entries: list[str]
    entries_error: str
    # False only for the local probe: there the parent graph is read on first
    # use, exactly as before, so a plan that needs no discovery reads nothing.
    descendants_read: bool = True


def _probe_tree_individually(ops: BtrfsOps, root: str, resolve: list[str] | None) -> _TreeProbe:
    """Local endpoint: the same reads through the individual helpers (no SSH to save)."""

    exists, exists_error = _path_exists(ops, root)
    physical, physical_error = (None, "")
    if resolve is not None:
        physical, physical_error = _resolve_physical_paths(ops, resolve)
    meta = ops.meta(root, required=False)
    entries, entries_error = list_direct_entries(ops, root)
    return _TreeProbe(exists, exists_error, physical, physical_error, meta, None, entries, entries_error,
                      descendants_read=False)


def _probe_tree(ops: BtrfsOps, root: str, *, resolve: list[str] | None = None) -> _TreeProbe:
    """Run the read-only probes for ``root``: one endpoint command over SSH."""

    if ops.endpoint.source is None:
        return _probe_tree_individually(ops, root, resolve)
    root_q = shlex.quote(root)
    show = ops.endpoint.shell_command(ops.argv(["subvolume", "show", root]))
    children = ops.endpoint.shell_command(ops.argv(["subvolume", "list", "-a", "-p", root]))
    remote_resolve = resolve is not None and ops.endpoint.source is not None
    if resolve is not None and any("\n" in path for path in resolve):
        remote_resolve = False
    resolve_cmd = "realpath -m -- " + " ".join(shlex.quote(path) for path in resolve or [])
    script = f"""
emit() {{ printf 'TSBTRFS_TREE_PROBE\\t%s\\t%s\\t%s\\n' "$1" "$2" "$(printf '%s' "$3" | base64 | tr -d '\\n')"; }}
test -e {root_q}; emit exists "$?" ""
{f'out=$({resolve_cmd} 2>&1); emit realpath "$?" "$out"' if remote_resolve else ":"}
out=$({show} 2>&1); show_status=$?; emit show "$show_status" "$out"
if [ "$show_status" -eq 0 ]; then out=$({children} 2>&1); emit children "$?" "$out"; fi
out=$(for entry in {root_q}/* {root_q}/.[!.]* {root_q}/..?*; do [ -e "$entry" ] || continue; printf '%s\\n' "$entry"; done); emit entries "$?" "$out"
exit 0
""".strip()
    result = ops.endpoint.run_shell(script, check=False, log_stderr=False, mirror_stderr=False)
    found: dict[str, tuple[int, str]] = {}
    for line in result.stdout.splitlines():
        fields = line.split("\t")
        if len(fields) != 4 or fields[0] != "TSBTRFS_TREE_PROBE":
            continue
        try:
            found[fields[1]] = (int(fields[2]), base64.b64decode(fields[3]).decode("utf-8", "replace"))
        except (ValueError, UnicodeError):
            continue
    failure = result.stderr.strip() or result.stdout.strip() or f"return code {result.returncode}"

    exists_status, exists_text = found.get("exists", (-1, failure))
    exists = True if exists_status == 0 else False if exists_status == 1 else None

    physical: list[str] | None = None
    physical_error = ""
    if resolve is not None:
        if any("\n" in path for path in resolve):
            physical_error = "a path contains a newline"
        elif ops.endpoint.source is None:
            physical = [os.path.realpath(path) for path in resolve]
        else:
            status, text = found.get("realpath", (-1, failure))
            lines = text.splitlines()
            if status == 0 and len(lines) == len(resolve) and all(line.startswith("/") for line in lines):
                physical = lines
            else:
                physical_error = text.strip() or f"return code {status}"

    show_status, show_text = found.get("show", (-1, ""))
    meta = parse_subvolume_show(show_text, Path(root).name, root) if show_status == 0 else None
    descendants: list[str] | None = None
    if meta is not None and meta.subvolume_id is not None:
        children_status, children_text = found.get("children", (-1, ""))
        if children_status == 0:
            descendants = _descendant_list_paths(children_text, meta.subvolume_id)
    entries_status, entries_text = found.get("entries", (-1, failure))
    return _TreeProbe(
        exists=exists, exists_error=exists_text.strip() or failure,
        physical=physical, physical_error=physical_error,
        meta=meta, descendants=descendants,
        entries=[line for line in entries_text.splitlines() if line] if entries_status == 0 else [],
        entries_error="" if entries_status == 0 else (entries_text.strip() or failure),
    )


def _discover_from_probe(probe: _TreeProbe, root: str) -> tuple[list[str], list[str]]:
    """Same result as :func:`discover_subvolume_tree`, from an existing probe."""

    if probe.meta is None:
        return [], []
    discovered: set[str] = {root}
    if probe.descendants is None:
        return sort_deepest_first(list(discovered)), [f"could not list Btrfs children below {root}"]
    for raw in probe.descendants:
        absolute = listed_path_to_absolute(root, raw)
        if absolute != root and is_same_or_under(absolute, root):
            discovered.add(absolute)
    return sort_deepest_first(list(discovered)), []


def _verify_absent_probed(result: TreeDeleteResult, ops: BtrfsOps) -> None:
    """:func:`_verify_absent` with existence, show and remaining tree in one SSH call."""

    if ops.endpoint.source is None:
        _verify_absent(result, ops)
        return
    probe = _probe_tree(ops, result.root)
    if probe.exists is None:
        result.errors.append(f"final configured-root existence check failed: {probe.exists_error}")
        return
    if not probe.exists and probe.meta is None:
        result.verified_root_absent = True
        return
    result.errors.append(f"configured root still exists after deletion: {result.root}")
    remaining, errors = _discover_from_probe(probe, result.root)
    result.remaining = remaining
    result.errors.extend(errors)
    if remaining:
        result.errors.append(f"remaining Btrfs subvolumes: {len(remaining)}")


def _protected_root_error(root_text: str, protected: str, root_physical: str, protected_physical: str) -> str | None:
    """Refuse a root that is, contains or lies inside a protected root."""

    if is_same_or_under(root_text, protected) or is_same_or_under(root_physical, protected_physical):
        return f"refusing to delete protected Btrfs path {root_text}; protected root: {protected}"
    if is_same_or_under(protected, root_text) or is_same_or_under(protected_physical, root_physical):
        # Deleting an ancestor would delete the protected tree as descendants.
        return f"refusing to delete {root_text}; it contains protected root {protected}"
    return None


def delete_subvolume_tree(
    ops: BtrfsOps,
    root: str | Path,
    *,
    protected_roots: Iterable[str | Path] = (),
    dry_run: bool = False,
    allow_empty_ordinary_root: bool = False,
    allowed_regular_names: Iterable[str] = (),
    expected_subvolume_paths: Iterable[str | Path] | None = None,
    refuse_unknown_entries: bool = False,
    native_cache_proof: NativeCacheDeletionProof | None = None,
) -> TreeDeleteResult:
    """Delete one managed tree deepest-first and prove the root is absent.

    This is the only recursive managed-tree deletion operation.  It refuses
    protected roots and ordinary non-empty directories; it never uses recursive
    ordinary deletion.
    """

    root_text = str(root)
    result = TreeDeleteResult(root=root_text, endpoint=ops.endpoint.label)
    protected_texts = [str(protected) for protected in protected_roots if protected]
    for protected in protected_texts:
        # Cheap lexical refusal first: it needs no endpoint command.
        error = _protected_root_error(root_text, protected, root_text, protected)
        if error:
            result.errors.append(error)
            return result
    # Native ID-based deletion must never use ordinary path readers (test -e,
    # entry listing), so it keeps its exact previous reads. Every other tree is
    # probed once; over SSH that is one session instead of one per read.
    probe = None if native_cache_proof is not None else _probe_tree(
        ops, root_text, resolve=[root_text, *protected_texts] if protected_texts else None,
    )
    if protected_texts:
        if probe is not None:
            physical, resolve_error = probe.physical, probe.physical_error
        else:
            physical, resolve_error = _resolve_physical_paths(ops, [root_text, *protected_texts])
        if physical is None:
            result.errors.append(
                f"refusing to delete {root_text}: cannot resolve its physical path against the protected roots "
                f"({resolve_error})"
            )
            return result
        for protected, protected_physical in zip(protected_texts, physical[1:]):
            error = _protected_root_error(root_text, protected, physical[0], protected_physical)
            if error:
                result.errors.append(error + f" (physical paths {physical[0]} and {protected_physical})")
                return result

    if native_cache_proof is not None:
        anchor = native_cache_proof.cache_root
        if root_text == anchor.path or not is_same_or_under(root_text, anchor.path):
            result.errors.append("native deletion must be strictly below the verified repository root")
            return result
        if root_text not in native_cache_proof.subvolumes:
            result.errors.append("native deletion proof does not identify the date container")
            return result
        exists, existence_error = True, ""
        meta = ops.meta(root_text, required=False)
    else:
        assert probe is not None
        exists, existence_error = probe.exists, probe.exists_error
        meta = probe.meta
    if exists is None:
        result.errors.append(f"could not check path existence: {existence_error}")
        return result
    result.existed = bool(exists or meta)
    if not result.existed:
        if not dry_run:
                    result.verified_root_absent = True
        return result

    if meta is None:
        if native_cache_proof is not None:
            result.errors.append("native date container identity became unavailable")
            return result
        if not allow_empty_ordinary_root:
            result.errors.append(
                "configured root is an ordinary path, not a Btrfs subvolume; manual inspection is required: "
                + root_text
            )
            return result
        assert probe is not None
        entries, entry_error = probe.entries, probe.entries_error
        if entry_error:
            result.errors.append(f"could not inspect ordinary configured root: {entry_error}")
            return result
        if entries:
            result.errors.append(
                "configured root is an ordinary non-empty directory. Recursive ordinary deletion is disabled; "
                "inspect and remove it manually: " + root_text
            )
            return result
        script = f"rmdir -- {shlex.quote(root_text)}"
        if dry_run:
            return result
        removed = ops.endpoint.run_shell(script, check=False, log_stderr=False, mirror_stderr=False)
        if removed.returncode != 0:
            detail = removed.stderr.strip() or removed.stdout.strip() or f"return code {removed.returncode}"
            result.errors.append(f"failed removing empty ordinary root {root_text}: {detail}")
        _verify_absent_probed(result, ops)
        return result

    # The probe already holds this root's show and parent graph (one SSH call
    # remotely; the same two helper reads locally), so discovery reuses it.
    planned, errors = discover_subvolume_tree(ops, root_text, include_root=True, probe=probe)
    result.planned = planned
    result.errors.extend(errors)
    if native_cache_proof is not None:
        proof = native_cache_proof
        if set(planned) != set(proof.subvolumes):
            result.errors.append("native repository subtree differs from the verified deletion identities")
        ids, view_error = _native_cache_view(ops, proof)
        if view_error:
            result.errors.append(view_error)
        for path in planned:
            expected = proof.subvolumes.get(path)
            live = ops.meta(path, required=False)
            if (not expected or not live or not expected.uuid or live.uuid != expected.uuid
                    or not expected.subvolume_id or live.subvolume_id != expected.subvolume_id
                    or expected.subvolume_id not in ids or live.readonly != expected.readonly
                    or live.parent_uuid != expected.parent_uuid or live.received_uuid != expected.received_uuid):
                result.errors.append(f"native repository identity not confirmed: {path}")
        if dry_run or result.errors:
            return result
        for path in planned:
            expected = proof.subvolumes[path]
            live = ops.meta(path, required=False)
            _ids, error = _native_cache_view(ops, proof)
            if (error or expected.subvolume_id not in _ids or not live or live.uuid != expected.uuid
                    or live.subvolume_id != expected.subvolume_id or live.readonly != expected.readonly
                    or live.parent_uuid != expected.parent_uuid or live.received_uuid != expected.received_uuid):
                result.errors.append(error or f"native repository identity changed before deletion: {path}")
                break
            # Delete by the proven numeric ID on the anchored filesystem. This
            # avoids ordinary path traversal and path/symlink redirection.
            removed = ops.run(["subvolume", "delete", "--commit-after", "--subvolid", str(expected.subvolume_id), proof.cache_root.path],
                              check=False, log_stderr=False, mirror_stderr=False)
            if removed.returncode:
                result.errors.append(f"native ID deletion failed for {path}: {removed.stderr.strip() or removed.stdout.strip()}")
                break
            result.confirmed.append(path)
        _validate_confirmations(result)
        ids, error = _native_cache_view(ops, proof)
        if error:
            result.errors.append(error)
        else:
            result.remaining = [path for path, expected in proof.subvolumes.items() if expected.subvolume_id in ids]
            if result.remaining:
                result.errors.append("native repository IDs remain after deletion: " + ", ".join(result.remaining))
            elif not result.errors:
                result.verified_root_absent = True
        return result
    if refuse_unknown_entries and not errors:
        if expected_subvolume_paths is not None:
            expected = {str(Path(path)) for path in expected_subvolume_paths}
            unexpected_subvolumes = [path for path in planned if path != root_text and path not in expected]
            if unexpected_subvolumes:
                result.errors.append(
                    "managed Btrfs root contains unexpected subvolume(s); manual inspection is required: "
                    + ", ".join(sorted(unexpected_subvolumes))
                )
        if probe is not None:
            entries, entry_error = probe.entries, probe.entries_error
        else:
            entries, entry_error = list_direct_entries(ops, root_text)
        if entry_error:
            result.errors.append(f"could not inspect direct root entries: {entry_error}")
        else:
            planned_set = set(planned)
            allowed_names = set(allowed_regular_names)
            unknown = [
                entry for entry in entries
                if entry not in planned_set and Path(entry).name not in allowed_names
            ]
            if unknown:
                result.errors.append(
                    "managed Btrfs root contains unexpected ordinary content; manual inspection is required: "
                    + ", ".join(sorted(unknown))
                )
    if dry_run or result.errors:
        return result

    confirmed, delete_errors = ops.batch_delete(planned)
    result.confirmed = confirmed
    result.errors.extend(delete_errors)
    _validate_confirmations(result)
    _verify_absent_probed(result, ops)
    return result
