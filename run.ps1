param(
    [Parameter(Mandatory = $true)]
    [string]$Company,

    [switch]$Scan,

    [Parameter(ValueFromRemainingArguments = $true)]
    [string[]]$ExtraArgs
)

if ($ExtraArgs) {
    & "$PSScriptRoot\scripts\run.ps1" -Company $Company -Scan:$Scan @ExtraArgs
} else {
    & "$PSScriptRoot\scripts\run.ps1" -Company $Company -Scan:$Scan
}
