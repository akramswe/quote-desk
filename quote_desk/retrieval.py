import hashlib
import json
import math
import re
from urllib.request import Request, urlopen


def post_json(url, payload, headers=None, timeout=90):
    request = Request(url, data=json.dumps(payload).encode(),
                      headers={"Content-Type": "application/json", **(headers or {})})
    with urlopen(request, timeout=timeout) as response:
        return json.load(response)


def chunks(text, size=120, overlap=20):
    if not 0 <= overlap < size:
        raise ValueError("Invalid overlap")
    words = text.split()
    for start in range(0, len(words), size - overlap):
        yield " ".join(words[start:start + size])
        if start + size >= len(words):
            break


class HashEmbeddings:
    """Offline lexical baseline. Not a semantic embedding model."""
    name = "hash-v1-512"

    def embed(self, texts):
        vectors = []
        for text in texts:
            vector = [0.0] * 512
            for token in re.findall(r"[a-z0-9]+", text.lower()):
                index = int.from_bytes(hashlib.blake2b(token.encode(), digest_size=4).digest(), "big") % 512
                vector[index] += 1
            vectors.append(vector)
        return vectors


class OllamaEmbeddings:
    def __init__(self, base_url, model):
        self.base_url = base_url.rstrip('/')
        self.model = model
        self.name = f"ollama:{model}"

    def embed(self, texts):
        return post_json(self.base_url + '/api/embed', {"model": self.model, "input": texts})['embeddings']


def cosine(a, b):
    if len(a) != len(b):
        raise ValueError("Embedding dimension mismatch; rebuild the index")
    norm = math.sqrt(sum(x*x for x in a) * sum(x*x for x in b))
    return sum(x*y for x, y in zip(a, b)) / norm if norm else 0.0


class Index:
    def __init__(self, store, embedder):
        self.store = store
        self.embedder = embedder

    def build(self, folder):
        records = []
        for path in sorted(folder.glob('*.md')):
            for number, content in enumerate(chunks(path.read_text()), 1):
                records.append((f"{path.stem}:{number}", path.name, content))
        if not records:
            raise ValueError("No policy documents found")
        vectors = self.embedder.embed([r[2] for r in records])
        if len(vectors) != len(records):
            raise ValueError("Unexpected embedding response")
        with self.store.connect() as db:
            db.execute("DELETE FROM chunks")
            db.executemany("INSERT INTO chunks VALUES (?,?,?,?,?)", [
                (*record, json.dumps(vector), self.embedder.name)
                for record, vector in zip(records, vectors)
            ])
        return len(records)

    def search(self, query, limit=2):
        with self.store.connect() as db:
            rows = db.execute("SELECT * FROM chunks").fetchall()
        if not rows or any(row['embedding_model'] != self.embedder.name for row in rows):
            raise ValueError("Index missing or embedding model changed; run init")
        vector = self.embedder.embed([query])[0]
        results = [{"id": row['id'], "source": row['source'], "text": row['content'],
                    "score": round(cosine(vector, json.loads(row['embedding'])), 5)} for row in rows]
        return sorted(results, key=lambda item: item['score'], reverse=True)[:limit]
