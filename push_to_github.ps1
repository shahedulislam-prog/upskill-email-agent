param(
    [string]$RepoUrl = "https://github.com/shahedulislam-prog/upskill-email-agent.git"
)
$ErrorActionPreference = "Stop"
$SrcDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$WorkDir = Join-Path $env:TEMP ("upskill-push-" + [guid]::NewGuid().ToString("N"))

git clone $RepoUrl $WorkDir
Set-Location $WorkDir

if (Test-Path "templates\templates") { git rm -rf "templates\templates" }
if (Test-Path "leads.csv") { git rm -f "leads.csv" }

robocopy $SrcDir $WorkDir /E /XD .git /XF email_state.db | Out-Null
git add -A
git status --short
git commit -m "feat(v3.0): modular email agent, EML Vercel studio, MJML pipeline, and lead hygiene"
git push origin main
Write-Host "Successfully pushed v3.0 monorepo to $RepoUrl"
