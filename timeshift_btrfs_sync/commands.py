"""Shared subprocess helpers.

This module centralizes local process execution and the streaming pipeline used
for `ssh ... btrfs send | [mbuffer] | btrfs receive`.

File logging is delegated to timeshift_btrfs_sync.log. This keeps naming,
.log/.err/.btrfs/.mbuffer/.succes splitting, and stream tee logic in one module as requested.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Callable, Iterable
import os
import errno
import time
import re
import shlex
import subprocess

from . import log as runlog


class CommandError(RuntimeError):
    """Raised when an external command exits with a non-zero status."""

    def __init__(
        self,
        cmd: list[str] | str,
        returncode: int,
        stdout: str = "",
        stderr: str = "",
        *,
        stage_returncodes: dict[str, int] | None = None,
        stage_stderr: dict[str, str] | None = None,
    ):
        self.returncode = returncode
        self.stdout = stdout
        self.stderr = stderr
        self.stage_returncodes = dict(stage_returncodes or {})
        self.stage_stderr = dict(stage_stderr or {})
        printable = cmd if isinstance(cmd, str) else shlex.join(cmd)
        details: list[str] = []
        if stdout.strip():
            details.append("COMMAND STDOUT:\n" + stdout.rstrip())
        if stderr.strip():
            details.append("COMMAND STDERR:\n" + stderr.rstrip())
        suffix = "\n" + "\n".join(details) if details else ""
        super().__init__(f"Command failed ({returncode}): {printable}{suffix}")


@dataclass(slots=True)
class Completed:
    """Captured exit status and text streams for one command."""

    returncode: int
    stdout: str
    stderr: str


@dataclass(slots=True, frozen=True)
class PipelineResult:
    """Successful streaming-pipeline statistics needed by higher-level summaries."""

    transferred_bytes: int | None = None
    transferred_bytes_source: str | None = None


def parse_mbuffer_transferred_bytes(text: str) -> int | None:
    """Return the successful byte total reported by mbuffer, when available.

    mbuffer writes progress and its final summary to stderr. Depending on the
    installed version/terminal mode, the final useful number may appear as
    ``summary: 6509 MiByte ...`` or in a progress line such as
    ``6509 MiB total``. Prefer the final summary and otherwise use the last
    progress total. No estimate is invented when mbuffer suppresses its total.
    """

    if not text:
        return None

    unit_powers = {
        "kb": (1000, 1), "kbyte": (1000, 1),
        "mb": (1000, 2), "mbyte": (1000, 2),
        "gb": (1000, 3), "gbyte": (1000, 3),
        "tb": (1000, 4), "tbyte": (1000, 4),
        "kib": (1024, 1), "kibyte": (1024, 1),
        "mib": (1024, 2), "mibyte": (1024, 2),
        "gib": (1024, 3), "gibyte": (1024, 3),
        "tib": (1024, 4), "tibyte": (1024, 4),
    }

    def convert(number: str, unit: str) -> int | None:
        spec = unit_powers.get(unit.lower())
        if spec is None:
            return None
        base, power = spec
        try:
            return int(round(float(number) * (base ** power)))
        except ValueError:
            return None

    summary_matches = re.findall(
        r"summary:\s*(?:[0-9]+x\s*)?([0-9]+(?:\.[0-9]+)?)\s*(KiByte|MiByte|GiByte|TiByte|KByte|MByte|GByte|TByte)\b",
        text,
        flags=re.IGNORECASE,
    )
    if summary_matches:
        return convert(*summary_matches[-1])

    progress_matches = re.findall(
        r"([0-9]+(?:\.[0-9]+)?)\s*(KiB|MiB|GiB|TiB|kB|MB|GB|TB)\s+total\b",
        text,
        flags=re.IGNORECASE,
    )
    if progress_matches:
        return convert(*progress_matches[-1])
    return None


def sudo_prefix(sudo: str | None) -> list[str]:
    """Split a configured sudo prefix into argv parts."""

    if not sudo:
        return []
    return shlex.split(sudo)


def quote_join(parts: Iterable[str]) -> str:
    """Quote argv parts into one safe remote-shell command string."""

    return " ".join(shlex.quote(str(p)) for p in parts)


def remote_double_quote(value: str) -> str:
    """Return a shell-safe double-quoted argument for a remote shell command.

    Most remote commands are built with :func:`quote_join`, which uses
    single-quote based shell escaping. That is very safe, but when a remote
    command itself is later displayed as one quoted SSH argument, nested
    single quotes are rendered as the classic ``'"'"'`` sequence.

    Human-entered Timeshift comments are a good case for double quoting: it
    keeps spaces safe, escapes the characters that are still special inside
    double quotes, and makes the logged SSH command much easier to read.
    """

    text = str(value)
    text = text.replace("\\", "\\\\")
    text = text.replace('"', '\\"')
    text = text.replace("$", "\\$")
    text = text.replace("`", "\\`")
    text = text.replace("\n", "\\n")
    text = text.replace("\r", "\\r")
    return f'"{text}"'


def _merged_env(extra_env: dict[str, str] | None) -> dict[str, str] | None:
    """Merge optional child-process environment variables."""

    if not extra_env:
        return None
    env = os.environ.copy()
    env.update(extra_env)
    return env


def run_local(
    cmd: list[str],
    *,
    check: bool = True,
    input_text: str | None = None,
    env: dict[str, str] | None = None,
    log_stderr: bool = True,
    mirror_stderr: bool = True,
    mirror_stdout_on_failure: bool = False,
) -> Completed:
    """Run a local command and capture stdout/stderr.

    Normal commands are recorded in .log when logging is enabled. By default,
    stderr is copied to .err and mirrored to the terminal when present.

    Expected negative probes pass ``log_stderr=False`` and
    ``mirror_stderr=False``. That keeps harmless Btrfs "not found" checks from
    looking like real failures while still allowing required command failures to
    surface with full stderr.
    """

    proc = subprocess.run(
        cmd,
        input=input_text,
        # Never let a child (notably ssh) read the app's own stdin: it would
        # swallow typed or piped confirmations meant for the app's prompts.
        stdin=subprocess.DEVNULL if input_text is None else None,
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        check=False,
        env=_merged_env(env),
    )
    result = Completed(returncode=proc.returncode, stdout=proc.stdout, stderr=proc.stderr)

    logger = runlog.get_logger()
    if logger:
        logger.completed(cmd, proc.returncode, proc.stdout, proc.stderr, log_stderr=log_stderr)

    # Make normal command stderr visible in the terminal too unless the caller
    # deliberately marked the command as an expected negative probe. Pipeline
    # stderr is handled separately by stream_pipeline().
    if proc.stderr and mirror_stderr:
        print(f"COMMAND STDERR: {shlex.join(cmd)}", file=runlog.terminal_stderr())
        print(proc.stderr.rstrip(), file=runlog.terminal_stderr())

    # Some tools, including Timeshift, may print useful failure details to
    # stdout instead of stderr. Do not mirror stdout for every successful
    # command because that would make normal output noisy, but allow selected
    # callers to expose stdout when a command fails.
    if check and proc.returncode != 0 and mirror_stdout_on_failure and proc.stdout:
        print(f"COMMAND STDOUT: {shlex.join(cmd)}", file=runlog.terminal_stderr())
        print(proc.stdout.rstrip(), file=runlog.terminal_stderr())

    if check and proc.returncode != 0:
        raise CommandError(cmd, proc.returncode, proc.stdout, proc.stderr)
    return result



def _start_pipeline_readers(streams: list[tuple]) -> list:
    """Start tee readers from compact stream routing specs."""

    threads = []
    for pipe, name, terminal, to_mbuffer, to_btrfs_out, capture, _ in streams:
        if pipe is None:
            continue
        threads.append(runlog.tee_pipe_to_log(
            pipe,
            stream_name=name,
            terminal=terminal,
            to_mbuffer=to_mbuffer,
            to_btrfs_out=to_btrfs_out,
            to_err=False,
            capture=capture,
        ))
    return threads


def _failed_stderr(streams: list[tuple]) -> str:
    """Return captured pipeline stderr for streams that belong in failures."""

    return "".join("".join(capture) for *_, capture, err_label in streams if err_label)


def _log_failed_streams(streams: list[tuple]) -> None:
    """Copy captured failed pipeline streams to .err."""

    logger = runlog.get_logger()
    if not logger:
        return
    for *_, capture, err_label in streams:
        if err_label and capture:
            logger.err(f"[{err_label}]")
            logger.err("".join(capture))


class _StreamMeter:
    """Forward the actual send/mbuffer stream and count bytes handed to receive.

    Linux splice keeps stream data in kernel pipes. The bounded-copy fallback
    supports environments without splice. Neither path parses Btrfs diagnostics
    or reads snapshot files a second time. Observer failures cannot break I/O.
    """

    def __init__(self, source, target, observer, interval):
        self.source, self.target, self.observer = source, target, observer
        self.interval = interval
        self.total = 0
        self.error = None

    def _report(self):
        """Send cumulative per-attempt bytes without making monitoring authoritative."""
        try:
            self.observer(self.total)
        except Exception:
            pass

    def _run(self):
        """Relay exact bytes, retain transport failures and close owned pipe ends."""
        splice = getattr(os, "splice", None)
        last_report = time.monotonic()
        self._report()
        try:
            while True:
                if splice is not None:
                    try:
                        size = splice(self.source.fileno(), self.target.fileno(), 1024 * 1024)
                    except OSError as exc:
                        if exc.errno not in {errno.EINVAL, errno.ENOSYS, errno.ENOTSUP}:
                            raise
                        splice = None
                        continue
                else:
                    block = os.read(self.source.fileno(), 256 * 1024)
                    if not block:
                        break
                    view = memoryview(block)
                    while view:
                        written = os.write(self.target.fileno(), view)
                        if written <= 0:
                            raise OSError("stream relay made no write progress")
                        self.total += written
                        view = view[written:]
                    size = 0  # Copy path has already counted every successful write.
                if splice is not None:
                    if not size:
                        break
                    self.total += size
                now = time.monotonic()
                if now - last_report >= self.interval:
                    self._report()
                    last_report = now
        except OSError as exc:
            self.error = exc
        finally:
            self.source.close()
            self.target.close()
            self._report()


def stream_pipeline(
    left_cmd: list[str],
    right_cmd: list[str],
    *,
    middle_cmd: list[str] | None = None,
    verbose: bool = True,
    left_env: dict[str, str] | None = None,
    middle_env: dict[str, str] | None = None,
    right_env: dict[str, str] | None = None,
    passthrough_right_stdout: bool = False,
    left_label: str = "REMOTE SEND",
    middle_label: str = "STREAM BUFFER",
    right_label: str = "LOCAL RECEIVE",
    progress_callback: Callable[[int], None] | None = None,
    progress_interval: float = 1.0,
) -> PipelineResult:
    """Stream left command into optional middle command, then right command.

    Without mbuffer:
      ssh source 'btrfs send ...' | btrfs receive ...

    With mbuffer:
      ssh source 'btrfs send ...' | mbuffer -m 256M | btrfs receive ...

    When progress_callback is supplied, count the actual binary stream between
    send/mbuffer and receive with a Linux splice relay (bounded-copy fallback).
    Report cumulative bytes during the active payload, independent of stderr
    rounding or verbose flags. Without the callback, retain the direct pipe.
    Byte counts prove traffic, not successful receive; all stage checks remain.

    Logging behavior when log_dir is set:
      * command/control output goes to .log
      * mbuffer progress/summary goes to .mbuffer and terminal
      * btrfs send/receive status/verbose output goes to .btrfs
      * pipeline stderr is buffered and copied to .err only if the pipeline fails
      * .log is not flooded with mbuffer or verbose Btrfs output

    Important Btrfs detail: `btrfs send` writes normal status lines such as
    `At subvol ...` to stderr even when the send succeeds. Those lines are not
    errors, so successful pipeline stderr must not make the run .err file
    non-empty.
    """

    logger = runlog.get_logger()

    if verbose:
        # Print each pipeline command as its own readable block. The blank lines
        # make it much easier to see when a transfer changes from one subvolume
        # to the next.
        term_err = runlog.terminal_stderr()
        print(file=term_err)
        print(f"{left_label}:", shlex.join(left_cmd), file=term_err)
        print(file=term_err)
        if middle_cmd:
            print(f"{middle_label}:", shlex.join(middle_cmd), file=term_err)
            print(file=term_err)
        print(f"{right_label}:", shlex.join(right_cmd), file=term_err)
        print(file=term_err)

    if logger:
        logger.pipeline_commands(left_cmd, right_cmd, middle_cmd)

    # Always pipe diagnostic output and consume it in reader threads. This avoids
    # deadlocks caused by a long-running process filling stdout/stderr while the
    # main thread waits for another process to finish.
    left = subprocess.Popen(
        left_cmd,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        env=_merged_env(left_env),
    )
    assert left.stdout is not None

    middle = None
    receive_stdin = left.stdout
    if middle_cmd:
        # mbuffer deliberately reopens /dev/tty for its status/progress output
        # when it detects a controlling terminal. If we launch it in the same
        # session as an interactive ts-btrfs run, that bypasses this stderr
        # pipe: the user can see mbuffer progress, but Python cannot capture the
        # final ``summary: ... MiByte`` line for transfer-byte accounting and
        # .mbuffer logging. Start the middle process in a fresh session so it has
        # no controlling terminal. mbuffer then keeps status on stderr, which our
        # reader mirrors live back to the user's terminal while also capturing
        # it for the run summary and .mbuffer log. This does not change the data
        # path: stdin/stdout remain the same pipes.
        try:
            middle = subprocess.Popen(
                middle_cmd,
                stdin=left.stdout,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                env=_merged_env(middle_env),
                start_new_session=True,
            )
        except BaseException:
            # The sender is already running (for example ssh + btrfs send). Never
            # leave it behind when the buffer cannot start.
            left.stdout.close()
            left.terminate()
            left.wait()
            raise
        left.stdout.close()
        assert middle.stdout is not None
        receive_stdin = middle.stdout

    try:
        right = subprocess.Popen(
            right_cmd,
            stdin=subprocess.PIPE if progress_callback is not None else receive_stdin,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            env=_merged_env(right_env),
        )
    except BaseException:
        receive_stdin.close()
        for process in [middle, left]:
            if process is not None:
                process.terminate()
                process.wait()
        raise
    meter = None
    if progress_callback is not None:
        meter = _StreamMeter(receive_stdin, right.stdin, progress_callback, max(0.01, progress_interval))
    else:
        receive_stdin.close()

    left_err_chunks: list[str] = []
    middle_err_chunks: list[str] = []
    right_out_chunks: list[str] = []
    right_err_chunks: list[str] = []
    stderr_terminal = runlog.terminal_stderr()

    # Tuple: pipe, stream name, terminal, .mbuffer?, .btrfs?, capture, failure .err label.
    # Successful btrfs/mbuffer stderr is captured but only copied to .err on failure.
    streams = [
        (left.stderr, "remote-send-stderr", stderr_terminal, False, bool(logger), left_err_chunks, "remote-send-stderr"),
        (middle.stderr if middle else None, "mbuffer", stderr_terminal, bool(logger), False, middle_err_chunks, "mbuffer-stderr"),
        (right.stdout, "local-receive-stdout", runlog.terminal_stdout() if passthrough_right_stdout else None, False, bool(logger), right_out_chunks, None),
        (right.stderr, "local-receive-stderr", stderr_terminal, False, bool(logger), right_err_chunks, "local-receive-stderr"),
    ]
    threads = _start_pipeline_readers(streams)

    try:
        if meter is not None:
            meter._run()
        right_return = right.wait()
        middle_return = middle.wait() if middle else 0
        left_return = left.wait()
    except BaseException:
        # Cancellation must also stop the optional independent mbuffer session.
        for process in [right, middle, left]:
            if process is not None and process.poll() is None:
                process.terminate()
        for process in [right, middle, left]:
            if process is not None:
                try:
                    process.wait(timeout=1)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.wait()
        for thread in threads:
            thread.join(timeout=1)
        raise

    for thread in threads:
        thread.join()

    returncode = right_return if right_return != 0 else middle_return if middle_return != 0 else left_return
    if meter is not None and meter.error:
        returncode = returncode or 1
    if logger:
        logger.pipeline_summary(returncode)

    if left_return != 0 or middle_return != 0 or right_return != 0 or (meter is not None and meter.error):
        stderr = _failed_stderr(streams)
        if meter is not None and meter.error:
            stderr += f"\nStream relay failed: {meter.error}\n"
        stdout = "".join(right_out_chunks)
        pipe_text = shlex.join(left_cmd)
        if middle_cmd:
            pipe_text += " | " + shlex.join(middle_cmd)
        pipe_text += " | " + shlex.join(right_cmd)

        # Pipeline stderr is buffered during the transfer because successful
        # btrfs send and mbuffer both use stderr for normal status/progress. Only
        # copy those captured streams to .err when the pipeline actually failed.
        if logger:
            logger.err("PIPELINE FAILED: " + pipe_text)
            _log_failed_streams(streams)

        raise CommandError(
            pipe_text,
            returncode,
            stdout,
            stderr,
            stage_returncodes={
                "send": left_return,
                "buffer": middle_return,
                "receive": right_return,
            },
            stage_stderr={
                "send": "".join(left_err_chunks),
                "buffer": "".join(middle_err_chunks),
                "receive": "".join(right_err_chunks),
            },
        )

    transferred_bytes = parse_mbuffer_transferred_bytes("".join(middle_err_chunks)) if middle else None
    if meter is not None:
        return PipelineResult(transferred_bytes=meter.total,
                              transferred_bytes_source="mbuffer-output" if middle else "btrfs-send-stream")
    return PipelineResult(transferred_bytes=transferred_bytes,
                          transferred_bytes_source="mbuffer" if transferred_bytes is not None else None)
