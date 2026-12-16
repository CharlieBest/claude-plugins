<#
.SYNOPSIS
  Create a Microsoft 365 user with licence and groups. Template - review every value before running.
.EXAMPLE
  ./New-Starter.ps1 -FirstName Asha -LastName Patel -Domain contoso.co.uk -JobTitle "Bar Manager" `
    -Department "Manchester" -ManagerUpn tom.hughes@contoso.co.uk -SkuPartNumber O365_BUSINESS_PREMIUM `
    -Groups "All Staff","Manchester Venue" -DryRun
.NOTES
  SKU part numbers: O365_BUSINESS_ESSENTIALS = Business Basic, O365_BUSINESS_PREMIUM = Business Standard,
  SPB = Business Premium. Confirm with Get-MgSubscribedSku in the client's tenant.
#>
param(
  [Parameter(Mandatory)] [string] $FirstName,
  [Parameter(Mandatory)] [string] $LastName,
  [Parameter(Mandatory)] [string] $Domain,
  [string] $JobTitle,
  [string] $Department,
  [string] $ManagerUpn,
  [Parameter(Mandatory)] [string] $SkuPartNumber,
  [string[]] $Groups = @(),
  [string] $UsageLocation = "GB",
  [string] $UpnFormat = "{first}.{last}",
  [switch] $DryRun
)
$ErrorActionPreference = "Stop"
function Step($msg) { Write-Host "→ $msg" -ForegroundColor Cyan }

$alias = $UpnFormat.Replace("{first}", $FirstName).Replace("{last}", $LastName).Replace("{f}", $FirstName.Substring(0,1)).ToLower() -replace "[^a-z0-9.\-]", ""
$upn = "$alias@$Domain"

Step "Connecting to Microsoft Graph (sign in with the admin account for THIS client's tenant)"
Connect-MgGraph -Scopes "User.ReadWrite.All","Group.ReadWrite.All","Directory.ReadWrite.All" -NoWelcome
$ctx = Get-MgContext
Write-Host "   Tenant: $($ctx.TenantId)  Account: $($ctx.Account)" -ForegroundColor Yellow
if (-not $DryRun) { if ((Read-Host "Correct tenant? (yes/no)") -ne "yes") { throw "Aborted" } }

if (Get-MgUser -Filter "userPrincipalName eq '$upn'" -ErrorAction SilentlyContinue) { throw "$upn already exists" }

$sku = Get-MgSubscribedSku | Where-Object SkuPartNumber -eq $SkuPartNumber
if (-not $sku) { throw "SKU $SkuPartNumber not found in tenant" }
$free = $sku.PrepaidUnits.Enabled - $sku.ConsumedUnits
Step "Licence $SkuPartNumber: $free spare"
if ($free -lt 1) { throw "No spare $SkuPartNumber licences - buy one first" }

# Random temporary password; user must change it at first sign-in. Send it via your secure channel, not the ticket.
$tempPassword = -join ((48..57) + (65..90) + (97..122) + (33,35,36,37,64) | Get-Random -Count 16 | ForEach-Object {[char]$_})

Step "Create user $upn"
if (-not $DryRun) {
  $user = New-MgUser -DisplayName "$FirstName $LastName" -GivenName $FirstName -Surname $LastName `
    -UserPrincipalName $upn -MailNickname $alias -AccountEnabled `
    -JobTitle $JobTitle -Department $Department -UsageLocation $UsageLocation `
    -PasswordProfile @{ Password = $tempPassword; ForceChangePasswordNextSignIn = $true }
} else { $user = [pscustomobject]@{ Id = "<new-user-id>" } }

if ($ManagerUpn) {
  Step "Set manager $ManagerUpn"
  if (-not $DryRun) {
    $mgr = Get-MgUser -UserId $ManagerUpn
    Set-MgUserManagerByRef -UserId $user.Id -BodyParameter @{ "@odata.id" = "https://graph.microsoft.com/v1.0/users/$($mgr.Id)" }
  }
}

Step "Assign licence $SkuPartNumber"
if (-not $DryRun) { Set-MgUserLicense -UserId $user.Id -AddLicenses @(@{ SkuId = $sku.SkuId }) -RemoveLicenses @() | Out-Null }

foreach ($g in $Groups) {
  $grp = Get-MgGroup -Filter "displayName eq '$g'"
  if (-not $grp) { Write-Warning "Group '$g' not found - skipped"; continue }
  Step "Add to group $g"
  if (-not $DryRun) { New-MgGroupMember -GroupId $grp.Id -DirectoryObjectId $user.Id }
}

Write-Host "`nDone: $upn" -ForegroundColor Green
if (-not $DryRun) { Write-Host "Temporary password (send securely, then clear your screen): $tempPassword" -ForegroundColor Yellow }
Write-Host "Next: MFA registration at first sign-in, device enrolment, shared mailbox permissions (Exchange Online), signature."
