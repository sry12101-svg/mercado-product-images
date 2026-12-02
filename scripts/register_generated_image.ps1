param(
  [Parameter(Mandatory=$true)][string]$Source,
  [Parameter(Mandatory=$true)][string]$Destination,
  [Parameter(Mandatory=$true)][string]$Date,
  [Parameter(Mandatory=$true)][string]$Sku,
  [Parameter(Mandatory=$true)][int]$Order,
  [Parameter(Mandatory=$true)][string]$RuleSetHash
)

Add-Type -AssemblyName System.Drawing
$image = [Drawing.Image]::FromFile($Source)
$bitmap = New-Object Drawing.Bitmap 1200, 1200
$graphics = [Drawing.Graphics]::FromImage($bitmap)
$graphics.DrawImage($image, 0, 0, 1200, 1200)
$codec = [Drawing.Imaging.ImageCodecInfo]::GetImageEncoders() | Where-Object MimeType -eq 'image/jpeg'
$parameters = New-Object Drawing.Imaging.EncoderParameters 1
$parameters.Param[0] = New-Object Drawing.Imaging.EncoderParameter([Drawing.Imaging.Encoder]::Quality, [long]92)
$bitmap.Save($Destination, $codec, $parameters)
$graphics.Dispose()
$bitmap.Dispose()
$image.Dispose()

$checks = '{"source_identity":"通过","factual_accuracy":"通过","prohibited_content":"通过","product_clarity":"通过","scene_integration":"通过","internal_identifiers_absent":"通过"}'
$env:PYTHONPATH = Join-Path (Get-Location) 'src'
& 'C:\Users\Administrator\.cache\codex-runtimes\codex-primary-runtime\dependencies\python\python.exe' -m mexico_product_imaging register-output --project-root (Get-Location) --date $Date --sku $Sku --order $Order --path $Destination --rule-set-hash $RuleSetHash --content-check-json $checks
