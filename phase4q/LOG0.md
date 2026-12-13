[16:40:16] SCAN total=22.56 GiB roles={'engram': 10.75, 'expert': 9.72, 'ssm': 0.78, 'shared': 0.65, 'attention': 0.47, 'shared_expert': 0.1, 'router': 0.08, 'mtp': 0.01, 'norm': 0.0}
[16:40:16] SCAN blk0 types={'blk.0.ffn_down_exps.weight': '18', 'blk.0.ffn_gate_exps.weight': '22', 'blk.0.ffn_up_exps.weight': '22'} type_ids={'14': 255, '0': 335, '2': 1, '18': 10, '22': 50, '13': 160, '30': 23, '17': 60, '12': 17}
[16:40:58] loaded AD2-base-NC13-1024-d3 loadVRAM=9.92 served=102400
[16:41:04] warm100 done rate=617.18 MB/s
[16:41:33] ROW AD2-base-NC13-1024-d3 p1 retrieval1 pp=487.84 tg=25.86 acc=64.1 vramP=10.929 pages=63134.1 needle=3
[16:41:46] ROW AD2-base-NC13-1024-d3 p1 retrieval2 pp=703.4 tg=28.68 acc=55.7 vramP=10.929 pages=51558.6 needle=3
[16:42:02] ROW AD2-base-NC13-1024-d3 p1 json1  pp=511.21 tg=31.85 acc=67.9 vramP=10.929 pages=8433.1 needle=3
[16:42:24] ROW AD2-base-NC13-1024-d3 p1 prose1 pp=571.17 tg=21.03 acc=40.4 vramP=10.929 pages=8978.0 needle=3
[16:42:37] ROW AD2-base-NC13-1024-d3 p2 retrieval1 pp=752.1 tg=34.46 acc=59.7 vramP=10.929 pages=25299.6 needle=3
[16:42:49] ROW AD2-base-NC13-1024-d3 p2 retrieval2 pp=779.12 tg=27.46 acc=55.7 vramP=10.929 pages=549.8 needle=3
[16:43:05] ROW AD2-base-NC13-1024-d3 p2 json1  pp=646.56 tg=31.4 acc=66.4 vramP=10.929 pages=5806.1 needle=1
[16:43:25] ROW AD2-base-NC13-1024-d3 p2 prose1 pp=635.4 tg=23.03 acc=36.4 vramP=10.929 pages=23261.8 needle=3
[16:44:19] loaded AD2-base-NC13-1024-d1 loadVRAM=9.92 served=102400
[16:44:25] warm100 done rate=676.94 MB/s
[16:44:49] ROW AD2-base-NC13-1024-d1 p1 retrieval1 pp=483.92 tg=35.05 acc=100.0 vramP=10.926 pages=67238.1 needle=3
[16:45:01] ROW AD2-base-NC13-1024-d1 p1 retrieval2 pp=758.8 tg=32.28 acc=100.0 vramP=10.926 pages=11693.4 needle=3
[16:45:18] ROW AD2-base-NC13-1024-d1 p1 json1  pp=558.77 tg=30.28 acc=88.2 vramP=10.926 pages=13772.5 needle=1
[16:45:36] ROW AD2-base-NC13-1024-d1 p1 prose1 pp=564.54 tg=25.19 acc=70.8 vramP=10.926 pages=5801.0 needle=3
[16:45:53] ROW AD2-base-NC13-1024-d1 p2 retrieval1 pp=734.45 tg=11.4 acc=100.0 vramP=10.926 pages=22720.7 needle=3
[16:46:06] ROW AD2-base-NC13-1024-d1 p2 retrieval2 pp=761.5 tg=21.48 acc=100.0 vramP=10.926 pages=15236.0 needle=3
[16:46:27] ROW AD2-base-NC13-1024-d1 p2 json1  pp=643.55 tg=21.99 acc=82.6 vramP=10.926 pages=7239.8 needle=3
[16:46:46] ROW AD2-base-NC13-1024-d1 p2 prose1 pp=624.46 tg=24.32 acc=83.4 vramP=10.926 pages=4366.4 needle=1
[16:46:48] PHASE0 AD BENCH DONE
=== PHASE0 AD-IQ2_XS NC13-1024 tag=base MMVQDISABLED= (medians) ===
Baseline known: AD-IQ2_XS nc13-1024 pp925 needle[3,3] acc~60% | CAND4 tg61.9 acc~85%
--- AD2-base-NC13-1024-d3 runs=8 ---
  retrieval1 pp=619.97 [487.84..752.1] tg=30.16 [25.86..34.46]
  retrieval2 pp=741.26 [703.4..779.12] tg=28.07 [27.46..28.68]
  json1  pp=578.88 [511.21..646.56] tg=31.62 [31.4..31.85]
  prose1 pp=603.28 [571.17..635.4] tg=22.03 [21.03..23.03]
  peakP=10.93 GiB
--- AD2-base-NC13-1024-d1 runs=8 ---
  retrieval1 pp=609.19 [483.92..734.45] tg=23.22 [11.4..35.05]
  retrieval2 pp=760.15 [758.8..761.5] tg=26.88 [21.48..32.28]
  json1  pp=601.16 [558.77..643.55] tg=26.13 [21.99..30.28]
  prose1 pp=594.5 [564.54..624.46] tg=24.76 [24.32..25.19]
  peakP=10.93 GiB
[16:46:51] SCAN total=22.56 GiB roles={'engram': 10.75, 'expert': 9.72, 'ssm': 0.78, 'shared': 0.65, 'attention': 0.47, 'shared_expert': 0.1, 'router': 0.08, 'mtp': 0.01, 'norm': 0.0}
[16:46:51] SCAN blk0 types={'blk.0.ffn_down_exps.weight': '18', 'blk.0.ffn_gate_exps.weight': '22', 'blk.0.ffn_up_exps.weight': '22'} type_ids={'14': 255, '0': 335, '2': 1, '18': 10, '22': 50, '13': 160, '30': 23, '17': 60, '12': 17}
[16:47:34] loaded AD2-nommvq-NC13-1024-d3 loadVRAM=10.70 served=102400
[16:47:40] warm100 done rate=688.18 MB/s
[16:48:04] ROW AD2-nommvq-NC13-1024-d3 p1 retrieval1 pp=503.62 tg=25.11 acc=55.7 vramP=10.901 pages=34596.5 needle=3
[16:48:16] ROW AD2-nommvq-NC13-1024-d3 p1 retrieval2 pp=751.09 tg=29.46 acc=59.7 vramP=10.901 pages=9421.1 needle=3
[16:48:36] ROW AD2-nommvq-NC13-1024-d3 p1 json1  pp=545.75 tg=24.84 acc=51.9 vramP=10.901 pages=9400.1 needle=0
[16:48:55] ROW AD2-nommvq-NC13-1024-d3 p1 prose1 pp=619.77 tg=24.59 acc=66.2 vramP=10.901 pages=16215.4 needle=1
[16:49:20] ROW AD2-nommvq-NC13-1024-d3 p2 retrieval1 pp=744.02 tg=4.36 acc=59.7 vramP=10.901 pages=14379.8 needle=3
[16:50:32] ROW AD2-nommvq-NC13-1024-d3 p2 retrieval2 pp=728.21 tg=1.02 acc=59.7 vramP=10.901 pages=18188.4 needle=3
[16:59:32] ROW AD2-nommvq-NC13-1024-d3 p2 json1  pp=366.97 tg=0.75 acc=59.0 vramP=10.901 pages=43984.1 needle=3
