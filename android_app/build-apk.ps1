$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath $PSScriptRoot
[Net.ServicePointManager]::SecurityProtocol = [Net.ServicePointManager]::SecurityProtocol -bor [Net.SecurityProtocolType]::Tls12
function Test-Jdk17([string]$HomePath) {
  if ([string]::IsNullOrWhiteSpace($HomePath)) { return $false }
  $HomePath = $HomePath.Trim().Trim('"')
  if (-not (Test-Path -LiteralPath (Join-Path $HomePath 'bin\java.exe') -PathType Leaf)) { return $false }
  if (-not (Test-Path -LiteralPath (Join-Path $HomePath 'bin\javac.exe') -PathType Leaf)) { return $false }
  $release = Join-Path $HomePath 'release'
  if (-not (Test-Path -LiteralPath $release -PathType Leaf)) { return $false }
  return ((Get-Content -LiteralPath $release -Raw) -match '(?m)^JAVA_VERSION="17(?:[.\-+][^"\r\n]*)?"\s*$')
}
$candidates = @($env:CLIMATEHUB_JDK_HOME, $env:JAVA_HOME, "$env:ProgramFiles\Android\Android Studio\jbr")
$roots = @("$env:ProgramFiles\Eclipse Adoptium", "$env:ProgramFiles\Java", "$env:ProgramFiles\Microsoft", "$env:ProgramFiles\Amazon Corretto", "$env:USERPROFILE\.jdks", "$env:LOCALAPPDATA\Programs\Eclipse Adoptium")
foreach ($root in $roots) {
  if (Test-Path -LiteralPath $root -PathType Container) {
    $candidates += @(Get-ChildItem -LiteralPath $root -Directory -ErrorAction SilentlyContinue | Sort-Object Name -Descending | ForEach-Object { $_.FullName })
  }
}
$jdk = $null
foreach ($candidate in $candidates) {
  if (Test-Jdk17 $candidate) { $jdk = $candidate.Trim().Trim('"'); break }
}
if (-not $jdk) {
  Write-Host 'JDK 17 was not detected. Install Eclipse Temurin JDK 17 (Windows x64 MSI).' -ForegroundColor Yellow
  Write-Host 'https://adoptium.net/temurin/releases/?version=17&os=windows&arch=x64&package=jdk'
  $candidate = Read-Host 'Enter the JDK 17 installation folder, or press Enter to exit'
  if (-not (Test-Jdk17 $candidate)) { throw 'A valid JDK 17 is required. Install it and double-click build-apk.bat again.' }
  $jdk = $candidate.Trim().Trim('"')
}
$jdk = (Get-Item -LiteralPath $jdk -ErrorAction Stop).FullName.TrimEnd([char[]]@([char]92, [char]47))
$gradleJdk = $jdk.Replace([char]92, [char]47)
$env:JAVA_HOME = $jdk
$env:Path = "$(Join-Path $jdk 'bin');$env:Path"
$gradleJavaArg = "-Dorg.gradle.java.home=$gradleJdk"
Write-Host "Gradle Java home: $gradleJdk"
Write-Host "Using JDK 17: $jdk" -ForegroundColor Green
& (Join-Path $jdk 'bin\java.exe') -version
if ($LASTEXITCODE -ne 0) { throw 'Selected Java installation could not start.' }
if (-not $env:ANDROID_HOME -and -not $env:ANDROID_SDK_ROOT) {
  $env:ANDROID_HOME = "$env:LOCALAPPDATA\Android\Sdk"
}
if (-not (Test-Path '.\gradlew.bat')) {
  $version = '8.13'
  $base = "https://services.gradle.org/distributions/gradle-$version-bin.zip"
  $cache = Join-Path $env:LOCALAPPDATA 'ClimateHubGradle'
  New-Item -ItemType Directory -Force $cache | Out-Null
  $zip = Join-Path $cache "gradle-$version-bin.zip"
  $dir = Join-Path $cache "gradle-$version"
  if (-not (Test-Path "$dir\bin\gradle.bat")) {
    $checksumFile = "$zip.sha256"
    Write-Host 'Downloading Gradle checksum...'
    Invoke-WebRequest -Uri "$base.sha256" -UseBasicParsing -OutFile $checksumFile
    $expected = (Get-Content -LiteralPath $checksumFile -Raw).Trim()
    if ($expected -notmatch '^[0-9a-fA-F]{64}$') { throw 'Invalid Gradle SHA256 checksum response.' }
    $validZip = (Test-Path -LiteralPath $zip -PathType Leaf) -and ((Get-FileHash -LiteralPath $zip -Algorithm SHA256).Hash -eq $expected)
    if (-not $validZip) {
      Write-Host 'Downloading Gradle 8.13...'
      Invoke-WebRequest -Uri $base -UseBasicParsing -OutFile $zip
    } else {
      Write-Host 'Using verified cached Gradle download.'
    }
    if ((Get-FileHash -LiteralPath $zip -Algorithm SHA256).Hash -ne $expected) { throw 'Gradle SHA256 mismatch. Run the builder again to retry.' }
    Expand-Archive $zip -DestinationPath $cache -Force
  }
  & "$dir\bin\gradle.bat" $gradleJavaArg --no-daemon wrapper --gradle-version $version
  if ($LASTEXITCODE -ne 0) { throw 'Gradle wrapper setup failed' }
}
& .\gradlew.bat $gradleJavaArg --no-daemon assembleDebug
if ($LASTEXITCODE -ne 0) { throw 'APK build failed' }
Write-Host 'APK: app\build\outputs\apk\debug\app-debug.apk'
