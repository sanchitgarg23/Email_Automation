"""Company knowledge: files in the data folder, searchable by meaning."""

import hashlib
import re
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

import chromadb

from .config import Settings

MAX_CHUNK_CHARS = 700
Embedder = Callable[[list[str]], list]


@dataclass(frozen=True)
class Passage:
    text: str
    source: str
    distance: float


def split_document(text: str) -> list[str]:
    """Split on '---' rules, then pack whole paragraphs together up to the size limit.

    Every chunk repeats its section title, so a price never loses the plan it belongs to.
    """
    chunks = []
    for section in re.split(r"^\s*---\s*$", text, flags=re.M):
        paragraphs = [p.strip() for p in re.split(r"\n\s*\n", section) if p.strip()]
        if not paragraphs:
            continue
        title, body = paragraphs[0], paragraphs[1:]
        if not body:
            chunks.append(title)
            continue
        current = title
        for paragraph in body:
            if current != title and len(current) + len(paragraph) > MAX_CHUNK_CHARS:
                chunks.append(current)
                current = title
            current += "\n\n" + paragraph
        chunks.append(current)
    return chunks


class KnowledgeBase:
    def __init__(self, path: Path, embed: Embedder | None = None):
        if embed is None:
            from chromadb.utils.embedding_functions import DefaultEmbeddingFunction

            embed = DefaultEmbeddingFunction()  # all-MiniLM-L6-v2, runs on this machine
        self._embed = embed
        path.mkdir(parents=True, exist_ok=True)
        self._collection = chromadb.PersistentClient(str(path)).get_or_create_collection(
            "knowledge", embedding_function=None, configuration={"hnsw": {"space": "cosine"}}
        )

    def sync(self, folder: Path) -> int:
        """Make the index match the folder. Running it again changes nothing."""
        files = sorted(p for p in folder.rglob("*") if p.suffix in {".txt", ".md"})
        wanted: dict[str, tuple[str, str]] = {}
        for file in files:
            source = file.relative_to(folder).as_posix()
            for text in split_document(file.read_text(encoding="utf-8")):
                key = hashlib.sha256(f"{source}\0{text}".encode()).hexdigest()
                wanted[key] = (text, source)
        if not wanted:
            raise ValueError(f"No .txt or .md content found in {folder}")

        existing = set(self._collection.get(include=[])["ids"])
        new = [key for key in wanted if key not in existing]
        if new:
            texts = [wanted[key][0] for key in new]
            self._collection.add(
                ids=new,
                documents=texts,
                embeddings=self._embed(texts),
                metadatas=[{"source": wanted[key][1]} for key in new],
            )
        if stale := list(existing - wanted.keys()):
            self._collection.delete(ids=stale)
        return len(wanted)

    def search(self, question: str, limit: int) -> list[Passage]:
        found = self._collection.query(query_embeddings=self._embed([question]), n_results=limit)
        return [
            Passage(text, metadata["source"], distance)
            for text, metadata, distance in zip(
                found["documents"][0], found["metadatas"][0], found["distances"][0], strict=True
            )
        ]


def open_knowledge(settings: Settings) -> KnowledgeBase:
    knowledge = KnowledgeBase(settings.var_dir / "knowledge")
    knowledge.sync(settings.knowledge_dir)
    return knowledge
