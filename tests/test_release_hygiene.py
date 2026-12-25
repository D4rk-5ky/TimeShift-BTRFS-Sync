from __future__ import annotations

import ast
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import tomllib
import unittest

from timeshift_btrfs_sync import __version__
from timeshift_btrfs_sync.cli import build_parser


PROJECT_ROOT = Path(__file__).resolve().parents[1]
RUNTIME_DIR = PROJECT_ROOT / "timeshift_btrfs_sync"
EXPECTED_COMMANDS = {
    "init-config",
    "test-source",
    "list-source",
    "list-snapshots",
    "sync",
    "prune",
    "restore",
    "create-manual",
    "destroy-leftovers",
    "clear-state",
    "delete-lock",
    "show-state",
}


class ReleaseHygieneTests(unittest.TestCase):
    def test_preserved_helper_is_separate_from_runtime(self) -> None:
        self.assertFalse((RUNTIME_DIR / "metadata.py").exists())
        self.assertTrue((PROJECT_ROOT / "delete-btrfs-tree.sh").is_file())
        # Preserve the original standalone helper; runtime commands do not import it.

    def test_runtime_success_logs_are_ignored_and_not_shipped(self) -> None:
        gitignore = (PROJECT_ROOT / ".gitignore").read_text(encoding="utf-8").splitlines()
        self.assertIn("*.succes", gitignore)
        for filename in (
            "config.example.toml",
            "config.restore-pull.example.toml",
            "config.remote-roundtrip.example.toml",
        ):
            self.assertIn(f"!timeshift_btrfs_sync/data/{filename}", gitignore)
        shipped = [
            path.relative_to(PROJECT_ROOT).as_posix()
            for path in PROJECT_ROOT.rglob("*.succes")
            if not any(part in {".git", "build", "dist"} for part in path.parts)
        ]
        self.assertEqual(shipped, [])

    def test_version_metadata_is_consistent(self) -> None:
        with (PROJECT_ROOT / "pyproject.toml").open("rb") as handle:
            pyproject = tomllib.load(handle)
        self.assertEqual(pyproject["project"]["version"], __version__)
        self.assertEqual(__version__, "0.2.27")

    def test_readme_documents_every_cli_command(self) -> None:
        readme = (PROJECT_ROOT / "README.md").read_text(encoding="utf-8")
        for command in EXPECTED_COMMANDS:
            with self.subTest(command=command):
                self.assertIn(f"### `{command}`", readme)

    def test_parser_command_set_matches_documented_command_set(self) -> None:
        parser = build_parser()
        subparser_choices = None
        for action in parser._actions:
            choices = getattr(action, "choices", None)
            if isinstance(choices, dict) and choices:
                subparser_choices = set(choices)
                break
        self.assertEqual(subparser_choices, EXPECTED_COMMANDS)

    def test_readme_mentions_every_public_parser_option(self) -> None:
        readme = (PROJECT_ROOT / "README.md").read_text(encoding="utf-8")
        parser = build_parser()
        parsers = [parser]
        for action in parser._actions:
            choices = getattr(action, "choices", None)
            if isinstance(choices, dict):
                parsers.extend(choices.values())
        missing: list[str] = []
        for current in parsers:
            for action in current._actions:
                for option in getattr(action, "option_strings", []):
                    if option not in readme:
                        missing.append(option)
        self.assertEqual(sorted(set(missing)), [])

    def test_code_map_names_every_runtime_and_build_symbol(self) -> None:
        code_map = (PROJECT_ROOT / "COMMENTED_CODE_MAP.md").read_text(encoding="utf-8")
        source_files = [
            PROJECT_ROOT / "scripts" / "build_pyinstaller.py",
            *sorted(RUNTIME_DIR.glob("*.py")),
        ]
        missing: list[str] = []
        for path in source_files:
            tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
            for node in ast.walk(tree):
                if isinstance(node, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
                    name = node.name
                    if re.search(rf"(?<![A-Za-z0-9_]){re.escape(name)}(?![A-Za-z0-9_])", code_map) is None:
                        missing.append(f"{path.relative_to(PROJECT_ROOT)}:{node.lineno}:{name}")
        self.assertEqual(missing, [], "undocumented symbols:\n" + "\n".join(missing))

    def test_no_python_cache_or_build_cache_is_present_in_source_tree(self) -> None:
        forbidden_names = {"__pycache__", ".pytest_cache", ".mypy_cache", ".ruff_cache", "build"}
        offenders = []
        for path in PROJECT_ROOT.rglob("*"):
            rel = path.relative_to(PROJECT_ROOT)
            if any(part in forbidden_names or part.endswith(".egg-info") for part in rel.parts):
                offenders.append(rel.as_posix())
            elif path.is_file() and path.suffix in {".pyc", ".pyo"}:
                offenders.append(rel.as_posix())
        self.assertEqual(offenders, [])
        # Prebuilt executables are generated locally and are not distributed.
        self.assertFalse((PROJECT_ROOT / "dist").exists())

    def test_only_capitalized_versioning_and_code_map_exist(self) -> None:
        # Compare exact directory entry names so this also works on case-insensitive filesystems.
        names = set(os.listdir(PROJECT_ROOT))
        self.assertIn("VERSIONING.md", names)
        self.assertIn("COMMENTED_CODE_MAP.md", names)
        self.assertNotIn("versioning.md", names)
        self.assertNotIn("commented_code_map.md", names)


TEXT_SUFFIXES = {".py", ".md", ".toml", ".yaml", ".yml", ".sh", ".txt", ".service", ".timer", ".json", ".example", ""}
INTERNAL_REPORTS = (
    "BTRFS_TIMESHIFT_AUDIT.md",
    "CONFIG_AND_CLI_AUDIT.md",
    "CONFIG_PROFILE_AUDIT.md",
    "NESTED_DOCUMENT_AUDIT.md",
    "PRIVACY_CLEANUP.md",
    "RELEASE_MANIFEST.json",
    "RELEASE_VERIFICATION.md",
    "REMOVED_NESTED_SOURCES.md",
)
QUEUE_EXAMPLE = PROJECT_ROOT / "TimeShift-BTRFS-Sync - Sequential Backup Queue - With continue on failure"


def _distributed_text_files() -> list[Path]:
    files = []
    for path in PROJECT_ROOT.rglob("*"):
        rel = path.relative_to(PROJECT_ROOT)
        if any(part.startswith(".") and part != ".gitignore" for part in rel.parts):
            continue
        if path.is_file() and path.suffix in TEXT_SUFFIXES:
            files.append(path)
    return files


class PrivacyRegressionTests(unittest.TestCase):
    """Guard against re-introducing environment-specific data into the release."""

    def test_internal_reports_are_not_distributed_and_are_ignored(self) -> None:
        gitignore = (PROJECT_ROOT / ".gitignore").read_text(encoding="utf-8")
        for name in INTERNAL_REPORTS:
            with self.subTest(report=name):
                self.assertFalse((PROJECT_ROOT / name).exists())
        for pattern in ("*AUDIT*.md", "RELEASE_VERIFICATION.md", "RELEASE_MANIFEST.json", "*verification-report*"):
            with self.subTest(pattern=pattern):
                self.assertIn(pattern, gitignore.splitlines())

    def test_gitignore_covers_secrets_runtime_and_build_outputs(self) -> None:
        lines = set((PROJECT_ROOT / ".gitignore").read_text(encoding="utf-8").splitlines())
        for pattern in (".env", "*.pem", "*.key", "id_ed25519*", "*.password", "state.json", "*.pid",
                        "*.lock", "*.log", ".venv/", "dist/*", "*.zip", ".idea/", ".vscode/"):
            with self.subTest(pattern=pattern):
                self.assertIn(pattern, lines)

    def test_gitignore_tracks_only_the_folder_mode_launcher_under_dist(self) -> None:
        lines = (PROJECT_ROOT / ".gitignore").read_text(encoding="utf-8").splitlines()
        self.assertNotIn("dist/", lines, "an ignored dist/ folder cannot re-include the launcher")
        expected = ["dist/*", "!dist/ts-btrfs/", "dist/ts-btrfs/*", "!dist/ts-btrfs/ts-btrfs"]
        positions = [lines.index(pattern) for pattern in expected]
        self.assertEqual(positions, sorted(positions), "the dist exceptions must follow their ignore rules")

    @unittest.skipUnless(shutil.which("git"), "git is not installed")
    def test_git_tracks_the_launcher_and_ignores_the_rest_of_dist(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            shutil.copyfile(PROJECT_ROOT / ".gitignore", root / ".gitignore")
            env = {**os.environ, "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1"}
            subprocess.run(["git", "init", "-q", str(root)], check=True, env=env)
            for rel in ("dist/ts-btrfs/ts-btrfs", "dist/ts-btrfs/_internal/libpython.so",
                        "dist/ts-btrfs/_internal/base_library.zip", "dist/ts-btrfs-onefile", "dist/other/tool"):
                (root / rel).parent.mkdir(parents=True, exist_ok=True)
                (root / rel).write_bytes(b"x")

            def ignored(rel: str) -> bool:
                result = subprocess.run(["git", "-C", str(root), "check-ignore", "-q", "--no-index", rel], env=env)
                self.assertIn(result.returncode, (0, 1))
                return result.returncode == 0

            self.assertFalse(ignored("dist/ts-btrfs/ts-btrfs"))
            for rel in ("dist/ts-btrfs/_internal/libpython.so", "dist/ts-btrfs/_internal/base_library.zip",
                        "dist/ts-btrfs-onefile", "dist/other/tool"):
                with self.subTest(path=rel):
                    self.assertTrue(ignored(rel))

    def test_queue_example_contains_only_placeholders(self) -> None:
        text = QUEUE_EXAMPLE.read_text(encoding="utf-8")
        self.assertIsNone(re.search(r"\b[0-9a-f]{32}\b", text), "real HA registry ID present")
        self.assertNotIn("homeassistant/", text)
        for topic in re.findall(r"^\s*topic:\s*(?:>-\s*\n\s*)?(\S+)", text, flags=re.MULTILINE):
            with self.subTest(topic=topic):
                self.assertTrue(topic.startswith("example/"), topic)
        for entity in re.findall(r"entity_id:\s*(\S+)", text):
            with self.subTest(entity=entity):
                self.assertTrue(
                    entity.startswith(("switch.example_", "binary_sensor.example_", "REPLACE_WITH_")), entity
                )
        for device in re.findall(r"device_id:\s*(\S+)", text):
            with self.subTest(device=device):
                self.assertTrue(device.startswith("REPLACE_WITH_"), device)

    def test_no_private_addresses_or_personal_paths_in_distributed_text(self) -> None:
        private_ip = re.compile(
            r"(?<![\d.])(?:10|127|192\.168|172\.(?:1[6-9]|2\d|3[01]))(?:\.\d{1,3}){2,3}(?![\d.])"
        )
        allowed_email_domain = re.compile(r"@(?:[\w-]+\.)*(?:example\.(?:com|org|net)|example|invalid|host\.example|openssh\.com)\b")
        home_path = re.compile(r"/home/(?!example_user\b)[A-Za-z0-9._-]+")
        offenders = []
        for path in _distributed_text_files():
            rel = path.relative_to(PROJECT_ROOT).as_posix()
            if rel == "tests/test_release_hygiene.py":
                continue
            text = path.read_text(encoding="utf-8", errors="replace")
            for match in private_ip.finditer(text):
                # Loopback (the integration lab's localhost-only sshd and the
                # standard Debian /etc/hosts entries) is not an infrastructure
                # identifier; every other private address is.
                if match.group(0) in {"127.0.0.1", "127.0.1.1"}:
                    continue
                offenders.append(f"{rel}: private IP {match.group(0)}")
            for match in re.finditer(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+", text):
                if not allowed_email_domain.search(match.group(0)):
                    offenders.append(f"{rel}: non-example email")
            for match in home_path.finditer(text):
                offenders.append(f"{rel}: personal home path")
            if re.search(r"(?i)kubuntu|/Backups/", text):
                offenders.append(f"{rel}: environment-specific example name")
        self.assertEqual(offenders, [])


if __name__ == "__main__":
    unittest.main()
