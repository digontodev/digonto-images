import SwiftUI
import UIKit
import PhotosUI
import CoreImage
import CoreImage.CIFilterBuiltins
import Photos

// Digonto Images for iPhone and iPad: crop, turn, mirror, adjust and filters. The original photo is never changed:
// the result is saved as a new photo (or shared). No internet.

enum Dg {
    /// cards and bars: white in light mode, dark plum in dark mode
    static let card = dyn(0xFFFFFF, 0x221A36)
    static let wineFixed = Color(red: 0x8A / 255, green: 0x21 / 255, blue: 0x50 / 255)
    /// a colour that follows the device: light-mode value, dark-mode value
    static func dyn(_ light: UInt32, _ dark: UInt32) -> Color {
        func c(_ v: UInt32) -> UIColor { UIColor(red: CGFloat((v >> 16) & 255) / 255, green: CGFloat((v >> 8) & 255) / 255, blue: CGFloat(v & 255) / 255, alpha: 1) }
        return Color(UIColor { $0.userInterfaceStyle == .dark ? c(dark) : c(light) })
    }
    static let night = Color(red: 0x1D / 255, green: 0x15 / 255, blue: 0x48 / 255)
    static let plum = Color(red: 0x4A / 255, green: 0x1F / 255, blue: 0x6E / 255)
    static let wine = dyn(0x8A2150, 0xFF8FA8)      // text/icons: wine in light, soft rose in dark
    static let ink = dyn(0x1B1040, 0xF3EEFA)
    static let soft = dyn(0x8A7FA6, 0xA99FC4)
    static let paper = dyn(0xF6F2FA, 0x2B2240)
    static let rose = Color(red: 1, green: 0x6F / 255, blue: 0x8E / 255)
    static let amber = Color(red: 1, green: 0xB0 / 255, blue: 0x5A / 255)
    static let deep = dyn(0x2A1241, 0xFFFFFF)
    static let dusk = LinearGradient(colors: [night, plum, wineFixed], startPoint: .topLeading, endPoint: .bottomTrailing)
    static let main = LinearGradient(colors: [rose, amber], startPoint: .leading, endPoint: .trailing)
}

/// the settings of one edit; applying them to the original makes the result
struct Look: Equatable {
    var turns = 0                    // quarter turns clockwise
    var mirror = false
    var crop = CGRect(x: 0, y: 0, width: 1, height: 1)   // part of the turned picture, 0...1, origin top-left
    var bright: Double = 0, contrast: Double = 0, saturation: Double = 0, warmth: Double = 0   // -1...1
    var filter = "None"
}

enum Edit {
    static let filters: [(String, String?)] = [("None", nil), ("Black & white", "CIPhotoEffectMono"), ("Noir", "CIPhotoEffectNoir"),
        ("Fade", "CIPhotoEffectFade"), ("Vivid", "CIPhotoEffectChrome"), ("Warm", "CIPhotoEffectTransfer"), ("Cool", "CIPhotoEffectProcess"),
        ("Sepia", "CISepiaTone"), ("Instant", "CIPhotoEffectInstant")]
    static let ctx = CIContext()

    /// a crop box with a fixed shape, centred and as big as fits (nil = the whole picture)
    static func box(_ size: CGSize, _ ratio: CGFloat?) -> CGRect {
        guard let ratio, size.width > 0, size.height > 0 else { return CGRect(x: 0, y: 0, width: 1, height: 1) }
        let pr = size.width / size.height
        if ratio > pr { let h = pr / ratio; return CGRect(x: 0, y: (1 - h) / 2, width: 1, height: h) }
        let w = ratio / pr; return CGRect(x: (1 - w) / 2, y: 0, width: w, height: 1)
    }

    static func apply(_ src: CIImage, _ l: Look) -> CIImage {
        var img = src
        if l.mirror { img = img.oriented(.upMirrored) }
        for _ in 0..<(l.turns % 4) { img = img.oriented(.right) }
        img = img.transformed(by: CGAffineTransform(translationX: -img.extent.minX, y: -img.extent.minY))
        let e = img.extent
        // crop is top-left based, Core Image is bottom-left based
        let r = CGRect(x: e.width * l.crop.minX, y: e.height * (1 - l.crop.maxY), width: e.width * l.crop.width, height: e.height * l.crop.height).integral
        img = img.cropped(to: r).transformed(by: CGAffineTransform(translationX: -r.minX, y: -r.minY))
        let cc = CIFilter.colorControls()
        cc.inputImage = img
        cc.brightness = Float(l.bright * 0.3); cc.contrast = Float(1 + l.contrast * 0.5); cc.saturation = Float(1 + l.saturation)
        img = cc.outputImage ?? img
        if l.warmth != 0 {
            let t = CIFilter.temperatureAndTint()
            t.inputImage = img; t.neutral = CIVector(x: 6500, y: 0); t.targetNeutral = CIVector(x: 6500 - l.warmth * 2500, y: 0)
            img = t.outputImage ?? img
        }
        if let name = filters.first(where: { $0.0 == l.filter })?.1, let f = CIFilter(name: name) {
            f.setValue(img, forKey: kCIInputImageKey)
            img = f.outputImage ?? img
        }
        return img
    }

    static func render(_ img: CIImage) -> UIImage? {
        guard let cg = ctx.createCGImage(img, from: img.extent) else { return nil }
        return UIImage(cgImage: cg)
    }

    /// the photo turned the way the camera meant, at most maxSide pixels on the long side
    static func load(_ data: Data, maxSide: CGFloat) -> CIImage? {
        guard var img = CIImage(data: data, options: [.applyOrientationProperty: true]) else { return nil }
        let long = max(img.extent.width, img.extent.height)
        if long > maxSide { let s = maxSide / long; img = img.transformed(by: CGAffineTransform(scaleX: s, y: s)) }
        return img.transformed(by: CGAffineTransform(translationX: -img.extent.minX, y: -img.extent.minY))
    }
}

@main
struct DigontoImagesApp: App {
    var body: some Scene { WindowGroup {
            OpeningHost(title: "Digonto Images") {
     HomeView().tint(Dg.wine) 
            }
        } }
}

struct HomeView: View {
    @State private var pick: PhotosPickerItem?
    @State private var data: Data?
    @State private var loading = false

    var body: some View {
        VStack(spacing: 0) {
            VStack(alignment: .leading, spacing: 2) {
                Text("Digonto Images").font(.title2.bold()).foregroundStyle(.white)
                Text("Crop, turn, adjust and filters - offline").font(.caption).foregroundStyle(.white.opacity(0.8))
            }
            .frame(maxWidth: .infinity, alignment: .leading).padding(.horizontal, 18).padding(.vertical, 14)
            .background(Dg.dusk.ignoresSafeArea(edges: .top))
            VStack(alignment: .leading, spacing: 18) {
                Text("Pick a picture to edit. The original is never changed: the result is saved as a new photo.")
                    .foregroundStyle(.white)
                PhotosPicker(selection: $pick, matching: .images) {
                    Text(loading ? "Opening…" : "Choose a photo").font(.headline).foregroundStyle(.white)
                        .frame(maxWidth: .infinity).padding(.vertical, 14).background(RoundedRectangle(cornerRadius: 14).fill(Dg.main))
                }
                Spacer()
            }.padding(20)
        }
        .background(Dg.paper)
        .onChange(of: pick) { _, item in
            guard let item else { return }
            loading = true
            Task {
                let d = try? await item.loadTransferable(type: Data.self)
                await MainActor.run { loading = false; data = d; pick = nil }
            }
        }
        .fullScreenCover(isPresented: Binding(get: { data != nil }, set: { if !$0 { data = nil } })) {
            if let data { EditorView(data: data) }
        }
    }
}

struct EditorView: View {
    let data: Data
    @Environment(\.dismiss) private var dismiss
    @State private var preview: CIImage?
    @State private var shown: UIImage?
    @State private var look = Look()
    @State private var undo: [Look] = []
    @State private var tool = "Adjust"
    @State private var message: String?
    @State private var shareURL: URL?

    var body: some View {
        VStack(spacing: 0) {
            HStack(spacing: 14) {
                Button { dismiss() } label: { Image(systemName: "xmark") }
                Spacer()
                Button("Undo") { if let l = undo.popLast() { look = l } }.disabled(undo.isEmpty)
                Button("Share") { export(share: true) }
                Button("Save") { export(share: false) }.bold()
            }
            .foregroundStyle(.white).padding(14)
            GeometryReader { g in
                ZStack {
                    if let shown { Image(uiImage: shown).resizable().scaledToFit() } else { ProgressView().tint(.white) }
                }.frame(width: g.size.width, height: g.size.height)
            }
            panel.padding(.horizontal, 16).padding(.vertical, 8)
            HStack {
                ForEach(["Crop", "Turn", "Adjust", "Filters"], id: \.self) { t in
                    Button(t) { tool = t }.frame(maxWidth: .infinity).foregroundStyle(tool == t ? Dg.rose : .white)
                }
            }.padding(.vertical, 12)
        }
        .background(Color.black.ignoresSafeArea())
        .task {
            preview = Edit.load(data, maxSide: 1600)
            redraw()
        }
        .onChange(of: look) { _, _ in redraw() }
        .alert(message ?? "", isPresented: Binding(get: { message != nil }, set: { if !$0 { message = nil } })) { Button("OK") {} }
        .sheet(item: Binding(get: { shareURL.map { Shared(url: $0) } }, set: { shareURL = $0?.url })) { s in ShareSheet(items: [s.url]) }
    }

    private func change(_ f: (inout Look) -> Void) { undo.append(look); if undo.count > 40 { undo.removeFirst() }; f(&look) }

    private func redraw() {
        guard let p = preview else { return }
        let l = look
        Task.detached { let img = Edit.render(Edit.apply(p, l)); await MainActor.run { shown = img } }
    }

    @ViewBuilder private var panel: some View {
        switch tool {
        case "Crop":
            let ratios: [(String, CGFloat?)] = [("Free", nil), ("Square", 1), ("4:3", 4 / 3), ("3:4", 3 / 4), ("16:9", 16 / 9), ("9:16", 9 / 16)]
            chips(ratios.map { r in (r.0, {
                guard let p = preview else { return }
                var e = p.extent.size
                if look.turns % 2 == 1 { e = CGSize(width: e.height, height: e.width) }
                change { $0.crop = Edit.box(e, r.1) }
            }) }, selected: nil)
        case "Turn":
            chips([("↻ Right", { change { $0.turns = ($0.turns + 1) % 4; $0.crop = CGRect(x: 0, y: 0, width: 1, height: 1) } }),
                   ("↺ Left", { change { $0.turns = ($0.turns + 3) % 4; $0.crop = CGRect(x: 0, y: 0, width: 1, height: 1) } }),
                   ("⇋ Mirror", { change { $0.mirror.toggle() } })], selected: nil)
        case "Filters":
            chips(Edit.filters.map { f in (f.0, { change { $0.filter = f.0 } }) }, selected: look.filter)
        default:
            VStack(spacing: 2) {
                slider("Brightness", \.bright); slider("Contrast", \.contrast); slider("Colour", \.saturation); slider("Warmth", \.warmth)
            }
        }
    }

    private func slider(_ name: String, _ kp: WritableKeyPath<Look, Double>) -> some View {
        HStack {
            Text(name).font(.footnote).foregroundStyle(.white).frame(width: 84, alignment: .leading)
            Slider(value: Binding(get: { look[keyPath: kp] }, set: { look[keyPath: kp] = $0 }), in: -1...1, onEditingChanged: { editing in
                if editing { undo.append(look) }
            }).tint(Dg.rose)
        }
    }

    private func chips(_ items: [(String, () -> Void)], selected: String?) -> some View {
        ScrollView(.horizontal, showsIndicators: false) {
            HStack(spacing: 8) {
                ForEach(items.indices, id: \.self) { i in
                    let on = items[i].0 == selected
                    Button(items[i].0, action: items[i].1).font(.subheadline)
                        .padding(.horizontal, 14).padding(.vertical, 8)
                        .foregroundStyle(on ? Dg.deep : .white)
                        .background(Capsule().fill(on ? AnyShapeStyle(Dg.main) : AnyShapeStyle(Color.white.opacity(0.14))))
                }
            }
        }
    }

    private func export(share: Bool) {
        let l = look
        let d = data
        Task.detached {
            guard let full = Edit.load(d, maxSide: 8000), let img = Edit.render(Edit.apply(full, l)), let jpg = img.jpegData(compressionQuality: 0.92) else {
                await MainActor.run { message = "Could not make the picture." }; return
            }
            if share {
                let f = Date().formatted(.iso8601.year().month().day().time(includingFractionalSeconds: false)).replacingOccurrences(of: ":", with: ".")
                let url = FileManager.default.temporaryDirectory.appendingPathComponent("Digonto \(f).jpg")
                try? jpg.write(to: url)
                await MainActor.run { shareURL = url }
                return
            }
            let status = await PHPhotoLibrary.requestAuthorization(for: .addOnly)
            guard status == .authorized || status == .limited else { await MainActor.run { message = "Allow Digonto Images to add photos in Settings." }; return }
            do {
                try await PHPhotoLibrary.shared().performChanges { PHAssetCreationRequest.forAsset().addResource(with: .photo, data: jpg, options: nil) }
                await MainActor.run { message = "Saved to your photos." }
            } catch { await MainActor.run { message = "Could not save: \(error.localizedDescription)" } }
        }
    }
}

struct Shared: Identifiable { let url: URL; var id: String { url.path } }

struct ShareSheet: UIViewControllerRepresentable {
    let items: [Any]
    func makeUIViewController(context: Context) -> UIActivityViewController { UIActivityViewController(activityItems: items, applicationActivities: nil) }
    func updateUIViewController(_ vc: UIActivityViewController, context: Context) {}
}
