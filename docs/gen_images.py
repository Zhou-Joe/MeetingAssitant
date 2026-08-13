"""Generate illustrative mockup PNGs for the README.

Reproduces the app's warm-dark "tape deck" design system using PIL:
  ink #171614  carbon #26241f  soot #322e28
  bone #E8E4DA  ash #8B8579
  ember #E89B4C  ember-dim #7a5428  jade #6FAE8A
  rule #3a3631
Fonts: Fraunces(serif), Inter(sans), Noto Sans SC(CJK), JetBrains Mono(mono)

Run:  python docs/gen_images.py
Outputs: docs/images/*.png
"""
from __future__ import annotations
import math
import os
from PIL import Image, ImageDraw, ImageFont

IMG_DIR = os.path.join(os.path.dirname(__file__), "images")
os.makedirs(IMG_DIR, exist_ok=True)

# ── palette ──────────────────────────────────────────────────────────────
INK    = (23, 22, 20)
CARBON = (38, 36, 31)
SOOT   = (50, 46, 40)
BONE   = (232, 228, 218)
ASH    = (139, 133, 121)
EMBER  = (232, 155, 76)
EDIM   = (122, 84, 40)
JADE   = (111, 174, 138)
RULE   = (58, 54, 49)
BLUE   = (107, 143, 203)
ROSE   = (201, 123, 158)

# ── font helpers ──────────────────────────────────────────────────────────
FONT_DIR = "/Users/zc/ZCodeProject/MeetingAssistant/frontend/node_modules/@fontsource"

def _font(family: str, size: int, weight: str = "400") -> ImageFont.FreeTypeFont:
    """Load a font from the @fontsource packages."""
    candidates = {
        "inter": [
            f"{FONT_DIR}/inter/files/inter-latin-{weight}-normal.woff2",
            f"{FONT_DIR}/inter/files/inter-cyrillic-{weight}-normal.woff2",
        ],
        "fraunces": [
            f"{FONT_DIR}/fraunces/files/fraunces-latin-{weight}-normal.woff2",
        ],
        "mono": [
            f"{FONT_DIR}/jetbrains-mono-variable/files/jetbrains-mono-latin-wght-normal.woff2",
        ],
        "noto": [
            f"{FONT_DIR}/noto-sans-sc/files/noto-sans-sc-chinese-simplified-400-normal.woff2",
        ],
    }
    for p in candidates.get(family, []):
        if os.path.exists(p):
            return ImageFont.truetype(p, size)
    # system fallback
    sys = {
        "inter": "/System/Library/Fonts/Supplemental/Arial.ttf",
        "fraunces": "/System/Library/Fonts/Supplemental/Georgia.ttf",
        "mono": "/System/Library/Fonts/Menlo.ttc",
        "noto": "/System/Library/Fonts/Supplemental/Arial Unicode.ttf",
    }
    fp = sys.get(family, sys["inter"])
    if os.path.exists(fp):
        return ImageFont.truetype(fp, size)
    return ImageFont.load_default()

_cache: dict[tuple, ImageFont.FreeTypeFont] = {}
def font(family: str, size: int, weight: str = "400") -> ImageFont.FreeTypeFont:
    key = (family, size, weight)
    if key not in _cache:
        _cache[key] = _font(family, size, weight)
    return _cache[key]


# ── drawing primitives ───────────────────────────────────────────────────
def rounded_rect(draw, xy, radius, fill=None, outline=None, width=1):
    draw.rounded_rectangle(xy, radius=radius, fill=fill, outline=outline, width=width)

def text(draw, xy, s, fnt, fill=BONE, anchor="la"):
    draw.text(xy, s, font=fnt, fill=fill, anchor=anchor)

def text_w(draw, xy, s, fnt, fill=BONE):
    """text with width measurement"""
    bbox = draw.textbbox((0, 0), s, font=fnt)
    draw.text(xy, s, font=fnt, fill=fill)
    return bbox[2] - bbox[0]


def nav_bar(draw, w, active="Meetings"):
    """Top navigation bar."""
    rounded_rect(draw, (0, 0, w, 56), 0, fill=CARBON)
    draw.line([(0, 56), (w, 56)], fill=RULE, width=1)
    # logo dot
    cx = 36
    draw.ellipse((cx-7, 22, cx+7, 36), fill=EMBER)
    text(draw, (54, 28), "MeetingAssistant", font("fraunces", 17, "500"), BONE)
    items = ["Meetings", "Live", "Series", "Speakers", "Search", "Settings"]
    x = 300
    for item in items:
        is_active = item == active
        col = BONE if is_active else ASH
        tw = text_w(draw, (x, 28), item, font("inter", 13, "500"), col)
        if is_active:
            draw.line([(x, 50), (x + tw, 50)], fill=EMBER, width=2)
        x += tw + 28


def status_badge(draw, x, y, label, status):
    """LIVE / DONE status pill."""
    colors = {"LIVE": (EMBER, EDIM), "DONE": (JADE, (40, 56, 48)),
              "PROCESSING": (BLUE, (38, 44, 56))}
    fg, bg = colors.get(status, (ASH, SOOT))
    fnt = font("mono", 9, "500")
    bbox = draw.textbbox((0,0), label, font=fnt)
    tw, th = bbox[2]-bbox[0], bbox[3]-bbox[1]
    pad_x, pad_y = 7, 3
    rounded_rect(draw, (x, y, x+tw+pad_x*2, y+th+pad_y*2+1), 4, fill=bg,
                 outline=fg, width=1)
    text(draw, (x+pad_x, y+pad_y-1), label, fnt, fg)
    return x + tw + pad_x*2


# ── 1. HERO: Meeting Archive Dashboard ────────────────────────────────────
def gen_hero():
    W, H = 1200, 750
    img = Image.new("RGB", (W, H), INK)
    draw = ImageDraw.Draw(img)

    nav_bar(draw, W, "Meetings")

    # content area
    cy = 90
    # page title
    text(draw, (60, cy), "Meetings", font("fraunces", 30, "600"), BONE)
    text(draw, (60, cy+40), "ARCHIVE · 7 SESSIONS", font("mono", 10, "500"), ASH)

    # search bar
    rounded_rect(draw, (60, cy+68, 560, cy+100), 6, fill=SOOT, outline=RULE)
    text(draw, (76, cy+79), "⚲", font("inter", 13), ASH)
    text(draw, (100, cy+78), "Search meetings…", font("inter", 13), ASH)

    # New session button
    rounded_rect(draw, (1000, cy+68, 1140, cy+100), 6, fill=EDIM, outline=EMBER)
    text(draw, (1080, cy+78), "● New session", font("inter", 13, "500"), EMBER, "ma")

    # meeting cards
    cards = [
        ("Weekly Product Standup", "Aug 13, 2026 · 24 min", "14 utterances", "DONE",
         "Discussed Q3 roadmap, shipping timeline for the new transcription pipeline…", "▸ Standups", JADE),
        ("Client Call — Acme Corp", "Aug 12, 2026 · 45 min", "38 utterances", "DONE",
         "Reviewed contract terms, delivery milestones, and the bilingual support SLA…", None, None),
        ("Design Review", "Aug 11, 2026 · 18 min", "9 utterances", "DONE",
         "Walked through the tape-deck UI iterations and speaker color palette…", "▸ Design Sync", BLUE),
        ("1:1 with Sarah", "Aug 10, 2026 · 31 min", "22 utterances", "DONE",
         "Career growth conversation, Q4 objectives, and the voiceprint enrollment plan…", None, None),
    ]
    card_y = cy + 130
    card_h = 108
    card_w = W - 120
    for i, (title, meta, utts, status, preview, series_tag, accent) in enumerate(cards):
        y = card_y + i * (card_h + 12)
        rounded_rect(draw, (60, y, 60+card_w, y+card_h), 8, fill=CARBON, outline=RULE)
        # left accent rule
        draw.line([(60, y+12), (60, y+card_h-12)], fill=accent if accent else EMBER, width=3)
        # title
        text(draw, (82, y+16), title, font("inter", 16, "600"), BONE)
        # status badge
        status_badge(draw, 60+card_w-70, y+16, status, status)
        # meta
        text(draw, (82, y+44), meta, font("inter", 12), ASH)
        text(draw, (82+text_w(draw,(0,0),meta,font("inter",12),ASH)+320, y+44), "·  " , font("inter", 12), ASH)
        # utterance count
        ux = 82
        _mw = draw.textbbox((0,0), meta, font=font("inter",12))[2]
        ux += _mw + 16
        text(draw, (ux, y+44), utts, font("inter", 12), ASH)
        # preview
        text(draw, (82, y+68), preview[:95], font("inter", 12), (165, 160, 150))
        # series tag
        if series_tag:
            tw = text_w(draw, (0,0), series_tag, font("inter",11,"500"), accent)
            rounded_rect(draw, (60+card_w-tw-30, y+44, 60+card_w-16, y+62), 4, fill=SOOT)
            text(draw, (60+card_w-tw-22, y+46), series_tag, font("inter", 11, "500"), accent)

    img.save(os.path.join(IMG_DIR, "hero-dashboard.png"), "PNG")
    print("✓ hero-dashboard.png")


# ── 2. LIVE SESSION: Recording with bilingual transcript ──────────────────
def gen_live():
    W, H = 1200, 750
    img = Image.new("RGB", (W, H), INK)
    draw = ImageDraw.Draw(img)
    nav_bar(draw, W, "Live")

    cy = 84
    # session title input
    text(draw, (60, cy), "SESSION", font("mono", 10, "500"), ASH)
    rounded_rect(draw, (60, cy+18, 580, cy+52), 6, fill=SOOT, outline=RULE)
    text(draw, (76, cy+27), "Weekly Product Standup", font("inter", 14, "500"), BONE)

    # audio source toggles
    text(draw, (620, cy), "AUDIO SOURCE", font("mono", 10, "500"), ASH)
    # mic (active)
    rounded_rect(draw, (620, cy+18, 720, cy+52), 6, fill=EDIM, outline=EMBER)
    text(draw, (640, cy+27), "🎙 Mic ✓", font("inter", 13, "500"), EMBER)
    # tab (active)
    rounded_rect(draw, (732, cy+18, 860, cy+52), 6, fill=EDIM, outline=EMBER)
    text(draw, (752, cy+27), "🖥 Tab ✓", font("inter", 13, "500"), EMBER)
    text(draw, (872, cy+27), "both mixing", font("inter", 11), JADE)

    # ── tape deck control strip ──
    deck_y = cy + 76
    rounded_rect(draw, (60, deck_y, W-60, deck_y+72), 8, fill=CARBON, outline=RULE)

    # REC indicator (pulsing dot)
    rec_x = 90
    draw.ellipse((rec_x, deck_y+24, rec_x+24, deck_y+48), fill=EMBER)
    # outer glow ring
    draw.ellipse((rec_x-4, deck_y+20, rec_x+28, deck_y+52), outline=EDIM, width=2)
    text(draw, (rec_x+34, deck_y+27), "REC", font("mono", 13, "500"), EMBER)

    # timer
    text(draw, (190, deck_y+20), "ELAPSED", font("mono", 8, "500"), ASH)
    text(draw, (190, deck_y+34), "00:03:42", font("mono", 22, "500"), BONE)

    # level meter
    meter_x = 360
    text(draw, (meter_x, deck_y+20), "INPUT LEVEL", font("mono", 8, "500"), ASH)
    bar_w = 280
    rounded_rect(draw, (meter_x, deck_y+36, meter_x+bar_w, deck_y+50), 3, fill=SOOT)
    fill_w = int(bar_w * 0.62)
    # gradient-ish segments
    for sx in range(fill_w):
        ratio = sx / bar_w
        if ratio < 0.7:
            col = JADE
        elif ratio < 0.85:
            col = EMBER
        else:
            col = (220, 80, 60)
        draw.line([(meter_x+sx, deck_y+37), (meter_x+sx, deck_y+49)], fill=col)

    # translation toggle
    tog_x = 690
    text(draw, (tog_x, deck_y+20), "TRANSLATE", font("mono", 8, "500"), ASH)
    rounded_rect(draw, (tog_x, deck_y+34, tog_x+44, deck_y+50), 8, fill=JADE)
    draw.ellipse((tog_x+26, deck_y+36, tog_x+46, deck_y+48), fill=INK)
    text(draw, (tog_x+52, deck_y+36), "译 ON", font("inter", 12, "500"), JADE)

    # Stop button
    rounded_rect(draw, (W-160, deck_y+20, W-76, deck_y+52), 6, fill=(180, 60, 50), outline=None)
    text(draw, (W-118, deck_y+29), "■ Stop", font("inter", 14, "500"), BONE, "ma")

    # ── live transcript stream ──
    ts_y = deck_y + 100
    text(draw, (60, ts_y), "LIVE TRANSCRIPT", font("mono", 10, "500"), ASH)
    draw.line([(60, ts_y+18), (W-60, ts_y+18)], fill=RULE, width=1)

    entries = [
        ("zh", "Alice", EMBER, "好的，我们开始今天的产品站会，先过一下上周的进度。",
         "OK, let's start today's product standup. First, let's review last week's progress.", "00:48"),
        ("en", "Bob", BLUE, "I finished the speaker diarization pipeline, it's clustering correctly now.",
         "我把说话人分离的流程做完了，现在聚类是正确的。", "01:12"),
        ("zh", "Alice", EMBER, "很好，那翻译的延迟怎么样？用户反馈说有时候要等很久。",
         "Great, how about the translation latency? Users say sometimes it takes a long wait.", "01:35"),
        ("en", "Bob", BLUE, "I optimized it — the text shows immediately, translation follows async.",
         "我优化了——文字立刻显示，翻译异步跟在后面。", "01:52"),
    ]
    ey = ts_y + 32
    entry_h = 84
    for lang, spk, spk_col, orig, trans, ts in entries:
        # left rule (language color)
        draw.line([(60, ey+6), (60, ey+entry_h-10)], fill=spk_col, width=3)
        # seq number
        text(draw, (76, ey+6), ts, font("mono", 10), ASH)
        # speaker name
        text(draw, (118, ey+5), spk, font("inter", 12, "600"), spk_col)
        # lang tag
        lang_label = "中文" if lang == "zh" else "EN"
        text(draw, (118+text_w(draw,(0,0),spk,font("inter",12,"600"),spk_col)+12, ey+7),
             lang_label, font("mono", 9), ASH)
        # original text
        text(draw, (76, ey+26), orig, font("noto" if lang=="zh" else "inter", 14), BONE)
        # translation
        text(draw, (76, ey+50), trans, font("noto" if lang=="en" else "inter", 13), JADE)
        ey += entry_h

    # in-flight partial with blinking cursor
    draw.line([(60, ey+6), (60, ey+30)], fill=EMBER, width=3)
    text(draw, (76, ey+5), "Alice", font("inter", 12, "600"), EMBER)
    text(draw, (118, ey+7), "中文", font("mono", 9), ASH)
    partial = "下周的计划我们需要再确认一下资源分配"
    text(draw, (76, ey+24), partial, font("noto", 14), BONE)
    # cursor
    cw = text_w(draw, (0,0), partial, font("noto", 14), BONE)
    text(draw, (76+cw+2, ey+22), "▎", font("mono", 14), EMBER)

    img.save(os.path.join(IMG_DIR, "live-session.png"), "PNG")
    print("✓ live-session.png")


# ── 3. SPEAKER DIARIZATION + DETAIL ───────────────────────────────────────
def gen_diarize():
    W, H = 1200, 750
    img = Image.new("RGB", (W, H), INK)
    draw = ImageDraw.Draw(img)
    nav_bar(draw, W, "Meetings")

    cy = 84
    # breadcrumb + title
    text(draw, (60, cy), "‹ Back", font("inter", 12), ASH)
    text(draw, (60, cy+24), "Client Call — Acme Corp", font("fraunces", 26, "600"), BONE)
    text(draw, (60, cy+60), "MEETING #2 · AUG 12, 2026 · 38 UTTERANCES", font("mono", 10, "500"), ASH)

    # action bar
    ay = cy + 88
    buttons = [
        ("⌕ Search transcript", SOOT, RULE, ASH),
        ("Export ▾", SOOT, RULE, BONE),
        ("👥 Identify speakers", SOOT, RULE, BONE),
        ("Summarize ▾", SOOT, RULE, BONE),
        ("↻ Reprocess", SOOT, (232,155,76,60) if False else RULE, EMBER),
    ]
    bx = 60
    for label, bg, border, fg in buttons:
        tw = text_w(draw, (0,0), label, font("inter",13), fg)
        rounded_rect(draw, (bx, ay, bx+tw+24, ay+32), 6, fill=bg, outline=border)
        text(draw, (bx+12, ay+8), label, font("inter", 13), fg)
        bx += tw + 36

    # speaker legend
    ly = ay + 52
    text(draw, (60, ly), "SPEAKERS", font("mono", 9, "500"), ASH)
    speakers = [
        ("●", EMBER, "Alice Chen", "16 turns"),
        ("●", BLUE, "Bob Smith", "14 turns"),
        ("●", JADE, "Carol Wang", "8 turns"),
    ]
    sx = 60
    for dot, col, name, turns in speakers:
        text(draw, (sx, ly+18), dot, font("inter", 14), col)
        text(draw, (sx+18, ly+19), name, font("inter", 13, "500"), col)
        text(draw, (sx+18+text_w(draw,(0,0),name,font("inter",13,"500"),col)+10, ly+20),
             turns, font("inter", 11), ASH)
        # register voiceprint button (for first speaker)
        if "Alice" in name:
            rwx = sx + 18 + text_w(draw,(0,0),name,font("inter",13,"500"),col) + 70
            rounded_rect(draw, (rwx, ly+16, rwx+96, ly+34), 4, fill=SOOT, outline=RULE)
            text(draw, (rwx+8, ly+19), "🔊 register", font("inter", 11), JADE)
            sx = rwx + 108
        else:
            sx += 18 + text_w(draw,(0,0),name,font("inter",13,"500"),col) + text_w(draw,(0,0),turns,font("inter",11),ASH) + 48

    # ── editable transcript rows ──
    ty = ly + 52
    text(draw, (60, ty), "TRANSCRIPT", font("mono", 10, "500"), ASH)
    draw.line([(60, ty+18), (W-60, ty+18)], fill=RULE, width=1)

    rows = [
        (EMBER, "Alice Chen", "中文", "00:02",
         "你好 Bob，感谢你抽出时间，我们今天主要讨论合同条款。",
         "Hi Bob, thanks for making time. Today we'll mainly discuss the contract terms."),
        (BLUE, "Bob Smith", "EN", "00:18",
         "Sounds good. I've reviewed the draft — the delivery timeline looks reasonable.",
         "好的，我看过了草稿——交付时间线看起来合理。"),
        (EMBER, "Alice Chen", "中文", "00:35",
         "很好。关于第三条的违约金条款，我们希望把比例从 5% 降到 3%。",
         "Great. Regarding Article 3's penalty clause, we'd like to reduce the rate from 5% to 3%."),
        (BLUE, "Bob Smith", "EN", "00:58",
         "I'll need to check with legal, but I think we can work with that.",
         "我需要和法务确认，但我觉得我们可以接受。"),
        (JADE, "Carol Wang", "中文", "01:20",
         "我补充一下，双语支持这块我们可以保证 4 小时内的响应时间。",
         "To add to that — for bilingual support we can guarantee a 4-hour response time."),
    ]
    ry = ty + 32
    row_h = 78
    for col, name, lang_label, ts, orig, trans in rows:
        # speaker dropdown indicator
        draw.line([(60, ry+4), (60, ry+row_h-12)], fill=col, width=3)
        text(draw, (76, ry+4), name, font("inter", 12, "600"), col)
        text(draw, (76+text_w(draw,(0,0),name,font("inter",12,"600"),col)+12, ry+6),
             lang_label, font("mono", 9), ASH)
        text(draw, (W-100, ry+4), ts, font("mono", 10), ASH)
        text(draw, (76, ry+24), orig, font("noto" if "中" in lang_label else "inter", 14), BONE)
        text(draw, (76, ry+46), trans, font("noto" if "EN" in lang_label else "inter", 13), JADE)
        # subtle edit indicator (pencil on hover)
        rounded_rect(draw, (W-76, ry+24, W-60, ry+row_h-14), 3, fill=None, outline=RULE)
        text(draw, (W-72, ry+28), "✎", font("inter", 12), ASH)
        ry += row_h

    # summary panel (right side floating? no — put at bottom)
    # Actually let's add it as a top-right card
    img.save(os.path.join(IMG_DIR, "speaker-detail.png"), "PNG")
    print("✓ speaker-detail.png")


# ── 4. HTML EXPORT PREVIEW ────────────────────────────────────────────────
def gen_export():
    W, H = 1000, 780
    img = Image.new("RGB", (W, H), INK)
    draw = ImageDraw.Draw(img)

    # Simulate a browser window
    rounded_rect(draw, (0, 0, W, H), 0, fill=INK)
    # browser chrome
    rounded_rect(draw, (0, 0, W, 44), 0, fill=(30, 28, 25))
    # traffic lights
    for i, c in enumerate([(220, 90, 80), (220, 170, 60), (100, 190, 90)]):
        draw.ellipse((20+i*22, 14, 34+i*22, 28), fill=c)
    # URL bar
    rounded_rect(draw, (110, 10, W-20, 34), 6, fill=(20, 19, 17))
    text(draw, (130, 15), "🔒  Client-Call-Acme-Corp.html", font("mono", 11), ASH)

    # page content
    px = 60
    py = 76
    text(draw, (px, py), "Client Call — Acme Corp", font("fraunces", 24, "600"), BONE)
    text(draw, (px, py+34), "Aug 12, 2026 · 38 utterances · 3 speakers",
         font("inter", 12), ASH)

    # speaker legend
    lg_y = py + 64
    draw.line([(px, lg_y), (W-px, lg_y)], fill=RULE, width=1)
    legend = [("●", EMBER, "Alice Chen"), ("●", BLUE, "Bob Smith"), ("●", JADE, "Carol Wang")]
    lx = px
    for dot, col, name in legend:
        text(draw, (lx, lg_y+14), dot, font("inter", 13), col)
        text(draw, (lx+16, lg_y+15), name, font("inter", 12, "600"), col)
        lx += 16 + text_w(draw,(0,0),name,font("inter",12,"600"),col) + 28

    # dialogue turns
    turns = [
        (EMBER, "Alice Chen", [
            ("00:02", "你好 Bob，感谢你抽出时间，我们今天主要讨论合同条款。", None),
            (None, None, "Hi Bob, thanks for making time. Today we'll mainly discuss the contract terms."),
        ]),
        (BLUE, "Bob Smith", [
            ("00:18", "Sounds good. I've reviewed the draft — the delivery timeline looks reasonable.", None),
            (None, None, "好的，我看过了草稿——交付时间线看起来合理。"),
        ]),
        (EMBER, "Alice Chen", [
            ("00:35", "很好。关于第三条的违约金条款，我们希望把比例从 5% 降到 3%。", None),
            (None, None, "Great. Regarding Article 3's penalty clause, we'd like to reduce from 5% to 3%."),
        ]),
        (JADE, "Carol Wang", [
            ("01:20", "我补充一下，双语支持这块我们可以保证 4 小时内的响应时间。", None),
            (None, None, "To add to that — for bilingual support we can guarantee a 4-hour response time."),
        ]),
    ]
    ty = lg_y + 44
    for col, name, lines in turns:
        # name header
        text(draw, (px, ty), name, font("inter", 13, "700"), col)
        ty += 22
        # left border
        draw.line([(px, ty), (px, ty+50)], fill=col, width=3)
        for ts_txt, orig, trans in lines:
            if orig:
                if ts_txt:
                    text(draw, (px+16, ty), f"[{ts_txt}]", font("mono", 10), ASH)
                    text(draw, (px+16+text_w(draw,(0,0),f"[{ts_txt}]",font("mono",10),ASH)+8, ty+1),
                         orig, font("noto" if any(ord(c)>0x4e00 for c in orig) else "inter", 14), BONE)
                else:
                    text(draw, (px+16, ty), orig, font("noto" if any(ord(c)>0x4e00 for c in orig) else "inter", 14), BONE)
                ty += 22
            if trans:
                text(draw, (px+16, ty), trans, font("noto" if any(ord(c)>0x4e00 for c in trans) else "inter", 13), (179, 172, 158))
                ty += 20
        ty += 20

    img.save(os.path.join(IMG_DIR, "html-export.png"), "PNG")
    print("✓ html-export.png")


# ── 5. ARCHITECTURE DIAGRAM ──────────────────────────────────────────────
def gen_architecture():
    W, H = 1100, 520
    img = Image.new("RGB", (W, H), INK)
    draw = ImageDraw.Draw(img)

    text(draw, (W//2, 30), "Architecture", font("fraunces", 22, "600"), BONE, "ma")

    def box(x, y, w, h, label, sublabel=None, fill=CARBON, border=RULE, text_col=BONE, accent=None):
        rounded_rect(draw, (x, y, x+w, y+h), 8, fill=fill, outline=border, width=1)
        if accent:
            draw.line([(x, y+8), (x, y+h-8)], fill=accent, width=3)
        text(draw, (x+w//2, y+h//2 - (8 if sublabel else 0)), label,
             font("inter", 14, "600"), text_col, "ma")
        if sublabel:
            text(draw, (x+w//2, y+h//2+12), sublabel, font("mono", 9), ASH, "ma")

    def arrow(x1, y1, x2, y2, label=None, color=ASH):
        draw.line([(x1, y1), (x2, y2)], fill=color, width=2)
        # arrowhead
        import math as m
        ang = m.atan2(y2-y1, x2-x1)
        for da in (2.6, -2.6):
            draw.line([(x2,y2), (x2-10*m.cos(ang+da), y2-10*m.sin(ang+da))], fill=color, width=2)
        if label:
            mx, my = (x1+x2)//2, (y1+y2)//2
            tw = text_w(draw, (0,0), label, font("mono",9), ASH)
            rounded_rect(draw, (mx-tw//2-6, my-9, mx+tw//2+6, my+7), 3, fill=INK, outline=RULE)
            text(draw, (mx, my), label, font("mono", 9), ASH, "mm")

    # Browser / Frontend
    box(40, 90, 200, 100, "Browser", "React + Vite + Tailwind", fill=CARBON, accent=EMBER)
    text(draw, (140, 175), "getUserMedia + getDisplayMedia", font("mono", 8), ASH, "ma")
    text(draw, (140, 187), "16kHz PCM · WS streaming", font("mono", 8), ASH, "ma")

    # Backend
    box(380, 70, 320, 140, "FastAPI Backend", "REST + WebSocket", fill=CARBON, accent=JADE)

    # Inner boxes for backend services
    inner_y = 130
    box(396, inner_y, 90, 60, "VAD", "FSMN-VAD", fill=SOOT)
    box(496, inner_y, 90, 60, "ASR", "SenseVoice", fill=SOOT)
    box(596, inner_y, 90, 60, "Translate", "LLM", fill=SOOT)

    # ML Models (bottom)
    box(380, 280, 320, 80, "ModelScope Models", "in-process · CPU", fill=SOOT, accent=EMBER)
    text(draw, (540, 325), "SenseVoice-Small · FSMN-VAD · ERes2NetV2", font("mono", 9), ASH, "ma")

    # Storage
    box(820, 90, 200, 100, "SQLite", "meetings · utterances\nspeakers · voiceprints", fill=CARBON, accent=BLUE)

    # Translator (external)
    box(820, 280, 200, 80, "LM Studio / vLLM", "OpenAI-compatible API", fill=CARBON, accent=ROSE)

    # Arrows
    arrow(240, 130, 380, 130, "PCM frames (WS)", EMBER)
    arrow(380, 150, 240, 160, "transcript JSON", JADE)
    arrow(540, 210, 540, 280, "audio", ASH)
    arrow(700, 120, 820, 120, "persist", BLUE)
    arrow(686, 160, 820, 160, None, ASH)
    arrow(686, 160, 820, 300, "translate", ROSE)

    # Audio capture note
    rounded_rect(draw, (40, 250, 240, 360), 8, fill=SOOT, outline=RULE)
    text(draw, (140, 268), "Audio Sources", font("inter", 12, "600"), EMBER, "ma")
    text(draw, (56, 292), "🎙  Microphone", font("inter", 11), BONE)
    text(draw, (56, 312), "🖥  Tab / System", font("inter", 11), BONE)
    text(draw, (56, 332), "⚖  Mixed simultaneously", font("inter", 11), JADE)

    # Post-processing note
    rounded_rect(draw, (40, 380, 240, 470), 8, fill=SOOT, outline=RULE)
    text(draw, (140, 398), "Post-Session", font("inter", 12, "600"), JADE, "ma")
    text(draw, (56, 420), "👥 Speaker diarization", font("inter", 11), BONE)
    text(draw, (56, 438), "🔊 Voiceprint matching", font("inter", 11), BONE)
    text(draw, (56, 456), "📝 LLM summary", font("inter", 11), BONE)

    img.save(os.path.join(IMG_DIR, "architecture.png"), "PNG")
    print("✓ architecture.png")


if __name__ == "__main__":
    gen_hero()
    gen_live()
    gen_diarize()
    gen_export()
    gen_architecture()
    print("\nAll images generated in", IMG_DIR)
