"""Regenerate polished SVGs (hero + charts) with gradients/glow for the README."""
import os

OUT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "docs", "assets")
os.makedirs(OUT, exist_ok=True)

BG, PANEL, GRID = "#0d1117", "#161b22", "#2d333b"
TXT, MUT = "#e6edf3", "#8b949e"
BLUE, GREEN, ORANGE, RED, PURPLE, CYAN = "#58a6ff", "#3fb950", "#d29922", "#f85149", "#bc8cff", "#39c5cf"


def esc(s):
    return str(s).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


DEFS = (
    '<defs>'
    '<linearGradient id="heroG" x1="0" y1="0" x2="1" y2="1">'
    '<stop offset="0" stop-color="#1f6feb"/><stop offset="0.55" stop-color="#8957e5"/><stop offset="1" stop-color="#39c5cf"/>'
    '<animate attributeName="x1" values="0;0.4;0" dur="9s" repeatCount="indefinite"/>'
    '<animate attributeName="x2" values="1;0.6;1" dur="9s" repeatCount="indefinite"/>'
    '</linearGradient>'
    '<linearGradient id="shine" x1="0" y1="0" x2="1" y2="0">'
    '<stop offset="0" stop-color="#ffffff" stop-opacity="0"/><stop offset="0.5" stop-color="#ffffff" stop-opacity="0.14"/>'
    '<stop offset="1" stop-color="#ffffff" stop-opacity="0"/></linearGradient>'
    '<filter id="soft" x="-20%" y="-20%" width="140%" height="140%"><feGaussianBlur stdDeviation="6"/></filter>'
    '<style>'
    '@keyframes fu{from{opacity:0;transform:translateY(16px)}to{opacity:1;transform:translateY(0)}}'
    '@keyframes grow{from{transform:scaleX(0)}to{transform:scaleX(1)}}'
    '.fu{animation:fu .8s cubic-bezier(.2,.7,.3,1) both}'
    '.bar{transform-box:fill-box;transform-origin:left center;animation:grow .9s cubic-bezier(.2,.7,.3,1) both}'
    '</style>'
    '</defs>'
)


def save(fname, parts):
    p = os.path.join(OUT, fname)
    open(p, "w", encoding="utf-8").write("".join(parts))
    print(p)


def _count_runs():
    import glob as _glob
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    total = 0
    for pat in ("data/bench/**/*.jsonl", "phase2k/results/*.jsonl",
                "phase3k/results/*.jsonl", "phase1b/results/*.jsonl",
                "phase4q/results/*.jsonl"):
        for p in _glob.glob(os.path.join(root, pat), recursive=True):
            if "archive" in p:
                continue
            try:
                with open(p, encoding="utf-8") as f:
                    total += sum(1 for ln in f if ln.strip())
            except OSError:
                pass
    return total


def hero():
    W, H = 1280, 600
    cards = [
        ("1,092", "pp tok/s · prefill", "ISTA-NC9 pass2 · needle ✓", "linear-gradient", PURPLE),
        ("108.5", "tg tok/s · decode", "ISTA32-NC0 · needle 2/3", "linear-gradient", GREEN),
        ("256,000", "context tokens", "UD + ISTA needle 3/3", "linear-gradient", BLUE),
        ("12.81", "GiB process VRAM", "ISTA32-NC0 proc", "linear-gradient", ORANGE),
    ]
    cw, gap = 272, 22
    total = 4 * cw + 3 * gap
    x0 = (W - total) // 2
    y = 205
    L = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}">', DEFS,
         f'<rect width="{W}" height="{H}" rx="18" fill="{BG}"/>',
         f'<ellipse cx="320" cy="120" rx="360" ry="140" fill="#1f6feb" opacity="0.16" filter="url(#soft)"><animate attributeName="opacity" values="0.16;0.30;0.16" dur="6s" repeatCount="indefinite"/></ellipse>',
         f'<ellipse cx="960" cy="150" rx="360" ry="140" fill="#8957e5" opacity="0.16" filter="url(#soft)"><animate attributeName="opacity" values="0.16;0.30;0.16" dur="7s" begin="1.5s" repeatCount="indefinite"/></ellipse>',
         f'<rect x="12" y="12" width="{W-24}" height="{H-24}" rx="16" fill="none" stroke="url(#heroG)" stroke-width="3"/>',
         f'<text class="fu" style="animation-delay:.05s" x="{W//2}" y="94" font-family="Segoe UI,Arial" font-size="58" font-weight="800" fill="url(#heroG)" text-anchor="middle">TITAN LAYER</text>',
         f'<text class="fu" style="animation-delay:.18s" x="{W//2}" y="138" font-family="Segoe UI,Arial" font-size="24" fill="{TXT}" text-anchor="middle">Qwen4-35B-A3B on RX 7800 XT 16 GB — measured, not guessed</text>',
         f'<text class="fu" style="animation-delay:.3s" x="{W//2}" y="168" font-family="Segoe UI,Arial" font-size="16" fill="{MUT}" text-anchor="middle">{_count_runs()} benchmark runs · exact flags + raw data in this repo · llama.cpp b13016 Vulkan</text>']
    x = x0
    for ci, (big, lab, sub, _g, color) in enumerate(cards):
        L.append(f'<g class="fu" style="animation-delay:{0.45 + ci * 0.14:.2f}s">')
        L.append(f'<rect x="{x}" y="{y}" width="{cw}" height="182" rx="16" fill="{PANEL}" stroke="{color}" stroke-width="2"/>')
        L.append(f'<rect x="{x}" y="{y}" width="{cw}" height="8" rx="4" fill="{color}"/>')
        L.append(f'<text x="{x+cw//2}" y="{y+92}" font-family="Segoe UI,Arial" font-size="56" font-weight="800" fill="{color}" text-anchor="middle">{big}</text>')
        L.append(f'<text x="{x+cw//2}" y="{y+128}" font-family="Segoe UI,Arial" font-size="19" fill="{TXT}" text-anchor="middle">{esc(lab)}</text>')
        L.append(f'<text x="{x+cw//2}" y="{y+154}" font-family="Segoe UI,Arial" font-size="15" fill="{MUT}" text-anchor="middle">{esc(sub)}</text>')
        L.append('</g>')
        x += cw + gap
    L.append(f'<g><animateTransform attributeName="transform" type="translate" from="-420 0" to="1620 0" dur="6s" begin="1.4s" repeatCount="indefinite"/><rect x="0" y="205" width="170" height="182" fill="url(#shine)" transform="skewX(-18)"/></g>')
    L.append(f'<text class="fu" style="animation-delay:1.05s" x="{W//2}" y="452" font-family="Segoe UI,Arial" font-size="21" font-weight="600" fill="{TXT}" text-anchor="middle">Median-gated defaults · expert warming · MTP + backend sampling</text>')
    L.append(f'<text class="fu" style="animation-delay:1.15s" x="{W//2}" y="486" font-family="Segoe UI,Arial" font-size="16" fill="{MUT}" text-anchor="middle">Ryzen 7 8700F · 16 GB DDR5 · PCIe NVMe · DR05→256K contexts tested</text>')
    L.append(f'<text class="fu" style="animation-delay:1.25s" x="{W//2}" y="{H-34}" font-family="Segoe UI,Arial" font-size="15" fill="{MUT}" text-anchor="middle">github.com/elouardighi/titan-layer</text>')
    L.append("</svg>")
    save("hero-v3.svg", L)


def bar(fname, title, sub, rows, xmax, note=None):
    W, rowH, topH, botH = 1020, 46, 104, 58
    H = topH + rowH * len(rows) + botH
    x0, x1 = 310, W - 160
    L = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}">', DEFS,
         f'<rect width="{W}" height="{H}" rx="14" fill="{BG}"/>',
         f'<rect x="10" y="10" width="{W-20}" height="{H-20}" rx="12" fill="none" stroke="{GRID}"/>',
         f'<rect x="10" y="10" width="{W-20}" height="6" rx="3" fill="url(#heroG)"/>',
         f'<text class="fu" x="38" y="52" font-family="Segoe UI,Arial" font-size="27" font-weight="700" fill="{TXT}">{esc(title)}</text>',
         f'<text class="fu" style="animation-delay:.12s" x="38" y="80" font-family="Segoe UI,Arial" font-size="16" fill="{MUT}">{esc(sub)}</text>']
    for i in range(5):
        x = x0 + (x1 - x0) * i / 4
        L.append(f'<line x1="{x:.0f}" y1="{topH-8}" x2="{x:.0f}" y2="{topH + rowH*len(rows)}" stroke="{GRID}"/>')
        L.append(f'<text x="{x:.0f}" y="{topH + rowH*len(rows) + 26}" font-family="Segoe UI,Arial" font-size="13" fill="{MUT}" text-anchor="middle">{xmax*i/4:g}</text>')
    y = topH + 8
    for bi, (label, val, color) in enumerate(rows):
        w = max(3, (x1 - x0) * float(val) / xmax)
        dly = f"{bi * 0.09:.2f}s"
        L.append(f'<text class="fu" style="animation-delay:{dly}" x="{x0-16}" y="{y+25}" font-family="Segoe UI,Arial" font-size="16" fill="{TXT}" text-anchor="end">{esc(label)}</text>')
        L.append(f'<rect class="bar" style="animation-delay:{dly}" x="{x0}" y="{y}" width="{w:.0f}" height="27" rx="7" fill="{color}"/>')
        L.append(f'<rect class="bar" style="animation-delay:{dly}" x="{x0}" y="{y}" width="{w:.0f}" height="9" rx="4" fill="#ffffff" opacity="0.18"/>')
        L.append(f'<text class="fu" style="animation-delay:{bi * 0.09 + 0.3:.2f}s" x="{x0+w+12:.0f}" y="{y+21}" font-family="Segoe UI,Arial" font-size="17" font-weight="700" fill="{color}">{val:g}</text>')
        y += rowH
    foot = note or "RX 7800 XT 16 GB · Qwen4-35B-A3B UD-Q4_K_M · llama.cpp b13016 Vulkan · medians, N=3"
    L.append(f'<text x="38" y="{H-18}" font-family="Segoe UI,Arial" font-size="13" fill="{MUT}">{esc(foot)}</text>')
    L.append("</svg>")
    save(fname, L)


hero()
bar("pp-by-profile.svg", "Prefill speed — pp tok/s by profile",
    "retrieval2 median · ctx 102400 · q4_0 · full warm",
    [("BASE ub512", 298, BLUE), ("★ CAND4 -bs", 294, GREEN),
     ("CAND3 nc23 ub1024", 465, PURPLE), ("CAND1 ub1024", 492, PURPLE),
     ("CAND2 ub1024 + -bs", 494, ORANGE)], 550)
bar("tg-by-profile.svg", "Decode speed — tg tok/s by profile",
    "mean of retrieval2/json/prose medians · higher is better",
    [("BASE (no -bs)", 52.3, BLUE), ("CAND1 ub1024", 52.8, PURPLE),
     ("CAND2 ub1024 + -bs", 57.4, ORANGE), ("★ CAND4 -bs", 61.9, GREEN)], 70)
bar("tg-by-context.svg", "Best decode by context size",
    "main matrix, best PASS row per context",
    [("32k", 61.0, GREEN), ("51k", 56.4, GREEN), ("102k", 61.1, GREEN),
     ("153k", 29.8, BLUE), ("204k", 31.1, BLUE), ("256k", 28.9, BLUE)], 70)
bar("warm-vs-cold.svg", "Prefill: cold vs warmed",
    "ctx 102400 · q4_0 · MTP off · residency A/B/C",
    [("A cold", 139, RED), ("C warm 100%", 268, BLUE), ("B warm 50%", 289, GREEN)], 320)
bar("vram-by-profile.svg", "Process VRAM by profile",
    "GiB, ctx 102400 · q4_0 · strict target ≤ 13.90",
    [("B1/B2 ncmoe23", 13.37, GREEN), ("CAND3 nc23 ub1024", 13.71, GREEN),
     ("★ CAND4 -bs", 13.83, BLUE), ("BASE", 13.83, BLUE), ("CAND1/2 ub1024", 14.17, ORANGE)], 16)
bar("acceptance.svg", "MTP acceptance by workload / gating",
    "51200 ctx · gated = --spec-draft-p-min 0.70",
    [("d3 ungated JSON", 76.7, BLUE), ("d3 ungated prose", 67.8, BLUE),
     ("d3 gated JSON", 97.3, GREEN), ("d3 gated prose", 98.4, GREEN),
     ("d4 gated prose", 95.8, PURPLE)], 110)
bar("draft-depth.svg", "Draft depth: d2 vs d3",
    "retrieval2 tg · ctx 102400 · ncmoe22",
    [("d2 (rejected)", 50.5, RED), ("d3 ★", 57.0, GREEN)], 70)
bar("threads-ab.svg", "CPU threads: -tb 8 vs -tb 16",
    "mean tg · 8700F 8c/16t · SMT contention hurts",
    [("★ -t8 -tb8", 61.3, GREEN), ("-t8 -tb16", 55.2, RED)], 70)
bar("kv-compare.svg", "KV cache type at 102400 (tg, MTP off)",
    "q4_0 frees VRAM for experts · q8_0 cleaner tokens",
    [("q8_0", 31.5, BLUE), ("q4_0", 27.8, ORANGE)], 40)
bar("residency-tg.svg", "Decode by residency warm level",
    "same load/prompt (102400, MTP off) — warming lifts tg too",
    [("A cold", 32.5, RED), ("B warm 50%", 33.2, BLUE), ("C warm 100%", 33.9, GREEN)], 40)
bar("cold-penalty.svg", "First-request cold penalty (retrieval1 pp)",
    "stage-2 synthetic warmup shrinks, not eliminates, the dip",
    [("before stage-2", 141.9, RED), ("after stage-2", 183.1, ORANGE), ("steady (retrieval2)", 292.1, GREEN)], 320)
bar("max-ctx-pp.svg", "Max-context prefill ladder (90% fill)",
    "MTP off · q4_0 · best pp per context · 256k needle 3/3",
    [("131k", 224.9, BLUE), ("153k", 247.5, BLUE), ("204k", 238.9, BLUE), ("256k", 229.1, BLUE)], 280)


def ctx_line():
    data = [("32k", 260, 61.0), ("51k", 270, 56.4), ("102k", 289, 61.1),
            ("153k", 238, 29.8), ("204k", 239, 31.1), ("256k", 229, 28.9)]
    W, topH, botH, plotH = 1020, 108, 78, 300
    H = topH + plotH + botH
    x0, x1, ppmax = 110, W - 70, 300
    L = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}">', DEFS,
         f'<rect width="{W}" height="{H}" rx="14" fill="{BG}"/>',
         f'<rect x="10" y="10" width="{W-20}" height="{H-20}" rx="12" fill="none" stroke="{GRID}"/>',
         f'<rect x="10" y="10" width="{W-20}" height="6" rx="3" fill="url(#heroG)"/>',
         f'<text x="38" y="52" font-family="Segoe UI,Arial" font-size="27" font-weight="700" fill="{TXT}">Scaling with context</text>',
         f'<text x="38" y="80" font-family="Segoe UI,Arial" font-size="16" fill="{MUT}">blue = prefill pp (best, MTP off) · green = decode tg (best, usually MTP d3)</text>']
    base_y = topH + plotH
    for gy in range(0, 301, 100):
        yv = base_y - plotH * gy / ppmax
        L.append(f'<line x1="{x0}" y1="{yv:.0f}" x2="{x1}" y2="{yv:.0f}" stroke="{GRID}"/>')
        L.append(f'<text x="{x0-12}" y="{yv+5:.0f}" font-family="Segoe UI,Arial" font-size="13" fill="{MUT}" text-anchor="end">{gy}</text>')
    slot = (x1 - x0) / len(data)
    for i, (label, ppv, tgv) in enumerate(data):
        cx = x0 + slot * i + slot / 2
        ph = plotH * ppv / ppmax
        L.append(f'<rect x="{cx-58:.0f}" y="{base_y-ph:.0f}" width="42" height="{ph:.0f}" rx="6" fill="{BLUE}"/>')
        L.append(f'<rect x="{cx-58:.0f}" y="{base_y-ph:.0f}" width="42" height="9" rx="4" fill="#ffffff" opacity="0.18"/>')
        L.append(f'<text x="{cx-37:.0f}" y="{base_y-ph-10:.0f}" font-family="Segoe UI,Arial" font-size="15" font-weight="700" fill="{BLUE}" text-anchor="middle">{ppv:g}</text>')
        th = plotH * tgv / ppmax
        L.append(f'<rect x="{cx+10:.0f}" y="{base_y-th:.0f}" width="42" height="{th:.0f}" rx="6" fill="{GREEN}"/>')
        L.append(f'<rect x="{cx+10:.0f}" y="{base_y-th:.0f}" width="42" height="9" rx="4" fill="#ffffff" opacity="0.18"/>')
        L.append(f'<text x="{cx+31:.0f}" y="{base_y-th-10:.0f}" font-family="Segoe UI,Arial" font-size="15" font-weight="700" fill="{GREEN}" text-anchor="middle">{tgv:g}</text>')
        L.append(f'<text x="{cx:.0f}" y="{base_y+30}" font-family="Segoe UI,Arial" font-size="17" fill="{TXT}" text-anchor="middle">{label}</text>')
    L.append(f'<text x="{W//2}" y="{H-16}" font-family="Segoe UI,Arial" font-size="13" fill="{MUT}" text-anchor="middle">RX 7800 XT 16 GB · Qwen4-35B-A3B UD-Q4_K_M · llama.cpp b13016 Vulkan</text>')
    L.append("</svg>")
    save("context-scaling.svg", L)


ctx_line()

# --- grouped full-result charts (pp bar + tg/VRAM text) ---
def grouped(fname, title, sub, groups, xmax, note):
    W, rowH, topH, botH = 1500, 176, 150, 84
    H = topH + rowH * len(groups) + botH
    x0, x1 = 470, W - 430
    L = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}">', DEFS,
         f'<rect width="{W}" height="{H}" rx="16" fill="{BG}"/>',
         f'<rect x="10" y="10" width="{W-20}" height="{H-20}" rx="14" fill="none" stroke="{GRID}"/>',
         f'<rect x="10" y="10" width="{W-20}" height="6" rx="3" fill="url(#heroG)"/>',
         f'<text class="fu" x="44" y="52" font-family="Segoe UI,Arial" font-size="36" font-weight="700" fill="{TXT}">{esc(title)}</text>',
         f'<text class="fu" style="animation-delay:.12s" x="44" y="92" font-family="Segoe UI,Arial" font-size="22" fill="{MUT}">{esc(sub)}</text>']
    plotBot = topH + rowH * len(groups)
    for i in range(5):
        x = x0 + (x1 - x0) * i / 4
        L.append(f'<line x1="{x:.0f}" y1="{topH}" x2="{x:.0f}" y2="{plotBot}" stroke="{GRID}"/>')
        L.append(f'<text x="{x:.0f}" y="{plotBot + 24}" font-family="Segoe UI,Arial" font-size="18" fill="{MUT}" text-anchor="middle">{xmax*i/4:g}</text>')
    y = topH + 16
    for glabel, bars in groups:
        L.append(f'<text x="44" y="{y + 30}" font-family="Segoe UI,Arial" font-size="25" font-weight="700" fill="{TXT}">{esc(glabel)}</text>')
        by = y + 44
        for slab, val, col, meta in bars:
            w = max(6, (x1 - x0) * float(val) / xmax)
            L.append(f'<rect x="{x0}" y="{by}" width="{w:.0f}" height="34" rx="9" fill="{col}"/>')
            L.append(f'<text x="{x0 + w + 12:.0f}" y="{by + 26}" font-family="Segoe UI,Arial" font-size="23" font-weight="700" fill="{col}">{val:g}</text>')
            L.append(f'<text x="{x0 + w + 95:.0f}" y="{by + 26}" font-family="Segoe UI,Arial" font-size="19" fill="{MUT}">{esc(meta)}</text>')
            L.append(f'<text x="{x0 + 4}" y="{by + 52}" font-family="Segoe UI,Arial" font-size="17" fill="{MUT}">{esc(slab)}</text>')
            by += 80
        y += rowH
    L.append(f'<text x="44" y="{H - 24}" font-family="Segoe UI,Arial" font-size="19" fill="{MUT}">{esc(note)}</text>')
    L.append("</svg>")
    save(fname, L)


grouped("ub1024-256k-full.svg",
        "ubatch 1024 at 256k - full results",
        "ctx 256000 | q4_0 | ncmoe 26 | MTP off | full warm | bars = pp tok/s, text = tg tok/s",
        [("retrieval (16k prompt)", [("ub 512", 252, BLUE, "tg 29.5 | VRAM 12.14"), ("ub 1024", 418, GREEN, "tg 31.1 | VRAM 12.73")]),
         ("JSON (2k prompt)", [("ub 512", 205, BLUE, "tg 31.2"), ("ub 1024", 301, GREEN, "tg 31.9")]),
         ("prose (2k prompt)", [("ub 512", 204, BLUE, "tg 31.3"), ("ub 1024", 353, GREEN, "tg 31.7")]),
         ("64k-prompt check", [("ub 1024", 383, GREEN, "tg 28.1 | needle 3/3")])], 500,
        "retrieval pp +66% | decode ~30 tg unchanged | VRAM +0.59 GiB | needle 3/3, no instability")
grouped("f16-kv-full.svg",
        "F16 KV on 16 GB RAM - full results",
        "UD-Q4_K_M | MTP d3 | full warm | bars = retrieval2 pp, text = tg / VRAM",
        [("51k K+V f16", [("ncmoe 24", 279, GREEN, "tg 59.4 | 13.22 GiB"), ("ncmoe 26", 243, BLUE, "tg 52.2 | 12.31 GiB")]),
         ("102k K+V f16", [("ncmoe 26", 233, ORANGE, "tg 45.9 | 13.76 GiB"), ("ncmoe 28", 190, RED, "tg 43.0 | 12.85 GiB")]),
         ("102k K f16 / V q8_0", [("ncmoe 24", 276, PURPLE, "tg 52.6 | 14.21 GiB")])], 320,
        "q4_0 default: 294 pp / 61.9 tg mean | F16 needs higher ncmoe on 16 GB RAM")
bar("engine32-gate.svg", "32K gate - mean tg by config",
    "N=3 medians · full warm · Q8BASE is the 32k tg winner",
    [("BASE32 q4 ub512", 54.9, BLUE), ("UB1024 q4", 55.6, PURPLE),
     ("★ Q8BASE q8 ub512", 62.2, GREEN), ("Q8UB1024", 58.5, ORANGE),
     ("MOECACHE512", 15.7, RED), ("NC17", 48.7, RED)], 70)
bar("phase1-draft.svg", "Phase 1 draft-path tweaks (32K, mean tg)",
    "none beats Q8BASE 62.2 — research only, no promotion",
    [("Q8UB1024 plain", 53.8, BLUE), ("dub256", 56.3, GREEN),
     ("poll100", 56.3, ORANGE), ("psplit25", 53.6, PURPLE)], 70)
bar("iq-pp-speed.svg", "IQ2_XS prefill @102K - retrieval2 pp",
    "AtomicChat AD-IQ2_XS, full warm, ctx 102400 (needle fails on most configs - see report)",
    [("CAND4 UD-Q4_K_M (ref)", 294, BLUE), ("IQ2-NC21-512", 424, PURPLE),
     ("IQ2-NC17-512", 497, ORANGE), ("IQ2-NC13-512", 585, CYAN),
     ("IQ2-NC13-1024", 925, GREEN), ("★ IQ2-NC5-1024", 1300, GREEN)], 1400)
bar("iq-tg-speed.svg", "Decode tg @102K - best cells",
    "IQ2/IQ3 draft acceptance ~60% caps tg (UD-Q4_K_M ~85%)",
    [("CAND4 UD mean-tg (ref)", 61.9, BLUE), ("IQ2-NC13-512 json", 60.2, PURPLE),
     ("IQ2-NC9-1024 json", 67.4, CYAN), ("★ IQ2-NC5-1024 json", 77.5, GREEN),
     ("IQ3-NC17-1024 retr", 45.7, ORANGE)], 100)
bar("hunt256.svg", "256K hunt - retrieval2 pp",
    "ctx 256000 q4_0; MTP-on and ub2048 collapse (measured)",
    [("★ B1 nc26 ub1024 off", 418, GREEN), ("P1 nc24 ub1024 off", 405, BLUE),
     ("ISTA-NC9 needle256K", 292, ORANGE), ("B0 nc26 ub512 off", 252, PURPLE),
     ("P2 nc24 ub1024 d3", 82, RED), ("P4 nc26 ub2048 off", 91, RED)], 500)
bar("ista-pp-speed.svg", "ISTA IQ2_S prefill @102K - retrieval2 pp (medians)",
    "clean GSQ IQ2_S; CAND4 UD ref 294; NC9 pass2 single-pass 1092",
    [("CAND4 UD (ref)", 294, BLUE), ("ISTA-NC17", 601, PURPLE),
     ("ISTA-NC13", 810, CYAN), ("ISTA-NC5", 757, ORANGE),
     ("★ ISTA-NC9", 914, GREEN)], 1100)
bar("ista-needle-gates.svg", "ISTA NC9 full-depth needle gates - pp by pass",
    "100K prompt acc 88.2% and 250K prompt acc 71.7%; needle 3/3 both passes, both depths",
    [("@100K pass1", 447, BLUE), ("@100K pass2", 547, GREEN),
     ("@250K pass1", 141, ORANGE), ("@250K pass2", 292, PURPLE)], 600)
bar("ista32k-tg.svg", "ISTA @32K sweep - mean tg by config (partial, operator-stopped)",
    "NC0/3/5 ran clean first; NC9+ tg collapsed mid-run (contention); UD Q8BASE ref 62.2",
    [("UD Q8BASE (ref)", 62.2, BLUE), ("ISTA32-NC3", 46.9, PURPLE),
     ("ISTA32-NC5", 73.4, CYAN), ("★ ISTA32-NC0", 108.5, GREEN)], 120)
print("polished charts done")
