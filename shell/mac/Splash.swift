import AppKit

/// What fills the window from the moment the program starts until the editor is ready: the icon, the
/// name, a progress bar and a line saying which step of starting is under way. Then it fades away and
/// the editor is there beneath it.
///
/// The steps are the real ones. They usually take well under a second, so the splash also stays up
/// for a shortest time: an opening that is seen, not a flicker.
final class Splash: NSView {
    static let shortestSeconds = 1.1
    static let fadeSeconds = 0.35
    /// A pale tint of the icon's green on a light window, a dark slate on a dark one.
    static let background = NSColor(name: nil) { appearance in
        appearance.bestMatch(from: [.aqua, .darkAqua]) == .darkAqua
            ? NSColor(srgbRed: 0.105, green: 0.115, blue: 0.125, alpha: 1) : NSColor(srgbRed: 0.955, green: 0.97, blue: 0.96, alpha: 1)
    }

    private let status = NSTextField(labelWithString: "")
    private let bar = NSProgressIndicator()
    private let shownAt = Date()
    private var leaving = false

    private var still: Bool { NSWorkspace.shared.accessibilityDisplayShouldReduceMotion }

    init(name: String, tagline: String, icon: NSImage?) {
        super.init(frame: .zero)
        autoresizingMask = [.width, .height]

        let picture = NSImageView(image: icon ?? NSImage())
        picture.imageScaling = .scaleProportionallyUpOrDown
        let title = NSTextField(labelWithString: name)
        title.font = .systemFont(ofSize: 34, weight: .semibold)
        title.textColor = .labelColor
        let line = NSTextField(labelWithString: tagline)
        line.font = .systemFont(ofSize: 14)
        line.textColor = .secondaryLabelColor
        status.font = .systemFont(ofSize: 12)
        status.textColor = .secondaryLabelColor
        bar.style = .bar
        bar.isIndeterminate = true
        bar.controlSize = .small
        bar.startAnimation(nil)

        let column = NSStackView(views: [picture, title, line, bar, status])
        column.orientation = .vertical
        column.alignment = .centerX
        column.spacing = 8
        column.setCustomSpacing(18, after: picture)
        column.setCustomSpacing(30, after: line)
        column.translatesAutoresizingMaskIntoConstraints = false
        addSubview(column)
        NSLayoutConstraint.activate([
            picture.widthAnchor.constraint(equalToConstant: 132), picture.heightAnchor.constraint(equalToConstant: 132),
            bar.widthAnchor.constraint(equalToConstant: 220),
            column.centerXAnchor.constraint(equalTo: centerXAnchor), column.centerYAnchor.constraint(equalTo: centerYAnchor, constant: -10),
        ])
    }

    required init?(coder: NSCoder) { nil }

    /// Filled by drawing, not by a layer colour, so it follows the window when that turns light or dark.
    override func draw(_ dirtyRect: NSRect) {
        Self.background.setFill()
        dirtyRect.fill()
    }

    /// Clicks stop here: what lies beneath is not ready to be used.
    override func mouseDown(with event: NSEvent) {}

    func say(_ step: String) {
        status.stringValue = step
    }

    /// Fades away once the splash has been up for its shortest time, then calls `then`.
    func finish(then: @escaping () -> Void) {
        guard !leaving else { return }
        leaving = true
        let wait = max(0, Self.shortestSeconds - Date().timeIntervalSince(shownAt))
        DispatchQueue.main.asyncAfter(deadline: .now() + wait) { [self] in
            let gone = { [self] in
                bar.stopAnimation(nil)
                removeFromSuperview()
                then()
            }
            if still { return gone() }
            NSAnimationContext.runAnimationGroup({ context in
                context.duration = Self.fadeSeconds
                animator().alphaValue = 0
            }, completionHandler: gone)
        }
    }

    /// The splash as a PNG, for checking a build without a person looking at the screen.
    func picture() -> Data? {
        layoutSubtreeIfNeeded()
        guard let image = bitmapImageRepForCachingDisplay(in: bounds) else { return nil }
        cacheDisplay(in: bounds, to: image)
        return image.representation(using: .png, properties: [:])
    }
}
