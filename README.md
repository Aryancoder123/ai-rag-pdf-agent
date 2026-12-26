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

## Chat streaming

The chat UI streams answer tokens and workflow status over Server-Sent Events
from `POST /api/chat/stream`. The existing `POST /api/chat` JSON endpoint remains
available for non-streaming clients.

Run the application and test the stream with:

```powershell
# Activate your project virtual environment, then:
python run.py
curl.exe -N -X POST http://127.0.0.1:8080/api/chat/stream `
  -H "Content-Type: application/json" `
  --data-raw '{"question":"Hello, how are you?"}'
```

The stream emits `status` events while the graph runs, `token` events containing
answer text, and a final `done` event with source, citations, trace, and rewritten
query metadata. Failures use a safe `error` event.

Assistant responses are prompted to use Markdown when it improves clarity. The
chat renders common Markdown safely, including headings, lists, emphasis, links,
quotes, and code blocks.