# Hermes brain: answer a multiple-choice question (AskUserQuestion) that the Claude desktop app is showing,
# by pressing its option buttons through UI Automation. Called by appask.py with one base64 JSON argument:
#   {"url": "claude://... or empty", "wait": seconds, "next": [names], "send": [names],
#    "own": [names of the free-text box],
#    "qs": [{"q": question, "multi": bool, "names": ["label description", ...], "labels": ["label", ...], "own": text}]}
# Prints one ASCII line: OK | ERR <reason>. Keep this file ASCII (Windows PowerShell 5.1 reads it as ANSI).
param([string]$b64)
$ErrorActionPreference = "Stop"
try {
  Add-Type -AssemblyName UIAutomationClient, UIAutomationTypes
  $job = [Text.Encoding]::UTF8.GetString([Convert]::FromBase64String($b64)) | ConvertFrom-Json
  $AE = [System.Windows.Automation.AutomationElement]
  $TS = [System.Windows.Automation.TreeScope]
  $TC = [System.Windows.Automation.Condition]::TrueCondition

  function Norm([string]$s) { return ($s -replace '\s+', ' ').Trim() }
  function Win {
    foreach ($w in $AE::RootElement.FindAll($TS::Children, $TC)) {
      $p = Get-Process -Id $w.Current.ProcessId -ErrorAction SilentlyContinue
      if ($p -and $p.ProcessName -eq "claude" -and $w.Current.Name) { return $w }
    }
    return $null
  }
  function Els { $w = Win; if (-not $w) { return @() }; return $w.FindAll($TS::Descendants, $TC) }
  function Kind($e) { return $e.Current.ControlType.ProgrammaticName }
  function Shown($e) { return -not $e.Current.IsOffscreen }
  function FindQ([string]$q) {
    foreach ($e in (Els)) {
      if ((Kind $e) -eq "ControlType.Group" -and (Shown $e) -and (Norm $e.Current.Name).StartsWith($q)) { return $e }
    }
    return $null
  }
  # The app keeps the question card at the end of the transcript; if the window shows an older part of the
  # chat the card is off-screen, so scroll it into view before looking for it as a shown element.
  function Reveal([string]$q) {
    foreach ($e in (Els)) {
      if ((Kind $e) -eq "ControlType.Group" -and -not (Shown $e) -and (Norm $e.Current.Name).StartsWith($q)) {
        try { $e.GetCurrentPattern([System.Windows.Automation.ScrollItemPattern]::Pattern).ScrollIntoView() } catch {}
        Start-Sleep -Milliseconds 600
        return
      }
    }
  }
  function WaitQ([string]$q, [double]$s) {
    $end = (Get-Date).AddSeconds($s)
    do { $g = FindQ $q; if ($g) { return $g }; Reveal $q; Start-Sleep -Milliseconds 250 } while ((Get-Date) -lt $end)
    return $null
  }
  function GoneQ([string]$q, [double]$s) {
    $end = (Get-Date).AddSeconds($s)
    do { if (-not (FindQ $q)) { return $true }; Start-Sleep -Milliseconds 250 } while ((Get-Date) -lt $end)
    return $false
  }
  function Opt([string]$name, [string]$label) {
    $hit = $null
    foreach ($e in (Els)) {
      $k = Kind $e
      if (($k -ne "ControlType.Button" -and $k -ne "ControlType.CheckBox") -or -not (Shown $e)) { continue }
      $n = Norm $e.Current.Name
      if ($n -eq $name) { return $e }
      if (-not $hit -and ($n -eq $label -or $n.StartsWith($label + " "))) { $hit = $e }
    }
    return $hit
  }
  function Btn($names) {
    foreach ($e in (Els)) {
      if ((Kind $e) -eq "ControlType.Button" -and (Shown $e) -and $e.Current.IsEnabled -and (@($names) -contains (Norm $e.Current.Name))) { return $e }
    }
    return $null
  }
  function Box($names) {
    foreach ($e in (Els)) {
      if ((Kind $e) -eq "ControlType.Edit" -and (Shown $e) -and (@($names) -contains (Norm $e.Current.Name))) { return $e }
    }
    return $null
  }
  function Press($e) { $e.GetCurrentPattern([System.Windows.Automation.InvokePattern]::Pattern).Invoke() }
  function IsOn($e) {
    $t = $e.GetCurrentPattern([System.Windows.Automation.TogglePattern]::Pattern)
    return $t.Current.ToggleState -eq [System.Windows.Automation.ToggleState]::On
  }
  function Flip($e) { $e.GetCurrentPattern([System.Windows.Automation.TogglePattern]::Pattern).Toggle() }

  if (-not (Win)) { "ERR noapp"; exit 1 }
  $qs = @($job.qs)
  $first = Norm $qs[0].q
  $last = Norm $qs[$qs.Count - 1].q
  if (-not (FindQ $first)) { Reveal $first }
  if (-not (FindQ $first)) {
    if ($job.url) { Start-Process $job.url }
    if (-not (WaitQ $first ([double]$job.wait))) { "ERR noq"; exit 1 }
  }
  for ($i = 0; $i -lt $qs.Count; $i++) {
    $q = Norm $qs[$i].q
    if (-not (WaitQ $q 4)) { "ERR q$i"; exit 1 }
    if ($qs[$i].own) {
      $box = Box $job.own
      if (-not $box) { "ERR own"; exit 1 }
      $box.SetFocus()
      $box.GetCurrentPattern([System.Windows.Automation.ValuePattern]::Pattern).SetValue([string]$qs[$i].own)
      Start-Sleep -Milliseconds 400
    }
    $names = @($qs[$i].names); $labels = @($qs[$i].labels)
    for ($j = 0; $j -lt $labels.Count; $j++) {
      $e = Opt (Norm $names[$j]) (Norm $labels[$j])
      if (-not $e) { "ERR opt$i"; exit 1 }
      if (-not (IsOn $e)) { Flip $e }
      Start-Sleep -Milliseconds 300
    }
    if ($i -lt $qs.Count - 1) {
      $nq = Norm $qs[$i + 1].q
      if (-not (WaitQ $nq 1.5)) { $b = Btn $job.next; if ($b) { Press $b } }
    }
  }
  if (GoneQ $last 1.5) { "OK"; exit 0 }
  $b = Btn $job.send
  if (-not $b) { "ERR send"; exit 1 }
  Press $b
  if (GoneQ $last 4) { "OK"; exit 0 }
  "ERR send"; exit 1
} catch {
  "ERR fail " + ($_.Exception.Message -replace '[^\x20-\x7E]', '?'); exit 1
}
