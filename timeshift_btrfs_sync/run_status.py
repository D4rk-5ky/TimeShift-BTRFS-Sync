"""Things a run held back or could not do, so it never ends as a plain success.

A run that finishes its work but had to leave something undone (a deletion
outside the retention rules that could not be completed or proven safe, a
backup date that could not be re-proven for ``state.json``, a notification
channel that failed) ends with :data:`WARNING_EXIT_CODE` and reports the state
``warning`` through mail and MQTT, with every held-back item listed.

Failures that make the result unsafe still raise and end the run as a failure;
this module is only for work that was deliberately kept for a later retry.
"""

from __future__ import annotations

# Non-zero so schedulers (systemd, cron wrappers) never show the run as green,
# and distinct from 1 (failure), 2 (configuration error) and 3 (lock busy).
WARNING_EXIT_CODE = 4

_held_back: dict[str, str] = {}


def reset() -> None:
    """Start a new run with no held-back items."""

    _held_back.clear()


def held_back(message: str, *, key: str | None = None) -> None:
    """Record one item this run left undone; duplicates are kept once.

    ``key`` lets a later step of the same run withdraw the item with
    :func:`resolve` once it is done after all (for example a backup date that
    could not be adopted into state.json because its receive was incomplete,
    and that the same run then transferred completely).
    """

    text = " ".join(str(message).split())
    if text:
        _held_back.setdefault(key or text, text)


def resolve(key: str) -> None:
    """Withdraw an item recorded with ``key``; unknown keys are ignored."""

    _held_back.pop(key, None)


def collected() -> list[str]:
    """Return the held-back items of the current run, in order."""

    return list(_held_back.values())


def format_block(items: list[str]) -> str:
    """Return the summary block listing held-back items ("" when none)."""

    if not items:
        return ""
    lines = [
        "COMPLETED WITH WARNINGS",
        "=======================",
        f"  exit code: {WARNING_EXIT_CODE}",
        f"  held back: {len(items)} item(s); each is retried or must be checked before the next run",
    ]
    lines += [f"  - {item}" for item in items]
    return "\n".join(lines)
