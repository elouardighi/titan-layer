[17:57:07] SCAN total=23.19 GiB roles={'engram': 10.77, 'expert': 9.81, 'shared': 1.27, 'attention': 0.56, 'ssm': 0.56, 'shared_expert': 0.13, 'router': 0.08, 'mtp': 0.01, 'norm': 0.0}
[17:57:07] SCAN blk0 types={'blk.0.ffn_down_exps.weight': 'IQ2_XS', 'blk.0.ffn_gate_exps.weight': '29', 'blk.0.ffn_up_exps.weight': '29'} type_ids={'13': 24, '30': 78, '0': 335, '23': 36, '17': 28, '8': 280, '29': 6, '16': 33, '19': 6, '12': 36, '21': 30, '22': 15, '14': 2, '18': 2}
[18:02:24] loaded ISTA-NC9-1024-NEEDLE loadVRAM=11.10 served=102400
[18:02:50] warm100 done rate=76.83 MB/s
[18:02:56] needle102k prompt chars=371115 codes=['KESTREL-323269', 'OSPREY-788402', 'MERLIN-661426']
[18:06:41] ROW ISTA-NC9-1024-NEEDLE p1 retrieval1 pp=447.28 tg=56.25 acc=88.2 vramP=12.491 pages=31530.5 needle=3
[18:09:49] ROW ISTA-NC9-1024-NEEDLE p2 retrieval2 pp=546.95 tg=15.11 acc=88.2 vramP=12.493 pages=20368.5 needle=3
[18:09:51] ISTA NEEDLE102K DONE
=== ISTA IQ2_S FULL-DEPTH NEEDLE GATE @102K NC9 ===
GATE: needle 3/3 both passes (~100k prompt, codes at 10/50/90%) | CAND4 known 3/3 @102K same builder
--- ISTA-NC9-1024-NEEDLE runs=2 ---
  retrieval1 pp=447.28 [447.28..447.28] tg=56.25 [56.25..56.25]
  retrieval2 pp=546.95 [546.95..546.95] tg=15.11 [15.11..15.11]
  peakP=12.49 GiB
