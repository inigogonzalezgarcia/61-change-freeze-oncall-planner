<#
.SYNOPSIS
    Reads the changes planned around the freeze from ServiceNow and writes changes.csv.
.DESCRIPTION
    Read-only: one GET to the Table API (change_request) for the changes whose planned start falls between -From and -To,
    with their number, short description, business service, planned start, approval and state, and the field your instance
    uses to mark a freeze exception (-ExceptionField; leave it empty if you keep exceptions somewhere else and fill the
    column by hand). Changes nothing in ServiceNow. The account needs read access to change_request.
    Writes changes.csv for `python -m freezeplan review`. services.csv, people.csv, leave.csv and rota.csv usually come from
    the service catalogue, the team list, HR and the rota spreadsheet: see docs/data-format.md.
.EXAMPLE
    .\Export-FreezeChanges.ps1 -Instance contoso.service-now.com -From 2026-12-01 -To 2027-01-31 -OutputFolder .\data
.EXAMPLE
    .\Export-FreezeChanges.ps1 -Instance contoso.service-now.com -From 2026-12-01 -To 2027-01-31 -ExceptionField u_freeze_exception
#>
[CmdletBinding()]
param(
    [Parameter(Mandatory)] [string] $Instance,
    [Parameter(Mandatory)] [datetime] $From,
    [Parameter(Mandatory)] [datetime] $To,
    [string] $ExceptionField = '',
    [string] $OutputFolder = '.',
    [pscredential] $Credential = (Get-Credential -Message "ServiceNow account with read access to change_request")
)
$ErrorActionPreference = 'Stop'
$fields = @('number', 'short_description', 'business_service', 'start_date', 'approval', 'state', 'risk')
if ($ExceptionField) { $fields += $ExceptionField }
$query = "start_date>=javascript:gs.dateGenerate('$($From.ToString('yyyy-MM-dd'))','00:00:00')" +
         "^start_date<=javascript:gs.dateGenerate('$($To.ToString('yyyy-MM-dd'))','23:59:59')^ORDERBYstart_date"
$uri = "https://$Instance/api/now/table/change_request?sysparm_query=$([uri]::EscapeDataString($query))" +
       "&sysparm_fields=$($fields -join ',')&sysparm_display_value=true&sysparm_exclude_reference_link=true&sysparm_limit=10000"
$result = (Invoke-RestMethod -Method Get -Uri $uri -Credential $Credential -Headers @{ Accept = 'application/json' }).result

$rows = foreach ($c in $result) {
    # approval says whether CAB approved it; a cancelled or closed state wins over it
    $status = if ($c.state -match 'Cancel|Closed|Review') { $c.state } elseif ($c.approval -match 'Approved') { 'Approved' } else { $c.approval }
    [pscustomobject]@{
        Change    = $c.number
        Title     = $c.short_description
        Service   = $c.business_service
        Planned   = $c.start_date
        Status    = $status
        Exception = $(if ($ExceptionField -and $c.$ExceptionField -match '^(true|yes|1)$') { 'yes' } else { '' })
        Risk      = $c.risk
    }
}
New-Item -ItemType Directory -Force -Path $OutputFolder | Out-Null
$out = Join-Path $OutputFolder 'changes.csv'
$rows | Export-Csv -Path $out -NoTypeInformation -Encoding UTF8
Write-Host "$(@($rows).Count) changes between $($From.ToString('yyyy-MM-dd')) and $($To.ToString('yyyy-MM-dd')) written to $out"
Write-Host "Planned start is in the account's time zone (display values): keep freeze_start and freeze_end in settings.json in the same one."
