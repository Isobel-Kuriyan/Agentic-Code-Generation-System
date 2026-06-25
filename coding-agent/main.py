import os
from dotenv import load_dotenv
from openai import OpenAI

load_dotenv()
# It loads variables from a .env file into your Python 
# program’s environment.

client=OpenAI()
# OpenAI() as the client object that lets your Python program 
# talk to OpenAI’s API.
# OpenAI() creates a client object from the OpenAI Python SDK.

# Note that: load_dotenv() loads variables from your .env file into Python’s environment.
# client = OpenAI()
# automatically looks for an environment variable named:
# OPENAI_API_KEY
# The official OpenAI Python SDK automatically infers api_key 
# from OPENAI_API_KEY if you do not pass it manually. OpenAI also recommends 
# storing the key as OPENAI_API_KEY in your environment instead of hardcoding it in 
# source code.

MODEL=os.getenv("OPENAI_MODEL","gpt-5.5")

CODING_AGENT_PROMPT="""
You are a coding agent.

Your job:
- Understand the user's coding task.
- Think in terms of code execution, test, files and outputs.
- Do not pretend that code hase run unless a tool result confirms it.
- Be concise.
- When tools become available, use them instead of guessing.

For now, tools are not available, explain what code you would write.
"""

# the API we're using here is Response API
def ask_llm(user_message: str)-> str:
    response= client.responses.create(
        model=MODEL,
        input=[
            {
                "role": "developer",
                "content": CODING_AGENT_PROMPT,
            },
            {
                "role": "user",
                "content": user_message,
            },
        ],
    )

    return response.output_text


if __name__== "__main__":
    user_task = input("Task: ")
    answer = ask_llm(user_task)
    print("\nAgent responses:\n")
    print(answer)
