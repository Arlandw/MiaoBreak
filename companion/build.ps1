$ErrorActionPreference = 'Stop'
Set-Location $PSScriptRoot
$dist = 'dist/0.7.0'
$python = Join-Path $PSScriptRoot '..\.venv-companion\Scripts\python.exe'
& $python -B -m unittest discover
if ($LASTEXITCODE) { throw "Tests failed" }
New-Item -ItemType Directory -Path build -Force | Out-Null
& $python -B -c "from hatsu import *; a=QApplication([]); assert icon().pixmap(96,96).save('build/icon.ico')"
if ($LASTEXITCODE) { throw "Icon generation failed" }
$opts = @('--noconfirm','--windowed','--onedir','--name','Hatsu','--icon','build/icon.ico','--distpath',$dist,
          '--collect-all','winrt',
          '--add-data','../firmware/releases/v1.2:firmware/releases/v1.2',
          '--paths','../firmware','--paths','../firmware/releases/v1.0',
          '--add-data','theme.qss:.','--add-data','../firmware/releases/v1.0:firmware/releases/v1.0',
          '--add-data','../firmware/candidates/recovery-radio:firmware/candidates/recovery-radio',
          '--add-data','../firmware/releases/v1.1:firmware/releases/v1.1',
          '--add-data','../firmware/preflight.py:firmware/releases/v1.0/tools',
          '--add-data','../firmware/verify.py:firmware/releases/v1.0/tools')
& $python -m PyInstaller @opts hatsu.py
if ($LASTEXITCODE) { throw "Packaging failed" }
Copy-Item -LiteralPath README.md -Destination "$dist/Hatsu/README.md"
$exe = (Resolve-Path "$dist/Hatsu/Hatsu.exe").Path
$test = Start-Process -FilePath $exe -ArgumentList '--self-test' -WindowStyle Hidden -PassThru
if (-not $test.WaitForExit(30000) -or $test.ExitCode -ne 0) { throw "Packaged self-test failed" }
