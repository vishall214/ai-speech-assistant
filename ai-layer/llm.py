
import os
from dotenv import load_dotenv
from anthropic import Anthropic

# Load environment variables
load_dotenv()

ANTHROPIC_API_KEY = os.getenv("ANTHROPIC_API_KEY")
ANTHROPIC_MODEL = os.getenv(
    "ANTHROPIC_MODEL",
    "claude-sonnet-5-6"
)

if not ANTHROPIC_API_KEY:
    raise ValueError("ANTHROPIC_API_KEY is missing from .env")

# Connect to Claude
client = Anthropic(api_key=ANTHROPIC_API_KEY)


def generate_response(user_text: str) -> str:
    """
    Generate a conversational response using Claude.
    """

    if not user_text.strip():
        raise ValueError("User text cannot be empty")

    response = client.messages.create(
        model=ANTHROPIC_MODEL,
        max_tokens=300,
        system=(
            "You are a friendly real-time voice conversation assistant. "
            "Give clear, natural and concise spoken responses. "
            "Avoid Markdown, headings, bullet points and tables."
        ),
        messages=[
            {
                "role": "user",
                "content": user_text
            }
        ]
    )

    # Extract generated text
    answer = "".join(
        block.text
        for block in response.content
        if block.type == "text"
    )

    return answer.strip()
