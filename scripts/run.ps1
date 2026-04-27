param(
    [Parameter(Mandatory = $true)]
    [string]$Company,

    [switch]$Scan,

    [Parameter(ValueFromRemainingArguments = $true)]
    [string[]]$ExtraArgs
)

$projectRoot = Split-Path -Parent $PSScriptRoot
$argsList = @("$projectRoot\requests-reclameAqui.py", "--company", $Company)

if ($Scan) {
    $argsList += "--scan"
}

if ($ExtraArgs) {
    $argsList += $ExtraArgs
}

python @argsList
