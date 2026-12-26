import asyncio
import unittest
from collections.abc import Iterator
from unittest.mock import patch

from fastapi import Request
from langchain_core.documents import Document
from langchain_core.language_models.fake_chat_models import FakeListChatModel
from langchain_core.runnables import RunnableLambda
from pydantic import PrivateAttr

from app.api import routes
from app.rag import workflow
from app.rag.state import EvidenceGrade, RouteDecision


class ScriptedChatModel(FakeListChatModel):
    _route: str = PrivateAttr()
    _grades: Iterator[str] = PrivateAttr()

    def __init__(self, *, route, grades, responses):
        super().__init__(responses=responses)
        self._route = route
        self._grades = iter(grades)

    def with_structured_output(self, schema, **_kwargs):
        if _kwargs.get("method") != "json_mode":
            raise AssertionError("The workflow should retain JSON-mode structured output")

        def result(_):
            if schema is RouteDecision:
                return RouteDecision(route=self._route)
            if schema is EvidenceGrade:
                return EvidenceGrade(grade=next(self._grades))
            raise AssertionError(f"Unexpected structured-output schema: {schema}")

        return RunnableLambda(result)


class FakeRetriever:
    def __init__(self, docs):
        self.docs = docs
        self.queries = []

    def invoke(self, query):
        self.queries.append(query)
        return self.docs


class FakeWebSearch:
    def __init__(self, result):
        self.result = result
        self.queries = []

    def invoke(self, query):
        self.queries.append(query["query"])
        return self.result


def collect_stream(question):
    async def collect():
        return [event async for event in workflow.ask_stream(question)]

    return asyncio.run(collect())

async def _collect_stream_async(question):
    return [event async for event in workflow.ask_stream(question)]


class StreamingWorkflowTests(unittest.TestCase):
    def test_text_extraction_ignores_non_text_content_blocks(self):
        content = [
            {"type": "text", "text": "Answer"},
            {"type": "image", "data": "not-for-the-user"},
            {"type": "text", "text": " text"},
        ]

        self.assertEqual(workflow.extract_text(content), "Answer text")

    def test_direct_answer_streams_only_the_answer(self):
        model = ScriptedChatModel(route="direct", grades=[], responses=["Hello there."])
        with patch.object(workflow, "llm", return_value=model), patch.object(
            workflow, "get_retriever", side_effect=AssertionError("retrieval should not run")
        ):
            events = collect_stream("Hello, how are you?")

        tokens = [event["data"]["text"] for event in events if event["event"] == "token"]
        self.assertEqual("".join(tokens), "Hello there.")
        self.assertEqual(events[-1]["data"]["source_used"], "direct")
        self.assertTrue(any(event["event"] == "status" for event in events))

    def test_kb_answer_streams_chunks_and_final_metadata(self):
        model = ScriptedChatModel(route="kb", grades=["good"], responses=["Reset from settings."])
        retriever = FakeRetriever([Document(page_content="VPN reset steps", metadata={"source": "vpn.md"})])
        with patch.object(workflow, "llm", return_value=model), patch.object(
            workflow, "get_retriever", return_value=retriever
        ):
            events = collect_stream("How do I reset VPN?")

        tokens = [event["data"]["text"] for event in events if event["event"] == "token"]
        final = events[-1]["data"]
        self.assertEqual("".join(tokens), "Reset from settings.")
        self.assertEqual(final["source_used"], "private_kb")
        self.assertEqual(final["citations"][0]["title"], "vpn.md")
        self.assertEqual(final["rewritten_query"], "How do I reset VPN?")

    def test_web_fallback_streams_answer_and_citations(self):
        model = ScriptedChatModel(route="kb", grades=["weak", "good"], responses=["Check vendor status."])
        retriever = FakeRetriever([])
        search = FakeWebSearch({
            "answer": "Vendor status is operational.",
            "results": [{"title": "Status", "url": "https://status.example", "content": "Operational"}],
        })
        with (
            patch.object(workflow, "llm", return_value=model),
            patch.object(workflow, "get_retriever", return_value=retriever),
            patch.object(workflow, "web_search_tool", return_value=search),
        ):
            events = collect_stream("Is the service down?")

        final = events[-1]["data"]
        self.assertEqual(final["source_used"], "web_search")
        self.assertEqual(final["citations"][0]["url"], "https://status.example")
        self.assertEqual(search.queries, ["Is the service down?"])

    def test_rewritten_query_is_not_streamed_as_answer(self):
        model = ScriptedChatModel(
            route="kb",
            grades=["weak", "weak", "good"],
            responses=["improved search terms", "Answer after retry."],
        )
        retriever = FakeRetriever([Document(page_content="Relevant help", metadata={"source": "help.md"})])
        with (
            patch.object(workflow, "llm", return_value=model),
            patch.object(workflow, "get_retriever", return_value=retriever),
            patch.object(workflow, "web_search_tool", return_value=FakeWebSearch({"results": []})),
        ):
            events = collect_stream("How do I fix this issue?")

        tokens = [event["data"]["text"] for event in events if event["event"] == "token"]
        final = events[-1]["data"]
        self.assertEqual("".join(tokens), "Answer after retry.")
        self.assertEqual(retriever.queries, ["How do I fix this issue?", "improved search terms"])
        self.assertEqual(final["rewritten_query"], "improved search terms")

    def test_insufficient_evidence_response_is_returned_without_fake_citations(self):
        model = ScriptedChatModel(route="kb", grades=["weak", "weak"], responses=[])
        with (
            patch.object(workflow, "llm", return_value=model),
            patch.object(workflow, "get_retriever", return_value=FakeRetriever([])),
            patch.object(workflow, "web_search_tool", return_value=FakeWebSearch({"results": []})),
            patch.object(workflow.settings, "max_retries", 0),
        ):
            events = collect_stream("Unknown issue?")

        token = next(event["data"]["text"] for event in events if event["event"] == "token")
        final = events[-1]["data"]
        self.assertIn("couldn't find enough reliable evidence", token)
        self.assertEqual(final["source_used"], "insufficient_evidence")
        self.assertEqual(final["citations"], [])

    def test_closing_consumer_closes_langgraph_stream(self):
        closed = []

        class CloseTrackingGraph:
            def astream(self, *_args, **_kwargs):
                if not _args or _kwargs.get("version") != "v2":
                    raise AssertionError("The graph should use the verified v2 async stream API")

                async def stream_parts():
                    try:
                        yield {"type": "custom", "data": {"stage": "retrieval", "message": "Searching"}}
                        await asyncio.Event().wait()
                    finally:
                        closed.append(True)

                return stream_parts()

        async def consume_one_event():
            with patch.object(workflow, "agent_graph", CloseTrackingGraph()):
                stream = workflow.ask_stream("A question")
                event = await anext(stream)
                self.assertEqual(event["event"], "status")
                await stream.aclose()

        asyncio.run(consume_one_event())
        self.assertEqual(closed, [True])

    def test_concurrent_requests_keep_their_own_final_state(self):
        model = ScriptedChatModel(route="direct", grades=[], responses=["Shared response"])

        async def collect_pair():
            return await asyncio.gather(
                _collect_stream_async("First question?"),
                _collect_stream_async("Second question?"),
            )

        with patch.object(workflow, "llm", return_value=model):
            results = asyncio.run(collect_pair())

        answers = {
            events[-1]["data"]["rewritten_query"]: "".join(
                event["data"]["text"] for event in events if event["event"] == "token"
            )
            for events in results
        }
        self.assertEqual(answers, {
            "First question?": "Shared response",
            "Second question?": "Shared response",
        })


class StreamingEndpointTests(unittest.TestCase):
    def test_sse_endpoint_audits_completed_request(self):
        async def events(_):
            yield {"event": "token", "data": {"text": "Hello"}}
            yield {
                "event": "done",
                "data": {"source_used": "direct", "trace": ["done"], "citations": [], "rewritten_query": "Hi"},
            }

        async def run():
            request = Request(
                {"type": "http", "method": "POST", "path": "/api/chat/stream", "headers": []},
                receive=lambda: None,
            )
            request.is_disconnected = lambda: asyncio.sleep(0, result=False)
            with patch.object(routes, "ask_stream", events), patch.object(routes, "write_audit") as audit:
                response = await routes.chat_stream(routes.ChatRequest(question="Hi"), request)
                body = "".join([chunk async for chunk in response.body_iterator])
            return body, audit

        body, audit = asyncio.run(run())
        self.assertIn('event: token\ndata: {"text": "Hello"}\n\n', body)
        self.assertIn('event: done\ndata: {"source_used": "direct"', body)
        audit.assert_called_once_with("Hi", "direct", ["done"])

    def test_stream_errors_are_safe_and_not_audited(self):
        async def failed_events(_):
            yield {"event": "token", "data": {"text": "Partial answer"}}
            raise RuntimeError("provider secret detail")

        async def run():
            request = Request(
                {"type": "http", "method": "POST", "path": "/api/chat/stream", "headers": []},
                receive=lambda: None,
            )
            request.is_disconnected = lambda: asyncio.sleep(0, result=False)
            with patch.object(routes, "ask_stream", failed_events), patch.object(routes, "write_audit") as audit:
                with self.assertLogs("app.api.routes", level="ERROR"):
                    response = await routes.chat_stream(routes.ChatRequest(question="Hi"), request)
                    body = "".join([chunk async for chunk in response.body_iterator])
            return body, audit

        body, audit = asyncio.run(run())
        self.assertIn("event: error", body)
        self.assertIn("Partial answer", body)
        self.assertIn("Something went wrong while generating the answer.", body)
        self.assertNotIn("provider secret detail", body)
        self.assertNotIn("event: done", body)
        audit.assert_not_called()

    def test_cancelled_stream_is_not_audited(self):
        async def unfinished_events(_):
            yield {"event": "token", "data": {"text": "Partial"}}
            await asyncio.Event().wait()

        async def run():
            request = Request(
                {"type": "http", "method": "POST", "path": "/api/chat/stream", "headers": []},
                receive=lambda: None,
            )
            request.is_disconnected = lambda: asyncio.sleep(0, result=False)
            with patch.object(routes, "ask_stream", unfinished_events), patch.object(routes, "write_audit") as audit:
                response = await routes.chat_stream(routes.ChatRequest(question="Hi"), request)
                stream = response.body_iterator
                self.assertIn("Partial", await anext(stream))
                await stream.aclose()
            return audit

        audit = asyncio.run(run())
        audit.assert_not_called()

    def test_existing_non_streaming_endpoint_is_unchanged(self):
        result = {
            "answer": "Hello",
            "source_used": "direct",
            "trace": ["direct"],
            "citations": [],
            "current_query": "Hi",
        }
        with patch.object(routes, "ask", return_value=result), patch.object(routes, "write_audit"):
            response = routes.chat(routes.ChatRequest(question="Hi"))

        self.assertEqual(response["answer"], "Hello")
        self.assertEqual(response["source_used"], "direct")
        self.assertEqual(response["rewritten_query"], "Hi")


if __name__ == "__main__":
    unittest.main()
