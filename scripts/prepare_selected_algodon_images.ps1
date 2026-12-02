Add-Type -AssemblyName System.Drawing

$sourceRoot = 'C:\Users\Administrator\.codex\generated_images\01a1d640-5f3b-7832-a4a1-18b33256ea34'
$outputDir = 'E:\墨西哥电商商品作图\输出\商品图\2026-11-14\MH-5716-7 algodon\待审核'
[System.IO.Directory]::CreateDirectory($outputDir) | Out-Null

function Save-Jpeg1200 {
    param(
        [System.Drawing.Image]$Image,
        [string]$OutputPath
    )
    $canvas = New-Object System.Drawing.Bitmap 1200, 1200, ([System.Drawing.Imaging.PixelFormat]::Format24bppRgb)
    $graphics = [System.Drawing.Graphics]::FromImage($canvas)
    try {
        $graphics.Clear([System.Drawing.Color]::White)
        $graphics.InterpolationMode = [System.Drawing.Drawing2D.InterpolationMode]::HighQualityBicubic
        $graphics.SmoothingMode = [System.Drawing.Drawing2D.SmoothingMode]::HighQuality
        $graphics.PixelOffsetMode = [System.Drawing.Drawing2D.PixelOffsetMode]::HighQuality
        $graphics.CompositingQuality = [System.Drawing.Drawing2D.CompositingQuality]::HighQuality
        $graphics.DrawImage($Image, 0, 0, 1200, 1200)
        $encoder = [System.Drawing.Imaging.ImageCodecInfo]::GetImageEncoders() | Where-Object MimeType -eq 'image/jpeg'
        $parameters = New-Object System.Drawing.Imaging.EncoderParameters 1
        $parameters.Param[0] = New-Object System.Drawing.Imaging.EncoderParameter([System.Drawing.Imaging.Encoder]::Quality, 94L)
        $canvas.Save($OutputPath, $encoder, $parameters)
        $parameters.Dispose()
    }
    finally {
        $graphics.Dispose()
        $canvas.Dispose()
    }
}

$selected = @{
    '01_v1.jpeg' = 'exec-e2ef861f-84bd-41d9-baa5-36873bfea1b4.png'
    '03_v1.jpeg' = 'exec-a47be141-992e-49a1-8315-e08b0533ef33.png'
    '05_v1.jpeg' = 'exec-e5357160-2c70-42d6-b537-836ffdf029d8.png'
    '07_v1.jpeg' = 'exec-00166a00-9909-4a4a-b379-3cfe17ca3320.png'
}

foreach ($entry in $selected.GetEnumerator()) {
    $source = [System.Drawing.Image]::FromFile((Join-Path $sourceRoot $entry.Value))
    try {
        Save-Jpeg1200 -Image $source -OutputPath (Join-Path $outputDir $entry.Key)
    }
    finally {
        $source.Dispose()
    }
}

$sizeSource = [System.Drawing.Bitmap]::FromFile((Join-Path $sourceRoot 'exec-74a7e0c4-0ce1-4050-bd60-b358ca90b977.png'))
$edited = New-Object System.Drawing.Bitmap $sizeSource.Width, $sizeSource.Height, ([System.Drawing.Imaging.PixelFormat]::Format24bppRgb)
$baseGraphics = [System.Drawing.Graphics]::FromImage($edited)
try {
    $baseGraphics.DrawImageUnscaled($sizeSource, 0, 0)
}
finally {
    $baseGraphics.Dispose()
    $sizeSource.Dispose()
}

# Remove only the height-line segment beside the diffuser reeds by reconstructing
# the smooth background between clean pixels on either side. Product pixels and
# all existing text remain untouched.
$leftX = 970
$rightX = 1010
$replaceStartX = 974
$replaceEndX = 1007
$replaceStartY = 78
$capTopY = 565
for ($y = $replaceStartY; $y -lt $capTopY; $y++) {
    $left = $edited.GetPixel($leftX, $y)
    $right = $edited.GetPixel($rightX, $y)
    for ($x = $replaceStartX; $x -le $replaceEndX; $x++) {
        $t = ($x - $leftX) / [double]($rightX - $leftX)
        $r = [int][Math]::Round($left.R + (($right.R - $left.R) * $t))
        $g = [int][Math]::Round($left.G + (($right.G - $left.G) * $t))
        $b = [int][Math]::Round($left.B + (($right.B - $left.B) * $t))
        $edited.SetPixel($x, $y, [System.Drawing.Color]::FromArgb($r, $g, $b))
    }
}

# Retain the original line style, but begin the 17.5 cm height measurement at
# the top of the bottle cap so the diffuser reeds are explicitly excluded.
$lineColor = $edited.GetPixel(989, 700)
$lineGraphics = [System.Drawing.Graphics]::FromImage($edited)
$pen = New-Object System.Drawing.Pen $lineColor, 2
try {
    $lineGraphics.SmoothingMode = [System.Drawing.Drawing2D.SmoothingMode]::AntiAlias
    $lineGraphics.DrawLine($pen, 989, $capTopY, 989, 1065)
    $lineGraphics.DrawLine($pen, 975, $capTopY, 1004, $capTopY)
}
finally {
    $pen.Dispose()
    $lineGraphics.Dispose()
}

try {
    Save-Jpeg1200 -Image $edited -OutputPath (Join-Path $outputDir '04_v1.jpeg')
}
finally {
    $edited.Dispose()
}

Get-ChildItem -LiteralPath $outputDir -File | Sort-Object Name | Select-Object Name, Length
