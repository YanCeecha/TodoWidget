param(
    [string]$Runtime = "win-x64",
    [switch]$SelfContained
)

$ErrorActionPreference = "Stop"
$project = Join-Path $PSScriptRoot "src\TodoWidget\TodoWidget.csproj"
$out = Join-Path $PSScriptRoot "dist\TodoWidget"
$sc = "false"
if ($SelfContained) { $sc = "true" }

dotnet publish $project -c Release -r $Runtime --self-contained $sc -o $out

Write-Host ""
Write-Host "构建完成: $out"
Write-Host "运行: $(Join-Path $out 'TodoWidget.exe')"
if (-not $SelfContained) {
    Write-Host "提示: 当前为框架依赖模式，需要本机安装 .NET 10 运行时。分发请加 -SelfContained。"
}
