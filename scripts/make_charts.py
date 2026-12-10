"""Generate README SVG charts from measured data (data/bench)."""
import os

OUT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "docs", "assets")
os.makedirs(OUT, exist_ok=True)

BG, PANEL, GRID = "#0d1117", "#161b22", "#30363d"
TXT, MUT, BLUE, GREEN, ORANGE, RED, PURPLE = "#e6edf3", "#8b949e", "#58a6ff", "#3fb950", "#d29922", "#f85149", "#bc8cff"


def esc(s):
    return str(s).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def bar_chart(fname, title, subtitle, rows, xmax, unit, highlight=None):
    """rows: [(label, value, color)] horizontal bars."""
    W, rowH, topH, botH = 980, 44, 96, 54
    H = topH + rowH * len(rows) + botH
    L = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}">',
         f'<rect width="{W}" height="{H}" rx="12" fill="{BG}"/>',
         f'<rect x="10" y="10" width="{W-20}" height="{H-20}" rx="10" fill="none" stroke="{GRID}"/>',
         f'<text x="36" y="44" font-family="Segoe UI,Arial" font-size="26" font-weight="700" fill="{TXT}">{esc(title)}</text>',
         f'<text x="36" y="72" font-family="Segoe UI,Arial" font-size="16" fill="{MUT}">{esc(subtitle)}</text>']
    x0, x1 = 300, W - 150
    for i in range(5):
        v = xmax * i / 4
        x = x0 + (x1 - x0) * i / 4
        L.append(f'<line x1="{x:.0f}" y1="{topH-6}" x2="{x:.0f}" y2="{topH + rowH*len(rows)}" stroke="{GRID}" stroke-width="1"/>')
        L.append(f'<text x="{x:.0f}" y="{topH + rowH*len(rows) + 24}" font-family="Segoe UI,Arial" font-size="13" fill="{MUT}" text-anchor="middle">{v:g}{unit}</text>')
    y = topH + 8
    for label, val, color in rows:
        w = max(2, (x1 - x0) * val / xmax)
        L.append(f'<text x="{x0-14}" y="{y+24}" font-family="Segoe UI,Arial" font-size="16" fill="{TXT}" text-anchor="end">{esc(label)}</text>')
        L.append(f'<rect x="{x0}" y="{y}" width="{w:.0f}" height="26" rx="6" fill="{color}"/>')
        L.append(f'<text x="{x0 + w + 10:.0f}" y="{y+20}" font-family="Segoe UI,Arial" font-size="16" font-weight="700" fill="{color}">{val:g}</text>')
        y += rowH
    L.append(f'<text x="36" y="{H-16}" font-family="Segoe UI,Arial" font-size="13" fill="{MUT}">RX 7800 XT 16 GB · Qwen4-35B-A3B UD-Q4_K_M · llama.cpp b13016 Vulkan · medians, N=3</text>')
    L.append("</svg>")
    p = os.path.join(OUT, fname)
    open(p, "w", encoding="utf-8").write("\n".join(L))
    print(p, W, H)


# 1) Prefill by profile (retrieval2 pp, medians)
bar_chart("pp-by-profile.svg", "Prefill speed (pp tok/s) — retrieval2, median of 3",
          "ctx 102400 · q4_0 · full warm · higher is better",
          [("BASE ub512", 298, BLUE), ("★ CAND4 -bs", 294, GREEN),
           ("CAND3 nc23 ub1024", 465, PURPLE), ("CAND1 ub1024", 492, PURPLE),
           ("CAND2 ub1024+-bs", 494, ORANGE)],
          550, "")

# 2) Decode mean-tg by profile
bar_chart("tg-by-profile.svg", "Decode speed (tg tok/s) — mean of r2/json/prose medians",
          "ctx 102400 · q4_0 · higher is better · BASE = 52.3",
          [("BASE (no -bs)", 52.3, BLUE), ("CAND1 ub1024", 52.8, PURPLE),
           ("CAND2 ub1024+-bs", 57.4, ORANGE), ("★ CAND4 -bs", 61.9, GREEN)],
          70, "")

# 3) Context scaling: best tg per context (main matrix, PASS rows)
bar_chart("tg-by-context.svg", "Best decode (tg tok/s) by context size",
          "main matrix, best PASS row per context · MTP d3 ≤102k, off above",
          [("32k", 61.0, GREEN), ("51k", 56.4, GREEN), ("102k", 61.1, GREEN),
           ("153k", 29.8, BLUE), ("204k", 31.1, BLUE), ("256k", 28.9, BLUE)],
          70, "")

# 4) Warm vs cold prefill (residency)
bar_chart("warm-vs-cold.svg", "Prefill: cold vs warmed (ctx 102400, q4_0, MTP off)",
          "retrieval 8k prompt · residency A/B/C quick check",
          [("A cold", 139, RED), ("C warm 100%", 268, BLUE), ("B warm 50%", 289, GREEN)],
          320, "")
