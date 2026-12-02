Add-Type -AssemblyName System.Drawing

$sourceRoot = 'C:\Users\Administrator\.codex\generated_images\01a1d640-5f3b-7832-a4a1-18b33256ea34'
$outputDir = 'E:\墨西哥电商商品作图\输出\商品图\2026-11-14\MH-5716-8 vainilla\待审核'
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
    '01_v1.jpeg' = 'exec-aa9efbb7-0bff-49d3-a89e-6c6eedc27069.png'
    '03_v1.jpeg' = 'exec-8a91c3e3-960f-43d9-8162-bfd6f358174f.png'
    '04_v1.jpeg' = 'exec-248c632e-de99-4ab4-a048-7844a2f80560.png'
    '05_v1.jpeg' = 'exec-067069fa-d4f1-418c-9c85-cd648d5837ed.png'
    '07_v1.jpeg' = 'exec-161c9547-5833-4137-bffc-7a6f2c85310b.png'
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

Get-ChildItem -LiteralPath $outputDir -File | Sort-Object Name | Select-Object Name, Length
