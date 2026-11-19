import AppKit

/// Windows of read-only text from files that ship with the program: the help and the notices. The
/// files are plain Markdown; headings and lists are set as such and the rest is shown as written.
final class TextWindows {
    static let size = NSSize(width: 620, height: 680)
    static let inset = NSSize(width: 24, height: 20)

    private var open: [URL: NSWindow] = [:]

    /// Shows `file` in a window of its own, or brings that window forward. False when the file cannot be read.
    func show(_ file: URL, title: String) -> Bool {
        if let window = open[file] {
            window.makeKeyAndOrderFront(nil)
            return true
        }
        guard let text = try? String(contentsOf: file, encoding: .utf8) else { return false }
        let scroll = NSTextView.scrollableTextView()
        guard let view = scroll.documentView as? NSTextView else { return false }
        view.isEditable = false
        view.textContainerInset = Self.inset
        view.textStorage?.setAttributedString(Self.styled(text))
        let window = NSWindow(contentRect: NSRect(origin: .zero, size: Self.size),
                              styleMask: [.titled, .closable, .miniaturizable, .resizable], backing: .buffered, defer: false)
        window.title = title
        window.contentView = scroll
        window.isReleasedWhenClosed = false
        window.center()
        open[file] = window
        window.makeKeyAndOrderFront(nil)
        return true
    }

    /// One line of the file and how it is set: (text, point size, weight, space above, hanging indent).
    static func line(_ raw: String) -> (text: String, size: CGFloat, weight: NSFont.Weight, above: CGFloat, indent: CGFloat) {
        let plain = raw.replacingOccurrences(of: "`", with: "").replacingOccurrences(of: "**", with: "")
        if plain.hasPrefix("# ") { return (String(plain.dropFirst(2)), 20, .bold, 0, 0) }
        if plain.hasPrefix("## ") { return (String(plain.dropFirst(3)), 15, .semibold, 16, 0) }
        if plain.hasPrefix("### ") { return (String(plain.dropFirst(4)), 13, .semibold, 10, 0) }
        if plain.hasPrefix("- ") { return ("•\t" + plain.dropFirst(2), 13, .regular, 3, 16) }
        return (plain, 13, .regular, plain.isEmpty ? 0 : 6, 0)
    }

    static func styled(_ markdown: String) -> NSAttributedString {
        let whole = NSMutableAttributedString()
        for raw in markdown.split(separator: "\n", omittingEmptySubsequences: true) {
            if raw.hasPrefix("<!--") { continue }                // a note for the program, such as the terms' version
            let set = line(String(raw))
            let paragraph = NSMutableParagraphStyle()
            paragraph.paragraphSpacingBefore = set.above
            paragraph.lineSpacing = 3
            paragraph.headIndent = set.indent
            paragraph.tabStops = [NSTextTab(textAlignment: .left, location: set.indent)]
            whole.append(NSAttributedString(string: set.text + "\n", attributes: [
                .font: NSFont.systemFont(ofSize: set.size, weight: set.weight), .foregroundColor: NSColor.labelColor,
                .paragraphStyle: paragraph]))
        }
        return whole
    }
}
