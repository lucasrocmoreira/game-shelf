"""Game-similarity vectors for Play next.

A small language model (BAAI/bge-base-en-v1.5) reads each game's IGDB labels as text (genres, themes,
perspective, modes, keywords), so it knows that "Side view" goes with "Platform" and what keywords like
"metroidvania" or "turn-based combat" mean. The vectors are centred and reduced to 32 numbers per game
(PCA over all games), which keeps site data small and lost nothing in testing.

The app blends this (45%) with its label distance (55%), then blends that (75%) with a second vector:
the larger BAAI/bge-large-en-v1.5 reading each game's synopsis (25%), which helps most where story and
setting define a sub-genre (horror, adventure, RPGs). In a test against hand-labelled subgenres
(3 sets of 100 games), the blend ranked same-subgenre games about +0.045 MAP better than the labels
alone, on both replication sets.

Embeddings are cached by text in cache/embeddings.npz, so only new or changed games are embedded.
If the model can't be loaded, cached vectors are still used and new games simply go without one.
"""
import hashlib
import pathlib

import numpy as np

MODEL = "BAAI/bge-base-en-v1.5"        # reads the labels and keywords
SYN_MODEL = "BAAI/bge-large-en-v1.5"  # reads the synopsis
DIMS = 32
FIELDS = (("genres", "Genres"), ("themes", "Themes"), ("perspectives", "Perspective"),
          ("modes", "Modes"), ("keywords", "Keywords"))


def text_of(row):
    parts = [f"{name}: {', '.join(row[k])}." for k, name in FIELDS if row.get(k)]
    return " ".join(parts)


def _h(t, model=MODEL):
    return hashlib.sha1((model + "|" + t).encode()).hexdigest()[:16]


def vectors(texts, cache_path, model_name=MODEL):
    """texts: {key: text}. Returns {key: [DIMS floats]} for every key that has a non-empty text."""
    texts = {k: t for k, t in texts.items() if t}
    if not texts:
        return {}
    cache_path = pathlib.Path(cache_path)
    cache = {}
    if cache_path.exists():
        z = np.load(cache_path)
        cache = dict(zip(z["hash"].tolist(), z["vec"].astype(np.float32)))
    need = sorted({t for t in texts.values() if _h(t, model_name) not in cache})
    if need:
        try:
            from sentence_transformers import SentenceTransformer
            model = SentenceTransformer(model_name)
            vecs = model.encode(need, normalize_embeddings=True, batch_size=64, show_progress_bar=False)
            for t, v in zip(need, vecs):
                cache[_h(t, model_name)] = np.asarray(v, dtype=np.float32)
            print(f"similarity: embedded {len(need)} new texts with {model_name}")
        except Exception as ex:  # model unavailable: keep going with what's cached
            print(f"similarity: could not embed {len(need)} texts ({ex}); using cached vectors only")
    keys = [k for k, t in texts.items() if _h(t, model_name) in cache]
    if len(keys) < DIMS + 1:
        return {}
    X = np.stack([cache[_h(texts[k], model_name)] for k in keys])
    X = X - X.mean(axis=0)
    _, _, vt = np.linalg.svd(X, full_matrices=False)
    Y = X @ vt[:DIMS].T
    Y /= np.linalg.norm(Y, axis=1, keepdims=True) + 1e-9
    # Save only what's still in use, so the cache doesn't grow forever.
    used = sorted({_h(t, model_name) for t in texts.values() if _h(t, model_name) in cache})
    np.savez_compressed(cache_path, hash=np.array(used), vec=np.stack([cache[h] for h in used]).astype(np.float16))
    return {k: [round(float(x), 4) for x in y] for k, y in zip(keys, Y)}
