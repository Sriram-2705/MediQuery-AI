import logging
import sys
import os
import json
from typing import Dict, Any, Optional

sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from vector_embedding.embedding_utils import load_vector_db, get_embedding_model
from config import TOP_K_RETRIEVAL

logger = logging.getLogger(__name__)

class PatientRetriever:
    """
    Handles connection to ChromaDB and performs hybrid searches (exact filtering + semantic matching) for patient records.
    """
    def __init__(self, top_k: int = TOP_K_RETRIEVAL):
        """
        Initialize the retriever with a default top_k value.
        Loads the ChromaDB collection and the embedding model.
        """
        self.top_k = top_k
        try:
            self.collection = load_vector_db()
            self.model = get_embedding_model()
            logger.info("PatientRetriever initialized successfully.")
        except Exception as e:
            logger.error(f"Failed to initialize PatientRetriever: {e}")
            raise

    def retrieve_documents(self, query: str, top_k: Optional[int] = None, role: str = "provider", auth_patient_id: Optional[str] = None) -> Dict[str, Any]:
        """
        Retrieves the most relevant patient records for a given query, supporting roles and hybrid constraints.
        
        Args:
            query (str): The processed query string.
            top_k (int, optional): Number of documents to retrieve. Overrides default if provided.
            role (str): Active user role: provider, patient, insurer, admin.
            auth_patient_id (str, optional): Enforced target patient ID for patient role.
            
        Returns:
            Dict[str, Any]: Results from ChromaDB including documents, metadatas, and distances.
        """
        k = top_k if top_k is not None else self.top_k
        logger.info(f"Retrieving top {k} documents for query '{query}' (role={role}, auth_id={auth_patient_id})")
        
        from retrieval.query_processor import extract_filters
        filters = extract_filters(query)
        
        # Enforce patient role constraint
        if role == "patient" and auth_patient_id:
            filters["patient_id"] = auth_patient_id
            
        # 1. Calculate matching IDs based on exact filters and implicit name mentions
        matched_ids = set()
        
        try:
            # Fetch all metadatas to do fast memory-based constraint checking
            all_records = self.collection.get(include=["metadatas"])
            if all_records and all_records.get("metadatas"):
                for i, meta in enumerate(all_records["metadatas"]):
                    doc_id = all_records["ids"][i]
                    
                    # A. Implicit Name Matching
                    p_name = meta.get("patient_name", "").lower()
                    if p_name and len(p_name) > 3 and p_name in query.lower():
                        matched_ids.add(doc_id)
                        continue
                        
                    # B. Explicit Filter Matching
                    if any(filters.values()):
                        if self._patient_matches_filters_meta(meta, filters):
                            matched_ids.add(doc_id)
        except Exception as e:
            logger.error(f"Error during metadata filtering: {e}")
            
        matched_ids = list(matched_ids)
        
        # 2. Query DB for the exact matched documents
        final_ids = []
        final_docs = []
        final_metas = []
        final_dists = []
        
        if matched_ids:
            try:
                fetched = self.collection.get(
                    ids=matched_ids,
                    include=["documents", "metadatas"]
                )
                if fetched and fetched.get("ids"):
                    ids_list = fetched["ids"]
                    docs_list = fetched["documents"]
                    metas_list = fetched["metadatas"]
                    dists_list = [0.0] * len(ids_list) # 0.0 is perfect constraint match
                    
                    final_ids.extend(ids_list)
                    final_docs.extend(docs_list)
                    final_metas.extend(metas_list)
                    final_dists.extend(dists_list)
            except Exception as e:
                logger.error(f"Error fetching exact matches: {e}")
                
        # Semantic search if needed to fill up to 10
        MAX_DYNAMIC = 10
        DISTANCE_THRESHOLD = 1.35
        
        if len(final_ids) < MAX_DYNAMIC:
            semantic_k = MAX_DYNAMIC - len(final_ids)
            try:
                query_embedding = self.model.encode([query])[0].tolist()
                
                # Apply metadata filter for patient_id if present
                where_filter = None
                if role == "patient" and auth_patient_id:
                    where_filter = {"patient_id": auth_patient_id}
                elif filters.get("patient_id"):
                    where_filter = {"patient_id": filters["patient_id"]}
                    
                results = self.collection.query(
                    query_embeddings=[query_embedding],
                    n_results=semantic_k + len(final_ids),
                    where=where_filter,
                    include=["documents", "metadatas", "distances"]
                )
                
                if results and results.get("ids") and results["ids"][0]:
                    for i in range(len(results["ids"][0])):
                        doc_id = results["ids"][0][i]
                        distance = results["distances"][0][i]
                        
                        # Only include semantically relevant matches
                        if doc_id not in final_ids and distance < DISTANCE_THRESHOLD:
                            final_ids.append(doc_id)
                            final_docs.append(results["documents"][0][i])
                            final_metas.append(results["metadatas"][0][i])
                            final_dists.append(distance)
                            if len(final_ids) >= MAX_DYNAMIC:
                                break
            except Exception as e:
                logger.error(f"Error in semantic search step: {e}")
                if not final_ids:
                    raise
                    
        # Apply role-based redactor for Insurer
        if role == "insurer":
            final_docs = [self._redact_document_text(d) for d in final_docs]
            
        # Format back to expected ChromaDB structure with double list nesting
        return {
            "ids": [final_ids],
            "documents": [final_docs],
            "metadatas": [final_metas],
            "distances": [final_dists]
        }

    def _patient_matches_filters_meta(self, meta: Dict[str, Any], filters: Dict[str, Any]) -> bool:
        """Helper to check if a patient record satisfies exact filter conditions based on ChromaDB metadata."""
        if not any(filters.values()): 
            return False
            
        # Patient ID check
        if filters.get("patient_id") and meta.get("patient_id") != filters["patient_id"]:
            return False
            
        # Conditions check
        if filters.get("conditions"):
            meta_conds = meta.get("conditions", "").lower()
            if not any(c.lower() in meta_conds for c in filters["conditions"]):
                return False
                
        # Medications check
        if filters.get("medications"):
            meta_meds = meta.get("medications", "").lower()
            if not any(m.lower() in meta_meds for m in filters["medications"]):
                return False
                
        # We don't filter labs on metadata because labs aren't in metadata.
        # If labs are the ONLY filter, we shouldn't fail them here.
        active_non_lab_filters = bool(filters.get("patient_id") or filters.get("conditions") or filters.get("medications"))
        if not active_non_lab_filters and filters.get("labs"):
            # Defer to semantic search
            return False
            
        return True


    def _redact_document_text(self, text: str) -> str:
        """Censors contact fields and address lines in documents before processing."""
        import re
        text = re.sub(r'Phone:\s*[^\n]+', 'Phone: [REDACTED FOR INSURER]', text)
        text = re.sub(r'Email:\s*[^\n]+', 'Email: [REDACTED FOR INSURER]', text)
        text = re.sub(r'Address:\s*[^\n]+', 'Address: [REDACTED FOR INSURER]', text)
        return text

def get_retriever(top_k: int = TOP_K_RETRIEVAL) -> PatientRetriever:
    """
    Reusable function to get a configured retriever instance.
    """
    return PatientRetriever(top_k=top_k)

