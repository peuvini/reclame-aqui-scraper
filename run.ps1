param(
    [Parameter(Mandatory = $true)]
    [string]$Company,

    [switch]$Scan,

    [Parameter(ValueFromRemainingArguments = $true)]
    [string[]]$ExtraArgs
)

$argsList = @("-Company", $Company)

if ($Scan) {
    $argsList += "-Scan"
}

if ($ExtraArgs) {
    $argsList += $ExtraArgs
}

& "$PSScriptRoot\scripts\run.ps1" @argsList
