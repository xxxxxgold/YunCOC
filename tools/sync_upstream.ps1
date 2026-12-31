#!/usr/bin/env pwsh
<#
.SYNOPSIS
    一键同步上游 BilinP/COCFARM 更新到 YunCOC（One-click upstream sync for YunCOC）.
.DESCRIPTION
    默认流程：拉取 upstream/main -> 镜像更新 upstream-main -> 合并到实验支线 dev。
    验证通过后可加 -PromoteMain [-Push] 将 dev 合并进稳定主线 main 并推送到 GitHub。
.EXAMPLE
    pwsh -File tools/sync_upstream.ps1 -CheckOnly
    pwsh -File tools/sync_upstream.ps1
    pwsh -File tools/sync_upstream.ps1 -PromoteMain -Push
#>
[CmdletBinding()]
param(
    [switch]$CheckOnly,
    [switch]$PromoteMain,
    [switch]$Push,
    [string]$UpstreamRemote = "upstream",
    [string]$UpstreamBranch = "main",
    [string]$DevBranch = "dev",
    [string]$MainBranch = "main"
)

Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"

function Invoke-Git {
    param([Parameter(Mandatory)][string[]]$Args)
    & git @Args
    if ($LASTEXITCODE -ne 0) {
        throw "git $($Args -join ' ') failed with exit code $LASTEXITCODE"
    }
}

$repoRoot = (& git rev-parse --show-toplevel 2>$null)
if ($LASTEXITCODE -ne 0 -or -not $repoRoot) {
    throw "当前目录不是有效的 Git 仓库 / Not inside a Git repository."
}
Set-Location $repoRoot

# 1. 确保工作区干净，避免合并污染未提交改动
$dirty = (& git status --porcelain)
if ($dirty) {
    Write-Host "[ERROR] 工作区有未提交改动，请先 git commit 或 git stash 后再同步。" -ForegroundColor Red
    Write-Host $dirty
    exit 1
}

# 2. 确认上游远程存在并锁定只读保护
$upstreamUrl = (& git remote get-url $UpstreamRemote 2>$null)
if ($LASTEXITCODE -ne 0 -or -not $upstreamUrl) {
    Write-Host "[INFO] 未检测到 $UpstreamRemote 远程，自动添加 BilinP/COCFARM..." -ForegroundColor Yellow
    Invoke-Git @("remote", "add", $UpstreamRemote, "https://github.com/BilinP/COCFARM.git")
    Invoke-Git @("remote", "set-url", "--push", $UpstreamRemote, "no_push")
}

Write-Host "==> 正在拉取上游更新 ($UpstreamRemote/$UpstreamBranch)..." -ForegroundColor Cyan
Invoke-Git @("fetch", $UpstreamRemote, "--prune")

# 静默快进本地 upstream-main 镜像分支（若存在且当前未检出）
$currentBranch = (& git branch --show-current).Trim()
$hasMirror = $(& git show-ref --verify --quiet "refs/heads/upstream-main"; $LASTEXITCODE -eq 0)
if ($hasMirror -and $currentBranch -ne "upstream-main") {
    & git fetch $UpstreamRemote "${UpstreamBranch}:upstream-main" 2>$null | Out-Null
}

$upstreamRef = "$UpstreamRemote/$UpstreamBranch"
$incoming = @(& git log --oneline "${DevBranch}..${upstreamRef}")

if ($incoming.Count -eq 0) {
    Write-Host "[OK] 实验支线 '$DevBranch' 已包含上游 $upstreamRef 的全部最新提交，无需合并。" -ForegroundColor Green
} else {
    Write-Host "[INFO] 发现上游新增 $($incoming.Count) 条提交：" -ForegroundColor Yellow
    $incoming | ForEach-Object { Write-Host "  $_" }
}

if ($CheckOnly) {
    exit 0
}

# 3. 合入实验支线 dev
if ($incoming.Count -gt 0) {
    Write-Host "`n==> 切换到实验支线 '$DevBranch' 并合并 $upstreamRef..." -ForegroundColor Cyan
    Invoke-Git @("checkout", $DevBranch)

    & git merge --no-edit $upstreamRef -m "merge(upstream): 合并上游 BilinP/COCFARM 更新至 $DevBranch / Merge $upstreamRef into $DevBranch"
    if ($LASTEXITCODE -ne 0) {
        $conflicts = @(& git diff --name-only --diff-filter=U)
        Write-Host "`n[CONFLICT] 合并存在冲突，需要手动处理以下文件：" -ForegroundColor Red
        $conflicts | ForEach-Object { Write-Host "  - $_" -ForegroundColor Yellow }
        Write-Host "`n处理完毕后依次执行：" -ForegroundColor Cyan
        Write-Host "  git add <已解决文件>"
        Write-Host "  git commit"
        Write-Host "  pwsh -File tools/sync_upstream.ps1 -PromoteMain -Push"
        exit 2
    }
    Write-Host "[OK] 已成功将上游更新合并到 '$DevBranch'。" -ForegroundColor Green
}

# 4. 可选：将验证后的 dev 晋升至稳定主线 main
if ($PromoteMain) {
    $ahead = @(& git log --oneline "${MainBranch}..${DevBranch}")
    if ($ahead.Count -eq 0) {
        Write-Host "[OK] 稳定主线 '$MainBranch' 已与 '$DevBranch' 同步。" -ForegroundColor Green
    } else {
        Write-Host "`n==> 将 '$DevBranch' ($($ahead.Count) 条提交) 合并到稳定主线 '$MainBranch'..." -ForegroundColor Cyan
        Invoke-Git @("checkout", $MainBranch)
        Invoke-Git @("merge", "--no-ff", $DevBranch, "-m", "merge: 同步实验支线至稳定主线 / Promote verified $DevBranch changes to $MainBranch")
        Write-Host "[OK] 稳定主线 '$MainBranch' 已更新。" -ForegroundColor Green
    }
}

# 5. 可选：推送到 origin
if ($Push) {
    Write-Host "`n==> 正在推送到 origin..." -ForegroundColor Cyan
    if ($PromoteMain) {
        Invoke-Git @("push", "origin", $MainBranch, $DevBranch)
    } else {
        Invoke-Git @("push", "origin", $DevBranch)
    }
    Write-Host "[OK] 推送完成。" -ForegroundColor Green
} elseif ($incoming.Count -gt 0 -or $PromoteMain) {
    Write-Host "`n[NEXT] 请先运行测试确认无回归，再执行以下任一命令：" -ForegroundColor Cyan
    Write-Host "  仅推送实验支线：git push origin $DevBranch"
    Write-Host "  晋升主线并推送：pwsh -File tools/sync_upstream.ps1 -PromoteMain -Push"
}
