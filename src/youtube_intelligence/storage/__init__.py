"""
Storage module for YouTube Intelligence Pipeline.

Handles persistence of video data to ChromaDB for RAG retrieval and search,
and writing notes to the Obsidian vault.
"""

from .chromadb import ChromaDBStorage
from .obsidian import ObsidianWriter

__all__ = ["ChromaDBStorage", "ObsidianWriter"]
