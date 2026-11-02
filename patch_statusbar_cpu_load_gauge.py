#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""为 useesee/SMCAMDProcessor 菜单栏添加 CPU Load 水位图与详细提示框（中央为1分钟Load，外围为15/5分钟双圆环）。

用法：
  cd /path/to/SMCAMDProcessor
  python3 /path/to/patch_statusbar_cpu_load_gauge.py --dry-run
  python3 /path/to/patch_statusbar_cpu_load_gauge.py

脚本以 GitHub main 分支当前 StatusbarController.swift 为严格基线；
所有锚点先校验、逐项修改内存副本、执行后置检查，最后才备份并写入。
不修改 ProcessorModel、驱动、Xcode 工程或 Info.plist。
"""
from __future__ import annotations

from pathlib import Path
import hashlib
import shutil
import sys
from typing import NoReturn

ROOT = Path.cwd()
SOURCE_PATH = ROOT / "AMD Power Gadget" / "StatusbarController.swift"
BACKUP_PATH = SOURCE_PATH.with_suffix(SOURCE_PATH.suffix + ".before-cpu-load-gauge.bak")
DRY_RUN = "--dry-run" in sys.argv[1:]

# GitHub blob SHA for AMD Power Gadget/StatusbarController.swift at main commit
# 2a6fff09559a42a9907fb2dd4c87695765ce46a4.
EXPECTED_GIT_BLOB_SHA = "ecca371eeb01ffb29e1bf6093f7f7eecda542444"
PATCH_MARKER = "BEGIN statusbar-cpu-load-gauge patch"


def fail(message: str) -> NoReturn:
    print("ERROR:", message, file=sys.stderr)
    raise SystemExit(1)


def git_blob_sha1(data: bytes) -> str:
    header = f"blob {len(data)}\0".encode("ascii")
    return hashlib.sha1(header + data).hexdigest()


def anchor(source: str, needle: str, label: str) -> int:
    """确认锚点严格出现一次并返回偏移。"""
    count = source.count(needle)
    if count != 1:
        fail(f"功能{label}：锚点应出现 1 次，实际 {count} 次；停止，未写入源文件。")
    print(f"anchor OK: 功能{label}")
    return source.index(needle)


def replace(source: str, old: str, new: str, label: str) -> str:
    """校验锚点后只替换一次，并核对替换结果。"""
    index = anchor(source, old, label)
    result = source[:index] + new + source[index + len(old):]
    if new not in result:
        fail(f"功能{label}：替换后校验失败。")
    print(f"check OK: 功能{label}")
    return result


def replacement(source: str, old: str, new: str, label: str) -> str:
    """保留项目补丁脚本使用的 replacement 接口。"""
    return replace(source, old, new, label)


def addition(source: str, needle: str, extra: str, label: str, *, before: bool = False) -> str:
    """校验锚点后插入内容；before=True 时插入到锚点之前。"""
    index = anchor(source, needle, label)
    if before:
        result = source[:index] + extra + source[index:]
    else:
        end = index + len(needle)
        result = source[:end] + extra + source[end:]
    if extra not in result:
        fail(f"功能{label}：插入后校验失败。")
    print(f"check OK: 功能{label}")
    return result


def replace_between(source: str, start: str, end: str, new_body: str, label: str) -> str:
    """校验首尾锚点，替换两者之间的整个代码段。new_body 必须含起始声明。"""
    start_index = anchor(source, start, label + "起点")
    end_index = anchor(source, end, label + "终点")
    if end_index <= start_index:
        fail(f"功能{label}：结束锚点位于起点之前。")
    result = source[:start_index] + new_body.rstrip() + "\n\n" + source[end_index:]
    print(f"check OK: 功能{label}")
    return result


def apply_patch(source: str) -> str:
    if PATCH_MARKER in source:
        fail("检测到 CPU Load 水位图补丁标记；拒绝重复应用。请先恢复原始备份。")

    # 1. 集中管理布局：频率文本右侧 4pt 放置 22pt Load 图；水位圆与5分钟环净距1pt。
    source = addition(
        source,
        "// BEGIN statusbar-cpu-gpu-tooltip patch (2026-10-29)\n",
        "// BEGIN statusbar-cpu-load-gauge patch (2026-10-30)\n",
        "CPU Load 功能标记",
    )
    source = addition(
        source,
        "    static let frequencyBottomY: CGFloat = -1\n",
        """    // Load 图放在 CPU 频率数值右侧；频率宽度是集中管理的布局预留值。
    static let frequencyValueWidth: CGFloat = 20
    static let loadIndicatorSize: CGFloat = 22
    static let loadFrequencyGap: CGFloat = 4
    static var loadIndicatorX: CGFloat { frequencyValueX + frequencyValueWidth + loadFrequencyGap }
    static let loadRingWidth: CGFloat = 1.5
    static let loadRingGap: CGFloat = 1.0
    static let loadOuterRingRadius: CGFloat = 10.0
    // 水位圆描边与 5 分钟内环的实际绘制边缘保持 1pt 间距。
    static let loadWaterRingGap: CGFloat = 1.0
    static let loadWaterOutlineWidth: CGFloat = 0.5
    static var loadWaterInset: CGFloat {
        let innerRingCenterRadius = loadOuterRingRadius - loadRingWidth - loadRingGap
        let innerRingInnerEdge = innerRingCenterRadius - loadRingWidth / 2
        // 描边向外扩展半个线宽，因此半径计算时扣除半个描边宽度。
        let waterRadius = innerRingInnerEdge - loadWaterRingGap - loadWaterOutlineWidth / 2
        return (loadIndicatorSize - waterRadius * 2) / 2
    }
    static let loadMaximum: Double = 16.0
    static let loadThreshold: Double = 8.0
    static let loadTooltipWidth: CGFloat = 128
    static let loadTooltipFontSize: CGFloat = 12
    static let loadTooltipRowHeight: CGFloat = 17
    static let loadTooltipMargin: CGFloat = 8
""",
        "Load 图尺寸、比例阈值和提示框布局参数",
    )
    source = replacement(
        source,
        "    static let powerTemperatureX: CGFloat = 36\n",
        "    static var powerTemperatureX: CGFloat { loadIndicatorX + loadIndicatorSize + 4 }\n",
        "Load 图后的功率温度布局顺延",
    )

    # 2. CPU 快照仅保留 Load、Nice 和逐核心利用率；不单独计算最高核心。
    cpu_snapshot = r'''private struct CPUSnapshot {
    let systemPercent: Double
    let userPercent: Double
    let idlePercent: Double
    let nicePercent: Double
    let gpuPercent: Double?
    let load1: Double
    let load5: Double
    let load15: Double
    /// 中央水位直接使用 1 分钟系统 Load。
    /// 驱动 selector 6 返回的物理核心忙碌比例，换算成百分比；nil 表示该核心本次不可读。
    let perCoreUsagePercent: [Double?]

    static let zero = CPUSnapshot(
        systemPercent: 0, userPercent: 0, idlePercent: 100, nicePercent: 0,
        gpuPercent: nil, load1: 0, load5: 0, load15: 0,
        perCoreUsagePercent: []
    )
}'''
    source = replace_between(
        source,
        "private struct CPUSnapshot {\n",
        "private enum GPUSampler {\n",
        cpu_snapshot,
        "CPU 快照字段扩展",
    )

    # 3. 只在原有 1 秒采样函数内调用一次 selector 6；Nice 从同一组 Mach ticks 拆出。
    cpu_sampler = r'''private enum CPUUsageSampler {
    private static var previousTicks: [UInt32]?

    static func sample() -> CPUSnapshot {
        let gpu = GPUSampler.samplePercent()
        var averages = [Double](repeating: 0, count: 3)
        let averageCount = averages.withUnsafeMutableBufferPointer { buffer -> Int32 in
            guard let base = buffer.baseAddress else { return 0 }
            return getloadavg(base, 3)
        }

        let validLoadCount = max(0, min(3, Int(averageCount)))
        let sanitizedLoads: [Double?] = (0..<3).map { index in
            guard index < validLoadCount else { return nil }
            let value = averages[index]
            return value.isFinite && value >= 0 ? value : nil
        }
        let load1 = sanitizedLoads[0] ?? 0
        let load5 = sanitizedLoads[1] ?? 0
        let load15 = sanitizedLoads[2] ?? 0
        // 不再计算三段 Load 的平均值；中央水位直接使用 load1。

        // selector 6 是项目现有驱动接口：每个物理核心返回 0...1 的平均忙碌比例。
        // 直接调用同一 selector，避免 getLoadIndex() 在驱动返回空数组时的闭区间切片风险。
        // 本调用每个状态栏采样周期只执行一次，不启用额外 Timer 或 shell 进程。
        let model = ProcessorModel.shared
        let coreCount = max(0, model.getNumOfCore())
        let rawCoreLoads = coreCount > 0 ? model.kernelGetFloats(count: coreCount, selector: 6) : []
        let perCoreUsage: [Double?] = (0..<coreCount).map { index in
            guard index < rawCoreLoads.count else { return nil }
            let raw = Double(rawCoreLoads[index])
            guard raw.isFinite, raw >= 0 else { return nil }
            return min(100.0, max(0.0, raw * 100.0))
        }

        var info = host_cpu_load_info_data_t()
        var count = mach_msg_type_number_t(
            MemoryLayout<host_cpu_load_info_data_t>.size / MemoryLayout<integer_t>.size
        )
        let host = mach_host_self()
        defer { mach_port_deallocate(mach_task_self_, host) }
        let result = withUnsafeMutablePointer(to: &info) { pointer in
            pointer.withMemoryRebound(to: integer_t.self, capacity: Int(count)) {
                host_statistics(host, HOST_CPU_LOAD_INFO, $0, &count)
            }
        }
        guard result == KERN_SUCCESS else {
            return CPUSnapshot(
                systemPercent: 0, userPercent: 0, idlePercent: 100, nicePercent: 0,
                gpuPercent: gpu, load1: load1, load5: load5, load15: load15,
                perCoreUsagePercent: perCoreUsage
            )
        }

        // host_cpu_load_info_data_t 的顺序：USER、SYSTEM、IDLE、NICE。
        let current = [info.cpu_ticks.0, info.cpu_ticks.1, info.cpu_ticks.2, info.cpu_ticks.3]
        var systemPercent = 0.0
        var userPercent = 0.0
        var idlePercent = 100.0
        var nicePercent = 0.0
        if let previous = previousTicks, previous.count == current.count {
            let deltas = zip(previous, current).map { Double($1 &- $0) }
            let total = deltas.reduce(0, +)
            if total > 0 {
                systemPercent = deltas[1] / total * 100.0
                nicePercent = deltas[3] / total * 100.0
                // 保持现有 CPU 饼图口径：User 扇区继续包含 Nice。
                userPercent = (deltas[0] + deltas[3]) / total * 100.0
                idlePercent = deltas[2] / total * 100.0
            }
        }
        previousTicks = current

        return CPUSnapshot(
            systemPercent: systemPercent,
            userPercent: userPercent,
            idlePercent: idlePercent,
            nicePercent: nicePercent,
            gpuPercent: gpu,
            load1: load1,
            load5: load5,
            load15: load15,
            perCoreUsagePercent: perCoreUsage
        )
    }
}'''
    source = replace_between(
        source,
        "private enum CPUUsageSampler {\n",
        "private final class MemoryColorDotView: NSView {\n",
        cpu_sampler,
        "Nice、核心负载和 Load 同周期采样",
    )

    # 4. 独立提示框：全部点默认 labelColor，顺序固定，核心数量按实际物理核心数生成。
    load_tooltip = r'''private final class LoadTooltipViewController: NSViewController {
    private var labelFields: [NSTextField] = []
    private var valueFields: [NSTextField] = []
    private var coreCount = -1

    override func loadView() {
        rebuildRows(coreCount: max(0, ProcessorModel.shared.getNumOfCore()))
    }

    private func rebuildRows(coreCount newCoreCount: Int) {
        coreCount = max(0, newCoreCount)
        labelFields.removeAll(keepingCapacity: true)
        valueFields.removeAll(keepingCapacity: true)

        let rowCount = 4 + coreCount
        let height = CGFloat(rowCount) * StatusbarLayout.loadTooltipRowHeight
            + StatusbarLayout.loadTooltipMargin * 2
        let content = NSView(frame: NSRect(
            x: 0, y: 0,
            width: StatusbarLayout.loadTooltipWidth,
            height: height
        ))

        for index in 0..<rowCount {
            let y = height - StatusbarLayout.loadTooltipMargin
                - CGFloat(index + 1) * StatusbarLayout.loadTooltipRowHeight
            let dot = MemoryColorDotView(frame: NSRect(x: 8, y: y + 4.5, width: 8, height: 8))
            dot.color = NSColor.labelColor
            content.addSubview(dot)

            let label = NSTextField(labelWithString: "")
            label.frame = NSRect(x: 20, y: y, width: 72, height: 16)
            label.font = NSFont.systemFont(ofSize: StatusbarLayout.loadTooltipFontSize, weight: .regular)
            label.textColor = NSColor.labelColor
            label.alignment = .left
            label.lineBreakMode = .byTruncatingTail
            content.addSubview(label)
            labelFields.append(label)

            let value = NSTextField(labelWithString: "--")
            value.frame = NSRect(x: 92, y: y, width: 28, height: 16)
            value.font = NSFont.systemFont(ofSize: StatusbarLayout.loadTooltipFontSize, weight: .regular)
            value.textColor = NSColor.labelColor
            value.alignment = .right
            value.lineBreakMode = .byTruncatingTail
            content.addSubview(value)
            valueFields.append(value)
        }
        view = content
    }

    func update(snapshot: CPUSnapshot) {
        _ = self.view
        if coreCount != snapshot.perCoreUsagePercent.count {
            rebuildRows(coreCount: snapshot.perCoreUsagePercent.count)
        }

        // 12pt 字体、128pt 总宽度；Load 保留一位小数，利用率取整数。
        // 15/5 分钟圆点复用 memoryPressureRingColor；1 分钟圆点复用 wiredColor。
        var rows: [(String, String, NSColor)] = [
            ("15分钟Load：", String(format: "%.1f", snapshot.load15), StatusbarLayout.memoryPressureRingColor),
            ("5分钟Load：", String(format: "%.1f", snapshot.load5), StatusbarLayout.memoryPressureRingColor),
            ("1分钟Load：", String(format: "%.1f", snapshot.load1), StatusbarLayout.wiredColor),
            ("Nice 使用率：", String(format: "%.0f%%", snapshot.nicePercent), NSColor.labelColor)
        ]
        for (index, usage) in snapshot.perCoreUsagePercent.enumerated() {
            let text = usage.map { String(format: "%.0f%%", $0) } ?? "--%"
            rows.append(("核心 \(index + 1)：", text, NSColor.labelColor))
        }

        let dots = view.subviews.compactMap { $0 as? MemoryColorDotView }
        for index in 0..<min(rows.count, min(labelFields.count, valueFields.count)) {
            if labelFields[index].stringValue != rows[index].0 {
                labelFields[index].stringValue = rows[index].0
            }
            if valueFields[index].stringValue != rows[index].1 {
                valueFields[index].stringValue = rows[index].1
            }
            if index < dots.count { dots[index].color = rows[index].2 }
        }
    }
}'''
    source = addition(
        source,
        "// END statusbar-fan-memory patch (2026-10-22)\n",
        "\n" + load_tooltip + "\n",
        "新增 CPU Load 详细提示框",
        before=True,
    )

    # 5. StatusbarView 的状态、Popover 和 tracking area。
    source = addition(
        source,
        "    private var cpuTrackingArea: NSTrackingArea?\n",
        "    private var loadPopover: NSPopover?\n"
        "    private var loadTooltipController: LoadTooltipViewController?\n"
        "    private var loadTrackingArea: NSTrackingArea?\n",
        "Load 提示框状态字段",
    )
    source = replacement(
        source,
        "    private enum TooltipKind: Equatable { case memory, cpu }\n",
        "    private enum TooltipKind: Equatable { case memory, cpu, load }\n",
        "提示框类型增加 Load",
    )

    # 6. 创建 Load Popover，复用现有位置检测器，不增加常驻计时器。
    setup_anchor = "        cpuController.update(snapshot: cpuSnapshot)\n"
    load_setup = r'''

        let loadController = LoadTooltipViewController(nibName: nil, bundle: nil)
        let loadPopover = NSPopover()
        loadPopover.behavior = .transient
        loadPopover.contentViewController = loadController
        self.loadTooltipController = loadController
        self.loadPopover = loadPopover
        loadPopover.contentSize = loadController.view.frame.size
'''.replace("\\n", "\n")
    source = addition(source, setup_anchor, load_setup, "创建 Load Popover")

    # 7. 计算图形区域，并在布局/窗口变化时刷新 tracking area。
    cpu_rect = r'''    private var cpuPieRect: NSRect {
        NSRect(
            x: StatusbarLayout.cpuPieX,
            y: max(0, (bounds.height - StatusbarLayout.cpuPieSize) / 2.0),
            width: StatusbarLayout.cpuPieSize,
            height: StatusbarLayout.cpuPieSize
        )
    }
'''
    load_rect = r'''    private var loadIndicatorRect: NSRect {
        NSRect(
            x: StatusbarLayout.loadIndicatorX,
            y: max(0, (bounds.height - StatusbarLayout.loadIndicatorSize) / 2.0),
            width: StatusbarLayout.loadIndicatorSize,
            height: StatusbarLayout.loadIndicatorSize
        )
    }
'''
    source = addition(source, cpu_rect, "\n" + load_rect, "Load 图绘制区域")

    layout_anchor = "        refreshMemoryTrackingArea()\n        refreshCPUTrackingArea()\n    }\n\n    override func viewDidMoveToWindow()"
    layout_replacement = "        refreshMemoryTrackingArea()\n        refreshCPUTrackingArea()\n        refreshLoadTrackingArea()\n    }\n\n    override func viewDidMoveToWindow()"
    source = replacement(source, layout_anchor, layout_replacement, "布局变化刷新 Load tracking area")
    window_anchor = "    override func viewDidMoveToWindow() {\n        super.viewDidMoveToWindow()\n        refreshMemoryTrackingArea()\n        refreshCPUTrackingArea()\n    }"
    window_replacement = "    override func viewDidMoveToWindow() {\n        super.viewDidMoveToWindow()\n        refreshMemoryTrackingArea()\n        refreshCPUTrackingArea()\n        refreshLoadTrackingArea()\n    }"
    source = replacement(source, window_anchor, window_replacement, "窗口变化刷新 Load tracking area")

    # 8. 新增 Load tracking area。
    tracking_anchor = "    override func mouseEntered(with event: NSEvent) {\n"
    load_tracking = r'''    private func refreshLoadTrackingArea() {
        if let oldArea = loadTrackingArea {
            removeTrackingArea(oldArea)
            loadTrackingArea = nil
        }
        guard bounds.height >= StatusbarLayout.loadIndicatorSize else { return }
        let area = NSTrackingArea(
            rect: loadIndicatorRect.insetBy(dx: -2, dy: -2),
            options: [.mouseEnteredAndExited, .activeAlways],
            owner: self,
            userInfo: nil
        )
        loadTrackingArea = area
        addTrackingArea(area)
    }

'''
    source = addition(source, tracking_anchor, load_tracking, "Load 图鼠标跟踪区域", before=True)

    mouse_anchor = "        if let area = cpuTrackingArea, event.trackingArea === area {\n            cpuTooltipController?.update(snapshot: cpuSnapshot)\n            showTooltip(kind: .cpu)\n            return\n        }\n"
    mouse_addition = "\n        if let area = loadTrackingArea, event.trackingArea === area {\n            loadTooltipController?.update(snapshot: cpuSnapshot)\n            if let controller = loadTooltipController, let popover = loadPopover {\n                popover.contentSize = controller.view.frame.size\n            }\n            showTooltip(kind: .load)\n            return\n        }\n"
    source = addition(source, mouse_anchor, mouse_addition, "Load 图悬停显示提示框")

    # 9. 把 Load 接入同一个 0.20 秒弹窗位置检测器。
    switch_anchor = "        case .cpu:\n            guard let popover = cpuPopover else { return }\n            targetPopover = popover\n            anchorRect = cpuPieRect\n        }\n"
    switch_replacement = "        case .cpu:\n            guard let popover = cpuPopover else { return }\n            targetPopover = popover\n            anchorRect = cpuPieRect\n        case .load:\n            guard let popover = loadPopover else { return }\n            targetPopover = popover\n            anchorRect = loadIndicatorRect\n        }\n"
    source = replacement(source, switch_anchor, switch_replacement, "Load Popover 复用显示入口")

    position_anchor = "        let anchorRect = (kind == .memory) ? memoryPieRect : cpuPieRect\n"
    position_replacement = """        let anchorRect: NSRect
        switch kind {
        case .memory: anchorRect = memoryPieRect
        case .cpu: anchorRect = cpuPieRect
        case .load: anchorRect = loadIndicatorRect
        }
"""
    source = replacement(source, position_anchor, position_replacement, "Load Popover 复用位置检测")

    close_anchor = "        if let popover = cpuPopover, popover.isShown { popover.performClose(nil) }\n        stopTooltipPositionMonitor()\n"
    close_replacement = "        if let popover = cpuPopover, popover.isShown { popover.performClose(nil) }\n        if let popover = loadPopover, popover.isShown { popover.performClose(nil) }\n        stopTooltipPositionMonitor()\n"
    source = replacement(source, close_anchor, close_replacement, "关闭状态栏时关闭 Load 提示框")

    # 10. 每秒复用同一份 CPU 快照更新提示框；不创建第二个采样周期。
    cpu_update_anchor = "        cpuTooltipController?.update(snapshot: cpu)\n"
    cpu_update_addition = """        // 隐藏状态不重复刷新 tooltip 子视图；仅在 Popover 显示期间更新行值/尺寸。
        if loadPopover?.isShown == true {
            loadTooltipController?.update(snapshot: cpu)
            if let controller = loadTooltipController, let popover = loadPopover {
                let desiredSize = controller.view.frame.size
                if popover.contentSize != desiredSize {
                    popover.contentSize = desiredSize
                }
            }
        }
"""
    source = addition(source, cpu_update_anchor, cpu_update_addition, "同周期刷新 Load 提示框")

    # 11. 绘制两条同心环和中央圆形水位。环从外到内是 15m、5m；中央为 1m。
    frequency_to_power_anchor = "        drawDoubleCompactValue(\n            up: \"\\(Int(round(pwr)))ᵂ\""
    source = addition(source, frequency_to_power_anchor, "        drawLoadIndicator()\n\n", "频率数值后绘制 Load 图", before=True)

    draw_load = r'''    private func drawLoadIndicator() {
        let rect = loadIndicatorRect
        let center = NSPoint(x: rect.midX, y: rect.midY)
        let outerRadius = StatusbarLayout.loadOuterRingRadius
        let ringStep = StatusbarLayout.loadRingWidth + StatusbarLayout.loadRingGap
        let ringValues: [(Double, CGFloat)] = [
            (cpuSnapshot.load15, outerRadius),
            (cpuSnapshot.load5, outerRadius - ringStep)
        ]

        for (value, radius) in ringValues {
            let ring = NSBezierPath(ovalIn: NSRect(
                x: center.x - radius, y: center.y - radius,
                width: radius * 2.0, height: radius * 2.0
            ))
            ring.lineWidth = StatusbarLayout.loadRingWidth
            StatusbarLayout.memoryPressureTrackColor.setStroke()
            ring.stroke()

            let bounded = min(StatusbarLayout.loadMaximum, max(0.0, value))
            let progress = bounded / StatusbarLayout.loadMaximum
            if progress > 0 {
                let arc = NSBezierPath()
                arc.lineWidth = StatusbarLayout.loadRingWidth
                arc.lineCapStyle = .round
                arc.appendArc(
                    withCenter: center,
                    radius: radius,
                    startAngle: 90,
                    endAngle: CGFloat(90.0 - 360.0 * progress),
                    clockwise: true
                )
                let color = value > StatusbarLayout.loadThreshold
                    ? StatusbarLayout.highlightColor
                    : StatusbarLayout.memoryPressureRingColor
                color.setStroke()
                arc.stroke()
            }
        }

        // 中央水位直接使用 1 分钟系统 Load。
        // 空余区域保持透明，不能先填满整个圆。
        // 水位圆描边与 5 分钟内环的实际绘制边缘净距为 1pt。
        let waterRect = rect.insetBy(dx: StatusbarLayout.loadWaterInset, dy: StatusbarLayout.loadWaterInset)
        let waterCircle = NSBezierPath(ovalIn: waterRect)

        let waterValue = min(StatusbarLayout.loadMaximum, max(0.0, cpuSnapshot.load1))
        let waterRatio = waterValue / StatusbarLayout.loadMaximum
        if waterRatio > 0 {
            NSGraphicsContext.saveGraphicsState()
            // 先裁剪为圆形容器，再只填充与 Load 比例相等的底部矩形。
            waterCircle.addClip()
            let waterFillHeight = waterRect.height * CGFloat(waterRatio)
            // 默认 NSView 坐标系 minY 为底部；flipped 坐标系 maxY 为底部。
            let waterFillY = self.isFlipped
                ? waterRect.maxY - waterFillHeight
                : waterRect.minY
            let waterFillRect = NSRect(
                x: waterRect.minX,
                y: waterFillY,
                width: waterRect.width,
                height: waterFillHeight
            )
            let waterColor = cpuSnapshot.load1 > StatusbarLayout.loadThreshold
                ? StatusbarLayout.highlightColor
                : StatusbarLayout.wiredColor
            waterColor.setFill()
            NSBezierPath(rect: waterFillRect).fill()
            NSGraphicsContext.restoreGraphicsState()
        }

        // 仅描边容器，不填充整个圆形背景；因此可见填充面积严格随 load1 / 16 变化。
        waterCircle.lineWidth = StatusbarLayout.loadWaterOutlineWidth
        StatusbarLayout.memoryPressureTrackColor.setStroke()
        waterCircle.stroke()
    }

'''
    source = addition(source, "    private func drawMemoryPie() {\n", draw_load, "绘制 15/5 分钟 Load 双环和 1 分钟水位", before=True)

    # 12. Load 采样只读取 Load、Mach CPU ticks 和驱动每核心负载，不额外读取封装温度/功率。

    return source


def verify_result(source: str) -> None:
    checks = {
        "patch marker": PATCH_MARKER,
        "layout 4pt gap": "static let loadFrequencyGap: CGFloat = 4",
        "22pt indicator": "static let loadIndicatorSize: CGFloat = 22",
        "load scale": "static let loadMaximum: Double = 16.0",
        "load threshold": "static let loadThreshold: Double = 8.0",
        "ring spacing": "static let loadRingGap: CGFloat = 1.0",
        "water-to-inner-ring gap": "static let loadWaterRingGap: CGFloat = 1.0",
        "water outline width included in gap calculation": "innerRingInnerEdge - loadWaterRingGap - loadWaterOutlineWidth / 2",
        "water inset derived from indicator size": "return (loadIndicatorSize - waterRadius * 2) / 2",
        "water fill height follows load ratio": "let waterFillHeight = waterRect.height * CGFloat(waterRatio)",
        "water fill clipped to circular container": "waterCircle.addClip()",
        "water fills from bottom in both coordinate systems": "let waterFillY = self.isFlipped",
        "empty water area is not filled as a full disk": "// 空余区域保持透明，不能先填满整个圆。",
        "two rings only": "(cpuSnapshot.load5, outerRadius - ringStep)",
        "central 1-minute load": "cpuSnapshot.load1",
        "Nice percentage": "let nicePercent: Double",
        "per-core sample": "model.kernelGetFloats(count: coreCount, selector: 6)",
        "tooltip rows exclude highest-core line": "let rowCount = 4 + coreCount",
        "15-minute tooltip dot color": 'StatusbarLayout.memoryPressureRingColor',
        "5-minute tooltip dot color": 'StatusbarLayout.memoryPressureRingColor',
        "1-minute tooltip dot color": 'StatusbarLayout.wiredColor',
        "load tooltip": "private final class LoadTooltipViewController",
        "load tracking area": "private func refreshLoadTrackingArea()",
        "load tooltip kind": "case memory, cpu, load",
        "load drawing": "private func drawLoadIndicator()",
        "existing one-second update": "Timer.scheduledTimer(withTimeInterval: 1, repeats: true",
        "existing popup monitor": "Timer(timeInterval: 0.20, repeats: true)",
        "same-cycle sampler": "let cpu = CPUUsageSampler.sample()",
    }
    for label, needle in checks.items():
        if needle not in source:
            fail(f"最终校验失败：缺少 {label}（{needle}）。")
        print(f"check OK: 功能最终验证-{label}")

    if source.count(PATCH_MARKER) != 1:
        fail("最终校验失败：CPU Load 补丁标记数量不是 1。")
    load_patch = source[source.index(PATCH_MARKER):]
    for token in ["averageLoad", "packageTemperature", "packagePower", "封装温度：", "封装功率："]:
        if token in load_patch:
            fail(f"最终校验失败：Load 功能仍残留已删除字段/标签 {token}。")
    for token in ["highestCoreUsagePercent", "highestCoreUsage", "最高核心："]:
        if token in load_patch:
            fail(f"最终校验失败：Load 功能仍残留已删除的最高核心计算/提示字段 {token}。")
    if "(cpuSnapshot.load1, outerRadius - 2.0 * ringStep)" in load_patch:
        fail("最终校验失败：1分钟 Load 仍被绘制为圆环。")
    if "waterCircle.fill()" in load_patch or "waterCircle.fill(" in load_patch:
        fail("最终校验失败：水位容器被无条件填满，无法按 Load 比例显示。")
    if "let waterFillHeight = waterRect.height * CGFloat(waterRatio)" not in load_patch:
        fail("最终校验失败：水位填充高度未绑定 waterRatio。")
    if "NSBezierPath(rect: waterFillRect).fill()" not in load_patch:
        fail("最终校验失败：没有找到按 waterFillRect 填充比例水位的绘制语句。")
    if source.count("Timer.scheduledTimer(withTimeInterval: 1, repeats: true") != 1:
        fail("最终校验失败：常驻 1 秒采样 Timer 数量异常。")
    if source.count("Timer(timeInterval: 0.20, repeats: true)") != 1:
        fail("最终校验失败：提示框位置检测 Timer 数量异常，不能增加第二个检测器。")
    if "Process()" in source[source.index("private struct CPUSnapshot"):source.index("private final class MemoryColorDotView")]:
        fail("最终校验失败：CPU Load 采样代码不应新增 shell 子进程。")
    if "private func refreshLoadTrackingArea()" not in source:
        fail("最终校验失败：Load tracking area 不存在。")
    print("check OK: 功能最终验证-未增加常驻采样 Timer")
    print("check OK: 功能最终验证-未增加 CPU shell 子进程")


def main() -> None:
    if not SOURCE_PATH.is_file():
        fail("未找到 AMD Power Gadget/StatusbarController.swift。请在仓库根目录运行脚本。")

    original_bytes = SOURCE_PATH.read_bytes()
    actual_sha = git_blob_sha1(original_bytes)
    if actual_sha != EXPECTED_GIT_BLOB_SHA:
        fail(
            "源文件不是本脚本对应的 GitHub main 基线。\n"
            f"期望 Git blob SHA：{EXPECTED_GIT_BLOB_SHA}\n"
            f"实际 Git blob SHA：{actual_sha}\n"
            "为防止覆盖其他修改，脚本已停止；请先核对分支/本地改动。"
        )
    print("check OK: 功能原始源码 SHA-1 与 GitHub main 基线一致")

    original = original_bytes.decode("utf-8")
    if DRY_RUN:
        print("模式：dry-run；只在内存中应用补丁并校验，不写入、不创建备份。")
    elif BACKUP_PATH.exists():
        fail(f"备份已存在：{BACKUP_PATH}。拒绝覆盖；请先核对并移走旧备份。")

    patched = apply_patch(original)
    verify_result(patched)
    patched_bytes = patched.encode("utf-8")

    if DRY_RUN:
        print("DRY-RUN OK: 全部锚点及后置检查通过；源文件未修改。")
        return

    # 仅在全部锚点和内存后置检查成功后备份，再写入。
    shutil.copy2(SOURCE_PATH, BACKUP_PATH)
    try:
        SOURCE_PATH.write_bytes(patched_bytes)
        written = SOURCE_PATH.read_bytes().decode("utf-8")
        verify_result(written)
        if written != patched:
            fail("写入后回读内容与内存补丁不一致。")
    except BaseException as exc:
        # 包括 fail() 抛出的 SystemExit；写入后的任意检查失败都先恢复备份。
        shutil.copy2(BACKUP_PATH, SOURCE_PATH)
        fail(f"写入或回读检查失败，已从备份恢复原文件：{exc}")

    print("PATCH OK: 按 load1 / 16 从底部按比例填充的1分钟 Load 水位、15/5分钟双圆环及不含最高核心行的提示框已写入 StatusbarController.swift。")
    print(f"BACKUP: {BACKUP_PATH}")
    print("下一步：使用 Xcode 编译，并在目标 macOS 上观察菜单栏尺寸、每核心百分比和悬停关闭行为。")
    print("注意：Python 锚点/结构校验不等同于 Xcode 编译或实机验证。")


if __name__ == "__main__":
    main()
