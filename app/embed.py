"""Small local model that turns text into vectors, for search by meaning."""
import asyncio
import threading
from functools import lru_cache


_lock = threading.Lock()
_loaded = None


def _model():
    """Load once, even when many threads ask at the same moment."""
    global _loaded
    with _lock:
        if _loaded is None:
            from fastembed import TextEmbedding
            _loaded = TextEmbedding("BAAI/bge-small-en-v1.5", cache_dir="/models", threads=2)
    return _loaded


def embed_passages(texts: list[str]) -> list[str]:
    return [_literal(v) for v in _model().embed(texts, batch_size=32)]


@lru_cache(maxsize=4096)
def _query(text: str) -> str:
    return _literal(next(iter(_model().query_embed(text))))


async def embed_query(text: str) -> str:
    return await asyncio.to_thread(_query, text)


def _literal(vector) -> str:
    return "[" + ",".join(f"{x:.6f}" for x in vector) + "]"
