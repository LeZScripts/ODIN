"""Script HTTP responses while exercising the real agent clients."""
import json
import os
from unittest.mock import patch

import httpx


class OfflineProviders:
    def setUp(self):
        super().setUp()
        env = patch.dict(os.environ, GROQ_API_KEY="test", TAVILY_API_KEY="test",
                         GROQ_MODEL="openai/gpt-oss-120b", GROQ_BASE_URL="https://api.groq.com",
                         LANGSMITH_TRACING="false", LANGCHAIN_TRACING_V2="false")
        env.start()
        self.addCleanup(env.stop)
        self.calls = []
        self.answers = []
        self.sources = [dict(title="Docs", url="https://example.org/docs", content="Evidence")]

        def respond(client, request, **kwargs):
            body = json.loads(request.content)
            if request.url.host == "api.tavily.com":
                self.assertEqual(request.headers["authorization"], "Bearer test")
                self.assertEqual(body["query"], "FastAPI and Django")
                return httpx.Response(200, json={"results": self.sources}, request=request)
            self.assertEqual(request.url.host, "api.groq.com")
            self.calls.append(json.loads(body["messages"][-1]["content"]))
            answer = self.answers.pop(0)
            if isinstance(answer, int):
                return httpx.Response(answer, headers={"Retry-After": "4"}, json={"error": {"message": "sensitive"}}, request=request)
            message = {"role": "assistant", "content": None}
            if isinstance(answer, dict):
                name = body["tools"][0]["function"]["name"]
                message["tool_calls"] = [dict(id="call_1", type="function",
                    function=dict(name=name, arguments=json.dumps(answer)))]
            else:
                message["content"] = answer
            result = dict(id="test", object="chat.completion", created=1, model="test",
                          choices=[dict(index=0, message=message,
                                        finish_reason="tool_calls" if isinstance(answer, dict) else "stop")])
            return httpx.Response(200, json=result, request=request)

        transport = patch.object(httpx.Client, "send", respond)
        transport.start()
        self.addCleanup(transport.stop)

