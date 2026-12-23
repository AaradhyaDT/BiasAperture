"""Tests for the OS-detecting web installer portal and remote bootstrappers."""

from __future__ import annotations

import os
import shutil
import subprocess
from html.parser import HTMLParser
from pathlib import Path

import pytest
import tomllib

from scripts.build_site import CANONICAL_SAMPLE_CSV_FILES, build_site

REPO_ROOT = Path(__file__).resolve().parents[2]
SITE_DIR = REPO_ROOT / "site"
# The fellowship repository is private, so installers must use the mirror.
PUBLIC_REPO_URL = "https://github.com/AaradhyaDT/BiasAperture"


class _InlineScriptExtractor(HTMLParser):
    """Extract non-JSON inline <script> blocks using stdlib HTML parsing."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=False)
        self.scripts: list[str] = []
        self._in_executable_script = False
        self._chunks: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag.lower() != "script":
            return
        attr_map = {k.lower(): (v or "") for k, v in attrs}
        if "src" in attr_map:
            return
        if "application/json" in attr_map.get("type", "").lower():
            return
        self._in_executable_script = True
        self._chunks = []

    def handle_data(self, data: str) -> None:
        if self._in_executable_script:
            self._chunks.append(data)

    def handle_endtag(self, tag: str) -> None:
        if tag.lower() == "script" and self._in_executable_script:
            body = "".join(self._chunks)
            if body.strip():
                self.scripts.append(body)
            self._in_executable_script = False
            self._chunks = []


def _extract_inline_executable_scripts(html: str) -> list[str]:
    """Return executable inline script bodies from HTML without regex tag matching."""
    extractor = _InlineScriptExtractor()
    extractor.feed(html)
    extractor.close()
    return extractor.scripts


def test_pyproject_declares_template_package_data() -> None:
    """Wheel installs must package Jinja2/HTML templates for ui and report."""
    data = tomllib.loads((REPO_ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    package_data = data.get("tool", {}).get("setuptools", {}).get("package-data", {})
    assert "bias_aperture.ui" in package_data
    assert "bias_aperture.report" in package_data
    assert "templates/*.j2" in package_data["bias_aperture.ui"]
    assert "templates/*.j2" in package_data["bias_aperture.report"]


def test_build_site_produces_self_contained_bundle(tmp_path: Path) -> None:
    """Site builder emits portal, studio, samples, bootstrappers, and .nojekyll."""
    out_dir = build_site(tmp_path / "site_out")
    for name in ("index.html", "studio.html", "install.ps1", "install.sh", ".nojekyll"):
        assert (out_dir / name).is_file(), f"Missing built portal file: {name}"
    assert (out_dir / "studio.html").stat().st_size > 10_000
    for csv_name in CANONICAL_SAMPLE_CSV_FILES:
        sample_path = out_dir / "samples" / csv_name
        assert sample_path.is_file(), f"Missing built sample CSV: {csv_name}"
        assert sample_path.stat().st_size > 100_000


def test_portal_html_contract_zero_cdn_and_valid_js(tmp_path: Path) -> None:
    """Verify OS tabs, Core/Direct toggle, studio links, zero CDN, and JS syntax."""
    html = (SITE_DIR / "index.html").read_text(encoding="utf-8")
    for token in (
        'id="os-tab-windows"',
        'id="os-tab-macos"',
        'id="os-tab-linux"',
        'id="mode-core"',
        'id="mode-direct"',
        'id="install-command"',
        'id="copy-install-cmd"',
        'href="./studio.html"',
        'href="./studio.html?demo=autoplay"',
        "/blob/main/site/install.ps1",
        "/blob/main/site/install.sh",
        "Python 3.11+",
        "| bash",
    ):
        assert token in html
    assert "| sh" not in html

    lower = html.lower()
    assert "fonts.googleapis.com" not in lower
    assert "<script src=" not in lower
    assert '<link rel="stylesheet" href="http' not in lower

    scripts = _extract_inline_executable_scripts(html)
    assert len(scripts) == 1

    node_bin = shutil.which("node")
    if node_bin:
        js_file = tmp_path / "portal_inline.js"
        js_file.write_text(scripts[0], encoding="utf-8")
        proc = subprocess.run(
            [node_bin, "--check", str(js_file)],
            capture_output=True,
            text=True,
            check=False,
        )
        assert proc.returncode == 0, f"Portal inline JS failed:\n{proc.stderr}"


def test_portal_guide_names_match_studio_controls() -> None:
    """The step-by-step guide must use names the Audit Studio really shows."""
    html = (SITE_DIR / "index.html").read_text(encoding="utf-8")
    template = REPO_ROOT / "src/bias_aperture/ui/templates/audit_studio.html.j2"
    studio = template.read_text(encoding="utf-8")
    guide = html.split('id="guide"', 1)[1].split("</section>", 1)[0]
    assert 'href="#guide"' in html
    assert "bias-aperture ui" in guide
    for name in (
        "Predictions CSV",
        "Direct Model",
        "Demographic Group",
        "Run Audit",
        "Run 1-Click Direct Audit",
        "Fairness metrics",
        "Demographic groups",
        "Compare models",
        "Export HTML",
        "Print / Save PDF",
    ):
        assert name in guide, f"Guide no longer mentions {name!r}"
        assert name in studio, f"Studio no longer shows {name!r}"


@pytest.mark.parametrize(
    ("mode", "exit_code"), [("core", 0), ("direct", 0), ("core", 7)]
)
def test_windows_install_status_ignores_uv_stdout(
    tmp_path: Path, mode: str, exit_code: int
) -> None:
    pwsh = shutil.which("pwsh") or shutil.which("powershell")
    if not pwsh:
        pytest.skip("PowerShell is unavailable")

    script = tmp_path / "mock_install.ps1"
    script.write_text(
        """
param([string]$Installer, [string]$Mode, [int]$InstallExit)
$ErrorActionPreference = 'Stop'
function uv {
    $global:LASTEXITCODE = 0
    if ($args[0] -eq 'tool' -and $args[1] -eq 'install') {
        Write-Output 'mock uv stdout'
        $global:LASTEXITCODE = $InstallExit
    }
}
function bias-aperture { $global:LASTEXITCODE = 0 }
try {
    & $Installer -Mode $Mode -Ref refs/heads/main
} catch {
    [Console]::Error.WriteLine($_.Exception.Message)
    exit 1
}
""",
        encoding="utf-8",
    )
    env = os.environ.copy()
    env.pop("USERPROFILE", None)
    env["HOME"] = str(tmp_path)
    proc = subprocess.run(
        [
            pwsh,
            "-NoProfile",
            "-File",
            str(script),
            str(SITE_DIR / "install.ps1"),
            mode,
            str(exit_code),
        ],
        capture_output=True,
        text=True,
        env=env,
        timeout=30,
        check=False,
    )
    assert "mock uv stdout" in proc.stdout
    if exit_code:
        assert proc.returncode != 0
        assert "failed with exit code 7." in proc.stderr
        assert "installed cleanly" not in proc.stdout
    else:
        assert proc.returncode == 0, proc.stderr
        assert "installed cleanly" in proc.stdout


def _find_bash() -> str | None:
    bash_bin = shutil.which("bash")
    git_bash = Path(r"C:\Program Files\Git\bin\bash.exe")
    if bash_bin and "system32\\bash.exe" in bash_bin.lower() and git_bash.is_file():
        bash_bin = str(git_bash)
    # Windows Store app-execution aliases (WindowsApps) cannot be spawned from
    # non-GUI subprocesses and raise WinError 1920; treat them as unavailable.
    if bash_bin and "windowsapps" in bash_bin.lower():
        bash_bin = None
    return bash_bin


@pytest.mark.parametrize(
    ("installed", "mode", "expected"),
    [
        (None, None, "fairness"),
        ("all", None, "all"),
        ("direct", None, "all"),
        ("fairness", None, "fairness"),
        ("all", "core", "fairness"),
    ],
)
@pytest.mark.parametrize("shell", ["ps1", "sh"])
def test_reinstall_keeps_direct_extras_unless_core_is_asked_for(
    tmp_path: Path,
    shell: str,
    installed: str | None,
    mode: str | None,
    expected: str,
) -> None:
    """`uv tool install --force` replaces the environment, so extras must carry."""
    if installed:
        receipt = tmp_path / "tools [1]" / "bias-aperture" / "uv-receipt.toml"
        receipt.parent.mkdir(parents=True)
        receipt.write_text(
            '[tool]\nrequirements = [{ name = "bias-aperture", '
            f'extras = ["{installed}"], url = "https://example.invalid/a.zip" }}]\n',
            encoding="utf-8",
        )
    env = os.environ.copy()
    env.pop("USERPROFILE", None)
    env.pop("BIAS_APERTURE_MODE", None)
    env["HOME"] = str(tmp_path)
    env["MOCK_TOOL_DIR"] = (tmp_path / "tools [1]").as_posix()
    if mode:
        env["BIAS_APERTURE_MODE"] = mode

    if shell == "ps1":
        binary = shutil.which("pwsh") or shutil.which("powershell")
        script = tmp_path / "mock_install.ps1"
        script.write_text(
            """
param([string]$Installer)
function uv {
    $global:LASTEXITCODE = 0
    # Like uv under FORCE_COLOR: coloured unless --color never is passed.
    if ($args[0] -eq 'tool' -and $args[1] -eq 'dir') {
        if ($args -contains 'never') { $env:MOCK_TOOL_DIR }
        else { "$([char]27)[36m$env:MOCK_TOOL_DIR" }
    }
    if ($args[0] -eq 'tool' -and $args[1] -eq 'install') { "mock spec $($args[-1])" }
}
function bias-aperture { $global:LASTEXITCODE = 0 }
& $Installer -Ref refs/heads/main
""",
            encoding="utf-8",
        )
        installer = str(SITE_DIR / "install.ps1")
        command = [binary, "-NoProfile", "-File", str(script), installer]
    else:
        binary = _find_bash()
        # install.sh puts $HOME/.local/bin first on PATH, so stubs there win.
        stubs = tmp_path / ".local" / "bin"
        stubs.mkdir(parents=True)
        uv_stub = (
            "#!/usr/bin/env bash\n"
            # Like uv under FORCE_COLOR: coloured unless --color never is passed.
            '[[ "$*" == *"--color never"* ]] || c="\\033[36m"\n'
            'if [[ "$1 $2" == "tool dir" ]]; then\n'
            '  printf "${c:-}%s" "$MOCK_TOOL_DIR"\n'
            "fi\n"
            'if [[ "$1 $2" == "tool install" ]]; then echo "mock spec ${@: -1}"; fi\n'
        )
        for name, body in (("uv", uv_stub), ("bias-aperture", "#!/bin/sh\n")):
            (stubs / name).write_bytes(body.encode())
            (stubs / name).chmod(0o755)
        script_path = (SITE_DIR / "install.sh").as_posix()
        command = [binary, script_path, "--ref", "refs/heads/main"]
    if not binary:
        pytest.skip(f"No shell available for install.{shell}")

    proc = subprocess.run(
        command, capture_output=True, text=True, env=env, timeout=30, check=False
    )
    assert proc.returncode == 0, proc.stderr
    assert f"mock spec bias_aperture[{expected}] @ " in proc.stdout


def test_windows_installer_rejects_unknown_mode_from_environment(
    tmp_path: Path,
) -> None:
    """A bad env mode must stop, not fall through to a core (stripping) install."""
    pwsh = shutil.which("pwsh") or shutil.which("powershell")
    if not pwsh:
        pytest.skip("PowerShell is unavailable")
    script = tmp_path / "mock_install.ps1"
    script.write_text(
        """
param([string]$Installer)
function uv { $global:LASTEXITCODE = 0; "mock uv $args" }
function bias-aperture { $global:LASTEXITCODE = 0 }
& $Installer -Ref refs/heads/main
""",
        encoding="utf-8",
    )
    env = os.environ.copy()
    env["BIAS_APERTURE_MODE"] = "all"
    proc = subprocess.run(
        [pwsh, "-NoProfile", "-File", str(script), str(SITE_DIR / "install.ps1")],
        capture_output=True,
        text=True,
        env=env,
        timeout=30,
        check=False,
    )
    assert proc.returncode != 0
    assert "Invalid mode" in proc.stderr
    assert "mock uv" not in proc.stdout


@pytest.mark.parametrize("script", ["install.sh", "launch_studio.sh"])
@pytest.mark.parametrize(
    ("flags", "inexact"),
    [([], True), (["--direct"], True), (["--core"], False)],
)
def test_local_scripts_remove_extras_only_for_explicit_core(
    tmp_path: Path, script: str, flags: list[str], inexact: bool
) -> None:
    """Plain `uv sync` removes unselected extras; the launcher must not ask for it."""
    bash_bin = _find_bash()
    if not bash_bin:
        pytest.skip("bash is unavailable")
    # A copy has no .venv, so the launcher always goes through install.sh.
    for name in ("install.sh", "launch_studio.sh"):
        text = (REPO_ROOT / name).read_text(encoding="utf-8")
        (tmp_path / name).write_bytes(text.encode())
    stubs = tmp_path / "stubs"
    stubs.mkdir()
    (stubs / "uv").write_bytes(b'#!/usr/bin/env bash\necho "mock uv $*"\n')
    (stubs / "uv").chmod(0o755)
    env = os.environ.copy()
    env["PATH"] = f"{stubs}{os.pathsep}{env['PATH']}"

    proc = subprocess.run(
        [bash_bin, (tmp_path / script).as_posix(), *flags],
        capture_output=True,
        text=True,
        env=env,
        timeout=30,
        check=False,
    )
    assert proc.returncode == 0, proc.stderr
    sync = next(
        line for line in proc.stdout.splitlines() if line.startswith("mock uv sync")
    )
    assert ("--inexact" in sync) is inexact


def test_remote_bootstrappers_syntax_and_line_endings() -> None:
    """Validate install.ps1 AST (on Windows) and install.sh LF + bash syntax."""
    ps1_path = SITE_DIR / "install.ps1"
    ps1_text = ps1_path.read_text(encoding="utf-8")
    assert "uv tool install" in ps1_text
    assert "bias-aperture --help" in ps1_text
    assert "Could not download branch or tag" in ps1_text
    assert f'$RepoUrl = "{PUBLIC_REPO_URL}"' in ps1_text

    pwsh_bin = shutil.which("powershell") or shutil.which("pwsh")
    if pwsh_bin:
        escaped_path = str(ps1_path).replace("'", "''")
        parser_type = "[System.Management.Automation.Language.Parser]"
        ps_check = (
            "$errs = $null; "
            f"[void]{parser_type}::ParseFile("
            f"'{escaped_path}', [ref]$null, [ref]$errs); "
            "if ($errs -and $errs.Count -gt 0) { "
            "$errs | ForEach-Object { Write-Error $_.Message }; exit 1 }"
        )
        proc = subprocess.run(
            [pwsh_bin, "-NoProfile", "-Command", ps_check],
            capture_output=True,
            text=True,
            check=False,
        )
        assert proc.returncode == 0, f"install.ps1 AST parse failed:\n{proc.stderr}"

    sh_path = SITE_DIR / "install.sh"
    sh_bytes = sh_path.read_bytes()
    assert b"\r\n" not in sh_bytes, "install.sh must use LF line endings"
    sh_text = sh_bytes.decode("utf-8")
    assert "uv tool install" in sh_text
    assert "bias-aperture --help" in sh_text
    assert "| bash" in sh_text
    assert "Could not download branch or tag" in sh_text
    assert f'REPO_URL="{PUBLIC_REPO_URL}"' in sh_text

    bash_bin = _find_bash()
    if bash_bin:
        proc = subprocess.run(
            [bash_bin, "-n", str(sh_path)],
            capture_output=True,
            text=True,
            check=False,
        )
        combined = proc.stdout + proc.stderr
        wsl_unavailable = (
            "Windows Subsystem for Linux has no installed distributions" in combined
            or "CreateProcessCommon:" in combined
        )
        if not wsl_unavailable:
            assert proc.returncode == 0, f"install.sh bash -n failed:\n{combined}"
