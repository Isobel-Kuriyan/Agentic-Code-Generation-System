import json
import os
import subprocess
import sys
import uuid
from pathlib import Path
from typing import Any
import shutil

from dotenv import load_dotenv
from openai import OpenAI

from memory import(
    create_attempt,
    create_task,
    init_db,
    log_tool_call,
    update_task_status,
)


load_dotenv()
client=OpenAI()
MODEL=os.getenv("OPENAI_MODEL", "gpt-5.5")


print("__file__ =", __file__)
print("cwd =", os.getcwd())

WORKSPACE_DIR = Path("workspace").resolve()
print("WORKSPACE_DIR =", WORKSPACE_DIR)

WORKSPACE_DIR.mkdir(parents=True, exist_ok=True)
print("mkdir succeeded")
WORKSPACE_DIR = Path("workspace").resolve()
WORKSPACE_DIR.mkdir(exist_ok=True)


SYSTEM_PROMPT="""
You are a coding agent.

You can use tools to read files, write files, list files, and execute Python code.

Rules:
- Do not claim code works unless execute_python_code confirms it.
- Prefer writing code to files, then executing it.
- If execution fails, inspect the error and fix the code.
- Use small, testable steps.
- When the task is fully solved, stop calling tools and explain the final result clearly.
"""

TOOLS = [
    {
        "type":"function",
        "name":"write_file",
        "description":"Write text content to a file inside the agent workspace.",
        "parameters":{
            "type":"object",
            "properties":{
                "path":{
                    "type": "string",
                    "description":"Relative file path inside the workspace, for example 'solution.py'. "
                },
                "content":{
                    "type":"string",
                    "description": "The full text content to write into the file",
                },
            },
            "required" : ["path","content"],
            "additionalProperties": False,
        },
        "strict":True,
    },

    {
        "type":"function",
        "name":"read_file",
        "description":"Read a text file from inside the agent workspace.",
        "parameters":{
            "type": "object",
            "properties":{
                "path":{
                    "type": "string",
                    "description":"Relative file path inside the workspace.",
                }
            },
            "required":["path"],
            "additionalProperties":False,
        },
        "strict":True,
    },
    {
        "type": "function",
        "name": "list_files",
        "description": "List files currently present inside the agent workspace.",
        "parameters": {
            "type": "object",
            "properties": {},
            "required": [],
            "additionalProperties": False,
        },
        "strict": True,
    },
    {
        "type": "function",
        "name": "execute_python_code",
        "description": (
            "Execute Python code inside the development workspace and return stdout, stderr, "
            "and exit code. This is a development runner, not a secure production sandbox yet."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "code": {
                    "type": "string",
                    "description": "Python code to execute.",
                }
            },
            "required": ["code"],
            "additionalProperties": False,
        },
        "strict": True,
    },
]

def safe_workspace_path(relative_path: str) -> Path:
    """
    Convert a relative workspace path into an absolute path.
    Blocks path traversal like ../../secret.txt.
    """
    path = (WORKSPACE_DIR / relative_path).resolve()

    if not str(path).startswith(str(WORKSPACE_DIR)):
        raise ValueError("Access outside workspace is not allowed.")

    return path



def trim_text(text: str, max_chars: int = 4000) -> str:
    """
    Prevent huge outputs from flooding the LLM context window.
    """
    if len(text) <= max_chars:
        return text

    return text[:max_chars] + "\n... [trimmed]"



def write_file(path: str, content: str)->dict[str,Any]:
    file_path=safe_workspace_path(path)
    file_path.parent.mkdir(parents=True, exist_ok=True)
    file_path.write_text(content, encoding="utf-8")

    return {
        "ok":True,
        "message": f"Wrote {len(content)} characters to {path}",
    }

def read_file(path: str)-> dict[str, Any]:
    file_path=safe_workspace_path(path)

    if not file_path.exists():
        return {
            "ok": False,
            "error": f"File not found: {path}"
        }
    
    content=file_path.read_text(encoding="utf-8")
    return {
        "ok": True,
        "path": path,
        "content_preview":trim_text(content),
        "length":len(content),
    }


def list_files()->dict[str,Any]:
    files=[]
    """
    Start from WORKSPACE_DIR and recursively search everything inside it.
    rglob = recursive glob.
    """
    for path in WORKSPACE_DIR.rglob("*"):
        if path.is_file():
            files.append(str(path.relative_to(WORKSPACE_DIR)))

        return {
            "ok": True,
            "files":files,
        }
    
def execute_python_code(code:str)->dict[str,Any]:
    """
    Execute generated Python code inside a Docker sandbox.

    The code is written to workspace/__agent_script.py.
    Docker runs that script with:
    - no network
    - memory limit
    - CPU limit
    - process limit
    - read-only root filesystem
    - only workspace mounted as writable
    """

    script_path=safe_workspace_path("__agent_script.py")
    script_path.write_text(code, encoding="utf-8")

    container_name=f"agent-run-{uuid.uuid4().hex[:12]}"

    command=[
        "docker",
        "run",
        "--rm",
        "--name",
        container_name,

        #Security / isolation 
        "--network","none",
        "--read-only",
        "--user","1000:1000",
        # Drop Linux capabilities
        "--cap-drop", "ALL",
        # Prevent privilege escalation
        "--security-opt", "no-new-privileges",

        # Resource limits
        "--memory","256m",
        "--cpus","1",
        "--pids-limit","128",

        # Temporary writable directory
        "--tmpfs","/tmp:rw,noexec,nosuid,size=64m",

        #Mout only the workspace
        "--mount",f"type=bind,src={WORKSPACE_DIR},dst=/workspace",

        # Working directory inside container
        "-w","/workspace",
        # Prevent Python from trying to write __pycache__
        "-e", "PYTHONDONTWRITEBYTECODE=1",
        #Docker image
        "coding-agent-sandbox:latest",

        #Command insdie container
        "python",
        "-B",
        "/workspace/__agent_script.py"
    ]

    try:
        completed=subprocess.run(
            command,
            capture_output=True,
            text=True,
            timeout=10,
        )

        return{
            "ok": completed.returncode==0,
            "returncode": completed.returncode,
            "stdout": trim_text(completed.stdout),
            "stderr":trim_text(completed.stderr),
            "sandbox":"docker",
        }
    except subprocess.TimeoutExpired:
        #Make sure the container is killed if Python timout happens.
        subprocess.run(
            ["docker","rm","-f",container_name],
            capture_output=True,
            text=True,
        )

        return {
            "ok":False,
            "error": "Execution timed out afer 10 seconds",
            "sandbox": "docker"
        }
    
    except FileNotFoundError:
        return{
            "ok": False,
            "error": "docker is not installled or not available in PATH.",
            "sandbox":"docker",
        }






# def execute_python_code(code: str)-> dict[str, Any]:
#     """
#     Development-only code execution.
#     In part 3, we will replcae this with real Docker sandbox execution.
#     """

#     script_path=WORKSPACE_DIR/ "__agent_script.py"
#     script_path.write_text(code, encoding="utf-8")

#     try:
#         completed= subprocess.run(
#             [sys.executable, str(script_path)],
#             cwd=WORKSPACE_DIR,
#             capture_output=True,
#             text=True,
#             timeout=8,
#         )

#         return{
#             "ok": completed.returncode==0,
#             "returncode": completed.returncode,
#             "stdout": trim_text(completed.stdout),
#             "stderr": trim_text(completed.stderr),
#         }
#     except subprocess.TimeoutExpired:
#         return {
#             "ok":False,
#             "error": "Execution timed out after 8 seconds."
#         }
    

def call_tool(name:str, arguments: dict[str,Any])->dict[str,Any]:
    """
    Route the LLM's chosend tool name to the actual Python function.
    """

    if name=="write_file":
        return write_file(**arguments)
    # **arguments means: Take a dictionary and unpack it into keyword arguments.
    # This is heavily used in agents because LLM tool calls usually come as structured JSON, and **arguments converts that JSON/dict into a real Python function call.

    if name=="read_file":
        return read_file(**arguments)
    
    if name=="list_files":
        return list_files()
    
    if name =="execute_python_code":
        return execute_python_code(**arguments)
    
    return{
        "ok":False,
        "error":f"Unknown tool:{name}"
    }


def run_agent(user_task: str, max_steps: int=5)->str:
    init_db()
    task_id=create_task(user_task)
    print(f"Created task ID:{task_id}")

    input_messages: list[Any]=[
        {
            "role": "developer",
            "content":SYSTEM_PROMPT,
        },
        {
            "role":"user",
            "content": user_task,
        },
    ]

    for step in range(max_steps):
        print(f"\n--- Agent step {step+1} ---")
        response=client.responses.create(
            model=MODEL,
            input=input_messages,
            tools=TOOLS,
            tool_choice="auto",
        )

        #Store the model's visible text output for this attempt.
        #Sometions output_text is empty if the model only called tools.
        model_output_text=response.output_text or ""
        attempt_id=create_attempt(
            task_id=task_id,
            step_number=step+1,
            model_output_text=model_output_text,
        )

        #Preserve model output for the next turn.
        input_messages+=response.output

        # Go through every item in response.output.
        # For each item, check if its type is "function_call".
        # If yes, put that item into the tool_calls list.
        tool_calls=[
            item for item in response.output
            if getattr(item,"type",None)=="function_call"
        ]

        #If not tool calls, the model is done.
        if not tool_calls:
            final_answer= response.output_text
            update_task_status(
                task_id=task_id,
                status="completed",
                final_answer=final_answer,
            )
            return final_answer
        
        for tool_call in tool_calls:
            name=tool_call.name
            arguments=json.loads(tool_call.arguments)

            print(f"Tool chosen: {name}")
            print(f"Arguments:{arguments}")

            result=call_tool(name,arguments)

            print(f"Tool result: {result} ")

            log_tool_call(
                task_id=task_id,
                attempt_id=attempt_id,
                tool_name=name,
                arguments=arguments,
                result=result,
            )

            input_messages.append(
                {
                    "type":"function_call_output",
                    "call_id": tool_call.call_id,
                    "output": json.dumps(result),
                }
            )
    final_answer= "Agent stopped because it reached the maximum number of steps."
    update_task_status(
        task_id=task_id,
        status="max_steps_reached",
        final_answer=final_answer,
    )
    return final_answer

if __name__=="__main__":
    task=input("Task: ")

    final_answer=run_agent(task)

    print("\nFinal answer:\n")
    print(final_answer)