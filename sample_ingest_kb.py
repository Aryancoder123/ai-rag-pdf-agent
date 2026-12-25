from app.services.ingestion import load_files, chunk_documents
from pathlib import Path
from app.rag.vectorstore import add_documents
from app.core.config import get_settings

settings = get_settings()

folder = Path(settings.sample_kb_dir)

files = [p for p in folder.iterdir() if p.is_file()]

all_docs = []

for file in files:
    all_docs.extend(load_files(file))

chunks = chunk_documents(all_docs)
ids = add_documents(chunks)

print(f"Indexed {len(files)} files -> {len(chunks)} chunks -> {len(ids)} Pinecone vectors")