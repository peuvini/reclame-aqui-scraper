param(
    [Parameter(Mandatory = $true)]
    [string]$Company,

    [switch]$Scan,

    [Parameter(ValueFromRemainingArguments = $true)]
    [string[]]$ExtraArgs
)

$argsList = @(".\requests-reclameAqui.py", "--company", $Company)

if ($Scan) {
    $argsList += "--scan"
}

if ($ExtraArgs) {
    $argsList += $ExtraArgs
}

python @argsList
