# MT5 on a computer that is thrown away: does the helper compile, and does it send?
$ErrorActionPreference = "Continue"
New-Item -ItemType Directory -Force out | Out-Null
python phone_test/mt5/prepare.py make
Invoke-WebRequest "https://download.mql5.com/cdn/web/metaquotes.software.corp/mt5/mt5setup.exe" -OutFile mt5setup.exe
$s = Get-AuthenticodeSignature mt5setup.exe
"signature: $($s.Status) $($s.SignerCertificate.Subject)"
if ($s.Status -ne "Valid") { exit 1 }
$t = Get-Date
Start-Process .\mt5setup.exe -ArgumentList "/auto" -Wait
$dir = "C:\Program Files\MetaTrader 5"
for ($i = 0; $i -lt 60 -and -not (Test-Path "$dir\metaeditor64.exe"); $i++) { Start-Sleep 5 }
"installed after $([int]((Get-Date) - $t).TotalSeconds) s"
Get-ChildItem $dir | Select-Object -ExpandProperty Name | Out-String
Start-Sleep 8
Get-Process terminal64, metaeditor64, mt5setup -ErrorAction SilentlyContinue | Stop-Process -Force
Start-Sleep 2
New-Item -ItemType Directory -Force "$dir\MQL5\Experts" | Out-Null
Copy-Item Linton_Link.mq5, Linton_Test.mq5 "$dir\MQL5\Experts\"
foreach ($n in "Linton_Link", "Linton_Test") {
  Start-Process "$dir\metaeditor64.exe" -ArgumentList "/portable", "/compile:`"$dir\MQL5\Experts\$n.mq5`"", "/log:`"$PWD\out\$n.log`"" -Wait
  "===== $n"
  Get-Content "out\$n.log" -Encoding Unicode | Select-Object -Last 25
  Test-Path "$dir\MQL5\Experts\$n.ex5"
}
New-Item -ItemType Directory -Force "$dir\Config" | Out-Null
$url = "https://linton-live-default-rtdb.europe-west1.firebasedatabase.app"
@"
[Experts]
AllowLiveTrading=0
AllowDllImport=0
Enabled=1
Account=0
Profile=0
WebRequest=1
WebRequestUrl=$url
[StartUp]
Expert=Linton_Test
Symbol=EURUSD
Period=H1
"@ | Out-File -Encoding Unicode start.ini
Start-Process "$dir\terminal64.exe" -ArgumentList "/portable", "/config:`"$PWD\start.ini`""
for ($i = 0; $i -lt 24; $i++) { Start-Sleep 5; if (-not (Get-Process terminal64 -ErrorAction SilentlyContinue)) { break } }
Add-Type -AssemblyName System.Windows.Forms, System.Drawing
$b = [System.Windows.Forms.Screen]::PrimaryScreen.Bounds
$bmp = New-Object System.Drawing.Bitmap $b.Width, $b.Height
[System.Drawing.Graphics]::FromImage($bmp).CopyFromScreen($b.Location, [System.Drawing.Point]::Empty, $b.Size)
$bmp.Save("$PWD\out\screen.png")
"===== what MT5 wrote"
Get-ChildItem "$dir\logs\*.log", "$dir\MQL5\Logs\*.log" -ErrorAction SilentlyContinue | ForEach-Object { "--- $($_.FullName)"; Get-Content $_.FullName -Encoding Unicode | Select-Object -Last 40 }
"===== its settings"
Get-ChildItem "$dir\Config" | Select-Object -ExpandProperty Name | Out-String
Get-Content "$dir\Config\common.ini" -Encoding Unicode -ErrorAction SilentlyContinue | Select-String -Pattern "WebRequest|\[|Enabled"
python phone_test/mt5/prepare.py look
Get-Process terminal64 -ErrorAction SilentlyContinue | Stop-Process -Force
python phone_test/mt5/prepare.py away
exit 0
