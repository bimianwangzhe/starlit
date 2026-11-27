# ============================================================
#  BirthdayHeart.ps1 —— 生日祝福爱心弹窗
#  128 个 WinForms 小弹窗沿爱心曲线逐一堆叠生成
#  启动方式：双击 BirthdayHeart.bat
#  退出方式：按 ESC，或关闭中央「生日快乐 ♡」窗口
#  依赖：仅 Windows 自带 PowerShell + .NET WinForms，无第三方依赖
# ============================================================

Add-Type -AssemblyName System.Windows.Forms
Add-Type -AssemblyName System.Drawing

# Win32：用于「不抢焦点地显示窗口」和「把新窗口压到 Z-order 最顶」
Add-Type -TypeDefinition @"
using System;
using System.Runtime.InteropServices;
public static class Win32 {
    [DllImport("user32.dll")] public static extern bool ShowWindow(IntPtr hWnd, int nCmdShow);
    [DllImport("user32.dll")] public static extern bool SetWindowPos(IntPtr hWnd, IntPtr after, int X, int Y, int cx, int cy, uint flags);
}
"@

[System.Windows.Forms.Application]::EnableVisualStyles()

# ------------------------- 可调参数 -------------------------
$WindowCount   = 128     # 弹窗数量（可改成 100 / 120 / 150 / 160）
$WindowWidth   = 166     # 单个弹窗宽 px
$WindowHeight  = 92      # 单个弹窗高 px
$SpawnDelayMs  = 30      # 弹窗生成间隔 ms（推荐 20~50）
$HeartCoverage = 0.78    # 爱心占屏幕可用区域比例（0.70~0.85）

# ------------------------- 全局状态 -------------------------
$script:Forms         = New-Object System.Collections.Generic.List[System.Windows.Forms.Form]
$script:Origins       = New-Object System.Collections.Generic.List[object]  # 各窗口原始中心点（呼吸动画用）
$script:FinalForm     = $null
$script:ExitRequested = $false
$script:Random        = New-Object System.Random

# ------------------------- 生日祝福文案 -------------------------
$Blessings = @(
    '生日快乐 🎂','天天开心','万事顺意','平安喜乐','心想事成','所愿皆成真',
    '新的一岁继续发光','要继续相信自己呀','祝你每天都开心','好运一直陪着你',
    '未来越来越好','愿所有美好如期而至','生日快乐，要快乐很久很久',
    '新的一岁也要闪闪发光','希望你永远做自己','愿你被世界温柔以待',
    '今天也要开心呀','所有期待都能实现','祝你自由、快乐、闪耀',
    '愿你一直拥有小小的幸福','新的一岁也要继续可爱','愿你每天都有好消息',
    '愿你的愿望都能实现','生日快乐呀','今天你最大','愿你一直被爱包围'
)

# ------------------------- 柔和浅色配色（高明度低饱和） -------------------------
$Palette = @(
    [System.Drawing.Color]::FromArgb(255, 227, 238),  # 浅粉
    [System.Drawing.Color]::FromArgb(255, 240, 245),  # 粉白
    [System.Drawing.Color]::FromArgb(227, 242, 255),  # 浅蓝
    [System.Drawing.Color]::FromArgb(255, 246, 214),  # 淡黄
    [System.Drawing.Color]::FromArgb(223, 247, 236),  # 薄荷绿
    [System.Drawing.Color]::FromArgb(221, 246, 243),  # 青绿
    [System.Drawing.Color]::FromArgb(239, 227, 255),  # 淡紫
    [System.Drawing.Color]::FromArgb(255, 224, 247),  # 浅洋红
    [System.Drawing.Color]::FromArgb(255, 243, 224),  # 奶油
    [System.Drawing.Color]::FromArgb(253, 232, 232)   # 淡玫瑰
)

# ------------------------- 公共事件：ESC 请求退出 -------------------------
$script:OnKeyDown = {
    param($sender, $e)
    if ($e.KeyCode -eq [System.Windows.Forms.Keys]::Escape) {
        $script:ExitRequested = $true
    }
}

# ---------------------------------------------------------------
#  Get-HeartPoints：计算爱心路径上的窗口坐标
#  经典心形参数方程 + 依据屏幕分辨率自动缩放、居中、钳制
# ---------------------------------------------------------------
function Get-HeartPoints {
    param([int]$Count)

    $area = [System.Windows.Forms.Screen]::PrimaryScreen.WorkingArea

    # 1) 按参数方程采样整圈（t: 0 -> 2π），t=0 即顶部中央凹口
    $raw  = New-Object System.Collections.Generic.List[object]
    $minX = [double]::MaxValue; $maxX = [double]::MinValue
    $minY = [double]::MaxValue; $maxY = [double]::MinValue
    for ($i = 0; $i -lt $Count; $i++) {
        $t  = 2 * [Math]::PI * $i / $Count
        $s  = [Math]::Sin($t)
        # x 取负：从凹口出发后先走「左上弧线」（符合要求的生成顺序）
        $hx = -16 * $s * $s * $s
        $hy = 13 * [Math]::Cos($t) - 5 * [Math]::Cos(2 * $t) - 2 * [Math]::Cos(3 * $t) - [Math]::Cos(4 * $t)
        $raw.Add([pscustomobject]@{ X = $hx; Y = $hy })
        if ($hx -lt $minX) { $minX = $hx }
        if ($hx -gt $maxX) { $maxX = $hx }
        if ($hy -lt $minY) { $minY = $hy }
        if ($hy -gt $maxY) { $maxY = $hy }
    }

    # 2) 依据屏幕可用区域自动计算缩放（预留窗口自身尺寸，绝不出屏）
    $rangeX = $maxX - $minX
    $rangeY = $maxY - $minY
    $availW = $area.Width  * $HeartCoverage - $WindowWidth
    $availH = $area.Height * $HeartCoverage - $WindowHeight
    $scale  = [Math]::Min($availW / $rangeX, $availH / $rangeY)

    $ccx  = $area.Left + $area.Width  / 2.0   # 屏幕中心
    $ccy  = $area.Top  + $area.Height / 2.0
    $midx = ($minX + $maxX) / 2.0             # 曲线包围盒中心
    $midy = ($minY + $maxY) / 2.0

    # 3) 映射到屏幕坐标（屏幕 Y 轴向下，取反），并做安全钳制
    $points = New-Object System.Collections.Generic.List[object]
    foreach ($p in $raw) {
        $px   = $ccx + ($p.X - $midx) * $scale
        $py   = $ccy - ($p.Y - $midy) * $scale
        $left = [int]($px - $WindowWidth  / 2)
        $top  = [int]($py - $WindowHeight / 2)
        $left = [Math]::Max($area.Left + 4, [Math]::Min($left, $area.Right  - $WindowWidth  - 4))
        $top  = [Math]::Max($area.Top  + 4, [Math]::Min($top,  $area.Bottom - $WindowHeight - 4))
        $points.Add([pscustomobject]@{ Left = $left; Top = $top })
    }
    return $points
}

# ---------------------------------------------------------------
#  New-BirthdayWindow：创建一个生日祝福弹窗
#  不抢焦点显示，并压到 Z-order 最顶（新窗口永远盖住旧窗口）
# ---------------------------------------------------------------
function New-BirthdayWindow {
    param(
        [int]$Left,
        [int]$Top,
        [string]$Text = ''
    )

    if ($Text -eq '') { $Text = $Blessings[$script:Random.Next($Blessings.Count)] }
    $color = $Palette[$script:Random.Next($Palette.Count)]

    $form = New-Object System.Windows.Forms.Form
    $form.Text            = '♡'          # 标题栏
    $form.Width           = $WindowWidth
    $form.Height          = $WindowHeight
    $form.StartPosition   = [System.Windows.Forms.FormStartPosition]::Manual
    $form.Location        = New-Object System.Drawing.Point($Left, $Top)
    $form.FormBorderStyle = [System.Windows.Forms.FormBorderStyle]::FixedToolWindow  # Windows 小标题栏弹窗
    $form.BackColor       = $color
    $form.ShowInTaskbar   = $false
    $form.TopMost         = $true
    $form.KeyPreview      = $true
    $form.MinimizeBox     = $false
    $form.MaximizeBox     = $false
    $form.add_KeyDown($script:OnKeyDown)

    # 按文字长度自适应字号（观感约 14~18px）
    $size = 13
    if ($Text.Length -gt 6)  { $size = 11 }
    if ($Text.Length -gt 11) { $size = 9 }
    $font = New-Object System.Drawing.Font('微软雅黑', $size, [System.Drawing.FontStyle]::Bold)

    $label = New-Object System.Windows.Forms.Label
    $label.Dock      = [System.Windows.Forms.DockStyle]::Fill
    $label.TextAlign = [System.Drawing.ContentAlignment]::MiddleCenter
    $label.Text      = $Text
    $label.Font      = $font
    $label.ForeColor = [System.Drawing.Color]::FromArgb(96, 74, 90)
    $label.BackColor = [System.Drawing.Color]::Transparent
    $form.Controls.Add($label)

    $null = $form.Handle                        # 强制创建句柄
    [void][Win32]::ShowWindow($form.Handle, 4)  # SW_SHOWNOACTIVATE：显示但不抢焦点
    # HWND_TOP + SWP_NOSIZE|SWP_NOMOVE|SWP_NOACTIVATE => 新窗口永远盖在旧窗口之上
    [void][Win32]::SetWindowPos($form.Handle, [IntPtr]::Zero, 0, 0, 0, 0, 0x0001 -bor 0x0002 -bor 0x0010)

    $script:Forms.Add($form)
    $script:Origins.Add([pscustomobject]@{
        CX = $Left + $WindowWidth  / 2.0
        CY = $Top  + $WindowHeight / 2.0
    })
    return $form
}

# ---------------------------------------------------------------
#  Show-HeartAnimation：沿爱心路径快速连续生成弹窗（生长感）
#  顺序：凹口 -> 左上 -> 左侧 -> 左下 -> 底部尖角 -> 右下 -> 右侧 -> 右上
# ---------------------------------------------------------------
function Show-HeartAnimation {
    $points = Get-HeartPoints -Count $WindowCount
    $i = 0
    foreach ($p in $points) {
        if ($script:ExitRequested) { break }
        if ($i -eq 0) {
            # 第一个窗口固定出现在顶部凹口，显示「生日快乐 🎂」
            $null = New-BirthdayWindow -Left $p.Left -Top $p.Top -Text '生日快乐 🎂'
        } else {
            $null = New-BirthdayWindow -Left $p.Left -Top $p.Top
        }
        $i++
        [System.Windows.Forms.Application]::DoEvents()
        Start-Sleep -Milliseconds $SpawnDelayMs
    }
}

# ---------------------------------------------------------------
#  Start-HeartBreathing：完整爱心形成后的轻微「呼吸」（约 1.6%）
#  所有窗口围绕屏幕中心同步缩放，不破坏相互位置关系
# ---------------------------------------------------------------
function Start-HeartBreathing {
    param([int]$Cycles = 2)

    $area = [System.Windows.Forms.Screen]::PrimaryScreen.WorkingArea
    $ccx  = $area.Left + $area.Width  / 2.0
    $ccy  = $area.Top  + $area.Height / 2.0
    $factors = @(1.0, 1.008, 1.016, 1.008, 1.0)   # 放大 -> 恢复，幅度约 1.6%

    for ($c = 0; $c -lt $Cycles; $c++) {
        foreach ($f in $factors) {
            if ($script:ExitRequested) { return }
            for ($i = 0; $i -lt $script:Forms.Count; $i++) {
                $fm = $script:Forms[$i]
                if ($fm.IsDisposed) { continue }
                $o  = $script:Origins[$i]
                $nl = [int]($ccx + ($o.CX - $ccx) * $f - $WindowWidth  / 2)
                $nt = [int]($ccy + ($o.CY - $ccy) * $f - $WindowHeight / 2)
                # SWP_NOSIZE|SWP_NOZORDER|SWP_NOACTIVATE：只挪位置
                [void][Win32]::SetWindowPos($fm.Handle, [IntPtr]::Zero, $nl, $nt, 0, 0, 0x0001 -bor 0x0004 -bor 0x0010)
            }
            [System.Windows.Forms.Application]::DoEvents()
            Start-Sleep -Milliseconds 45
        }
    }
}

# ---------------------------------------------------------------
#  Show-FinalMessage：爱心完成后，中央淡入「生日快乐 ♡」
# ---------------------------------------------------------------
function Show-FinalMessage {
    $w = 340; $h = 160
    $area = [System.Windows.Forms.Screen]::PrimaryScreen.WorkingArea
    $left = [int]($area.Left + ($area.Width  - $w) / 2)
    $top  = [int]($area.Top  + ($area.Height - $h) / 2)

    $form = New-Object System.Windows.Forms.Form
    $form.Width           = $w
    $form.Height          = $h
    $form.StartPosition   = [System.Windows.Forms.FormStartPosition]::Manual
    $form.Location        = New-Object System.Drawing.Point($left, $top)
    $form.FormBorderStyle = [System.Windows.Forms.FormBorderStyle]::None
    $form.BackColor       = [System.Drawing.Color]::FromArgb(255, 244, 248)   # 柔和粉白
    $form.TopMost         = $true
    $form.ShowInTaskbar   = $false
    $form.KeyPreview      = $true
    $form.Opacity         = 0
    $form.add_KeyDown($script:OnKeyDown)
    $form.add_FormClosed({ $script:ExitRequested = $true })   # 关闭中央窗口即退出

    # 圆角外形，区别于普通弹窗
    $d = 22
    $gp = New-Object System.Drawing.Drawing2D.GraphicsPath
    $gp.AddArc(0, 0, $d, $d, 180, 90)
    $gp.AddArc($w - $d - 1, 0, $d, $d, 270, 90)
    $gp.AddArc($w - $d - 1, $h - $d - 1, $d, $d, 0, 90)
    $gp.AddArc(0, $h - $d - 1, $d, $d, 90, 90)
    $gp.CloseFigure()
    $form.Region = New-Object System.Drawing.Region($gp)

    $l1 = New-Object System.Windows.Forms.Label
    $l1.SetBounds(0, 34, $w, 52)
    $l1.Text      = '生日快乐 ♡'
    $l1.Font      = New-Object System.Drawing.Font('微软雅黑', 26, [System.Drawing.FontStyle]::Bold)
    $l1.ForeColor = [System.Drawing.Color]::FromArgb(197, 84, 124)
    $l1.TextAlign = [System.Drawing.ContentAlignment]::MiddleCenter
    $l1.BackColor = [System.Drawing.Color]::Transparent
    $form.Controls.Add($l1)

    $l2 = New-Object System.Windows.Forms.Label
    $l2.SetBounds(0, 96, $w, 26)
    $l2.Text      = '愿你新的一岁，继续闪闪发光'
    $l2.Font      = New-Object System.Drawing.Font('微软雅黑', 12, [System.Drawing.FontStyle]::Regular)
    $l2.ForeColor = [System.Drawing.Color]::FromArgb(150, 112, 128)
    $l2.TextAlign = [System.Drawing.ContentAlignment]::MiddleCenter
    $l2.BackColor = [System.Drawing.Color]::Transparent
    $form.Controls.Add($l2)

    $null = $form.Handle
    [void][Win32]::ShowWindow($form.Handle, 4)
    [void][Win32]::SetWindowPos($form.Handle, [IntPtr]::Zero, 0, 0, 0, 0, 0x0001 -bor 0x0002 -bor 0x0010)

    # 淡入：完成后的视觉高潮
    for ($op = 0.05; $op -lt 0.97; $op += 0.07) {
        if ($script:ExitRequested) { break }
        $form.Opacity = $op
        [System.Windows.Forms.Application]::DoEvents()
        Start-Sleep -Milliseconds 35
    }
    $form.Opacity = 0.97

    $script:FinalForm = $form
}

# ---------------------------------------------------------------
#  Close-AllWindows：关闭全部弹窗并退出
# ---------------------------------------------------------------
function Close-AllWindows {
    if ($script:FinalForm -and -not $script:FinalForm.IsDisposed) {
        try { $script:FinalForm.Close() } catch {}
    }
    foreach ($f in $script:Forms) {
        if (-not $f.IsDisposed) { try { $f.Close() } catch {} }
    }
    $script:Forms.Clear()
    $script:Origins.Clear()
}

# ============================ 主流程 ============================
try {
    Show-HeartAnimation                       # 沿爱心路径逐一生成弹窗（生长动画）
    if (-not $script:ExitRequested) {
        Start-Sleep -Milliseconds 400         # 完成后停顿 300~500ms
        Start-HeartBreathing -Cycles 2        # 轻微「呼吸」两次
        Show-FinalMessage                     # 中央「生日快乐 ♡」淡入
    }
    # 消息循环：直到按 ESC 或关闭中央窗口
    while (-not $script:ExitRequested) {
        [System.Windows.Forms.Application]::DoEvents()
        Start-Sleep -Milliseconds 40
    }
}
catch {
    [void][System.Windows.Forms.MessageBox]::Show(
        "运行出错：$($_.Exception.Message)", 'Birthday Heart',
        [System.Windows.Forms.MessageBoxButtons]::OK,
        [System.Windows.Forms.MessageBoxIcon]::Error)
}
finally {
    Close-AllWindows
}
