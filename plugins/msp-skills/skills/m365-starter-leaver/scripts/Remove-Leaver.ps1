<#
.SYNOPSIS
  Offboard a Microsoft 365 user safely, in the right order. Template - review before running.
.EXAMPLE
  ./Remove-Leaver.ps1 -Upn asha.patel@contoso.co.uk -ManagerUpn tom.hughes@contoso.co.uk `
    -AutoReply "Asha has left the company. Please contact Tom Hughes (tom.hughes@contoso.co.uk)." -DryRun
#>
param(
  [Parameter(Mandatory)] [string] $Upn,
  [Parameter(Mandatory)] [string] $ManagerUpn,
  [string] $AutoReply,
  [string] $ForwardTo,
  [switch] $KeepGroups,
  [switch] $DryRun
)
$ErrorActionPreference = "Stop"
function Step($msg) { Write-Host "→ $msg" -ForegroundColor Cyan }
function Run([scriptblock]$b) { if (-not $DryRun) { & $b } }

Connect-MgGraph -Scopes "User.ReadWrite.All","Group.ReadWrite.All","Directory.ReadWrite.All" -NoWelcome
Write-Host "Tenant: $((Get-MgContext).TenantId)" -ForegroundColor Yellow
if (-not $DryRun) { if ((Read-Host "Offboard $Upn in this tenant? (yes/no)") -ne "yes") { throw "Aborted" } }
$user = Get-MgUser -UserId $Upn -Property Id,DisplayName,AssignedLicenses

# 1. Cut access first
Step "Block sign-in";        Run { Update-MgUser -UserId $user.Id -AccountEnabled:$false }
Step "Revoke all sessions";  Run { Revoke-MgUserSignInSession -UserId $user.Id | Out-Null }

# 2. Mailbox -> shared, manager access, auto-reply/forward
Connect-ExchangeOnline -ShowBanner:$false
Step "Convert mailbox to shared";            Run { Set-Mailbox -Identity $Upn -Type Shared }
Step "Grant $ManagerUpn Full Access";        Run { Add-MailboxPermission -Identity $Upn -User $ManagerUpn -AccessRights FullAccess -AutoMapping $true | Out-Null }
if ($AutoReply) {
  Step "Auto-reply on";                      Run { Set-MailboxAutoReplyConfiguration -Identity $Upn -AutoReplyState Enabled -InternalMessage $AutoReply -ExternalMessage $AutoReply }
}
if ($ForwardTo) {
  Step "Forward to $ForwardTo (keep a copy)"; Run { Set-Mailbox -Identity $Upn -ForwardingSmtpAddress "smtp:$ForwardTo" -DeliverToMailboxAndForward $true }
}
Step "Hide from address list";               Run { Set-Mailbox -Identity $Upn -HiddenFromAddressListsEnabled $true }

# 3. OneDrive handover is done in the M365 admin centre (Users > user > OneDrive > Create link to files)
Write-Warning "Give $ManagerUpn access to the OneDrive BEFORE removing the licence (admin centre > Users > $Upn > OneDrive)."
if (-not $DryRun) { Read-Host "Press Enter once OneDrive access is sorted" | Out-Null }

# 4. Groups
if (-not $KeepGroups) {
  foreach ($m in Get-MgUserMemberOf -UserId $user.Id -All) {
    if ($m.AdditionalProperties.'@odata.type' -ne '#microsoft.graph.group') { continue }
    if ($m.AdditionalProperties.groupTypes -contains 'DynamicMembership') { continue }
    Step "Remove from group $($m.AdditionalProperties.displayName)"
    Run { Remove-MgGroupMemberDirectoryObjectByRef -GroupId $m.Id -DirectoryObjectId $user.Id }
  }
}

# 5. Licences last
$skus = @($user.AssignedLicenses.SkuId)
if ($skus.Count) {
  Step "Remove $($skus.Count) licence(s)"
  Run { Set-MgUserLicense -UserId $user.Id -AddLicenses @() -RemoveLicenses $skus | Out-Null }
}

Write-Host "`nDone. Still to do by hand: wipe/retire devices (Intune/NinjaOne), collect hardware, rotate shared credentials they knew (Wi-Fi, alarm, EPOS), update the ticket." -ForegroundColor Green
