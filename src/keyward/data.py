"""AG News articles as vectors.

Downloads the public AG News files from GitHub, checks them against known SHA-256 sums, and turns
every article into a 300-number vector with spaCy's en_core_web_md model (the average of its word
vectors, the same model HoneyBee used). The result is cached, so this happens once."""
import csv
import hashlib
import os
import urllib.request

import numpy as np

URL = "https://raw.githubusercontent.com/mhjabreel/CharCnn_Keras/master/data/ag_news_csv/"
FILES = {"train.csv": "76a0a2d2f92b286371fe4d4044640910a04a803fdd2538e0f3f29a5c6f6b672e", "test.csv": "521465c2428ed7f02f8d6db6ffdd4b5447c1c701962353eb2c40d548c3c85699"}
TOPICS = ["World", "Sports", "Business", "SciTech"]


def _download(folder):
    for name, wanted in FILES.items():
        path = os.path.join(folder, name)
        if not os.path.exists(path):
            print(f"downloading AG News {name}", flush=True)
            urllib.request.urlretrieve(URL + name, path + ".part")
            os.replace(path + ".part", path)
        with open(path, "rb") as f:
            found = hashlib.sha256(f.read()).hexdigest()
        if found != wanted:
            raise SystemExit(f"{name} is not the expected file (SHA-256 {found}). Delete it and try again.")


def _read(path):
    with open(path, encoding="utf8", newline="") as f:
        rows = [(int(a) - 1, (b + " " + c).replace("\\", " ")) for a, b, c in csv.reader(f)]
    return np.array([r[0] for r in rows]), [r[1] for r in rows]


def _embed(texts):
    import spacy
    nlp = spacy.load("en_core_web_md", exclude=["tok2vec", "tagger", "parser", "senter", "ner",
                                                "attribute_ruler", "lemmatizer"])
    return np.stack([d.vector for d in nlp.pipe(texts, batch_size=1000)]).astype(np.float32)


def _unit(x):
    return x / np.linalg.norm(x, axis=1, keepdims=True)


def load(folder):
    """Returns document vectors, document topics and query vectors (unit length), in a fixed random order."""
    os.makedirs(folder, exist_ok=True)
    cache = os.path.join(folder, "agnews_en_core_web_md.npz")
    if not os.path.exists(cache):
        _download(folder)
        out = {}
        for part in ("train", "test"):
            topic, texts = _read(os.path.join(folder, part + ".csv"))
            print(f"turning {len(texts)} {part} articles into vectors", flush=True)
            vec = _embed(texts)
            keep = np.linalg.norm(vec, axis=1) > 0
            order = np.random.default_rng(2102).permutation(int(keep.sum()))
            out[part], out[part + "_topic"] = _unit(vec[keep])[order], topic[keep][order]
        np.savez(cache + ".part.npz", **out)
        os.replace(cache + ".part.npz", cache)
    z = np.load(cache)
    return z["train"], z["train_topic"], z["test"]
