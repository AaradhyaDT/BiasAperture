[CmdletBinding(DefaultParameterSetName = 'Sync')]
param(
    [Parameter(ParameterSetName = 'Sync')]
    [string]$m,

    [Parameter(ParameterSetName = 'Sync')]
    [string]$Issue,

    [Parameter(ParameterSetName = 'Sync')]
    [string]$Branch,

    [Parameter(ParameterSetName = 'Sync')]
    [switch]$NoAutoBranch,

    [Parameter(ParameterSetName = 'Sync')]
    [switch]$sync,

    [Parameter(ParameterSetName = 'Sync')]
    [switch]$MirrorOnly,

    [Parameter(ParameterSetName = 'Sync')]
    [switch]$Force,

    [Parameter(ParameterSetName = 'Pull')]
    [switch]$LocalCi,

    [Parameter(ParameterSetName = 'Sync')]
    [switch]$SkipLocalCi,

    [Parameter(ParameterSetName = 'Pull')]
    [switch]$PullOnly
)

$ErrorActionPreference = 'Stop'
$repoRoot = git rev-parse --show-toplevel 2>$null
if (-not $repoRoot) { throw "Not inside a git repository." }
Set-Location $repoRoot

$originRemote = 'origin'
$originUrl = 'https://github.com/fuseai-fellowship/BiasAperture-A-Diagnostic-Framework-for-Demographic-Bias-Auditing-in-Facial-Analysis-Models.git'
$orgRemote = 'org'
$orgUrl = 'https://github.com/Aaradhya-Dev-Tamrakar/BiasAperture.git'
$duoRemote = 'duo'
$duoUrl = 'https://github.com/AaradhyaDT/BiasAperture.git'

# Files that must ONLY be edited on main to avoid perennial merge conflicts.
# sync.ps1 will warn (but not block) if any of these are staged on a feature branch.
$conflictProneFiles = @(
    'docs/CHANGELOG.md',
    'README.md',
    'report/main.pdf'
)

# -- Conflict-prevention helpers -----------------------------------------------

function Test-MergeConflictRisk {
    <#
    .SYNOPSIS
    Warns when conflict-prone shared files are staged on a feature branch.
    These files (CHANGELOG.md, README.md, report/main.pdf) are edited on every
    branch by sync, causing guaranteed merge conflicts at integration time.
    #>
    param([string]$CurrentBranch)
    if ($CurrentBranch -eq 'main') { return }

    $staged = git diff --cached --name-only 2>$null
    $riskyFiles = $staged | Where-Object {
        $f = $_.Replace('\', '/')
        $conflictProneFiles -contains $f
    }

    if ($riskyFiles) {
        Write-Warning (@(
            "MERGE-CONFLICT RISK: The following shared files are staged on branch [$CurrentBranch].",
            "Edits to these files on feature branches cause conflicts when merging to main.",
            "Consider: (a) un-staging them now, or (b) ensuring main is rebased before merging.",
            "Affected: $($riskyFiles -join ', ')"
        ) -join "`n")

        # Specific binary-PDF guard: merging a PDF is always manual.
        if ($riskyFiles -contains 'report/main.pdf') {
            Write-Warning "report/main.pdf is a binary — it CANNOT be auto-merged. Only commit compiled PDFs on main."
        }
    }
}

function Sync-FeatureBranchWithMain {
    <#
    .SYNOPSIS
    Rebases the current feature branch against origin/main so it stays current.
    Skips if already up to date. This prevents long branch drift which is the
    primary cause of merge conflicts at integration time.
    #>
    param([string]$CurrentBranch)
    if ($CurrentBranch -eq 'main') { return }

    # Fetch latest main quietly
    $null = git fetch $originRemote main --quiet 2>$null
    if ($LASTEXITCODE -ne 0) {
        Write-Warning "Could not fetch origin/main for drift check. Skipping auto-rebase."
        return
    }

    $behind = [int](git rev-list --count "$CurrentBranch..refs/remotes/$originRemote/main" 2>$null)
    if ($behind -gt 0) {
        Write-Host "Branch [$CurrentBranch] is $behind commit(s) behind origin/main. Rebasing to prevent drift..."
        git rebase --autostash "refs/remotes/$originRemote/main"
        if ($LASTEXITCODE -ne 0) {
            Write-Warning "Auto-rebase failed. Resolve conflicts manually, then re-run sync.ps1."
            git rebase --abort 2>$null
            throw "Rebase of [$CurrentBranch] against origin/main failed. Aborting sync."
        }
        Write-Host "Rebase complete. Branch [$CurrentBranch] is now up to date with main."
    }
    else {
        Write-Host "Branch [$CurrentBranch] is up to date with origin/main. No rebase needed."
    }
}

function Skip-ChangelogOnFeatureBranch {
    <#
    .SYNOPSIS
    Removes docs/CHANGELOG.md from the staging area when on a feature branch.
    CHANGELOG is append-only on main; letting it accumulate per-branch timestamps
    is the single largest source of merge conflicts in this repo.
    #>
    param([string]$CurrentBranch)
    if ($CurrentBranch -eq 'main') { return }

    $staged = git diff --cached --name-only 2>$null
    if ($staged -contains 'docs/CHANGELOG.md') {
        git restore --staged 'docs/CHANGELOG.md' 2>$null
        git restore 'docs/CHANGELOG.md' 2>$null
        Write-Host "[conflict-guard] Unstaged docs/CHANGELOG.md — CHANGELOG is main-only to prevent merge conflicts."
    }
}

function Initialize-Remotes {
    $remotes = git remote
    if ($remotes -notcontains $originRemote) {
        git remote add $originRemote $originUrl
    }
    else {
        $currentOrigin = git remote get-url $originRemote 2>$null
        if ($currentOrigin -ne $originUrl) {
            git remote set-url $originRemote $originUrl
        }
    }

    # Ensure origin push URL is clean (single upstream target)
    git remote set-url --push $originRemote $originUrl 2>$null

    # Auxiliary mirrors
    if ($remotes -notcontains $orgRemote) {
        git remote add $orgRemote $orgUrl
    }
    else {
        git remote set-url $orgRemote $orgUrl 2>$null
    }

    if ($remotes -notcontains $duoRemote) {
        git remote add $duoRemote $duoUrl
    }
    else {
        git remote set-url $duoRemote $duoUrl 2>$null
    }

    # Clean up redundant fuseai alias if present
    if ($remotes -contains 'fuseai') {
        git remote remove fuseai 2>$null
    }
}

function Push-AllRemotes {
    param([string]$Branch, [switch]$Force)
    Initialize-Remotes

    $compulsoryRemotes = @($originRemote, $duoRemote)
    $refspec = if ($Force) { "+refs/heads/$Branch`:refs/heads/$Branch" } else { "refs/heads/$Branch`:refs/heads/$Branch" }
    $repoPath = (Get-Location).Path

    # -- Stage 1: Push compulsory upstream (origin) sequentially --
    $originPushOutput = & git.exe push $originRemote $refspec 2>&1
    if ($LASTEXITCODE -ne 0) {
        throw "Compulsory remote [$originRemote] failed to push: $($originPushOutput -join ' '). Resolve upstream conflicts before syncing mirrors."
    }
    Write-Host "push [compulsory] [$originRemote]: OK"

    # -- Stage 2: Push auxiliary mirrors (duo, org) concurrently in parallel --
    $auxRemotes = @($duoRemote, $orgRemote)
    $jobs = foreach ($remote in $auxRemotes) {
        Start-Job -ScriptBlock {
            param($r, $spec, $dir)
            Set-Location $dir
            $pOut = & git.exe push $r $spec 2>&1
            [PSCustomObject]@{
                Remote  = $r
                Success = ($LASTEXITCODE -eq 0)
                Output  = ($pOut -join ' ')
            }
        } -ArgumentList $remote, $refspec, $repoPath
    }

    $results = $jobs | Wait-Job | Receive-Job
    $jobs | Remove-Job

    foreach ($res in $results) {
        $isCompulsory = ($compulsoryRemotes -contains $res.Remote)
        $tag = if ($isCompulsory) { '[compulsory]' } else { '[optional]  ' }
        if ($res.Success) {
            Write-Host "push $tag [$($res.Remote)]: OK (concurrent)"
        }
        else {
            if ($isCompulsory) {
                throw "Compulsory remote [$($res.Remote)] failed to push: $($res.Output)"
            }
            else {
                Write-Warning "push $tag [$($res.Remote)] skipped: $($res.Output)"
            }
        }
    }
}

function Sync-AllOriginBranches {
    Initialize-Remotes
    git fetch $originRemote --prune
    if ($LASTEXITCODE -ne 0) {
        throw "Failed to fetch branches from $originRemote."
    }

    $branches = @(git for-each-ref --format='%(refname:strip=3)' "refs/remotes/$originRemote/" | Where-Object { $_ -and $_ -ne 'HEAD' })
    if (-not $branches -or $branches.Count -eq 0) {
        Write-Host "No remote branches found to mirror."
        return
    }

    $refspecs = $branches | ForEach-Object { "+refs/remotes/$originRemote/$_`:refs/heads/$_" }
    $mirrorRemotes = @($duoRemote, $orgRemote)
    $repoPath = (Get-Location).Path

    Write-Host "Concurrent mirror: broadcasting $($branches.Count) branches across ($($mirrorRemotes -join ', '))..."

    $jobs = foreach ($remote in $mirrorRemotes) {
        Start-Job -ScriptBlock {
            param($r, $specs, $dir, $origBranches)
            Set-Location $dir
            $pushOut = & git.exe push $r @specs 2>&1
            $pushOk = ($LASTEXITCODE -eq 0)

            # Single-pass verification of all branch heads
            $remoteShas = @{}
            & git.exe ls-remote --heads $r | ForEach-Object {
                $p = $_ -split "\s+"
                if ($p.Count -ge 2) {
                    $remoteShas[($p[1] -replace '^refs/heads/', '')] = $p[0].Trim()
                }
            }

            $verified = $true
            foreach ($b in $origBranches) {
                $srcSha = (git rev-parse "refs/remotes/origin/$b" 2>$null)
                if ($srcSha) { $srcSha = $srcSha.Trim() }
                if (-not $remoteShas.ContainsKey($b) -or $remoteShas[$b] -ne $srcSha) {
                    $verified = $false
                    break
                }
            }

            [PSCustomObject]@{
                Remote   = $r
                Success  = ($pushOk -and $verified)
                Count    = $origBranches.Count
                Error    = if (-not $pushOk) { ($pushOut -join ' ') } else { $null }
            }
        } -ArgumentList $remote, $refspecs, $repoPath, $branches
    }

    $results = $jobs | Wait-Job | Receive-Job
    $jobs | Remove-Job

    foreach ($res in $results) {
        if ($res.Success) {
            Write-Host "mirror [$($res.Count) branches] -> [$($res.Remote)]: OK (concurrent)"
        }
        else {
            if ($res.Remote -eq $duoRemote) {
                throw "mirror -> [$($res.Remote)] failed: $($res.Error)"
            }
            else {
                Write-Warning "mirror -> [$($res.Remote)] skipped: $($res.Error)"
            }
        }
    }
}

function Get-InferredBranch {
    $statusOutput = git status --porcelain
    if (-not $statusOutput) { return $null }

    $files = $statusOutput -split "`n" | Where-Object { $_ } | ForEach-Object {
        $_.Substring(3).Trim()
    }

    $hasStreamData = $false
    $hasStreamReport = $false
    $hasStreamEngine = $false
    $hasStreamIntegration = $false
    $hasUiUx = $false

    foreach ($f in $files) {
        if ($f -match 'data_ingestion|test_data_ingestion') { $hasStreamData = $true }
        elseif ($f -match 'src/bias_aperture/report/templates/|report\.html\.j2|src/bias_aperture/report/generator\.py') { $hasUiUx = $true }
        elseif ($f -match 'src/bias_aperture/report|test_offline_report') { $hasStreamReport = $true }
        elseif ($f -match 'fairness/|explainability|test_backend_harmonization|test_known_answer') { $hasStreamEngine = $true }
        elseif ($f -match 'pipeline|orchestrator') { $hasStreamIntegration = $true }
    }

    # UI/UX changes (templates + generator's rendering/context-prep logic)
    # are a strict subset of Stream-Report scope but route to their own
    # branch — checked first, independent of the single-stream-match rule
    # below, since a UI/UX-only edit set should never fall through to
    # feat/stream-report just because no other stream also matched.
    if ($hasUiUx -and -not ($hasStreamData -or $hasStreamEngine -or $hasStreamIntegration)) {
        return 'feat/ui-ux-report'
    }

    $matchedStreams = @($hasStreamData, $hasStreamReport, $hasStreamEngine, $hasStreamIntegration) | Where-Object { $_ }
    if ($matchedStreams.Count -eq 1) {
        if ($hasStreamData) { return 'feat/stream-data' }
        if ($hasStreamReport) { return 'feat/stream-report' }
        if ($hasStreamEngine) { return 'feat/wp4-engine' }
        if ($hasStreamIntegration) { return 'feat/wp5-integration' }
    }

    return $null
}

function Switch-ToBranch {
    param([string]$Target)
    $current = git rev-parse --abbrev-ref HEAD
    if ($current -eq $Target) { return }

    Write-Host "Routing changes from [$current] to target work branch: [$Target]..."

    git switch $Target 2>$null
    if ($LASTEXITCODE -ne 0) {
        git checkout -b $Target --track "origin/$Target" 2>$null
        if ($LASTEXITCODE -ne 0) {
            $stashed = $false
            $stashOutput = git stash push -u -m "sync-autobranch" 2>&1
            if ($stashOutput -match 'Saved working directory') { $stashed = $true }

            git switch $Target 2>$null
            if ($LASTEXITCODE -ne 0) {
                git checkout -b $Target --track "origin/$Target" 2>$null
                if ($LASTEXITCODE -ne 0) {
                    git checkout -b $Target 2>$null
                }
            }
            if ($stashed) {
                git stash pop 2>$null
            }
        }
    }
}

function Show-CiProgress {
    param(
        [int]$Step,
        [int]$Total,
        [string]$Label
    )
    $pct = [int](($Step / $Total) * 100)
    $width = 20
    $filled = [int]([Math]::Round(($pct / 100.0) * $width))
    $bar = ('#' * $filled) + ('.' * ($width - $filled))
    Write-Host ("[{0}] {1,3}% [{2}/{3}] {4}" -f $bar, $pct, $Step, $Total, $Label)
    Write-Progress -Activity "BiasAperture Local CI" -Status "[$Step/$Total] $Label" -PercentComplete $pct
}

function Test-GitHubCiFallback {
    <#
    .SYNOPSIS
    Returns $true if GitHub Actions CI is disabled or blocked by org spending limit
    (auto-disabling workflows if a spending-limit failure is detected).
    #>
    if (-not (Get-Command gh -ErrorAction SilentlyContinue)) { return $false }

    $wfRaw = gh workflow list --all --json path,state 2>$null
    if ($LASTEXITCODE -ne 0 -or -not $wfRaw) { return $false }

    try {
        $workflows = $wfRaw | ConvertFrom-Json
    }
    catch {
        return $false
    }

    $ciWf = $workflows | Where-Object { $_.path -eq '.github/workflows/ci.yml' } | Select-Object -First 1
    if ($ciWf -and $ciWf.state -ne 'active') {
        Write-Host "GitHub Actions CI is [$($ciWf.state)] -- falling back to Local CI..."
        return $true
    }

    $runRaw = gh run list --workflow ci.yml --limit 1 --json databaseId,conclusion 2>$null
    if ($LASTEXITCODE -eq 0 -and $runRaw) {
        try {
            $latestRun = ($runRaw | ConvertFrom-Json) | Select-Object -First 1
            if ($latestRun -and $latestRun.conclusion -eq 'failure') {
                $viewText = (gh run view $latestRun.databaseId 2>$null) -join "`n"
                if ($viewText -match 'spending limit|payments have failed') {
                    Write-Warning "GitHub Actions org spending limit reached. Disabling GitHub workflows and falling back to Local CI..."
                    foreach ($wfName in @('ci.yml', 'pr-title.yml', 'audit-trail-linker.yml', 'sync-drive.yml')) {
                        $null = gh workflow disable $wfName 2>$null
                    }
                    return $true
                }
            }
        }
        catch {
            return $false
        }
    }

    return $false
}

function Invoke-LocalCiSuite {
    <#
    .SYNOPSIS
    Runs verbose local CI checks with live progress bars and returns a commit summary.
    #>
    Write-Host "============================================================"
    Write-Host "  BiasAperture Local CI Fallback (Verbose)"
    Write-Host "============================================================"

    Show-CiProgress -Step 1 -Total 4 -Label "Ruff format check (src/)"
    $t0 = Get-Date
    uv run --extra dev ruff format --check --diff src/
    $fmtPass = ($LASTEXITCODE -eq 0)
    Write-Host ("  -> ruff-format: {0} ({1:N1}s)" -f ($(if ($fmtPass) { 'PASS' } else { 'FAIL' }), ((Get-Date) - $t0).TotalSeconds))

    Show-CiProgress -Step 2 -Total 4 -Label "Ruff lint check (src/)"
    $t0 = Get-Date
    uv run --extra dev ruff check src/
    $lintPass = ($LASTEXITCODE -eq 0)
    Write-Host ("  -> ruff-lint: {0} ({1:N1}s)" -f ($(if ($lintPass) { 'PASS' } else { 'FAIL' }), ((Get-Date) - $t0).TotalSeconds))

    Show-CiProgress -Step 3 -Total 4 -Label "Deterministic verification (scripts/verify.py)"
    $t0 = Get-Date
    $verifyLines = @()
    uv run --extra dev python scripts/verify.py | Tee-Object -Variable verifyLines
    $verifyPass = ($LASTEXITCODE -eq 0)
    $verifyOut = $verifyLines -join "`n"
    $verifyTag = if ($verifyOut -match 'Passed:\s*(\d+)\s+Errors:\s*(\d+)') {
        "$($Matches[1]) passed, $($Matches[2]) errors"
    }
    elseif ($verifyPass) { 'PASS' } else { 'FAIL' }
    Write-Host ("  -> verify: {0} ({1:N1}s)" -f $verifyTag, ((Get-Date) - $t0).TotalSeconds)

    Show-CiProgress -Step 4 -Total 4 -Label "Full pytest suite (-v --tb=short)"
    $t0 = Get-Date
    $junitPath = Join-Path ([System.IO.Path]::GetTempPath()) ("bias_aperture_ci_" + [guid]::NewGuid().ToString('N') + ".xml")
    $pytestPass = $false
    $pytestTag = 'FAIL'
    $failedNames = @()
    try {
        uv run --extra dev pytest -v --tb=short "--junitxml=$junitPath"
        $pytestPass = ($LASTEXITCODE -eq 0)
        if (Test-Path $junitPath) {
            [xml]$xml = Get-Content $junitPath
            $suites = $xml.testsuites.testsuite
            if (-not $suites) { $suites = @($xml.testsuite) }
            $total = 0; $fails = 0; $errs = 0; $skips = 0
            foreach ($s in $suites) {
                $total += [int]$s.tests
                $fails += [int]$s.failures
                $errs += [int]$s.errors
                $skips += [int]$s.skipped
                foreach ($tc in $s.testcase) {
                    if ($tc.failure -or $tc.error) {
                        $failedNames += $tc.name
                    }
                }
            }
            $passed = [Math]::Max(0, $total - $fails - $errs - $skips)
            $failedTotal = $fails + $errs
            $pytestTag = "$passed passed, $failedTotal failed, $skips skipped"
            if ($failedNames.Count -gt 0) {
                $preview = ($failedNames | Select-Object -First 5) -join ', '
                if ($failedNames.Count -gt 5) { $preview += ", +$($failedNames.Count - 5) more" }
                $pytestTag += " [$preview]"
            }
        }
        elseif ($pytestPass) {
            $pytestTag = 'PASS'
        }
        Write-Host ("  -> pytest: {0} ({1:N1}s)" -f $pytestTag, ((Get-Date) - $t0).TotalSeconds)
    }
    finally {
        if (Test-Path $junitPath) { Remove-Item $junitPath -Force -ErrorAction SilentlyContinue }
        Write-Progress -Activity "BiasAperture Local CI" -Completed
    }

    $allPass = $fmtPass -and $lintPass -and $verifyPass -and $pytestPass
    $overall = if ($allPass) { 'PASS' } else { 'FAIL' }
    $fmtTag = if ($fmtPass) { 'PASS' } else { 'FAIL' }
    $lintTag = if ($lintPass) { 'PASS' } else { 'FAIL' }

    $summary = "Local-CI: $overall | ruff-format=$fmtTag | ruff-lint=$lintTag | verify=$verifyTag | pytest=$pytestTag"
    Write-Host "============================================================"
    Write-Host "  $summary"
    Write-Host "============================================================"

    return @{
        Passed  = $allPass
        Summary = $summary
    }
}
function Get-ConventionalCommitMessage {
    $staged = git diff --cached --name-only
    if (-not $staged) { return $null }

    $files = $staged -split "`n" | Where-Object { $_ }
    $scope = ($files | ForEach-Object { ($_ -split '/')[0] } | Select-Object -Unique)
    $scopeStr = if ($scope.Count -eq 1) { $scope[0] } else { 'repo' }

    $type = 'chore'
    if ($files -match '\.tex$|references\.bib$|\.cls$') { $type = 'docs' }
    if ($files | Where-Object { $_ -match '^docs/' }) { $type = 'docs' }
    if ($files -match '\.ps1$') { $type = 'chore' }
    if ($files | Where-Object { $_ -match '^src/bias_aperture/data_ingestion' }) { $type = 'feat'; $scopeStr = 'data' }
    if ($files | Where-Object { $_ -match '^src/bias_aperture/report' }) { $type = 'feat'; $scopeStr = 'report' }
    if ($files | Where-Object { $_ -match '^src/bias_aperture/fairness|^src/bias_aperture/explainability' }) { $type = 'feat'; $scopeStr = 'engine' }

    $summary = if ($files.Count -eq 1) {
        Split-Path $files[0] -Leaf
    }
    else {
        "$($files.Count) files"
    }

    return "$type($scopeStr): update $summary"
}

Initialize-Remotes

if ($PSCmdlet.ParameterSetName -eq 'Pull') {
    $branch = git rev-parse --abbrev-ref HEAD
    git pull --autostash $originRemote $branch
    exit $LASTEXITCODE
}

if ($sync -or $MirrorOnly) {
    Sync-AllOriginBranches
    exit $LASTEXITCODE
}

# Auto-detect or switch to specified branch before staging & committing
$currentBranch = git rev-parse --abbrev-ref HEAD
$targetBranch = if ($Branch) { $Branch } elseif (-not $NoAutoBranch -and ($currentBranch -eq 'main')) { Get-InferredBranch } else { $null }

if ($targetBranch -and ($targetBranch -ne $currentBranch)) {
    Switch-ToBranch -Target $targetBranch
}

# Re-read current branch after any potential switch
$currentBranch = git rev-parse --abbrev-ref HEAD

# -- Conflict-prevention: rebase feature branch against main before staging --
# This keeps feature branches current and prevents drift-induced merge conflicts.
Sync-FeatureBranchWithMain -CurrentBranch $currentBranch

git add -A

# -- Conflict-prevention: drop CHANGELOG from staging on feature branches --
# CHANGELOG timestamps are main-only; per-branch timestamps cause conflicts.
Skip-ChangelogOnFeatureBranch -CurrentBranch $currentBranch

# -- Conflict-prevention: warn about risky shared files staged on feature branches --
Test-MergeConflictRisk -CurrentBranch $currentBranch

$staged = git diff --cached --name-only
if ($staged) {
    if (-not $m) {
        $m = Get-ConventionalCommitMessage
        if (-not $m) { $m = "chore(repo): sync" }
    }

    if ($Issue) {
        $cleanIssue = $Issue.TrimStart('#')
        if ($m -notmatch "#$cleanIssue\b") {
            $m = "$m (#$cleanIssue)"
        }
    }

    $ciBody = $null
    if (-not $SkipLocalCi -and ($LocalCi -or (Test-GitHubCiFallback))) {
        $ciResult = Invoke-LocalCiSuite
        $ciBody = $ciResult.Summary
        if (-not $ciResult.Passed -and -not $Force) {
            throw "Local CI failed ($ciBody). Fix failures or pass -Force to commit with failure details."
        }
    }

    if ($ciBody) {
        git commit -m "$m" -m "$ciBody"
    }
    else {
        git commit -m "$m"
    }
}
else {
    Write-Host "No unstaged changes to commit. Syncing remotes..."
}

$branch = git rev-parse --abbrev-ref HEAD
$remoteRefExists = git ls-remote --heads $originRemote $branch
if ($remoteRefExists -and -not $Force) {
    & git.exe pull --autostash --rebase $originRemote $branch
    if ($LASTEXITCODE -ne 0) {
        throw "Failed to pull and rebase [$branch] from [$originRemote]. Resolve the pull conflict or remote error before pushing."
    }
}
Push-AllRemotes -Branch $branch -Force:$Force
Sync-AllOriginBranches