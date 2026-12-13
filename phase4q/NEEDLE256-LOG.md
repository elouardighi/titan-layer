[18:16:00] SCAN total=23.19 GiB roles={'engram': 10.77, 'expert': 9.81, 'shared': 1.27, 'attention': 0.56, 'ssm': 0.56, 'shared_expert': 0.13, 'router': 0.08, 'mtp': 0.01, 'norm': 0.0}
[18:16:00] SCAN blk0 types={'blk.0.ffn_down_exps.weight': 'IQ2_XS', 'blk.0.ffn_gate_exps.weight': '29', 'blk.0.ffn_up_exps.weight': '29'} type_ids={'13': 24, '30': 78, '0': 335, '23': 36, '17': 28, '8': 280, '29': 6, '16': 33, '19': 6, '12': 36, '21': 30, '22': 15, '14': 2, '18': 2}
[18:16:46] loaded ISTA-NC9-1024-NEEDLE256K loadVRAM=13.30 served=256000
[18:16:52] warm100 done rate=332.93 MB/s
[18:16:58] needle256k prompt chars=910605 codes=['KESTREL-898295', 'OSPREY-577161', 'MERLIN-377097']
[18:46:41] ROW ISTA-NC9-1024-NEEDLE256K p1 retrieval1 pp=141.38 tg=4.69 acc=71.7 vramP=14.177 pages=43113.1 needle=3
[19:01:00] ROW ISTA-NC9-1024-NEEDLE256K p2 retrieval2 pp=292.12 tg=22.1 acc=71.7 vramP=14.055 pages=24834.3 needle=3
[19:01:02] ISTA NEEDLE256K DONE
=== ISTA IQ2_S FULL-DEPTH NEEDLE GATE @256K NC9 ===
GATE: needle 3/3 both passes (~250k prompt, codes at 10/50/90%) | 102K gate passed pp447-547 acc88.2
--- ISTA-NC9-1024-NEEDLE256K runs=2 ---
  retrieval1 pp=141.38 [141.38..141.38] tg=4.69 [4.69..4.69]
  retrieval2 pp=292.12 [292.12..292.12] tg=22.1 [22.1..22.1]
  peakP=14.18 GiB
