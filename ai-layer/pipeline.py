
from stt import transcribe_audio
from llm import generate_response
from tts import generate_speech


def process_audio(audio_bytes: bytes, mime_type: str) -> dict:
    """
    Complete AI workflow:
    Audio -> STT -> LLM -> TTS -> Audio
    """

    # Step 1: Convert user audio into text
    print("1. Transcribing user audio...")
    user_text = transcribe_audio(audio_bytes, mime_type)

    print("User said:", user_text)

    # Step 2: Generate Claude response
    print("\n2. Generating AI response...")
    assistant_text = generate_response(user_text)

    print("Assistant:", assistant_text)

    # Step 3: Convert response into speech
    print("\n3. Generating speech...")
    assistant_audio = generate_speech(assistant_text)

    print("Speech generated successfully!")

    # Return all results to the caller (backend)
    return {
        "user_text": user_text,
        "assistant_text": assistant_text,
        "audio_bytes": assistant_audio,
        "audio_format": "pcm_s16le",
        "sample_rate": 24000,
        "channels": 1
    }
