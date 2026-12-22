# Denial for the Motorola edge 2021 (berlna): the installer for Windows.
# Start it with install.bat (double-click), from this folder, phone on USB:
#   1. phone in Motorola's bootloader  -> puts Denial's boot image on the phone
#   2. phone in Denial's install mode  -> writes the system (erases the phone)
# Needs fastboot.exe (Google's platform-tools) in .\platform-tools or on PATH.
$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath $PSScriptRoot

# Motorola builds this release accepts: T1RM33.1-110-17-8-2 is the one it was
# tested on; T1RMS33.1-110-17-12's firmware is what the boot image checks for.
$Firmware = @('T1RM33.1-110-17-8-2', 'T1RMS33.1-110-17-12')
$Pieces = '000','001','002','003','004','005' | ForEach-Object { "userdata-$_.bin" }

function Die($msg) { Write-Host ""; Write-Host "*** $msg" -ForegroundColor Red; Read-Host "Press Enter to close"; exit 1 }
function Step($msg) { Write-Host ""; Write-Host "==> $msg" -ForegroundColor Cyan }
function Ask($prompt, $word) { if ((Read-Host $prompt) -cne $word) { Die "Stopped: nothing was changed." } }

$fb = $null
if ($env:FASTBOOT) { $fb = $env:FASTBOOT }
elseif (Test-Path -LiteralPath '.\platform-tools\fastboot.exe') { $fb = (Resolve-Path '.\platform-tools\fastboot.exe').Path }
elseif (Get-Command fastboot -ErrorAction SilentlyContinue) { $fb = 'fastboot' }
else { Die "fastboot not found. Download Google's platform-tools for Windows:`n    https://developer.android.com/tools/releases/platform-tools`nand unzip it into this folder (so platform-tools\fastboot.exe exists)." }

# Run fastboot, return its combined output lines and exit code.
function Fb([string[]]$fbArgs) {
    $prev = $ErrorActionPreference; $ErrorActionPreference = 'Continue'
    $out = & $fb @fbArgs 2>&1 | ForEach-Object { "$_" }
    $code = $LASTEXITCODE
    $ErrorActionPreference = $prev
    return @{ Out = @($out); Code = $code }
}
function Getv($name) {
    $r = Fb @('getvar', $name)
    foreach ($l in $r.Out) { if ($l.StartsWith("${name}: ")) { return $l.Substring($name.Length + 2).Trim() } }
    return ''
}

# Motorola splits long values over "(bootloader) NAME[0]: ...", "[1]: ...",
# then answers "NAME: Done": join the parts, else take the plain answer.
function GetLong($name) {
    $r = Fb @('getvar', $name)
    $parts = ''
    foreach ($l in $r.Out) {
        if ($l -match ('^\(bootloader\) ' + [regex]::Escape($name) + '\[\d+\]: (.*)$')) { $parts += $Matches[1].TrimEnd("`r") }
    }
    if ($parts) { return $parts }
    return (Getv $name)
}

Step "Checking the files"
$sums = @{}
foreach ($line in Get-Content -LiteralPath 'SHA256SUMS') {
    if ($line -match '^([0-9a-f]{64})  (.+)$') { $sums[$Matches[2]] = $Matches[1] }
}
foreach ($f in @('boot.img') + $Pieces) {
    if (-not $sums.ContainsKey($f)) { Die "$f is not in SHA256SUMS: download the release again." }
    if (-not (Test-Path -LiteralPath $f)) { Die "$f is missing: download it again." }
    $h = (Get-FileHash -LiteralPath $f -Algorithm SHA256).Hash.ToLower()
    if ($h -ne $sums[$f]) { Die "$f is damaged: download it again." }
    Write-Host "  $f OK"
}
if (@(Get-ChildItem -Path 'userdata-*.bin' -File).Count -ne 6) { Die "This folder must hold exactly the 6 files userdata-000.bin to userdata-005.bin." }

Step "Looking for the phone"
$n = @((Fb @('devices')).Out | Where-Object { $_ -match "\sfastboot\s*$" }).Count
if ($n -ne 1) { Die "Found $n phones in fastboot mode; connect exactly one.`n    Step 1 (Motorola's bootloader): turn the phone off, hold Volume Down +`n    Power until the bootloader appears, plug in USB.`n    Step 2 (install mode): if the phone started normally, turn it off, then`n    HOLD Volume Up and while holding it press Power; let go of Power at the`n    Motorola logo, keep holding Volume Up about 20 seconds. If you just did`n    that, wait 30 seconds and run this again.`n    Still nothing: install Motorola Device Manager (USB driver)." }
$product = Getv 'product'

if ($product -eq 'berlna') {
    Step "Phone found in Motorola's bootloader"
    # Motorola answers securestate (flashing_unlocked), others unlocked (yes).
    $unl = Getv 'unlocked'; $sec = Getv 'securestate'
    if ($unl -eq 'yes' -or $sec -eq 'flashing_unlocked') { Write-Host "Bootloader unlocked: OK." }
    else { Die "The bootloader is locked (fastboot says '$unl $sec'). Unlock it first`n    (Motorola's unlock page), then try again." }
    $slot = Getv 'current-slot'
    if ($slot -ne 'a' -and $slot -ne 'b') { Die "Could not read the active slot." }
    $fp = GetLong 'ro.build.fingerprint'
    $ok = $Firmware | Where-Object { $fp.Contains("/$_/") } | Select-Object -First 1
    if (-not $ok) {
        Die "This phone's Motorola build is '$fp'.`n    This release supports only these builds: $($Firmware -join ', ').`n    Denial uses the phone's own Motorola firmware; with another build it may`n    not start. Ask in the project's issues before trying another build."
    }
    Write-Host "Motorola build ${ok}: OK."
    Write-Host ""
    Write-Host "This replaces the boot image on slot $slot with Denial's. Android will no"
    Write-Host "longer start from this slot (the next step erases it anyway)."
    Ask "Type YES to continue" 'YES'
    Step "Writing Denial's boot image"
    $r = Fb @('flash', "boot_$slot", 'boot.img')
    # Newer fastboot first tries to read "super", which Motorola's bootloader
    # does not support; harmless, so not shown.
    $r.Out | Where-Object { -not ($_.StartsWith('Fetching super') -or $_.StartsWith('Failed to fetch first')) } | ForEach-Object { Write-Host $_ }
    if ($r.Code -ne 0 -or -not ($r.Out | Where-Object { $_ -match "^Writing 'boot_$slot' .*OKAY" })) {
        Die "Writing the boot image failed. The phone is still in Motorola's`n    bootloader and Android is untouched apart from this slot's boot image.`n    Do not continue; ask for help with the output above."
    }
    if ((Fb @('reboot')).Code -ne 0) { Die "The boot image is written, but the restart was not confirmed.`n    Restart the phone yourself (hold Power), then wait for install mode." }
    Write-Host ""
    Write-Host "Step 1 done. The phone is restarting now."
    Write-Host ""
    Write-Host "  The phone will start up NORMALLY (Android, or Denial if it already"
    Write-Host "  had it). That is expected, nothing went wrong. Now:"
    Write-Host ""
    Write-Host "   1. Turn the phone OFF."
    Write-Host "   2. Press and HOLD Volume Up, and while holding it press Power."
    Write-Host "   3. Let go of Power when the Motorola logo appears, but keep"
    Write-Host "      holding Volume Up about 20 more seconds."
    Write-Host "   4. The phone is now in install mode. There is no menu: the screen"
    Write-Host "      stays dark or on the logo. Keep it plugged in."
    Write-Host "   5. Double-click install.bat again."
}
elseif ($product -eq 'Motorola Edge (2021)') {
    Step "Phone found in Denial's install mode"
    if ((Getv 'denial-install') -ne 'yes') { Die "This is not Denial's install mode." }
    Write-Host "Slot: $(Getv 'current-slot')"
    Write-Host ""
    Write-Host "This ERASES EVERYTHING on the phone (apps, photos, messages, Android)"
    Write-Host "and installs Denial. Back up anything you want to keep first."
    Ask "Type ERASE to install" 'ERASE'
    $i = 0
    foreach ($p in $Pieces) {
        $i++
        Step "Writing the system, part $i of 6 (about a minute each)"
        $r = Fb @('flash', 'userdata', $p)
        $r.Out | Where-Object { -not ($_.StartsWith('Warning: skip copying') -or $_.StartsWith('Fetching super') -or $_.StartsWith('Failed to fetch first')) } | ForEach-Object { Write-Host $_ }
        if ($r.Code -ne 0 -or -not ($r.Out | Where-Object { $_ -match "^Writing 'userdata' .*OKAY" })) {
            Die "Part $i failed. The system is only partly written.`n    Do NOT restart or unplug the phone: it is still in install mode.`n    Ask for help with the output above before doing anything else."
        }
    }
    Step "Restarting into Denial"
    if ((Fb @('reboot')).Code -ne 0) { Die "All 6 parts are written, but the restart was not confirmed.`n    If the phone does not start Denial's setup within 2 minutes, hold Power`n    to restart it." }
    Write-Host ""
    Write-Host "Installed. The phone starts Denial's setup: choose your name, PIN and"
    Write-Host "fingerprint, and connect to Wi-Fi. A few minutes after your first login"
    Write-Host "(online), the lock screen gets its flashlight and camera shortcuts."
}
else {
    Die "This does not look like a Motorola edge 2021 (product '$product')."
}
Read-Host "Press Enter to close"
