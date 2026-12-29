# Configure and build the Windows test. Usage: .\build.ps1 [-Config RelWithDebInfo] [-Jobs 12]
# The port's own files are compiled first: a slip in one shows in seconds, not after the generated code.
param([string]$Config = "RelWithDebInfo", [int]$Jobs = 12, [string]$NoOpt = "")
$vs = & "${env:ProgramFiles(x86)}\Microsoft Visual Studio\Installer\vswhere.exe" -latest -products * -requires Microsoft.VisualStudio.Component.VC.Tools.x86.x64 -property installationPath
if (-not $vs) { throw "No Visual C++ build tools found" }
$b = Join-Path $PSScriptRoot "build"
$own = (Get-ChildItem (Join-Path $PSScriptRoot 'src\*.c') | ForEach-Object { 'CMakeFiles/nfl2k28_recomp.dir/src/' + $_.Name + '.obj' }) -join ' '
$cmd = "`"$vs\VC\Auxiliary\Build\vcvars64.bat`" >nul && cmake -S `"$PSScriptRoot`" -B `"$b`" -G Ninja -DCMAKE_BUILD_TYPE=$Config `"-DNOOPT=$NoOpt`" && cmake --build `"$b`" -j $Jobs --target $own && cmake --build `"$b`" -j $Jobs --target nfl2k28_recomp"
cmd /c $cmd
exit $LASTEXITCODE
