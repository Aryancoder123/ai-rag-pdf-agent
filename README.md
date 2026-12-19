# ai-rag-pdf-agent

## Embeddings

Document embeddings use `sentence-transformers/all-MiniLM-L6-v2` locally through
LangChain Hugging Face embeddings. The model is free to use and does not require
an OpenAI API key for embedding; its weights download from Hugging Face on first
use and run on CPU. Pinecone remains the vector store and still requires its own
API key.

The model creates 384-dimensional vectors. Existing Pinecone indexes with a
different dimension cannot store these vectors. Set `PINECONE_INDEX_NAME` to a
new index name or recreate the existing index after backing it up, then
re-ingest your documents. The current dimension-mismatch handling may remove
the configured index, so back up its vectors before starting the application.