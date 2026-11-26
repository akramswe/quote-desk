import os
from pathlib import Path

from .retrieval import HashEmbeddings, Index, OllamaEmbeddings
from .store import Store


def setup(db_path, embedding):
    store = Store(db_path)
    if embedding == 'ollama':
        embedder = OllamaEmbeddings(os.getenv('OLLAMA_URL', 'http://127.0.0.1:11434'),
                                    os.getenv('OLLAMA_EMBED_MODEL', 'embeddinggemma'))
    else:
        embedder = HashEmbeddings()
    return store, Index(store, embedder)


def default_db():
    return os.getenv('QUOTE_DB', str(Path('runtime/quotes.db').resolve()))
