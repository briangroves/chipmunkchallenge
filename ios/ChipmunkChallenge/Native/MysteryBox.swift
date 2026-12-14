import SwiftUI

/* Mystery boxes in the HUD and on the win card (the web page's .mbox, .heldchip and .reveal). */

/// `.mbox`: a rounded square with a rainbow turning inside it and a white "?" (grey and still when `grey`).
struct MysteryBoxIcon: View {
    var size: CGFloat = 20
    var grey = false
    @Environment(\.accessibilityReduceMotion) private var reduceMotion

    private static let rainbow = Gradient(colors: [0xFF4D4D, 0xFFA53A, 0xFFE14D, 0x5FD35F, 0x4DC3FF, 0x6B6BFF, 0xC065FF,
                                                   0xFF4D4D].map { Color(hex: $0) })

    var body: some View {
        let shape = RoundedRectangle(cornerRadius: size * 0.3, style: .continuous)
        TimelineView(.animation(paused: grey || reduceMotion)) { tl in
            let turn = grey || reduceMotion ? 0 : tl.date.timeIntervalSinceReferenceDate / 1.6 * 360
            ZStack {
                if grey {
                    Color(hex: 0xBBBBBB)
                } else {
                    AngularGradient(gradient: Self.rainbow, center: .center)
                        .frame(width: size * 2.2, height: size * 2.2)
                        .rotationEffect(.degrees(turn.truncatingRemainder(dividingBy: 360)))
                }
                Text("?")
                    .font(.system(size: size * 0.7, weight: .black))
                    .foregroundStyle(.white)
                    .shadow(color: Color(hex: 0x1F2A18), radius: 0.6)
                    .shadow(color: Color(hex: 0x1F2A18), radius: 0, y: 1)
            }
            .frame(width: size, height: size)
            .clipShape(shape)
            .overlay(shape.strokeBorder(Color(hex: 0x1F2A18), lineWidth: max(2, size * 0.07)))
        }
        .frame(width: size, height: size)
        .accessibilityHidden(true)
    }
}

/// `.reveal`: the win card opens the boxes. They shake, burst, and the tools inside pop out. Boxes lost to help show
/// grey with a red ✕.
struct BoxRevealView: View {
    let box: GameModel.BoxReveal
    /// Extra wait before it opens (seconds), so a second reveal on the same card follows the first.
    var delay: Double = 0
    @SwiftUI.State private var phase = 0     // 0 shut, 1 shaking, 2 burst, 3 tools shown
    @SwiftUI.State private var wobble: Double = 0
    @Environment(\.accessibilityReduceMotion) private var reduceMotion

    private var n: Int { min(3, max(1, box.count)) }
    private var boxSize: CGFloat { n > 1 ? 52 : 64 }

    /// "Backpack full: Magic Wand is at 99, the most you can hold."
    private var fullNote: String {
        var names: [String] = []
        for t in box.full where !names.contains(t.name) { names.append(t.name) }
        return "Backpack full: \(names.joined(separator: " and ")) \(names.count > 1 ? "are" : "is") at \(Tool.maxHeld), "
            + "the most you can hold."
    }

    var body: some View {
        ZStack {
            HStack(spacing: 8) {
                ForEach(0..<n, id: \.self) { _ in MysteryBoxIcon(size: boxSize, grey: box.lost) }
            }
            .opacity(box.lost ? 0.55 : phase >= 2 ? 0 : 1)
            .scaleEffect(phase >= 2 && !box.lost ? 1.3 : 1)
            .rotationEffect(.degrees(wobble))
            if box.lost {
                Text("✕").font(.system(size: 44, weight: .black)).foregroundStyle(Color(hex: 0xC62828))
            } else {
                Circle()
                    .fill(RadialGradient(colors: [Color(hex: 0xFFF6B0), Color(hex: 0xFFD54A), .clear],
                                         center: .center, startRadius: 0, endRadius: 60))
                    .frame(width: 120, height: 120)
                    .scaleEffect(phase >= 2 ? 1.2 : 0.3)
                    .opacity(phase == 2 ? 1 : 0)
                HStack(spacing: n > 1 ? 10 : 14) {
                    ForEach(Array(box.tools.enumerated()), id: \.offset) { _, t in
                        ToolIcon(tool: t, size: n > 1 ? 34 : 46)
                    }
                }
                .scaleEffect(phase >= 3 ? 1 : 0.2)
                .opacity(phase >= 3 ? 1 : 0)
            }
        }
        .frame(minWidth: 84, minHeight: 84)
        .padding(.top, 6)
        .padding(.bottom, 2)
        .overlay(alignment: .bottom) {
            // A tool the player already has the most of: it doesn't go in, and the card says why.
            if !box.lost && !box.full.isEmpty {
                Text(fullNote)
                    .font(Theme.body(13, 800))
                    .foregroundStyle(Color(hex: 0xC62828))
                    .multilineTextAlignment(.center)
                    .fixedSize()
                    .offset(y: 20)
                    .opacity(phase >= 3 ? 1 : 0)
            }
        }
        .padding(.bottom, !box.lost && !box.full.isEmpty ? 20 : 0)
        .accessibilityElement(children: .ignore)
        .accessibilityLabel(box.lost ? "Mystery box lost"
                            : "Mystery box: " + box.tools.map(\.name).joined(separator: ", ")
                              + (box.full.isEmpty ? "" : ". " + fullNote))
        .task {
            if box.lost { return }
            if reduceMotion {
                phase = 3
                return
            }
            try? await Task.sleep(for: .milliseconds(250 + Int(delay * 1000)))
            phase = 1
            for a in [-8.0, 8, -6, 6, -3, 0] {
                withAnimation(.easeInOut(duration: 0.11)) { wobble = a }
                try? await Task.sleep(for: .milliseconds(115))
            }
            withAnimation(.easeOut(duration: 0.35)) { phase = 2 }
            try? await Task.sleep(for: .milliseconds(150))
            withAnimation(.spring(response: 0.45, dampingFraction: 0.55)) { phase = 3 }
        }
    }
}

/// Home's Pro pass clock: the time left on a streak's free Pro. Tapping it opens the unlock screen.
struct ProPassChip: View {
    @ObservedObject var model: GameModel

    var body: some View {
        Button { model.openPaywall() } label: {
            VStack(spacing: -2) {
                Text("PRO").font(Theme.body(10, 900)).tracking(0.6)
                Text(model.passClock).font(Theme.body(14, 800)).monospacedDigit()
            }
            .foregroundStyle(Theme.ink)
            .padding(.horizontal, 9)
            .frame(height: HUDButton.diameter)
            .background(Capsule().fill(Theme.gold).shadow(color: .black.opacity(0.12), radius: 1.5, y: 1))
        }
        .buttonStyle(Pressable())
        .accessibilityLabel("Free Chipmunk Pro pass, \(model.passClock) left")
    }
}

/// Home's daily gift (`.giftcard`): one free mystery box a day. Greyed once today's is opened.
struct GiftButton: View {
    @ObservedObject var model: GameModel

    var body: some View {
        let ready = model.giftReady
        Button { model.openGift() } label: {
            HStack(spacing: 5) {
                MysteryBoxIcon(size: 24, grey: !ready)
                Text(ready || !model.isPro ? "Gift" : "✓").font(Theme.body(14, 800)).foregroundStyle(Theme.ink)
            }
            .padding(.leading, 6)
            .padding(.trailing, 10)
            .frame(height: HUDButton.diameter)
            .background(Capsule().fill(.white.opacity(0.92)).shadow(color: .black.opacity(0.12), radius: 1.5, y: 1))
            .overlay(Capsule().strokeBorder(ready ? Theme.gold : .clear, lineWidth: 3))
            .opacity(ready ? 1 : 0.5)
        }
        .buttonStyle(Pressable())
        .disabled(!ready)
        .accessibilityLabel(ready ? "Daily gift: a free mystery box" : "Daily gift opened. Come back tomorrow")
        .proLock(!model.isPro, "Daily gift") { model.openPaywall(.dailyGift) }
    }
}

/// The daily gift opening (`.giftov`): a dimmed screen with a card that shakes the box open to show the tool.
struct GiftOverlay: View {
    @ObservedObject var model: GameModel
    let box: GameModel.BoxReveal

    var body: some View {
        ZStack {
            Color(red: 20 / 255, green: 28 / 255, blue: 16 / 255, opacity: 0.55)
                .ignoresSafeArea()
                .onTapGesture { model.closeGift() }
            VStack(spacing: 10) {
                Text("🎁").font(.system(size: 34))
                Text("Daily gift").font(Theme.display(24)).foregroundStyle(Theme.ink)
                BoxRevealView(box: box)
                Button { model.closeGift() } label: { Text("✓").bigLabel(alt: false).frame(minWidth: 120) }
                    .buttonStyle(Pressable())
                    .accessibilityLabel("Done")
            }
            .padding(.vertical, 22)
            .padding(.horizontal, 28)
            .frame(minWidth: 220)
            .background(RoundedRectangle(cornerRadius: 24).fill(Color(hex: 0xFFFDF5))
                .shadow(color: .black.opacity(0.3), radius: 20, y: 12))
            .accessibilityAddTraits(.isModal)
        }
    }
}
