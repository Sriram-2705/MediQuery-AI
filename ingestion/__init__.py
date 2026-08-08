"""
Multi-Hospital Data Ingestion and Normalization Pipeline.

This module provides a completely independent data ingestion layer that
transforms patient health records from multiple hospital systems (each
with a unique schema) into a single canonical patient schema, then feeds
them into the existing ChromaDB → RAG pipeline.

Architecture:
    Hospital Sources → NiFi ETL → Rule Engine → Decision Engine
    → Batch Queue → LLM Workers (semantic normalization)
    → Embedding Workers → Existing ChromaDB → Existing RAG

Usage:
    python -m ingestion.run_pipeline [--generate-data] [--workers 3]
"""

__version__ = "1.0.0"
