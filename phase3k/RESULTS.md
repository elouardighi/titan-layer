
## IQ3_S bench verdicts (partial, chain timed out; 55 rows)
- NC21-512: r2pp 339.6 tg 39.5 needle3/3 peakP12.14 | NC17-512: pp394.3 tg44.6 needle3/3 peakP13.55
- NC17-1024: pp665.9 tg45.7 needle3/3 peakP14.05 (best IQ3) | NC13 configs spill (tg 9.8-27.5, peakP>14.2)
- NC9-1024: pp120.8 tg21.6 (spill) | NC5-1024: partial, needle0/3, tg10.5 (spill)
- Acceptance json ~60-67% on ALL AtomicChat uncensored builds (IQ2 and IQ3) vs UD 85-88%:
  the abliteration edit itself degrades MTP drafting, not the quantization.
- Conclusion: AtomicChat uncensored quants capped ~45-78 tg by acceptance. Next path:
  requantize OUR UD-Q4_K_M weights to IQ2_S/IQ3_S experts via llama-quantize
  (same weights -> acceptance should stay ~85%; bytes -50% -> EST tg 90-105).
