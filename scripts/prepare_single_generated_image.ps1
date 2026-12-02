param(
    [Parameter(Mandatory = $true)][string]$Sku,
    [Parameter(Mandatory = $true)][int]$Order,
    [Parameter(Mandatory = $true)][int]$Version,
    [Parameter(Mandatory = $true)][string]$Source
)

Add-Type -AssemblyName System.Drawing

$sourceRoot = 'C:\Users\Administrator\.codex\generated_images\01a1d640-5f3b-7832-a4a1-18b33256ea34'
$outputDir = Join-Path 'E:\墨西哥电商商品作图\输出\商品图\2026-11-14' (Join-Path $Sku '待审核')
[System.IO.Directory]::CreateDirectory($outputDir) | Out-Null
$outputPath = Join-Path $outputDir ('{0:d2}_v{1}.jpeg' -f $Order, $Version)

$image = [System.Drawing.Image]::FromFile((Join-Path $sourceRoot $Source))
$canvas = New-Object System.Drawing.Bitmap 1200, 1200, ([System.Drawing.Imaging.PixelFormat]::Format24bppRgb)
$graphics = [System.Drawing.Graphics]::FromImage($canvas)
try {
    $graphics.Clear([System.Drawing.Color]::White)
    $graphics.InterpolationMode = [System.Drawing.Drawing2D.InterpolationMode]::HighQualityBicubic
    $graphics.SmoothingMode = [System.Drawing.Drawing2D.SmoothingMode]::HighQuality
    $graphics.PixelOffsetMode = [System.Drawing.Drawing2D.PixelOffsetMode]::HighQuality
    $graphics.CompositingQuality = [System.Drawing.Drawing2D.CompositingQuality]::HighQuality
    $graphics.DrawImage($image, 0, 0, 1200, 1200)
    $encoder = [System.Drawing.Imaging.ImageCodecInfo]::GetImageEncoders() | Where-Object MimeType -eq 'image/jpeg'
    $parameters = New-Object System.Drawing.Imaging.EncoderParameters 1
    $parameters.Param[0] = New-Object System.Drawing.Imaging.EncoderParameter([System.Drawing.Imaging.Encoder]::Quality, 94L)
    $canvas.Save($outputPath, $encoder, $parameters)
    $parameters.Dispose()
}
finally {
    $graphics.Dispose()
    $canvas.Dispose()
    $image.Dispose()
}

Get-Item -LiteralPath $outputPath | Select-Object FullName, Length
