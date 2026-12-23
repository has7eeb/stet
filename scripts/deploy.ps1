<#
Puts Stet on Google Cloud Run, for its owner only. Without -Go it prints the commands and changes nothing.

    ./scripts/deploy.ps1 -Project <project id>
    ./scripts/deploy.ps1 -Project <project id> -Go

Before the first run, the owner has signed in with `gcloud auth login`, set a spend cap, and added the secrets that
docs/hosting.md names. This script never sees a secret. It only gives the server the right to read them.
#>
param(
  [Parameter(Mandatory)][ValidatePattern('^[a-z][a-z0-9-]{4,28}[a-z0-9]$')][string]$Project,
  [string]$Region = 'europe-west1',
  [switch]$WithModel,
  [switch]$Go
)
$ErrorActionPreference = 'Stop'

function Invoke-Step([string]$What, [string[]]$Command) {
  Write-Host "`n# $What`n$($Command -join ' ')"
  if (-not $Go) { return }
  & $Command[0] $Command[1..($Command.Length - 1)]
  if ($LASTEXITCODE) { throw "Stopped: $What did not work. Nothing after it was done." }
}

$tag = git rev-parse --short HEAD
if ($Go -and (git status --porcelain)) { throw 'Commit your changes first. The image is named after the commit.' }
$image = "$Region-docker.pkg.dev/$Project/stet/stet:$tag"
$runner = "stet-run@$Project.iam.gserviceaccount.com"
$secrets = [ordered]@{ STET_APP_URL = 'stet-app-url'; STET_VISITOR_SECRET = 'stet-visitor-secret' }
# Without this key the server starts too. It then shows passages and writes no answers, so nothing can be spent.
if ($WithModel) { $secrets.STET_ANTHROPIC_KEY = 'stet-anthropic-key' }
# Written answers are checked by the open model too. It is part of the image only then.
$check = if ($WithModel) { 'yes', 'local' } else { 'no', 'off' }

Invoke-Step 'Turn on the three services' @('gcloud', 'services', 'enable', 'run.googleapis.com', 'artifactregistry.googleapis.com', 'secretmanager.googleapis.com', "--project=$Project")
$there = $Go -and (gcloud artifacts repositories list "--project=$Project" "--location=$Region" '--format=value(name)' | Select-String '/stet$')
if (-not $there) {
  Invoke-Step 'Make a place for the image' @('gcloud', 'artifacts', 'repositories', 'create', 'stet', '--repository-format=docker', "--location=$Region", "--project=$Project")
}
Invoke-Step 'Keep only the newest image. With the checking model it takes 0.85 GB, and 0.5 GB is free' @('gcloud', 'artifacts', 'repositories', 'set-cleanup-policies', 'stet', '--policy=scripts/keep-newest-image.json', '--no-dry-run', "--location=$Region", "--project=$Project")
$there = $Go -and (gcloud iam service-accounts list "--project=$Project" '--format=value(email)' | Select-String $runner -SimpleMatch)
if (-not $there) {
  Invoke-Step 'Make an account for the server, with no rights' @('gcloud', 'iam', 'service-accounts', 'create', 'stet-run', "--project=$Project")
}
foreach ($name in $secrets.Values) {
  Invoke-Step "Let the server read $name and nothing else" @('gcloud', 'secrets', 'add-iam-policy-binding', $name, "--member=serviceAccount:$runner", '--role=roles/secretmanager.secretAccessor', "--project=$Project", '--format=none')
}
Invoke-Step 'Build the image' @('docker', 'build', '--platform=linux/amd64', "--build-arg=LOCAL_CHECK=$($check[0])", '-t', $image, '.')
Invoke-Step 'Let Docker sign in through gcloud' @('gcloud', 'auth', 'configure-docker', "$Region-docker.pkg.dev", '--quiet')
Invoke-Step 'Send the image' @('docker', 'push', $image)
$pairs = ($secrets.GetEnumerator() | ForEach-Object { "$($_.Key)=$($_.Value):latest" }) -join ','
Invoke-Step 'Start the server, closed to the public' @('gcloud', 'run', 'deploy', 'stet', "--image=$image", "--region=$Region", "--project=$Project", "--service-account=$runner", '--no-allow-unauthenticated', '--cpu=1', '--memory=2Gi', '--min-instances=0', '--max=1', '--concurrency=4', '--timeout=60', '--cpu-throttling', "--set-env-vars=STET_PROXIES=1,STET_SECOND_CHECK=$($check[1])", "--set-secrets=$pairs", '--quiet')

if (-not $Go) { Write-Host "`nNothing was changed. Add -Go to do it."; return }
$who = gcloud run services get-iam-policy stet "--region=$Region" "--project=$Project" --format=json
if ($who -match 'allUsers|allAuthenticatedUsers') { throw 'The page is open to the public. Remove that right in Cloud Run now.' }
$url = gcloud run services describe stet "--region=$Region" "--project=$Project" '--format=value(status.url)'
$reply = Invoke-WebRequest $url -SkipHttpErrorCheck -MaximumRedirection 0
if ($reply.StatusCode -ne 403) { throw "A visitor without a sign-in got $($reply.StatusCode) and not 403. Check the rights now." }
Write-Host "`nReady and private. Open it with: gcloud run services proxy stet --region=$Region --project=$Project"
