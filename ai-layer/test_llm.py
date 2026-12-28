
from llm import generate_response

user_message = "Hello, how are you today?"

print("Sending message to Claude...")

answer = generate_response(user_message)

print("\nClaude's response:")
print(answer)
