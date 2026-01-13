"""
ChromaDB storage implementation for YouTube Intelligence Pipeline.

This module handles persistence of video transcripts and summaries to ChromaDB
for semantic search and RAG retrieval.

Collections:
    - youtube_transcripts: Chunked transcripts for RAG retrieval
    - youtube_summaries: Video summaries for search and browsing
"""

import os
from pathlib import Path

import chromadb
from chromadb.config import Settings
from datetime import datetime
from typing import Optional
import logging

from ..models import VideoMetadata, TranscriptChunk, VideoSummary
from ..config import get_project_root


logger = logging.getLogger(__name__)


def get_default_chroma_path() -> str:
    """
    Get default ChromaDB path from environment or fallback.

    Priority:
    1. CHROMA_PATH environment variable
    2. DATA_ROOT/youtube_chroma
    3. PROJECT_ROOT/data/youtube_chroma
    4. Default fallback path
    """
    if os.environ.get("CHROMA_PATH"):
        return os.environ["CHROMA_PATH"]
    if os.environ.get("DATA_ROOT"):
        return str(Path(os.environ["DATA_ROOT"]) / "youtube_chroma")
    if os.environ.get("PROJECT_ROOT"):
        return str(Path(os.environ["PROJECT_ROOT"]) / "data" / "youtube_chroma")
    return str(get_project_root() / "data" / "youtube_chroma")


class ChromaDBStorage:
    """
    ChromaDB storage adapter for YouTube video data.

    Manages two collections:
    1. youtube_transcripts - Chunked transcripts for RAG
    2. youtube_summaries - Video summaries for search

    Attributes:
        client: ChromaDB persistent client
        transcripts_collection: Collection for transcript chunks
        summaries_collection: Collection for video summaries
    """

    TRANSCRIPTS_COLLECTION = "youtube_transcripts"
    SUMMARIES_COLLECTION = "youtube_summaries"

    def __init__(self, persist_path: Optional[str] = None):
        """
        Initialize ChromaDB storage.

        Args:
            persist_path: Directory path for ChromaDB persistence. If None, uses environment-based default.

        Raises:
            RuntimeError: If ChromaDB initialization fails
        """
        self.persist_path = persist_path if persist_path is not None else get_default_chroma_path()
        try:
            self.client = chromadb.PersistentClient(
                path=self.persist_path,
                settings=Settings(
                    anonymized_telemetry=False,
                    allow_reset=False
                )
            )

            # Get or create collections
            self.transcripts_collection = self.client.get_or_create_collection(
                name=self.TRANSCRIPTS_COLLECTION,
                metadata={"description": "YouTube video transcript chunks for RAG retrieval"}
            )

            self.summaries_collection = self.client.get_or_create_collection(
                name=self.SUMMARIES_COLLECTION,
                metadata={"description": "YouTube video summaries for search"}
            )

            logger.info(
                f"ChromaDB initialized: {self.transcripts_collection.count()} transcript chunks, "
                f"{self.summaries_collection.count()} summaries"
            )

        except Exception as e:
            logger.error(f"Failed to initialize ChromaDB: {e}")
            raise RuntimeError(f"ChromaDB initialization failed: {e}") from e

    async def store_chunks(
        self,
        video: VideoMetadata,
        chunks: list[TranscriptChunk]
    ) -> int:
        """
        Store transcript chunks for a video.

        Uses upsert to handle reprocessing of the same video.

        Args:
            video: Video metadata
            chunks: List of transcript chunks to store

        Returns:
            Number of chunks successfully stored

        Raises:
            ValueError: If chunks list is empty
            RuntimeError: If storage operation fails
        """
        if not chunks:
            raise ValueError("Cannot store empty chunks list")

        try:
            ids = []
            documents = []
            metadatas = []

            for chunk in chunks:
                chunk_id = f"yt_{video.video_id}_chunk_{chunk.chunk_index}"

                metadata = {
                    "video_id": video.video_id,
                    "title": video.title,
                    "channel": video.channel_name,
                    "chunk_index": chunk.chunk_index,
                    "start_seconds": chunk.start_seconds,
                    "end_seconds": chunk.end_seconds,
                    "sources": ",".join(video.sources),
                    "published_at": video.published_at.isoformat(),
                    "content_type": "transcript_chunk"
                }

                ids.append(chunk_id)
                documents.append(chunk.text)
                metadatas.append(metadata)

            # Upsert to handle reprocessing
            self.transcripts_collection.upsert(
                ids=ids,
                documents=documents,
                metadatas=metadatas
            )

            logger.info(
                f"Stored {len(chunks)} transcript chunks for video {video.video_id} "
                f"({video.title})"
            )

            return len(chunks)

        except Exception as e:
            logger.error(f"Failed to store transcript chunks for {video.video_id}: {e}")
            raise RuntimeError(f"Transcript storage failed: {e}") from e

    async def store_summary(
        self,
        video: VideoMetadata,
        summary: VideoSummary
    ) -> bool:
        """
        Store video summary.

        Uses upsert to handle reprocessing of the same video.

        Args:
            video: Video metadata
            summary: AI-generated video summary

        Returns:
            True if storage successful

        Raises:
            RuntimeError: If storage operation fails
        """
        try:
            summary_id = f"yt_summary_{video.video_id}"

            # Build document text combining summary and key information
            document_parts = [summary.summary]

            if summary.takeaways:
                document_parts.append("\n\nKey Takeaways:")
                document_parts.extend(f"- {t}" for t in summary.takeaways)

            if summary.key_facts:
                document_parts.append("\n\nKey Facts:")
                document_parts.extend(f"- {f}" for f in summary.key_facts)

            document = "\n".join(document_parts)

            # Build metadata
            metadata = {
                "video_id": video.video_id,
                "title": video.title,
                "channel": video.channel_name,
                "topics": ",".join(summary.topics),
                "takeaways": "|".join(summary.takeaways),
                "sources": ",".join(video.sources),
                "published_at": video.published_at.isoformat(),
                "duration_seconds": video.duration_seconds,
                "content_type": "video_summary",
                "model_used": summary.model_used,
                "generated_at": summary.generated_at.isoformat()
            }

            # Add entities if present
            if summary.has_entities:
                for entity_type, entities in summary.entities.items():
                    if entities:
                        metadata[f"entities_{entity_type}"] = ",".join(entities)

            # Upsert to handle reprocessing
            self.summaries_collection.upsert(
                ids=[summary_id],
                documents=[document],
                metadatas=[metadata]
            )

            logger.info(
                f"Stored summary for video {video.video_id} ({video.title})"
            )

            return True

        except Exception as e:
            logger.error(f"Failed to store summary for {video.video_id}: {e}")
            raise RuntimeError(f"Summary storage failed: {e}") from e

    async def delete_video(self, video_id: str) -> bool:
        """
        Delete all data for a video from both collections.

        Args:
            video_id: YouTube video ID to delete

        Returns:
            True if deletion successful (or video not found)

        Raises:
            RuntimeError: If deletion operation fails
        """
        try:
            # Delete transcript chunks
            chunk_results = self.transcripts_collection.get(
                where={"video_id": video_id}
            )

            if chunk_results and chunk_results['ids']:
                self.transcripts_collection.delete(ids=chunk_results['ids'])
                logger.info(f"Deleted {len(chunk_results['ids'])} transcript chunks for {video_id}")

            # Delete summary
            summary_id = f"yt_summary_{video_id}"
            try:
                self.summaries_collection.delete(ids=[summary_id])
                logger.info(f"Deleted summary for {video_id}")
            except Exception:
                # Summary may not exist, that's ok
                pass

            return True

        except Exception as e:
            logger.error(f"Failed to delete video {video_id}: {e}")
            raise RuntimeError(f"Video deletion failed: {e}") from e

    def search_transcripts(
        self,
        query: str,
        n_results: int = 10,
        where: Optional[dict] = None
    ) -> list[dict]:
        """
        Search transcript chunks using semantic similarity.

        Args:
            query: Search query text
            n_results: Maximum number of results to return
            where: Optional metadata filter (e.g., {"channel": "IndyDevDan"})

        Returns:
            List of matching transcript chunks with metadata

        Raises:
            ValueError: If query is empty
            RuntimeError: If search operation fails
        """
        if not query or not query.strip():
            raise ValueError("Search query cannot be empty")

        try:
            results = self.transcripts_collection.query(
                query_texts=[query],
                n_results=n_results,
                where=where,
                include=["documents", "metadatas", "distances"]
            )

            # Format results
            formatted_results = []
            if results['ids'] and results['ids'][0]:
                for i in range(len(results['ids'][0])):
                    formatted_results.append({
                        "id": results['ids'][0][i],
                        "document": results['documents'][0][i],
                        "metadata": results['metadatas'][0][i],
                        "distance": results['distances'][0][i]
                    })

            logger.info(f"Found {len(formatted_results)} transcript chunks for query: {query[:50]}")

            return formatted_results

        except Exception as e:
            logger.error(f"Transcript search failed: {e}")
            raise RuntimeError(f"Search operation failed: {e}") from e

    def search(
        self,
        collection_name: str,
        query_text: str,
        n_results: int = 10,
        where: Optional[dict] = None
    ) -> list[dict]:
        """
        Search summaries or transcripts by collection name.

        Args:
            collection_name: 'youtube_summaries' or 'youtube_transcripts'
            query_text: Search query text
            n_results: Maximum number of results to return
            where: Optional metadata filter

        Returns:
            List of matching documents with metadata
        """
        if collection_name == self.SUMMARIES_COLLECTION:
            return self.search_summaries(query=query_text, n_results=n_results, where=where)
        if collection_name == self.TRANSCRIPTS_COLLECTION:
            return self.search_transcripts(query=query_text, n_results=n_results, where=where)

        raise ValueError(
            f"Unknown collection '{collection_name}'. "
            f"Expected '{self.SUMMARIES_COLLECTION}' or '{self.TRANSCRIPTS_COLLECTION}'."
        )

    def search_summaries(
        self,
        query: str,
        n_results: int = 5,
        where: Optional[dict] = None
    ) -> list[dict]:
        """
        Search video summaries using semantic similarity.

        Args:
            query: Search query text
            n_results: Maximum number of results to return
            where: Optional metadata filter (e.g., {"channel": "IndyDevDan"})

        Returns:
            List of matching video summaries with metadata

        Raises:
            ValueError: If query is empty
            RuntimeError: If search operation fails
        """
        if not query or not query.strip():
            raise ValueError("Search query cannot be empty")

        try:
            results = self.summaries_collection.query(
                query_texts=[query],
                n_results=n_results,
                where=where,
                include=["documents", "metadatas", "distances"]
            )

            # Format results
            formatted_results = []
            if results['ids'] and results['ids'][0]:
                for i in range(len(results['ids'][0])):
                    # Parse takeaways back to list
                    metadata = results['metadatas'][0][i].copy()
                    if 'takeaways' in metadata:
                        metadata['takeaways'] = metadata['takeaways'].split('|')
                    if 'topics' in metadata:
                        metadata['topics'] = metadata['topics'].split(',')
                    if 'sources' in metadata:
                        metadata['sources'] = metadata['sources'].split(',')

                    formatted_results.append({
                        "id": results['ids'][0][i],
                        "document": results['documents'][0][i],
                        "metadata": metadata,
                        "distance": results['distances'][0][i]
                    })

            logger.info(f"Found {len(formatted_results)} video summaries for query: {query[:50]}")

            return formatted_results

        except Exception as e:
            logger.error(f"Summary search failed: {e}")
            raise RuntimeError(f"Search operation failed: {e}") from e

    def get_video_chunks(self, video_id: str) -> list[dict]:
        """
        Get all transcript chunks for a specific video.

        Args:
            video_id: YouTube video ID

        Returns:
            List of transcript chunks ordered by chunk_index

        Raises:
            RuntimeError: If retrieval operation fails
        """
        try:
            results = self.transcripts_collection.get(
                where={"video_id": video_id},
                include=["documents", "metadatas"]
            )

            # Format and sort results
            chunks = []
            if results['ids']:
                for i in range(len(results['ids'])):
                    chunks.append({
                        "id": results['ids'][i],
                        "document": results['documents'][i],
                        "metadata": results['metadatas'][i]
                    })

                # Sort by chunk_index
                chunks.sort(key=lambda x: x['metadata']['chunk_index'])

            logger.info(f"Retrieved {len(chunks)} chunks for video {video_id}")

            return chunks

        except Exception as e:
            logger.error(f"Failed to get chunks for video {video_id}: {e}")
            raise RuntimeError(f"Chunk retrieval failed: {e}") from e

    def get_collection_stats(self) -> dict:
        """
        Get statistics about stored data.

        Returns:
            Dictionary with collection counts and metadata
        """
        return {
            "transcripts": self.transcripts_collection.count(),
            "summaries": self.summaries_collection.count(),
            "persist_path": self.persist_path
        }
