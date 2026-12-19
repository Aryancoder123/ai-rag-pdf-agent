from app.services.ingestion import load_files, chunk_documents
from pathlib import Path
from app.rag.vectorstore import add_documents

raw_docs = load_files(Path("data/company_it_handbook.md"))
chunk_docs = chunk_documents(raw_docs)

add_documents(chunk_docs)
