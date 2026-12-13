import sys, os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
os.chdir(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
from titan_layer.gguf import read_gguf
from titan_layer import engine as e

g = read_gguf(e.model_path())
names = {12: "Q4_K", 13: "Q5_K", 14: "Q6_K", 23: "IQ4_XS", 2: "Q4_0", 6: "Q5_0", 8: "Q8_0",
         1: "F16", 0: "F32", 22: "IQ2_S", 21: "IQ3_S", 18: "IQ3_XXS", 16: "IQ2_XXS",
         17: "IQ2_XS", 19: "IQ1_S", 29: "IQ1_M", 20: "IQ4_NL"}


def tn(i):
    return names.get(i, str(i))


layers = {}
for t in g.tensors:
    if "_exps.weight" in t.name and t.name.startswith("blk."):
        blk = int(t.name.split(".")[1])
        kind = t.name.split(".")[2].replace("_exps", "")
        layers.setdefault(blk, {})[kind] = tn(t.ggml_type)
for b in sorted(layers):
    d = layers[b]
    print(f"blk.{b:<3} gate={d.get('ffn_gate','?'):<8} up={d.get('ffn_up','?'):<8} down={d.get('ffn_down','?')}")
