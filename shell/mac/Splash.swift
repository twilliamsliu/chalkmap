import AppKit

/// What is on screen from the moment the program starts until its window is ready: the icon, the
/// name, and a line saying which step of starting is under way.
///
/// The steps are the real ones. They usually take well under a second, so the splash also stays up
/// for a shortest time: otherwise it would be a flicker, and the window would seem to pop out of nowhere.
final class Splash {
    static let size = NSSize(width: 360, height: 248)
    static let shortestSeconds = 0.9
    static let fadeSeconds = 0.22
    static let cornerRadius: CGFloat = 18

    private let window: NSWindow
    private let card = NSVisualEffectView()
    private let status = NSTextField(labelWithString: "")
    private let bar = NSProgressIndicator()
    private var shownAt = Date()
    private var leaving = false

    private var still: Bool { NSWorkspace.shared.accessibilityDisplayShouldReduceMotion }

    init(name: String, icon: NSImage?) {
        window = NSWindow(contentRect: NSRect(origin: .zero, size: Self.size), styleMask: [.borderless], backing: .buffered, defer: false)
        window.isOpaque = false
        window.backgroundColor = .clear
        window.hasShadow = true
        window.isReleasedWhenClosed = false
        window.isMovableByWindowBackground = true

        card.frame = NSRect(origin: .zero, size: Self.size)
        card.material = .windowBackground
        card.state = .active
        card.wantsLayer = true
        card.layer?.cornerRadius = Self.cornerRadius
        card.layer?.masksToBounds = true

        let picture = NSImageView(image: icon ?? NSImage())
        picture.imageScaling = .scaleProportionallyUpOrDown
        let title = NSTextField(labelWithString: name)
        title.font = .systemFont(ofSize: 22, weight: .semibold)
        status.font = .systemFont(ofSize: 12)
        status.textColor = .secondaryLabelColor
        bar.style = .bar
        bar.isIndeterminate = true
        bar.controlSize = .small

        let column = NSStackView(views: [picture, title, bar, status])
        column.orientation = .vertical
        column.alignment = .centerX
        column.spacing = 10
        column.setCustomSpacing(16, after: title)
        column.translatesAutoresizingMaskIntoConstraints = false
        card.addSubview(column)
        NSLayoutConstraint.activate([
            picture.widthAnchor.constraint(equalToConstant: 96), picture.heightAnchor.constraint(equalToConstant: 96),
            bar.widthAnchor.constraint(equalToConstant: 180),
            column.centerXAnchor.constraint(equalTo: card.centerXAnchor), column.centerYAnchor.constraint(equalTo: card.centerYAnchor),
        ])
        window.contentView = card
    }

    func show(_ step: String) {
        say(step)
        shownAt = Date()
        window.center()
        bar.startAnimation(nil)
        window.alphaValue = still ? 1 : 0
        window.orderFrontRegardless()
        window.invalidateShadow()
        if !still { fade(to: 1, then: nil) }
    }

    func say(_ step: String) {
        status.stringValue = step
    }

    /// Calls `then` (which shows the program's window) once the splash has been up for its shortest
    /// time, and takes the splash away.
    func finish(then: @escaping () -> Void) {
        guard !leaving else { return then() }
        leaving = true
        let wait = max(0, Self.shortestSeconds - Date().timeIntervalSince(shownAt))
        DispatchQueue.main.asyncAfter(deadline: .now() + wait) { [self] in
            then()
            if still { return close() }
            fade(to: 0) { [weak self] in self?.close() }
        }
    }

    /// Takes the splash away at once: something went wrong and an alert is about to say so.
    func close() {
        leaving = true
        bar.stopAnimation(nil)
        window.orderOut(nil)
    }

    /// The splash as a PNG, for checking a build without a person looking at the screen.
    func picture() -> Data? {
        card.layoutSubtreeIfNeeded()
        guard let image = card.bitmapImageRepForCachingDisplay(in: card.bounds) else { return nil }
        card.cacheDisplay(in: card.bounds, to: image)
        return image.representation(using: .png, properties: [:])
    }

    private func fade(to alpha: CGFloat, then done: (() -> Void)?) {
        NSAnimationContext.runAnimationGroup({ context in
            context.duration = Self.fadeSeconds
            window.animator().alphaValue = alpha
        }, completionHandler: done)
    }
}
