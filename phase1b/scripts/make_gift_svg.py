"""Build for-lina gift SVG (1080x1350) with embedded QR of the hosted page URL."""
import os
import subprocess
import sys

URL = "https://elouardighi.github.io/for-lina/"
OUT_SVG = r"C:\Users\SAKISAKI\Downloads\for-lina-gift.svg"

try:
    import qrcode
except ImportError:
    subprocess.run([sys.executable, "-m", "pip", "install", "--quiet", "qrcode"], check=True)
    import qrcode

qr = qrcode.QRCode(version=None, error_correction=qrcode.constants.ERROR_CORRECT_M, box_size=1, border=0)
qr.add_data(URL)
qr.make(fit=True)
matrix = qr.get_matrix()
n = len(matrix)
print(f"QR version modules={n}")

# QR tile geometry
QT = 372.0          # tile size incl padding
QMOD = QT * 0.82 / n
QX = 1080 - QT - 64  # right aligned under link pill area
QY = 1560 - QT - 170

rows = []
for y, row in enumerate(matrix):
    x = 0
    while x < n:
        if row[x]:
            x0 = x
            while x < n and row[x]:
                x += 1
            w = (x - x0) * QMOD
            rows.append(f'<rect x="{QX + x0*QMOD:.1f}" y="{QY + y*QMOD + (QT-QMOD*n)/2:.1f}" width="{w:.1f}" height="{QMOD:.1f}" fill="#1e293b"/>')
        else:
            x += 1
qr_rects = "".join(rows)
qr_inner = QT * 0.82
qr_ox, qr_oy = QX + (QT - qr_inner) / 2, QY + (QT - qr_inner) / 2
# rebuild rects with proper offsets (centered)
rows = []
for y, row in enumerate(matrix):
    x = 0
    while x < n:
        if row[x]:
            x0 = x
            while x < n and row[x]:
                x += 1
            rows.append(f'<rect x="{qr_ox + x0*QMOD:.1f}" y="{qr_oy + y*QMOD:.1f}" width="{(x-x0)*QMOD:.1f}" height="{QMOD:.1f}" fill="#1e293b"/>')
        else:
            x += 1
qr_rects = "".join(rows)

svg = f'''<svg xmlns="http://www.w3.org/2000/svg" width="1080" height="1560" viewBox="0 0 1080 1560" font-family="'Fredoka','Segoe UI',Arial,sans-serif">
<defs>
<linearGradient id="bg" x1="0" y1="0" x2="1" y2="1">
<stop offset="0" stop-color="#fff5f8"/><stop offset="0.5" stop-color="#ffe4ee"/><stop offset="1" stop-color="#ffd6e7"/>
</linearGradient>
<linearGradient id="card" x1="0" y1="0" x2="1" y2="1">
<stop offset="0" stop-color="#ffffff"/><stop offset="0.45" stop-color="#fff0f6"/><stop offset="1" stop-color="#ffe0ec"/>
</linearGradient>
<pattern id="dots1" width="72" height="72" patternUnits="userSpaceOnUse"><circle cx="6" cy="6" r="5" fill="#ffc9de"/></pattern>
<pattern id="dots2" width="72" height="72" patternUnits="userSpaceOnUse"><circle cx="42" cy="42" r="5" fill="#ffe4ee"/></pattern>
<filter id="soft" x="-20%" y="-20%" width="140%" height="140%"><feGaussianBlur stdDeviation="10"/></filter>
<path id="heart" d="M12 21.35l-1.45-1.32C5.4 15.36 2 12.28 2 8.5 2 5.42 4.42 3 7.5 3c1.74 0 3.41.81 4.5 2.09C13.09 3.81 14.76 3 16.5 3 19.58 3 22 5.42 22 8.5c0 3.78-3.4 6.86-8.55 11.54L12 21.35z" fill="#ff9ec3"/>
<path id="spark" d="M32 8l4 14 14 4-14 4-4 14-4-14-14-4 14-4z" fill="#ff66a1"/>
<style>@import url('https://fonts.googleapis.com/css2?family=Fredoka:wght@500;600;700&amp;family=JetBrains+Mono:wght@700&amp;display=swap');</style>
</defs>
<rect width="1080" height="1560" fill="url(#bg)"/>
<rect width="1080" height="1560" fill="url(#dots1)" opacity="0.55"/>
<rect width="1080" height="1560" fill="url(#dots2)" opacity="0.55"/>

<!-- floating deco -->
<g opacity="0.75">
<use href="#spark" transform="translate(90,120) scale(2.4)"/>
<use href="#heart" transform="translate(950,140) scale(2.2) rotate(8)"/>
<use href="#spark" transform="translate(90,1240) scale(1.8)"/>
<use href="#heart" transform="translate(120,1050) scale(1.9) rotate(-10)"/>
<use href="#spark" transform="translate(500,60) scale(1.4)"/>
<use href="#heart" transform="translate(60,560) scale(1.5) rotate(-6)"/>
<use href="#heart" transform="translate(985,620) scale(1.6) rotate(10)"/>
</g>
<!-- bunny ears top-right -->
<g transform="translate(820,30) rotate(10)" fill="#ffffff" stroke="#ff9ec3" stroke-width="5" opacity="0.9">
<ellipse cx="70" cy="95" rx="34" ry="95" transform="rotate(-12 70 95)"/>
<ellipse cx="70" cy="95" rx="17" ry="62" transform="rotate(-12 70 95)" fill="#ffc9de" stroke="none"/>
<ellipse cx="165" cy="95" rx="34" ry="95" transform="rotate(12 165 95)"/>
<ellipse cx="165" cy="95" rx="17" ry="62" transform="rotate(12 165 95)" fill="#ffc9de" stroke="none"/>
</g>

<!-- top pill -->
<g>
<rect x="330" y="120" width="420" height="64" rx="32" fill="#ffffff" opacity="0.85"/>
<circle cx="374" cy="152" r="11" fill="#ff66a1"/>
<text x="400" y="162" font-size="27" font-weight="700" fill="#dc1862" letter-spacing="3">OFFICIAL GIFT DROP</text>
</g>

<!-- heading -->
<text x="540" y="310" text-anchor="middle" font-size="92" font-weight="700" fill="#1e293b">For <tspan fill="#f53680">Lina</tspan></text>
<path d="M330 332 q30 14 60 0 t60 0 t60 0 t60 0 t60 0 t60 0 t60 0" fill="none" stroke="#ff9ec3" stroke-width="6" stroke-linecap="round"/>
<text x="540" y="400" text-anchor="middle" font-size="36" font-weight="500" fill="#64748b">A special Robux treat for our <tspan fill="#dc1862" font-weight="700">Bunny</tspan> adventures!</text>

<!-- gift card -->
<g filter="url(#soft)"><rect x="92" y="512" width="896" height="490" rx="48" fill="#f53680" opacity="0.35"/></g>
<rect x="80" y="490" width="920" height="490" rx="48" fill="url(#card)" stroke="#ffc9de" stroke-width="3"/>
<polygon points="80,490 420,490 240,980 80,980" fill="#ffffff" opacity="0.35"/>
<!-- roblox logo -->
<rect x="124" y="532" width="84" height="84" rx="18" fill="#0f172a"/>
<g transform="translate(143,551)"><rect x="0" y="0" width="46" height="46" rx="6" fill="#ffffff" transform="rotate(-12 23 23)"/></g>
<text x="228" y="578" font-size="44" font-weight="700" fill="#0f172a" letter-spacing="1">ROBLOX</text>
<text x="230" y="612" font-size="21" font-weight="700" fill="#f53680" letter-spacing="4">BUNNY EDITION</text>
<!-- amount pill -->
<rect x="724" y="536" width="232" height="62" rx="31" fill="#0f172a"/>
<path transform="translate(748,550) scale(1.45)" d="M12 2L3.5 6.9v10.2L12 22l8.5-4.9V6.9L12 2zm0 3.2l5.7 3.3v6.9L12 18.8l-5.7-3.4V8.5L12 5.2zm-2.5 4.3v5h5v-5h-5z" fill="#ff9ec3"/>
<text x="792" y="578" font-size="26" font-weight="600" fill="#ffffff">GIFT CARD</text>

<!-- bunny tile -->
<rect x="124" y="648" width="220" height="170" rx="28" fill="#ffe4ee" stroke="#ffc9de" stroke-width="3"/>
<g transform="translate(177,658) scale(0.95)">
<ellipse cx="44" cy="34" rx="10" ry="26" transform="rotate(-10 44 34)" fill="#ffffff" stroke="#ff9ec3" stroke-width="2.5"/>
<ellipse cx="44" cy="35" rx="5" ry="18" transform="rotate(-10 44 35)" fill="#ffc9de"/>
<ellipse cx="76" cy="34" rx="10" ry="26" transform="rotate(10 76 34)" fill="#ffffff" stroke="#ff9ec3" stroke-width="2.5"/>
<ellipse cx="76" cy="35" rx="5" ry="18" transform="rotate(10 76 35)" fill="#ffc9de"/>
<path d="M78 24 L88 18 L86 28 Z" fill="#f53680"/><path d="M78 24 L70 15 L68 25 Z" fill="#f53680"/><circle cx="78" cy="24" r="3" fill="#ffe4ee"/>
<ellipse cx="60" cy="74" rx="32" ry="26" fill="#ffffff" stroke="#ff9ec3" stroke-width="2.5"/>
<ellipse cx="42" cy="78" rx="6" ry="3" fill="#ff9ec3" opacity="0.7"/>
<ellipse cx="78" cy="78" rx="6" ry="3" fill="#ff9ec3" opacity="0.7"/>
<circle cx="48" cy="70" r="4" fill="#334155"/><circle cx="72" cy="70" r="4" fill="#334155"/>
<path d="M57 76 Q60 79 63 76" fill="none" stroke="#ff66a1" stroke-width="2.5" stroke-linecap="round"/>
<path d="M60 98 C60 98 51 91 51 86 C51 83 54 81 56.5 81 C58.5 81 60 82.5 60 82.5 C60 82.5 61.5 81 63.5 81 C66 81 69 83 69 86 C69 91 60 98 60 98 Z" fill="#f53680"/>
</g>
<rect x="372" y="664" width="150" height="40" rx="20" fill="#ffe4ee"/>
<text x="447" y="692" text-anchor="middle" font-size="21" font-weight="700" fill="#dc1862" letter-spacing="2">VIP PLAYER</text>
<text x="372" y="744" font-size="47" font-weight="700" fill="#1e293b">Lina's Robux Stash</text>
<text x="372" y="786" font-size="27" fill="#64748b">Redeemable for Robux, cute bunny</text>
<text x="372" y="822" font-size="27" fill="#64748b">ears &amp; outfits in Bunny!</text>

<!-- scratch strip -->
<rect x="124" y="862" width="832" height="88" rx="24" fill="#0f172a"/>
<rect x="124" y="862" width="832" height="88" rx="24" fill="none" stroke="#f53680" stroke-width="3" stroke-dasharray="10 8" opacity="0.7"/>
<path transform="translate(152,886) scale(2)" d="M5 9V7a5 5 0 0110 0v2a2 2 0 012 2v5a2 2 0 01-2 2H5a2 2 0 01-2-2v-5a2 2 0 012-2zm8-2v2H7V7a3 3 0 016 0z" fill="#ff9ec3"/>
<text x="216" y="904" font-size="24" font-weight="700" fill="#ffffff" letter-spacing="2">SECRET GIFT CARD PIN</text>
<text x="216" y="936" font-size="24" fill="#ffc9de">Scratch the card on the website to reveal it!</text>

<!-- QR tile -->
<rect x="{QX}" y="{QY}" width="{QT}" height="{QT}" rx="36" fill="#ffffff" stroke="#ffc9de" stroke-width="3"/>
{qr_rects}
<text x="{QX+QT/2}" y="{QY+QT+44}" text-anchor="middle" font-size="25" font-weight="600" fill="#dc1862">scan me!</text>

<!-- link pill -->
<rect x="80" y="1020" width="560" height="92" rx="46" fill="#0f172a"/>
<path transform="translate(112,1048) scale(1.9)" d="M10.59 13.41c.41.39.41 1.03 0 1.41-.39.39-1.03.39-1.41 0l-2.83-2.83c-.39-.39-.39-1.03 0-1.41l2.83-2.83c.39-.39 1.03-.39 1.41 0 .39.39.39 1.03 0 1.41L8.35 11l2.24 2.41zm5.82-8.24c-.39-.39-1.03-.39-1.41 0l-2.83 2.83c-.39.39-.39 1.03 0 1.41l2.83 2.83c.39.39 1.03.39 1.41 0 .39-.39.39-1.03 0-1.41L13.65 13l-2.24-2.41c-.41-.39-.41-1.03 0-1.41l2.83-2.83c.39-.39 1.03-.39 1.41 0 .39.39.39 1.03 0 1.82z" fill="#ff9ec3"/>
<text x="176" y="1078" font-family="'JetBrains Mono',monospace" font-size="25" font-weight="700" fill="#ffffff">elouardighi.github.io/for-lina</text>

<text x="540" y="1485" text-anchor="middle" font-size="30" fill="#dc1862" font-weight="600">made for you, my favourite player two</text>
<text x="540" y="1527" text-anchor="middle" font-size="26" fill="#f472a5">thank you for always being my Bunny</text>
</svg>'''

with open(OUT_SVG, "w", encoding="utf-8") as f:
    f.write(svg)
print(f"wrote {OUT_SVG} ({os.path.getsize(OUT_SVG)} B), QR modules={n}")
