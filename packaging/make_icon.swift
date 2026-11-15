// Draws the application icon: a sheet of paper on the ink-dark desk, with Taiwan printed in green.
//
//     swiftc -swift-version 5 -O packaging/make_icon.swift -o OUT/make_icon
//     OUT/make_icon ../data/work/territory/county_regions.geojson OUT/AppIcon.iconset
//     iconutil -c icns OUT/AppIcon.iconset -o packaging/AppIcon.icns
//
// The result, packaging/AppIcon.icns, is kept in the repo; this is run again only to change the design.
// The outline comes from the same county boundaries the maps are drawn from.
import AppKit

let canvas: CGFloat = 1024
let ink = NSColor(srgbRed: 0.105, green: 0.135, blue: 0.19, alpha: 1)
let inkLight = NSColor(srgbRed: 0.17, green: 0.215, blue: 0.29, alpha: 1)
let paper = NSColor(srgbRed: 0.99, green: 0.985, blue: 0.97, alpha: 1)
let grid = NSColor(srgbRed: 0.80, green: 0.83, blue: 0.87, alpha: 1)
let land = NSColor(srgbRed: 0.16, green: 0.56, blue: 0.33, alpha: 1)

// The main island only: longitude and latitude bounds that leave out Penghu, Kinmen, Matsu and the far islets.
let west = 119.98, east = 122.02, south = 21.88, north = 25.32
let smallestPart = 0.0004                                         // square degrees; drops rocks that would be specks

func rings(in file: URL) -> [[CGPoint]] {
    guard let data = try? Data(contentsOf: file),
          let root = try? JSONSerialization.jsonObject(with: data) as? [String: Any],
          let features = root["features"] as? [[String: Any]] else { return [] }
    var found: [[CGPoint]] = []
    for feature in features {
        guard let geometry = feature["geometry"] as? [String: Any], let coordinates = geometry["coordinates"] as? [Any] else { continue }
        let polygons = (geometry["type"] as? String) == "Polygon" ? [coordinates] : coordinates
        for polygon in polygons {
            guard let outer = (polygon as? [[[Double]]])?.first else { continue }
            let xs = outer.map { $0[0] }, ys = outer.map { $0[1] }
            guard let x0 = xs.min(), let x1 = xs.max(), let y0 = ys.min(), let y1 = ys.max() else { continue }
            if x0 < west || x1 > east || y0 < south || y1 > north || (x1 - x0) * (y1 - y0) < smallestPart { continue }
            found.append(outer.map { CGPoint(x: $0[0], y: $0[1]) })
        }
    }
    return found
}

/// The island as a path that fits `box`, keeping its shape at this latitude.
func island(_ rings: [[CGPoint]], in box: NSRect) -> NSBezierPath {
    let squeeze = CGFloat(cos(23.6 * Double.pi / 180))            // a degree of longitude is shorter than one of latitude
    let points = rings.map { $0.map { CGPoint(x: $0.x * squeeze, y: $0.y) } }
    let all = points.flatMap { $0 }
    let path = NSBezierPath()
    guard let x0 = all.map(\.x).min(), let x1 = all.map(\.x).max(), let y0 = all.map(\.y).min(), let y1 = all.map(\.y).max() else { return path }
    let scale = min(box.width / (x1 - x0), box.height / (y1 - y0))
    let left = box.midX - (x1 - x0) * scale / 2, bottom = box.midY - (y1 - y0) * scale / 2
    for ring in points {
        for (index, point) in ring.enumerated() {
            let place = CGPoint(x: left + (point.x - x0) * scale, y: bottom + (point.y - y0) * scale)
            if index == 0 { path.move(to: place) } else { path.line(to: place) }
        }
        path.close()
    }
    return path
}

func draw(_ rings: [[CGPoint]]) {
    // The rounded square of a Mac icon: 824 of 1024, leaving room for its shadow.
    let tile = NSRect(x: 100, y: 100, width: 824, height: 824)
    let shape = NSBezierPath(roundedRect: tile, xRadius: 186, yRadius: 186)
    NSGraphicsContext.saveGraphicsState()
    let lift = NSShadow()
    lift.shadowColor = NSColor.black.withAlphaComponent(0.3)
    lift.shadowBlurRadius = 24
    lift.shadowOffset = NSSize(width: 0, height: -10)
    lift.set()
    ink.setFill()
    shape.fill()
    NSGraphicsContext.restoreGraphicsState()
    NSGradient(starting: inkLight, ending: ink)?.draw(in: shape, angle: -90)

    NSGraphicsContext.saveGraphicsState()
    shape.addClip()
    let turn = NSAffineTransform()
    turn.translateX(by: 512, yBy: 512)
    turn.rotate(byDegrees: -7)
    turn.translateX(by: -512, yBy: -512)
    turn.concat()

    let sheet = NSRect(x: 262, y: 176, width: 500, height: 672)
    NSGraphicsContext.saveGraphicsState()
    let under = NSShadow()
    under.shadowColor = NSColor.black.withAlphaComponent(0.45)
    under.shadowBlurRadius = 30
    under.shadowOffset = NSSize(width: 0, height: -14)
    under.set()
    paper.setFill()
    NSBezierPath(roundedRect: sheet, xRadius: 10, yRadius: 10).fill()
    NSGraphicsContext.restoreGraphicsState()

    let frame = sheet.insetBy(dx: 40, dy: 40)
    grid.setStroke()
    let lines = NSBezierPath()
    lines.lineWidth = 3
    for step in 1...2 {
        let x = frame.minX + frame.width * CGFloat(step) / 3, y = frame.minY + frame.height * CGFloat(step) / 3
        lines.move(to: CGPoint(x: x, y: frame.minY)); lines.line(to: CGPoint(x: x, y: frame.maxY))
        lines.move(to: CGPoint(x: frame.minX, y: y)); lines.line(to: CGPoint(x: frame.maxX, y: y))
    }
    lines.stroke()
    let border = NSBezierPath(rect: frame)
    border.lineWidth = 5
    ink.withAlphaComponent(0.75).setStroke()
    border.stroke()

    let printed = island(rings, in: frame.insetBy(dx: 46, dy: 46))
    printed.lineWidth = 2                                             // closes the hairlines between neighbouring counties
    printed.lineJoinStyle = .round
    land.set()
    printed.fill()
    printed.stroke()
    NSGraphicsContext.restoreGraphicsState()
}

func picture(_ rings: [[CGPoint]], pixels: Int) -> Data? {
    guard let bitmap = NSBitmapImageRep(bitmapDataPlanes: nil, pixelsWide: pixels, pixelsHigh: pixels, bitsPerSample: 8, samplesPerPixel: 4,
                                        hasAlpha: true, isPlanar: false, colorSpaceName: .deviceRGB, bytesPerRow: 0, bitsPerPixel: 0),
          let context = NSGraphicsContext(bitmapImageRep: bitmap) else { return nil }
    NSGraphicsContext.saveGraphicsState()
    NSGraphicsContext.current = context
    let fit = NSAffineTransform()
    fit.scale(by: CGFloat(pixels) / canvas)
    fit.concat()
    draw(rings)
    NSGraphicsContext.restoreGraphicsState()
    return bitmap.representation(using: .png, properties: [:])
}

let arguments = CommandLine.arguments
guard arguments.count == 3 else {
    FileHandle.standardError.write("usage: make_icon COUNTIES.geojson OUT.iconset\n".data(using: .utf8)!)
    exit(2)
}
let outline = rings(in: URL(fileURLWithPath: arguments[1]))
guard !outline.isEmpty else {
    FileHandle.standardError.write("no outline read from \(arguments[1])\n".data(using: .utf8)!)
    exit(1)
}
let folder = URL(fileURLWithPath: arguments[2])
try FileManager.default.createDirectory(at: folder, withIntermediateDirectories: true)
for (points, scale) in [(16, 1), (16, 2), (32, 1), (32, 2), (128, 1), (128, 2), (256, 1), (256, 2), (512, 1), (512, 2)] {
    let name = "icon_\(points)x\(points)" + (scale == 2 ? "@2x" : "") + ".png"
    guard let png = picture(outline, pixels: points * scale) else { exit(1) }
    try png.write(to: folder.appendingPathComponent(name))
}
