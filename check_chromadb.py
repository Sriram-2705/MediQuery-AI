import chromadb
from config import COLLECTION_NAME
client = chromadb.PersistentClient(path='vector_embedding/chroma_db')
collection = client.get_collection(COLLECTION_NAME)
results = collection.get()
print(f"Total: {collection.count()}")
print(f"Some IDs: {results['ids'][:10]}")
new_records = [i for i in results['ids'] if 'UTH' in i or 'CG' in i or 'hospital' in i]
print(f"New records: {len(new_records)}")
if len(new_records) > 0:
    print(new_records[:5])
