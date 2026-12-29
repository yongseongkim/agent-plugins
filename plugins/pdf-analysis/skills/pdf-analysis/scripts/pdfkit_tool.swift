#!/usr/bin/env swift
// macOS PDFKit + CoreGraphics helper for text/outline extraction, high-DPI page cropping, and contact sheets.
import AppKit
import CoreGraphics
import Foundation
import PDFKit

struct OutlineItem: Codable {
    let title: String
    let page: Int?
    let level: Int
}

struct PageExtract: Codable {
    let page: Int
    let widthPt: Double
    let heightPt: Double
    let text: String
    let charCount: Int
    let links: [String]
}

struct PdfMetadata: Codable {
    let title: String?
    let author: String?
    let subject: String?
    let creator: String?
    let creationDate: String?
    let modificationDate: String?
}

struct ExtractPayload: Codable {
    let pageCount: Int
    let metadata: PdfMetadata
    let outline: [OutlineItem]
    let pages: [PageExtract]
}

struct CropBox: Codable {
    let x: Double
    let y: Double
    let width: Double
    let height: Double
}

struct RenderedPageItem: Codable {
    let page: Int
    let image: String
    let widthPx: Int
    let heightPx: Int
    let dpi: Double
    let crop: CropBox?
}

struct RenderManifest: Codable {
    let pageCount: Int
    let dpi: Double
    let crop: CropBox?
    let pages: [RenderedPageItem]
}

struct SheetItem: Codable {
    let image: String
    let widthPx: Int
    let heightPx: Int
    let pages: [Int]
}

struct SheetManifest: Codable {
    let pageCount: Int
    let cols: Int
    let rows: Int
    let sheets: [SheetItem]
}

func fail(_ message: String) -> Never {
    FileHandle.standardError.write(Data((message + "\n").utf8))
    exit(2)
}

func formatIsoDate(_ date: Date?) -> String? {
    guard let date = date else { return nil }
    let formatter = ISO8601DateFormatter()
    formatter.formatOptions = [.withInternetDateTime]
    formatter.timeZone = TimeZone(secondsFromGMT: 0)
    return formatter.string(from: date)
}

func collectOutline(from root: PDFOutline, document: PDFDocument, level: Int, into result: inout [OutlineItem]) {
    for index in 0..<root.numberOfChildren {
        guard let child = root.child(at: index) else { continue }
        let label = (child.label ?? "").trimmingCharacters(in: .whitespacesAndNewlines)
        var pageNumber: Int? = nil
        if let destPage = child.destination?.page {
            let idx = document.index(for: destPage)
            if idx != NSNotFound {
                pageNumber = idx + 1
            }
        } else if let action = child.action as? PDFActionGoTo, let destPage = action.destination.page {
            let idx = document.index(for: destPage)
            if idx != NSNotFound {
                pageNumber = idx + 1
            }
        }
        if !label.isEmpty {
            result.append(OutlineItem(title: label, page: pageNumber, level: level))
        }
        collectOutline(from: child, document: document, level: level + 1, into: &result)
    }
}

func parsePageList(_ csv: String, pageCount: Int) -> [Int] {
    var result: [Int] = []
    var seen = Set<Int>()
    for raw in csv.split(separator: ",") {
        let token = raw.trimmingCharacters(in: .whitespacesAndNewlines)
        guard let num = Int(token), num >= 1, num <= pageCount else {
            fail("Invalid page number '\(token)' for document with \(pageCount) pages")
        }
        if !seen.contains(num) {
            seen.insert(num)
            result.append(num)
        }
    }
    if result.isEmpty {
        fail("No valid page numbers specified")
    }
    return result
}

func parseCrop(_ raw: String) -> CropBox {
    let parts = raw.split(separator: ",").map { String($0).trimmingCharacters(in: .whitespaces) }
    guard parts.count == 4,
          let x = Double(parts[0]),
          let y = Double(parts[1]),
          let w = Double(parts[2]),
          let h = Double(parts[3]),
          x >= 0, y >= 0, w > 0, h > 0,
          x + w <= 1.000001, y + h <= 1.000001 else {
        fail("Invalid crop box '\(raw)'; expected normalized x,y,width,height in 0..1")
    }
    return CropBox(x: x, y: y, width: w, height: h)
}

func writePng(_ image: CGImage, to url: URL) {
    let rep = NSBitmapImageRep(cgImage: image)
    guard let data = rep.representation(using: .png, properties: [:]) else {
        fail("Failed to encode PNG: \(url.path)")
    }
    do {
        try data.write(to: url)
    } catch {
        fail("Failed to write PNG \(url.path): \(error.localizedDescription)")
    }
}

func openUnlockedDocument(_ pdfPath: String) -> PDFDocument {
    guard let doc = PDFDocument(url: URL(fileURLWithPath: pdfPath)) else {
        fail("Failed to open PDF: \(pdfPath)")
    }
    if doc.isLocked {
        fail("PDF is password-locked or encrypted: \(pdfPath)")
    }
    return doc
}

func displaySize(for page: PDFPage) -> (width: CGFloat, height: CGFloat) {
    let bounds = page.bounds(for: .cropBox)
    let rot = ((page.rotation % 360) + 360) % 360
    if rot == 90 || rot == 270 {
        return (bounds.height, bounds.width)
    }
    return (bounds.width, bounds.height)
}

func renderPageImage(_ page: PDFPage, dpi: Double, crop: CropBox?) -> CGImage {
    let size = displaySize(for: page)
    let scale = CGFloat(dpi / 72.0)
    let fullW = max(1, Int((size.width * scale).rounded()))
    let fullH = max(1, Int((size.height * scale).rounded()))

    let colorSpace = CGColorSpaceCreateDeviceRGB()
    let bitmapInfo = CGImageAlphaInfo.premultipliedLast.rawValue
    guard let ctx = CGContext(
        data: nil,
        width: fullW,
        height: fullH,
        bitsPerComponent: 8,
        bytesPerRow: 0,
        space: colorSpace,
        bitmapInfo: bitmapInfo
    ) else {
        fail("Failed to allocate CoreGraphics bitmap context")
    }

    ctx.setFillColor(CGColor(red: 1, green: 1, blue: 1, alpha: 1))
    ctx.fill(CGRect(x: 0, y: 0, width: fullW, height: fullH))
    ctx.interpolationQuality = .high
    ctx.scaleBy(x: scale, y: scale)
    // .cropBox 원점과 page.rotation(90/180/270)을 함께 반영해 정방향 페이지 좌표로 변환한다.
    ctx.concatenate(page.transform(for: .cropBox))
    page.draw(with: .cropBox, to: ctx)

    guard let fullImage = ctx.makeImage() else {
        fail("Failed to create CGImage from rendered PDF page")
    }

    guard let crop = crop else {
        return fullImage
    }

    // CGImage.cropping uses top-left origin, matching normalized x,y,width,height from top-left.
    let cx = Int((crop.x * Double(fullW)).rounded(.down))
    let cy = Int((crop.y * Double(fullH)).rounded(.down))
    let cw = max(1, min(fullW - cx, Int((crop.width * Double(fullW)).rounded())))
    let ch = max(1, min(fullH - cy, Int((crop.height * Double(fullH)).rounded())))
    guard let cropped = fullImage.cropping(to: CGRect(x: cx, y: cy, width: cw, height: ch)) else {
        fail("Failed to crop rendered page image")
    }
    return cropped
}

func runExtract(pdfPath: String, outPath: String) {
    let doc = openUnlockedDocument(pdfPath)
    let attrs = doc.documentAttributes ?? [:]
    let metadata = PdfMetadata(
        title: attrs[PDFDocumentAttribute.titleAttribute] as? String,
        author: attrs[PDFDocumentAttribute.authorAttribute] as? String,
        subject: attrs[PDFDocumentAttribute.subjectAttribute] as? String,
        creator: attrs[PDFDocumentAttribute.creatorAttribute] as? String,
        creationDate: formatIsoDate(attrs[PDFDocumentAttribute.creationDateAttribute] as? Date),
        modificationDate: formatIsoDate(attrs[PDFDocumentAttribute.modificationDateAttribute] as? Date)
    )

    var outline: [OutlineItem] = []
    if let rootOutline = doc.outlineRoot {
        collectOutline(from: rootOutline, document: doc, level: 1, into: &outline)
    }

    var pages: [PageExtract] = []
    for index in 0..<doc.pageCount {
        guard let page = doc.page(at: index) else { continue }
        let size = displaySize(for: page)
        let text = page.string ?? ""
        var linkSet: [String] = []
        var seenLinks = Set<String>()
        for annotation in page.annotations {
            if let url = annotation.url?.absoluteString, !seenLinks.contains(url) {
                seenLinks.insert(url)
                linkSet.append(url)
            }
        }
        pages.append(PageExtract(
            page: index + 1,
            widthPt: Double(size.width),
            heightPt: Double(size.height),
            text: text,
            charCount: text.trimmingCharacters(in: .whitespacesAndNewlines).count,
            links: linkSet
        ))
    }

    let payload = ExtractPayload(
        pageCount: doc.pageCount,
        metadata: metadata,
        outline: outline,
        pages: pages
    )
    let encoder = JSONEncoder()
    encoder.outputFormatting = [.prettyPrinted, .sortedKeys]
    do {
        let data = try encoder.encode(payload)
        try data.write(to: URL(fileURLWithPath: outPath))
    } catch {
        fail("Failed to write extract JSON: \(error.localizedDescription)")
    }
}

func runRender(pdfPath: String, outDir: String, pagesCsv: String, dpi: Double, crop: CropBox?) {
    let doc = openUnlockedDocument(pdfPath)
    let pageNumbers = parsePageList(pagesCsv, pageCount: doc.pageCount)
    let dirUrl = URL(fileURLWithPath: outDir, isDirectory: true)
    try? FileManager.default.createDirectory(at: dirUrl, withIntermediateDirectories: true)

    var items: [RenderedPageItem] = []
    for pageNum in pageNumbers {
        guard let page = doc.page(at: pageNum - 1) else { continue }
        let img = renderPageImage(page, dpi: dpi, crop: crop)
        let suffix = crop != nil ? "-crop" : ""
        let filename = String(format: "page-%04d%@.png", pageNum, suffix)
        writePng(img, to: dirUrl.appendingPathComponent(filename))
        items.append(RenderedPageItem(
            page: pageNum,
            image: filename,
            widthPx: img.width,
            heightPx: img.height,
            dpi: dpi,
            crop: crop
        ))
    }

    let manifest = RenderManifest(pageCount: doc.pageCount, dpi: dpi, crop: crop, pages: items)
    let encoder = JSONEncoder()
    encoder.outputFormatting = [.prettyPrinted]
    if let data = try? encoder.encode(manifest), let text = String(data: data, encoding: .utf8) {
        print(text)
    }
}

func runSheet(pdfPath: String, outDir: String, pagesCsv: String, cols: Int, rows: Int, sheetWidth: Int) {
    let doc = openUnlockedDocument(pdfPath)
    let pageNumbers = parsePageList(pagesCsv, pageCount: doc.pageCount)
    let dirUrl = URL(fileURLWithPath: outDir, isDirectory: true)
    try? FileManager.default.createDirectory(at: dirUrl, withIntermediateDirectories: true)

    let perSheet = max(1, cols * rows)
    let pad = 16
    let headerH = 28
    let cellW = max(120, (sheetWidth - pad * (cols + 1)) / cols)

    var sheetItems: [SheetItem] = []
    var sheetIdx = 0
    var cursor = 0
    while cursor < pageNumbers.count {
        sheetIdx += 1
        let chunk = Array(pageNumbers[cursor..<min(cursor + perSheet, pageNumbers.count)])
        cursor += chunk.count

        // Render thumbnails for this sheet at a DPI matching cellW.
        var rendered: [(Int, CGImage)] = []
        var maxThumbH = 120
        for pageNum in chunk {
            guard let page = doc.page(at: pageNum - 1) else { continue }
            let size = displaySize(for: page)
            let dpi = max(48.0, min(180.0, (Double(cellW) / max(1.0, Double(size.width))) * 72.0))
            let img = renderPageImage(page, dpi: dpi, crop: nil)
            let scaledH = Int((Double(img.height) * Double(cellW) / max(1.0, Double(img.width))).rounded())
            maxThumbH = max(maxThumbH, scaledH)
            rendered.append((pageNum, img))
        }

        let usedRows = Int(ceil(Double(rendered.count) / Double(cols)))
        let cellTotalH = headerH + maxThumbH
        let totalW = pad + cols * (cellW + pad)
        let totalH = pad + usedRows * (cellTotalH + pad)

        let colorSpace = CGColorSpaceCreateDeviceRGB()
        guard let ctx = CGContext(
            data: nil,
            width: totalW,
            height: totalH,
            bitsPerComponent: 8,
            bytesPerRow: 0,
            space: colorSpace,
            bitmapInfo: CGImageAlphaInfo.premultipliedLast.rawValue
        ) else {
            fail("Failed to allocate sheet context")
        }

        // Light gray canvas
        ctx.setFillColor(CGColor(red: 0.94, green: 0.95, blue: 0.96, alpha: 1))
        ctx.fill(CGRect(x: 0, y: 0, width: totalW, height: totalH))

        let nsCtx = NSGraphicsContext(cgContext: ctx, flipped: false)
        NSGraphicsContext.saveGraphicsState()
        NSGraphicsContext.current = nsCtx

        let labelAttrs: [NSAttributedString.Key: Any] = [
            .font: NSFont.monospacedSystemFont(ofSize: 14, weight: .semibold),
            .foregroundColor: NSColor.white,
        ]

        for (slot, pair) in rendered.enumerated() {
            let (pageNum, img) = pair
            let col = slot % cols
            let row = slot / cols
            let x = pad + col * (cellW + pad)
            // CoreGraphics origin is bottom-left.
            let cellTopFromBottom = totalH - pad - row * (cellTotalH + pad)
            let headerRect = CGRect(x: x, y: cellTopFromBottom - headerH, width: cellW, height: headerH)
            let bodyRect = CGRect(x: x, y: cellTopFromBottom - cellTotalH, width: cellW, height: maxThumbH)

            ctx.setFillColor(CGColor(red: 0.13, green: 0.15, blue: 0.19, alpha: 1))
            ctx.fill(headerRect)
            ctx.setFillColor(CGColor(red: 1, green: 1, blue: 1, alpha: 1))
            ctx.fill(bodyRect)

            let aspect = Double(img.width) / max(1.0, Double(img.height))
            var drawW = Double(cellW)
            var drawH = drawW / aspect
            if drawH > Double(maxThumbH) {
                drawH = Double(maxThumbH)
                drawW = drawH * aspect
            }
            let drawX = Double(x) + (Double(cellW) - drawW) / 2.0
            let drawY = Double(bodyRect.origin.y) + (Double(maxThumbH) - drawH) / 2.0
            ctx.interpolationQuality = .high
            ctx.draw(img, in: CGRect(x: drawX, y: drawY, width: drawW, height: drawH))

            ctx.setStrokeColor(CGColor(red: 0.78, green: 0.80, blue: 0.84, alpha: 1))
            ctx.setLineWidth(1)
            ctx.stroke(CGRect(
                x: CGFloat(x),
                y: bodyRect.origin.y,
                width: CGFloat(cellW),
                height: CGFloat(cellTotalH)
            ))

            let label = NSString(string: "p.\(pageNum)")
            label.draw(at: NSPoint(x: x + 10, y: Int(headerRect.origin.y) + 6), withAttributes: labelAttrs)
        }

        NSGraphicsContext.restoreGraphicsState()

        guard let sheetImage = ctx.makeImage() else {
            fail("Failed to finalize contact sheet image")
        }
        let filename = String(format: "sheet-%03d.png", sheetIdx)
        writePng(sheetImage, to: dirUrl.appendingPathComponent(filename))
        sheetItems.append(SheetItem(
            image: filename,
            widthPx: sheetImage.width,
            heightPx: sheetImage.height,
            pages: chunk
        ))
    }

    let manifest = SheetManifest(pageCount: doc.pageCount, cols: cols, rows: rows, sheets: sheetItems)
    let encoder = JSONEncoder()
    encoder.outputFormatting = [.prettyPrinted]
    if let data = try? encoder.encode(manifest), let text = String(data: data, encoding: .utf8) {
        print(text)
    }
}

let args = CommandLine.arguments
if args.count < 2 {
    fail("Usage: pdfkit_tool.swift <extract|render|sheet> ...")
}

switch args[1] {
case "extract":
    if args.count != 4 { fail("Usage: pdfkit_tool.swift extract <pdf> <out_json>") }
    runExtract(pdfPath: args[2], outPath: args[3])
case "render":
    if args.count < 6 || args.count > 7 {
        fail("Usage: pdfkit_tool.swift render <pdf> <out_dir> <pages_csv> <dpi> [x,y,w,h]")
    }
    guard let dpi = Double(args[5]), dpi >= 36, dpi <= 600 else {
        fail("DPI must be between 36 and 600")
    }
    let crop = args.count == 7 ? parseCrop(args[6]) : nil
    runRender(pdfPath: args[2], outDir: args[3], pagesCsv: args[4], dpi: dpi, crop: crop)
case "sheet":
    if args.count != 8 {
        fail("Usage: pdfkit_tool.swift sheet <pdf> <out_dir> <pages_csv> <cols> <rows> <sheet_width>")
    }
    guard let cols = Int(args[5]), cols >= 1,
          let rows = Int(args[6]), rows >= 1,
          let width = Int(args[7]), width >= 400 else {
        fail("Invalid sheet layout parameters")
    }
    runSheet(pdfPath: args[2], outDir: args[3], pagesCsv: args[4], cols: cols, rows: rows, sheetWidth: width)
default:
    fail("Unknown subcommand: \(args[1])")
}
