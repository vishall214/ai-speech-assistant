import os
import usage
from anthropic import Anthropic, AsyncAnthropic
from settings import required

options = dict(api_key=required("ANTHROPIC_API_KEY"), timeout=25, max_retries=0)
client = Anthropic(**options)
stream_client = AsyncAnthropic(**options)


def request(text, history=()):
    if not text.strip():
        raise ValueError("Empty user question")
    return dict(
        model=os.getenv("ANTHROPIC_MODEL") or "claude-haiku-5-5",
        max_tokens=int(os.getenv("LLM_MAX_TOKENS","300")),
        system=(
            "You are a conversational voice assistant. Reply in the language of "
            "the latest question unless asked otherwise. Start with a short, "
            "useful sentence. Prefer two concise sentences unless details are "
            "requested. Use natural speech with no lists, tables or markdown."
        ),
        messages=[*history[-max(1,min(10,int(os.getenv("CONVERSATION_HISTORY_LIMIT","10")))):], dict(role="user", content=text.strip())],
    )


def generate_response(user_text, history=()):
    result = client.messages.create(**request(user_text, history))
    return "".join(b.text for b in result.content if b.type == "text").strip()


async def stream_response(text, history):
    usage.last.set(None)
    async with stream_client.messages.stream(**request(text, history)) as stream:
        async for token in stream.text_stream:
            if token:
                yield token
        if hasattr(stream, "get_final_message"):
            usage.record((await stream.get_final_message()).usage)
