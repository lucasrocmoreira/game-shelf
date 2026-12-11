import json, numpy as np
from sentence_transformers import SentenceTransformer
G = json.load(open("exp/games.json"))
def tags(g):
    p = []
    for k, n in (("genres","Genres"),("themes","Themes"),("perspectives","Perspective"),("modes","Modes"),("keywords","Keywords")):
        if g[k]: p.append(f"{n}: {', '.join(g[k])}.")
    return " ".join(p)
texts = {"S": [g["summary"] for g in G], "T": [tags(g) for g in G], "ST": [g["summary"] + " " + tags(g) for g in G]}
out = {}
for m in ["sentence-transformers/all-MiniLM-L6-v2", "sentence-transformers/all-mpnet-base-v2", "BAAI/bge-base-en-v1.5", "BAAI/bge-large-en-v1.5"]:
    model = SentenceTransformer(m)
    for v, t in texts.items():
        out[m.split("/")[1] + "|" + v] = model.encode(t, normalize_embeddings=True, batch_size=32, show_progress_bar=False)
        print(m, v, out[m.split("/")[1] + "|" + v].shape, flush=True)
np.savez_compressed("exp/emb.npz", **out)
