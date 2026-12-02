param(
    [Parameter(Mandatory = $true)][string]$Sku,
    [Parameter(Mandatory = $true)][string]$Order1,
    [Parameter(Mandatory = $true)][string]$Order3,
    [Parameter(Mandatory = $true)][string]$Order4,
    [Parameter(Mandatory = $true)][string]$Order5,
    [Parameter(Mandatory = $true)][string]$Order7
)

Add-Type -AssemblyName System.Drawing

$sourceRoot = 'C:\Users\Administrator\.codex\generated_images\01a1d640-5f3b-7832-a4a1-18b33256ea34'
$outputDir = Join-Path 'E:\墨西哥电商商品作图\输出\商品图\2026-11-14' (Join-Path $Sku '待审核')
[System.IO.Directory]::CreateDirectory($outputDir) | Out-Null

function Save-Jpeg1200 {
    param([System.Drawing.Image]$Image, [string]$OutputPath)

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
    1 = $Order1
    3 = $Order3
    4 = $Order4
    5 = $Order5
    7 = $Order7
}

foreach ($entry in $selected.GetEnumerator()) {
    $source = [System.Drawing.Image]::FromFile((Join-Path $sourceRoot $entry.Value))
    try {
        $name = '{0:d2}_v1.jpeg' -f [int]$entry.Key
        Save-Jpeg1200 -Image $source -OutputPath (Join-Path $outputDir $name)
    }
    finally {
        $source.Dispose()
    }
}

Get-ChildItem -LiteralPath $outputDir -File | Sort-Object Name | Select-Object Name, Length
