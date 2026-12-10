import os
from PIL import Image, ImageDraw, ImageFont

# Canvas setup
WIDTH = 1200
HEIGHT = 900
img = Image.new("RGB", (WIDTH, HEIGHT), color=(15, 23, 42))  # Dark slate base
draw = ImageDraw.Draw(img)

# Fonts
font_dir = "C:/Windows/Fonts/"
def get_font(name, size):
    try:
        return ImageFont.truetype(os.path.join(font_dir, name), size)
    except:
        return ImageFont.load_default()

f_title = get_font("segoeuib.ttf", 26)
f_subtitle = get_font("segoeui.ttf", 15)
f_section = get_font("segoeuib.ttf", 18)
f_card_title = get_font("segoeuib.ttf", 18)
f_badge = get_font("segoeuib.ttf", 13)
f_body = get_font("segoeui.ttf", 13)
f_bold = get_font("segoeuib.ttf", 13)
f_price = get_font("segoeuib.ttf", 20)
f_small = get_font("segoeui.ttf", 11)

# Title Header
draw.rectangle([(0, 0), (WIDTH, 75)], fill=(11, 14, 20))
draw.line([(0, 75), (WIDTH, 75)], fill=(249, 115, 22), width=2)
draw.text((30, 16), "SOVEX PRO | UI/UX & Calculation Upgrade Preview", fill=(255, 255, 255), font=f_title)
draw.text((30, 48), "Addressing: 1. Unified Header & SGV Score Visibility  2. Light Theme Contrast  3. 4% SL from Pivot 2 Math", fill=(148, 163, 184), font=f_subtitle)

# Helper for rounded rectangles
def draw_rounded_rect(xy, fill, outline=None, width=1, radius=8):
    draw.rounded_rectangle(xy, radius=radius, fill=fill, outline=outline, width=width)

# ----------------- SECTION 1: DARK THEME REDESIGNED TILE -----------------
draw.text((30, 95), "1. NEW REDESIGNED TILE HEADER (Dark Theme - Professional Institutional Look)", fill=(249, 115, 22), font=f_section)

card_x0, card_y0 = 30, 130
card_w = 1140
card_h = 330
draw_rounded_rect([(card_x0, card_y0), (card_x0 + card_w, card_y0 + card_h)], fill=(13, 17, 26), outline=(30, 41, 59), width=1, radius=10)

# Card Top Header Bar (Unified Flex Container)
hdr_h = 58
draw_rounded_rect([(card_x0, card_y0), (card_x0 + card_w, card_y0 + hdr_h)], fill=(17, 24, 39), outline=(51, 65, 85), width=1, radius=10)
# Flatten bottom corners of header
draw.rectangle([(card_x0, card_y0 + hdr_h - 10), (card_x0 + card_w, card_y0 + hdr_h)], fill=(17, 24, 39))

# Ticker + Exchange
draw.text((card_x0 + 16, card_y0 + 10), "ORIENTHOT", fill=(255, 255, 255), font=f_card_title)
draw_rounded_rect([(card_x0 + 138, card_y0 + 12), (card_x0 + 176, card_y0 + 30)], fill=(30, 41, 59), radius=4)
draw.text((card_x0 + 144, card_y0 + 14), "NSE", fill=(148, 163, 184), font=f_small)

# Subtitle under ticker
draw.text((card_x0 + 16, card_y0 + 34), "Volatility Contraction Pattern (VCP)  *  Orderly U-Shape  *  Tight 8.1%  *  -3.8% to P1", fill=(148, 163, 184), font=f_small)

# ALWAYS VISIBLE SGV SCORE BADGE (Fixes user issue!)
draw_rounded_rect([(card_x0 + 200, card_y0 + 10), (card_x0 + 300, card_y0 + 34)], fill=(217, 119, 6), outline=(245, 158, 11), radius=6)
draw.text((card_x0 + 208, card_y0 + 13), "* SGV 74.1", fill=(0, 0, 0), font=f_badge)

# STATUS BADGE (Side by side with score, doesn't hide it!)
draw_rounded_rect([(card_x0 + 310, card_y0 + 10), (card_x0 + 440, card_y0 + 34)], fill=(14, 116, 144), outline=(6, 182, 212), radius=6)
draw.text((card_x0 + 318, card_y0 + 13), "🎯 P2 Anticipation", fill=(255, 255, 255), font=f_badge)

# Price & Change
draw.text((card_x0 + card_w - 240, card_y0 + 10), "Rs 141.97", fill=(255, 255, 255), font=f_price)
draw.text((card_x0 + card_w - 145, card_y0 + 14), "(+0.30%)", fill=(34, 197, 94), font=f_badge)

# Sleek Integrated PIN Button (Not an ugly separate block!)
draw_rounded_rect([(card_x0 + card_w - 85, card_y0 + 10), (card_x0 + card_w - 16, card_y0 + 46)], fill=(30, 41, 59), outline=(249, 115, 22), width=1, radius=6)
draw.text((card_x0 + card_w - 72, card_y0 + 20), "★ Pin", fill=(249, 115, 22), font=f_bold)

# Simulated Chart Area
chart_y0 = card_y0 + hdr_h + 10
draw_rounded_rect([(card_x0 + 16, chart_y0), (card_x0 + card_w - 16, chart_y0 + 140)], fill=(11, 14, 20), outline=(30, 41, 59), radius=6)
draw.text((card_x0 + 30, chart_y0 + 12), "[ Interactive Plotly Candlestick Chart Area ]", fill=(71, 85, 105), font=f_body)
draw.text((card_x0 + 30, chart_y0 + 40), "- EMAs (10 / 21 / 50 / 200) + P1 Breakout Line (Green) + P2 5D Avg Line (Cyan)", fill=(100, 116, 139), font=f_small)
draw.text((card_x0 + 30, chart_y0 + 65), "- Anchored VWAP Line (Yellow Dashed) from Impulse Pole High", fill=(250, 204, 21), font=f_small)
draw.text((card_x0 + 30, chart_y0 + 90), "- VCP Contraction Waves (T1, T2, T3) with volume dry-up confirmation", fill=(56, 189, 248), font=f_small)

# Strip 1: Trade Setup Levels (Using Pivot 2 as Entry + 4% SL + 1:3 RR)
s1_y0 = chart_y0 + 150
draw_rounded_rect([(card_x0 + 16, s1_y0), (card_x0 + card_w - 16, s1_y0 + 34)], fill=(17, 24, 39), outline=(30, 41, 59), radius=6)
draw.text((card_x0 + 30, s1_y0 + 8), "Entry (Pivot 2): Rs 140.40", fill=(56, 189, 248), font=f_bold)
draw.text((card_x0 + 260, s1_y0 + 8), "Stop Loss (-4.0%): Rs 134.78", fill=(248, 113, 113), font=f_bold)
draw.text((card_x0 + 520, s1_y0 + 8), "Target (+12.0% 3R): Rs 157.25", fill=(74, 222, 128), font=f_bold)
draw.text((card_x0 + 800, s1_y0 + 8), "R:R: 1 : 3.0", fill=(250, 204, 21), font=f_bold)
draw.text((card_x0 + 940, s1_y0 + 8), "P1 Breakout: Rs 147.54", fill=(148, 163, 184), font=f_small)

# Strip 2: Instant Position Sizing & Capital Allocation (₹1.4L Cap, ₹1400 Max Risk, ₹40k Max Alloc)
s2_y0 = s1_y0 + 40
draw_rounded_rect([(card_x0 + 16, s2_y0), (card_x0 + card_w - 16, s2_y0 + 36)], fill=(9, 19, 34), outline=(30, 58, 95), width=1, radius=6)
draw.text((card_x0 + 30, s2_y0 + 9), "💼 Suggested Alloc: Rs 35,100 (Capped <=Rs 40,000)", fill=(56, 189, 248), font=f_bold)
draw.text((card_x0 + 450, s2_y0 + 9), "📦 Suggested Qty: 250 shares", fill=(74, 222, 128), font=f_bold)
draw.text((card_x0 + 720, s2_y0 + 9), "🛡️ Risk: Rs 1,400 (1.0% of Rs 1.40L)", fill=(248, 113, 113), font=f_bold)
draw.text((card_x0 + 990, s2_y0 + 9), "⚓ Above AVWAP", fill=(74, 222, 128), font=f_bold)


# ----------------- SECTION 2: LIGHT THEME CONTRAST FIX PREVIEW -----------------
draw.text((30, 480), "2. LIGHT THEME HIGH-CONTRAST PREVIEW (Fixing Washout & Invisibility on White Background)", fill=(249, 115, 22), font=f_section)

l_y0 = 515
l_h = 165
draw_rounded_rect([(card_x0, l_y0), (card_x0 + card_w, l_y0 + l_h)], fill=(255, 255, 255), outline=(203, 213, 225), width=2, radius=10)

# Light Header
draw_rounded_rect([(card_x0, l_y0), (card_x0 + card_w, l_y0 + 52)], fill=(241, 245, 249), outline=(203, 213, 225), width=1, radius=10)
draw.rectangle([(card_x0, l_y0 + 42), (card_x0 + card_w, l_y0 + 52)], fill=(241, 245, 249))

draw.text((card_x0 + 16, l_y0 + 8), "LIQUIDPLUS", fill=(15, 23, 42), font=f_card_title)
draw_rounded_rect([(card_x0 + 145, l_y0 + 10), (card_x0 + 185, l_y0 + 28)], fill=(226, 232, 240), radius=4)
draw.text((card_x0 + 152, l_y0 + 12), "NSE", fill=(71, 85, 105), font=f_small)

# Score badge in Light Mode
draw_rounded_rect([(card_x0 + 210, l_y0 + 8), (card_x0 + 310, l_y0 + 32)], fill=(22, 163, 74), radius=6)
draw.text((card_x0 + 218, l_y0 + 11), "★ SGV 81.2", fill=(255, 255, 255), font=f_badge)

# Setup badge in Light Mode
draw_rounded_rect([(card_x0 + 320, l_y0 + 8), (card_x0 + 435, l_y0 + 32)], fill=(14, 116, 144), radius=6)
draw.text((card_x0 + 328, l_y0 + 11), "⭐ Prime Setup", fill=(255, 255, 255), font=f_badge)

# Price in Light Mode (Deep Navy, not washed out)
draw.text((card_x0 + card_w - 240, l_y0 + 8), "Rs 1,107.57", fill=(15, 23, 42), font=f_price)
draw.text((card_x0 + card_w - 125, l_y0 + 12), "(+0.03%)", fill=(22, 163, 74), font=f_badge)

# Pin button in Light Mode
draw_rounded_rect([(card_x0 + card_w - 85, l_y0 + 8), (card_x0 + card_w - 16, l_y0 + 44)], fill=(255, 255, 255), outline=(234, 88, 12), width=1, radius=6)
draw.text((card_x0 + card_w - 72, l_y0 + 18), "★ Pin", fill=(234, 88, 12), font=f_bold)

# Subtitle in Light Mode
draw.text((card_x0 + 16, l_y0 + 32), "Consolidation Base  *  Symmetrical Contraction  *  Tight 0.7%  *  -0.4% to P1", fill=(71, 85, 105), font=f_small)

# Light Mode Position Sizing Strip (High Contrast deep colors)
l_s1_y0 = l_y0 + 62
draw_rounded_rect([(card_x0 + 16, l_s1_y0), (card_x0 + card_w - 16, l_s1_y0 + 36)], fill=(248, 250, 252), outline=(203, 213, 225), radius=6)
draw.text((card_x0 + 30, l_s1_y0 + 9), "Entry (P2): Rs 1,107.00", fill=(3, 105, 161), font=f_bold)
draw.text((card_x0 + 260, l_s1_y0 + 9), "Stop Loss (-4.0%): Rs 1,062.72", fill=(185, 28, 28), font=f_bold)
draw.text((card_x0 + 520, l_s1_y0 + 9), "Target (+12.0% 3R): Rs 1,239.84", fill=(21, 128, 61), font=f_bold)
draw.text((card_x0 + 800, l_s1_y0 + 9), "R:R: 1 : 3.0", fill=(180, 83, 9), font=f_bold)
draw.text((card_x0 + 940, l_s1_y0 + 9), "P1 Breakout: Rs 1,111.63", fill=(71, 85, 105), font=f_small)

l_s2_y0 = l_s1_y0 + 44
draw_rounded_rect([(card_x0 + 16, l_s2_y0), (card_x0 + card_w - 16, l_s2_y0 + 38)], fill=(240, 249, 255), outline=(186, 230, 253), radius=6)
draw.text((card_x0 + 30, l_s2_y0 + 10), "💼 Suggested Alloc: Rs 34,317 (Cap <=Rs 40,000)", fill=(3, 105, 161), font=f_bold)
draw.text((card_x0 + 450, l_s2_y0 + 10), "📦 Suggested Qty: 31 shares", fill=(21, 128, 61), font=f_bold)
draw.text((card_x0 + 720, l_s2_y0 + 10), "🛡️ Risk: Rs 1,373 (1.0% of Rs 1.40L)", fill=(185, 28, 28), font=f_bold)
draw.text((card_x0 + 990, l_s2_y0 + 10), "⚓ Above AVWAP", fill=(21, 128, 61), font=f_bold)


# ----------------- SECTION 3: MATHEMATICAL SUMMARY BOX -----------------
m_y0 = 705
draw.text((30, m_y0), "3. RISK & POSITION SIZING MATHEMATICAL FORMULA CONFIRMATION", fill=(249, 115, 22), font=f_section)

draw_rounded_rect([(card_x0, m_y0 + 30), (card_x0 + card_w, m_y0 + 165)], fill=(15, 23, 42), outline=(249, 115, 22), width=2, radius=8)
draw.text((card_x0 + 20, m_y0 + 42), "1. Entry Price: Defaulted to Pivot 2 (5-Day Average Close anticipation price) instead of Pivot 1.", fill=(255, 255, 255), font=f_bold)
draw.text((card_x0 + 20, m_y0 + 64), "2. Stop Loss (SL): Exactly -4.0% below Entry -> SL = Pivot 2 * 0.96 (Risk Per Share = Pivot 2 * 0.04).", fill=(255, 255, 255), font=f_bold)
draw.text((card_x0 + 20, m_y0 + 86), "3. Profit Target (3R): Exactly +12.0% above Entry -> Target = Pivot 2 * 1.12 (1 : 3.0 Risk / Reward).", fill=(255, 255, 255), font=f_bold)
draw.text((card_x0 + 20, m_y0 + 108), "4. Position Sizing: Suggested Qty = min( int(Rs 1,400 / RiskPerShare), int(Rs 40,000 / Pivot 2) ).", fill=(74, 222, 128), font=f_bold)
draw.text((card_x0 + 20, m_y0 + 130), "-> Guaranteed Result: Risk cash NEVER exceeds Rs 1,400 (1% of Rs 1.4L capital) AND allocation never exceeds Rs 40,000 per stock!", fill=(250, 204, 21), font=f_bold)

# Save
output_path = "C:/Users/SOVAN GHOSH/.gemini/antigravity/brain/741ed220-1caf-48c1-b268-a559839d9ab3/preview_design_v3.png"
img.save(output_path, "PNG")
print("Saved preview image successfully to:", output_path)
