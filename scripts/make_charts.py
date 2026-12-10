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

# --- extra charts (hero + 9) -------------------------------------------------
def hero(fname="hero-main.svg"):
    W, H = 1200, 560
    L = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}">',
         f'<defs><linearGradient id="g" x1="0" y1="0" x2="1" y2="1">'
         f'<stop offset="0" stop-color="#1f6feb"/><stop offset="1" stop-color="#8957e5"/></linearGradient></defs>',
         f'<rect width="{W}" height="{H}" rx="16" fill="{BG}"/>',
         f'<rect x="12" y="12" width="{W-24}" height="{H-24}" rx="14" fill="none" stroke="url(#g)" stroke-width="3"/>',
         f'<text x="600" y="96" font-family="Segoe UI,Arial" font-size="54" font-weight="800" fill="{TXT}" text-anchor="middle">TITAN LAYER</text>',
         f'<text x="600" y="142" font-family="Segoe UI,Arial" font-size="24" fill="{MUT}" text-anchor="middle">Qwen4-35B-A3B on RX 7800 XT 16 GB — measured, not guessed</text>']
    cards = [
        ("494", "pp tok/s prefill\nub1024 profile", PURPLE),
        ("61.9", "tg tok/s decode\npromoted default", GREEN),
        ("102,400", "context tokens\nq4_0 KV", BLUE),
        ("13.83", "GiB process VRAM\nunder the 14.5 cap", ORANGE),
    ]
    cw, gap, total = 258, 20, 4 * 258 + 3 * 20
    x = (W - total) // 2
    y = 190
    for big, small, color in cards:
        L.append(f'<rect x="{x}" y="{y}" width="{cw}" height="170" rx="14" fill="{PANEL}" stroke="{GRID}"/>')
        L.append(f'<text x="{x+cw//2}" y="{y+84}" font-family="Segoe UI,Arial" font-size="52" font-weight="800" fill="{color}" text-anchor="middle">{big}</text>')
        for j, line in enumerate(small.split("\n")):
            L.append(f'<text x="{x+cw//2}" y="{y+122+j*26}" font-family="Segoe UI,Arial" font-size="18" fill="{MUT}" text-anchor="middle">{esc(line)}</text>')
        x += cw + gap
    L.append(f'<text x="600" y="430" font-family="Segoe UI,Arial" font-size="20" fill="{TXT}" text-anchor="middle">246 measured runs · exact CLI flags + raw data in the repo</text>')
    L.append(f'<text x="600" y="466" font-family="Segoe UI,Arial" font-size="16" fill="{MUT}" text-anchor="middle">llama.cpp b13016 Vulkan · Ryzen 7 8700F · 16 GB DDR5 · PR # :  pen the numbers, TITAN ships the proof</text>')
    L.append(f'<text x="600" y="{H-36}" font-family="Segoe UI,Arial" font-size="14" fill="{MUT}" text-anchor="middle">github.com/elouardighi/titan-layer</text>')
    L.append("</svg>")
    p = os.path.join(OUT, fname)
    open(p, "w", encoding="utf-8").write("\n".join(L))
    print(p, W, H)


def ctx_line(fname="context-scaling.svg"):
    # dual bars per context: pp (blue) best MTP-off, tg (green) best overall
    data = [
        ("32k", 260, 61.0), ("51k", 270, 56.4), ("102k", 289, 61.1),
        ("153k", 238, 29.8), ("204k", 239, 31.1), ("256k", 229, 28.9),
    ]
    W, topH, botH, plotH = 980, 100, 70, 300
    H = topH + plotH + botH
    x0, x1 = 110, W - 70
    ppmax = 300
    L = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}">',
         f'<rect width="{W}" height="{H}" rx="12" fill="{BG}"/>',
         f'<rect x="10" y="10" width="{W-20}" height="{H-20}" rx="10" fill="none" stroke="{GRID}"/>',
         f'<text x="36" y="44" font-family="Segoe UI,Arial" font-size="26" font-weight="700" fill="{TXT}">Scaling with context — prefill (pp) vs decode (tg)</text>',
         f'<text x="36" y="72" font-family="Segoe UI,Arial" font-size="16" fill="{MUT}">best PASS row per context · blue = pp tok/s (MTP off) · green = tg tok/s (best, usually MTP d3)</text>']
    base_y = topH + plotH
    for gy in range(0, 301, 100):
        yv = base_y - plotH * gy / ppmax
        L.append(f'<line x1="{x0}" y1="{yv:.0f}" x2="{x1}" y2="{yv:.0f}" stroke="{GRID}"/>')
        L.append(f'<text x="{x0-12}" y="{yv+5:.0f}" font-family="Segoe UI,Arial" font-size="13" fill="{MUT}" text-anchor="end">{gy}</text>')
    slot = (x1 - x0) / len(data)
    for i, (label, ppv, tgv) in enumerate(data):
        cx = x0 + slot * i + slot / 2
        ph = plotH * ppv / ppmax
        L.append(f'<rect x="{cx-58:.0f}" y="{base_y-ph:.0f}" width="42" height="{ph:.0f}" rx="5" fill="{BLUE}"/>')
        L.append(f'<text x="{cx-37:.0f}" y="{base_y-ph-10:.0f}" font-family="Segoe UI,Arial" font-size="15" font-weight="700" fill="{BLUE}" text-anchor="middle">{ppv:g}</text>')
        th = plotH * tgv / ppmax
        L.append(f'<rect x="{cx+10:.0f}" y="{base_y-th:.0f}" width="42" height="{th:.0f}" rx="5" fill="{GREEN}"/>')
        L.append(f'<text x="{cx+31:.0f}" y="{base_y-th-10:.0f}" font-family="Segoe UI,Arial" font-size="15" font-weight="700" fill="{GREEN}" text-anchor="middle">{tgv:g}</text>')
        L.append(f'<text x="{cx:.0f}" y="{base_y+28}" font-family="Segoe UI,Arial" font-size="16" fill="{TXT}" text-anchor="middle">{label}</text>')
    L.append(f'<text x="{W//2}" y="{H-14}" font-family="Segoe UI,Arial" font-size="13" fill="{MUT}" text-anchor="middle">RX 7800 XT 16 GB · Qwen4-35B-A3B UD-Q4_K_M · llama.cpp b13016</text>')
    L.append("</svg>")
    p = os.path.join(OUT, fname)
    open(p, "w", encoding="utf-8").write("\n".join(L))
    print(p, W, H)


hero()
ctx_line()
bar_chart("vram-by-profile.svg", "Process VRAM by profile (GiB) — stay under the cap",
          "102400 ctx · q4_0 · lower is better · strict cap 13.90 shown by value",
          [("B1/B2 ncmoe23", 13.37, GREEN), ("CAND3 nc23 ub1024", 13.71, GREEN),
           ("★ CAND4 -bs", 13.83, BLUE), ("BASE", 13.83, BLUE),
           ("CAND1/2 ub1024", 14.17, ORANGE)],
          16, "")
bar_chart("acceptance.svg", "MTP acceptance % by workload (gated p_min 0.70, 51200)",
          "higher = draft guesses accepted · gating trades a little tg for quality",
          [("d3 ungated JSON", 76.7, BLUE), ("d3 ungated prose", 67.8, BLUE),
           ("d3 gated JSON", 97.3, GREEN), ("d3 gated prose", 98.4, GREEN),
           ("d4 gated prose", 95.8, PURPLE)],
          110, "%")
bar_chart("draft-depth.svg", "MTP draft depth: d2 vs d3 (retrieval2 tg)",
          "ctx 102400 · ncmoe22 · d2 never won on this PCIe setup",
          [("d2 (A)", 50.5, RED), ("d3 BASE", 57.0, GREEN)],
          70, "")
bar_chart("threads-ab.svg", "Threads: -t 8 -tb 8 vs -t 8 -tb 16 (mean tg)",
          "8700F 8c/16t · SMT contention hurts — keep tb8",
          [("★ -t8 -tb8", 61.3, GREEN), ("-t8 -tb16", 55.2, RED)],
          70, "")
bar_chart("kv-compare.svg", "KV cache: q8_0 vs q4_0 at 102400 (tg, MTP off)",
          "main matrix · q4_0 frees VRAM for experts; q8_0 cleaner tokens",
          [("q8_0", 31.5, BLUE), ("q4_0", 27.8, ORANGE)],
          40, "")
bar_chart("residency-tg.svg", "Decode by residency warm level (102400, MTP off)",
          "same load, same prompt — warming lifts tg as well as pp",
          [("A cold", 32.5, RED), ("B warm50%", 33.2, BLUE), ("C warm100%", 33.9, GREEN)],
          40, "")
bar_chart("cold-penalty.svg", "First-request cold penalty (retrieval1 pp)",
          "before stage-2 synthetic warmup vs after (BASE load)",
          [("before (no stage-2)", 141.9, RED), ("after stage-2", 183.1, ORANGE),
           ("steady retrieval2", 292.1, GREEN)],
          320, "")
bar_chart("max-ctx-pp.svg", "Max-context ladder: prefill at 90% fill (MTP off, q4_0)",
          "best pp per context · 256k still needle 3/3",
          [("131k", 224.9, BLUE), ("153k", 247.5, BLUE), ("204k", 238.9, BLUE), ("256k", 229.1, BLUE)],
          280, "")
