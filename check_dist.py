import chromadb
from sentence_transformers import SentenceTransformer
model = SentenceTransformer('all-MiniLM-L6-v2')
client = chromadb.PersistentClient(path='vector_embedding/chroma_db')
collection = client.get_collection('patient_records')
q = model.encode(['provide me the details of "Nisha Sharma" patient'])[0].tolist()
res = collection.query(query_embeddings=[q], n_results=10)
print(f"Distances: {res['distances'][0]}")
print(f"Names: {[m.get('patient_name') for m in res['metadatas'][0]]}")
