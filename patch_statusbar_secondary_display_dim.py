#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Patch AMD Power Gadget so custom menu-bar metrics dim on inactive displays.

Run from the repository root:
    python3 patch_statusbar_secondary_display_dim.py

Only AMD Power Gadget/StatusbarController.swift is modified.
A timestamped backup is created beside the source file before writing.
"""

from datetime import datetime
from pathlib import Path
import shutil
import sys

ROOT = Path.cwd()
SOURCE_PATH = ROOT / "AMD Power Gadget" / "StatusbarController.swift"
PATCH_MARKER = "// BEGIN secondary-display-dim patch (2026-10-30)"


def fail(message: str) -> "NoReturn":
    print(f"ERROR: {message}", file=sys.stderr)
    raise SystemExit(1)


def anchor(source: str, expected: str, feature: str, count: int = 1) -> str:
    """Validate an exact source anchor and report it before any replacement."""
    actual = source.count(expected)
    if actual != count:
        fail(
            f"功能{feature}锚点数量不符：期望 {count} 处，实际 {actual} 处。\n"
            f"请确认当前 StatusbarController.swift 是否与目标源码版本一致。"
        )
    print(f"anchor OK: 功能{feature}")
    return expected


def replacement(source: str, old: str, new: str, feature: str) -> str:
    """Replace exactly one already-validated source block."""
    anchor(source, old, feature)
    if not new:
        fail(f"功能{feature}的新代码为空，拒绝替换。")
    result = source.replace(old, new, 1)
    if result == source:
        fail(f"功能{feature}替换后源码没有变化，停止。")
    print(f"check OK: 功能{feature}替换完成")
    return result


def addition(source: str, insertion_anchor: str, added_text: str, feature: str) -> str:
    """Insert code immediately after one validated anchor."""
    anchor(source, insertion_anchor, feature)
    if not added_text:
        fail(f"功能{feature}的插入代码为空，拒绝继续。")
    result = source.replace(insertion_anchor, insertion_anchor + added_text, 1)
    if result == source:
        fail(f"功能{feature}插入后源码没有变化，停止。")
    print(f"check OK: 功能{feature}代码已插入")
    return result


def replace(source: str, old: str, new: str, feature: str) -> str:
    """Named wrapper matching the original project's patch-script style."""
    return replacement(source, old, new, feature)


def verify_patched_source(source: str) -> None:
    required = {
        "状态栏鼠标命中区域": "override func hitTest(_ point: NSPoint) -> NSView?",
        "首击响应": "override func acceptsFirstMouse(for event: NSEvent?) -> Bool",
        "左键点击转发": "override func mouseUp(with event: NSEvent)",
        "右键点击转发": "override func rightMouseUp(with event: NSEvent)",
        "状态栏自定义视图宿主": "statusItem.view = view",
        "自定义视图图层合成": "view.wantsLayer = true",
        "左键动作绑定": "view.onLeftMouseUp =",
        "右键菜单绑定": "view.onRightMouseUp =",
    }
    for feature, token in required.items():
        if source.count(token) != 1:
            fail(f"修改后检查失败：功能{feature}的代码标记不存在或重复。")
        print(f"check OK: 功能{feature}")

    if "statusItem.button?.addSubview(view)" in source:
        fail("修改后检查失败：旧的 button.addSubview(view) 挂载方式仍然存在。")
    if "statusItem.button?.target = self" in source:
        fail("修改后检查失败：旧的 NSStatusBarButton target/action 绑定仍然存在。")
    if PATCH_MARKER not in source:
        fail("修改后检查失败：补丁标记缺失。")
    print("check OK: 功能旧挂载方式已清除")


def main() -> None:
    if not SOURCE_PATH.is_file():
        fail(
            "请在仓库根目录运行；未找到：\n"
            f"  {SOURCE_PATH}\n"
            "预期仓库：useesee/SMCAMDProcessor"
        )

    original = SOURCE_PATH.read_text(encoding="utf-8")
    if PATCH_MARKER in original or "statusItem.view = view" in original:
        fail("检测到该修复已应用或文件已采用 NSStatusItem.view，拒绝重复打补丁。")

    patched = original

    # Step 1: Give the custom NSView its own click handling. NSStatusItem.view
    # replaces NSStatusItem.button's automatic target/action path.
    class_anchor = "fileprivate class StatusbarView: NSView {\n"
    event_handlers = '''\n    // BEGIN secondary-display-dim patch (2026-10-30)\n    // NSStatusItem.view owns mouse handling; keep the decorative fan subview\n    // from intercepting clicks intended for this full-width status item.\n    var onLeftMouseUp: (() -> Void)?\n    var onRightMouseUp: (() -> Void)?\n\n    override func hitTest(_ point: NSPoint) -> NSView? {\n        let localPoint = superview.map { convert(point, from: $0) } ?? point\n        return bounds.contains(localPoint) ? self : nil\n    }\n\n    override func acceptsFirstMouse(for event: NSEvent?) -> Bool { true }\n\n    override func mouseDown(with event: NSEvent) {}\n\n    override func mouseUp(with event: NSEvent) {\n        let localPoint = convert(event.locationInWindow, from: nil)\n        guard bounds.contains(localPoint) else { return }\n        onLeftMouseUp?()\n    }\n\n    override func rightMouseDown(with event: NSEvent) {}\n\n    override func rightMouseUp(with event: NSEvent) {\n        let localPoint = convert(event.locationInWindow, from: nil)\n        guard bounds.contains(localPoint) else { return }\n        onRightMouseUp?()\n    }\n    // END secondary-display-dim patch (2026-10-30)\n'''
    patched = addition(
        patched,
        class_anchor,
        event_handlers,
        "StatusbarView自定义鼠标事件分发入口",
    )

    # Step 2: Replace the NSStatusBarButton subview approach with the legacy
    # NSStatusItem.view hook. It is deprecated from macOS 10.14, but remains
    # available for this project's macOS 10.13 deployment target.
    old_host_block = '''        statusItem.button?.wantsLayer = true\n        statusItem.button?.addSubview(view)\n\n        statusItem.button?.target = self\n        statusItem.button?.action = #selector(itemClicked)\n        statusItem.button?.sendAction(on: [.leftMouseUp, .rightMouseUp])\n\n        statusItem.length = StatusbarLayout.itemWidth\n        view.frame = statusItem.button!.bounds\n'''
    new_host_block = '''        // NSStatusItem.view lets AppKit apply its secondary-display disabled\n        // appearance to the complete custom view. The API is deprecated from\n        // macOS 10.14, but is retained to support the app's macOS 10.13 target.\n        view.onLeftMouseUp = { [weak self] in\n            self?.itemClicked(eventType: .leftMouseUp)\n        }\n        view.onRightMouseUp = { [weak self] in\n            self?.itemClicked(eventType: .rightMouseUp)\n        }\n\n        // Keep the custom drawing and the animated fan in one layer-backed tree.\n        view.wantsLayer = true\n\n        statusItem.length = StatusbarLayout.itemWidth\n        view.frame = NSRect(\n            x: 0,\n            y: 0,\n            width: StatusbarLayout.itemWidth,\n            height: NSStatusBar.system.thickness\n        )\n        statusItem.view = view\n'''
    patched = replacement(
        patched,
        old_host_block,
        new_host_block,
        "状态栏视图改由NSStatusItem.view承载",
    )

    # Step 3: Make the existing left-click and right-click behavior explicit;
    # no statusItem.button target/action is needed after Step 2.
    old_click_handler = '''    @objc func itemClicked() {\n        switch NSApp.currentEvent?.type {\n        case .leftMouseUp:\n            NSApp.activate(ignoringOtherApps: true)\n            ViewController.launch(forceFocus: true)\n\n        case .rightMouseUp:\n            guard let m = menu else { return }\n            statusItem.popUpMenu(m)\n\n        default:\n            break\n        }\n    }\n'''
    new_click_handler = '''    func itemClicked(eventType: NSEvent.EventType) {\n        switch eventType {\n        case .leftMouseUp:\n            NSApp.activate(ignoringOtherApps: true)\n            ViewController.launch(forceFocus: true)\n\n        case .rightMouseUp:\n            guard let m = menu else { return }\n            statusItem.popUpMenu(m)\n\n        default:\n            break\n        }\n    }\n'''
    patched = replace(
        patched,
        old_click_handler,
        new_click_handler,
        "保留状态栏左键打开主界面和右键菜单",
    )

    verify_patched_source(patched)

    timestamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    backup_path = SOURCE_PATH.with_name(
        SOURCE_PATH.name + f".before-secondary-display-dim-{timestamp}.bak"
    )
    if backup_path.exists():
        fail(f"备份文件已存在，拒绝覆盖：{backup_path}")

    # All anchors and post-patch checks passed before this point. Back up first,
    # then atomically replace the source file.
    try:
        shutil.copy2(SOURCE_PATH, backup_path)
        temp_path = SOURCE_PATH.with_name(SOURCE_PATH.name + ".secondary-display-dim.tmp")
        temp_path.write_text(patched, encoding="utf-8")
        temp_path.replace(SOURCE_PATH)
    except Exception as exc:
        if backup_path.exists():
            try:
                shutil.copy2(backup_path, SOURCE_PATH)
            except Exception:
                pass
        fail(f"写入补丁失败，已尝试从备份恢复：{exc}")

    written = SOURCE_PATH.read_text(encoding="utf-8")
    try:
        verify_patched_source(written)
    except SystemExit:
        shutil.copy2(backup_path, SOURCE_PATH)
        fail(f"写入后的复核失败，原文件已从备份恢复：{backup_path}")

    print("\n补丁应用成功。")
    print(f"备份文件：{backup_path}")
    print("修改文件：AMD Power Gadget/StatusbarController.swift")
    print("未修改：指标采样周期、CPU/内存采样、绘制数据和 Xcode 部署目标。")
    print("注意：NSStatusItem.view 在 macOS 10.14+ 已弃用，编译时可能出现弃用警告。")
    print("请在目标 Mac 上使用 Xcode 编译，并在双屏环境验证系统置灰和左右键行为。")


if __name__ == "__main__":
    main()
