"""Split a corpus, embed it locally, and search the fragments."""

import hashlib
import json
import math
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

from agent_project.consts import (
    RAG_CACHE_DIR_NAME,
    RAG_CHUNK_CHARS,
    RAG_CORPUS_DIR_NAME,
    RAG_EMBED_CACHE_DIR_NAME,
    RAG_HASH_DIM,
    RAG_INDEX_DIR_NAME,
    RAG_INDEX_FILE_NAME,
    RAG_MODEL_NAME,
    RAG_TOP_K,
)
from agent_project.rag.words import tokens

_HEADING = "#"


class Embedder(Protocol):
    """Document vectors and one query vector in the same space."""

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        """Embed passage texts."""

    def embed_query(self, text: str) -> list[float]:
        """Embed one search query."""


@dataclass(frozen=True)
class Chunk:
    """One searchable fragment and the file it came from."""

    source: str
    heading: str
    text: str
    chunk_id: str

    def as_dict(self) -> dict[str, str]:
        return {
            "source": self.source,
            "heading": self.heading,
            "text": self.text,
            "chunk_id": self.chunk_id,
        }


@dataclass(frozen=True)
class Hit:
    """A retrieved fragment and its cosine score."""

    source: str
    heading: str
    text: str
    chunk_id: str
    score: float

    def as_dict(self) -> dict[str, str | float]:
        return {
            "source": self.source,
            "heading": self.heading,
            "text": self.text,
            "chunk_id": self.chunk_id,
            "score": self.score,
        }


def project_root() -> Path:
    """Repository root. This file lives in src/agent_project/rag."""
    return Path(__file__).resolve().parents[3]


def default_corpus_dir() -> Path:
    return project_root() / RAG_CORPUS_DIR_NAME


def default_cache_dir() -> Path:
    return project_root() / RAG_CACHE_DIR_NAME / RAG_EMBED_CACHE_DIR_NAME


def default_index_path() -> Path:
    cache = project_root() / RAG_CACHE_DIR_NAME / RAG_INDEX_DIR_NAME
    return cache / RAG_INDEX_FILE_NAME


def split_document(source: str, text: str) -> list[Chunk]:
    """Split one markdown file on headings. The source name stays on every chunk."""
    chunks: list[Chunk] = []
    heading = source
    buffer: list[str] = []

    def flush() -> None:
        body = "\n".join(buffer).strip()
        if not body:
            return
        piece = f"{heading}\n{body}"
        chunk_id = f"{source}#{len(chunks)}"
        chunks.append(Chunk(source, heading, piece, chunk_id))

    for line in text.splitlines():
        if line.startswith(_HEADING):
            flush()
            buffer = []
            heading = line.lstrip(_HEADING).strip() or source
            continue
        buffer.append(line)
        size = sum(len(item) for item in buffer)
        if size >= RAG_CHUNK_CHARS:
            flush()
            buffer = []
    flush()
    return chunks


def load_corpus(corpus_dir: Path) -> list[Chunk]:
    """Read every markdown file. The file name is the citation source."""
    chunks: list[Chunk] = []
    for path in sorted(corpus_dir.glob("*.md")):
        text = path.read_text(encoding="utf-8")
        chunks.extend(split_document(path.name, text))
    return chunks


def _bucket(token: str, dim: int) -> int:
    digest = hashlib.sha256(token.encode("utf-8")).digest()
    return int.from_bytes(digest[:4], "big") % dim


def _normalize(vector: list[float]) -> list[float]:
    norm = math.sqrt(sum(value * value for value in vector))
    if norm == 0:
        return vector
    return [value / norm for value in vector]


class HashEmbedder:
    """Bag-of-words vectors for tests. No download and no model credit."""

    def __init__(self, dim: int = RAG_HASH_DIM) -> None:
        self._dim = dim
        self.model_name = "hash"

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        return [self._embed(text) for text in texts]

    def embed_query(self, text: str) -> list[float]:
        return self._embed(text)

    def _embed(self, text: str) -> list[float]:
        vector = [0.0] * self._dim
        for token in tokens(text):
            vector[_bucket(token, self._dim)] += 1.0
        return _normalize(vector)


class FastEmbedder:
    """Local FastEmbed model. The first call downloads into the project cache."""

    def __init__(
        self,
        cache_dir: Path | None = None,
        model_name: str = RAG_MODEL_NAME,
    ) -> None:
        self._cache_dir = cache_dir or default_cache_dir()
        self.model_name = model_name
        self._model = None

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        model = self._load()
        return [vector.tolist() for vector in model.embed(texts)]

    def embed_query(self, text: str) -> list[float]:
        model = self._load()
        return next(iter(model.query_embed(text))).tolist()

    def _load(self):
        if self._model is None:
            from fastembed import TextEmbedding

            self._cache_dir.mkdir(parents=True, exist_ok=True)
            self._model = TextEmbedding(
                model_name=self.model_name,
                cache_dir=str(self._cache_dir),
            )
        return self._model


def _cosine(left: list[float], right: list[float]) -> float:
    return float(sum(one * other for one, other in zip(left, right, strict=True)))


class EvidenceIndex:
    """In-memory fragment index. Search never sees a path outside the corpus."""

    def __init__(
        self,
        chunks: list[Chunk],
        vectors: list[list[float]],
        embedder: Embedder,
        model_name: str,
    ) -> None:
        self._chunks = list(chunks)
        self._vectors = vectors
        self._embedder = embedder
        self.model_name = model_name

    def search(self, query: str, limit: int = RAG_TOP_K) -> list[Hit]:
        if not self._chunks or not query.strip():
            return []
        query_vector = self._embedder.embed_query(query)
        ranked = sorted(
            (
                (_cosine(query_vector, vector), chunk)
                for chunk, vector in zip(self._chunks, self._vectors, strict=True)
            ),
            key=lambda item: item[0],
            reverse=True,
        )
        return [
            Hit(chunk.source, chunk.heading, chunk.text, chunk.chunk_id, score)
            for score, chunk in ranked[:limit]
        ]

    def read_source(self, source: str) -> str:
        """Full text of one corpus file already stored in the index."""
        parts = [chunk.text for chunk in self._chunks if chunk.source == source]
        return "\n".join(parts)

    def sources(self) -> list[str]:
        found: list[str] = []
        for chunk in self._chunks:
            if chunk.source not in found:
                found.append(chunk.source)
        return found

    def save(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        payload = {
            "model": self.model_name,
            "chunks": [chunk.as_dict() for chunk in self._chunks],
            "vectors": self._vectors,
        }
        path.write_text(json.dumps(payload), encoding="utf-8")

    @classmethod
    def load(cls, path: Path, embedder: Embedder) -> "EvidenceIndex":
        payload = json.loads(path.read_text(encoding="utf-8"))
        chunks = [
            Chunk(
                item["source"],
                item["heading"],
                item["text"],
                item["chunk_id"],
            )
            for item in payload["chunks"]
        ]
        return cls(chunks, payload["vectors"], embedder, str(payload["model"]))


def build_index(
    corpus_dir: Path,
    embedder: Embedder,
    model_name: str,
) -> EvidenceIndex:
    chunks = load_corpus(corpus_dir)
    vectors = embedder.embed_documents([chunk.text for chunk in chunks])
    return EvidenceIndex(chunks, vectors, embedder, model_name)
