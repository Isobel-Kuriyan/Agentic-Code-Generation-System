import json 
from memory import get_task_history

def pretty_json(value: str)->str:
    try:
        return json.dumps(json.loads(value),indent=2)
    except Exception:
        return value
    
if __name__=="__main__":
    task_id = int(input("Task ID: "))

    history =get_task_history(task_id)
    task=history["task"]
    attempts=history["attempts"]
    tool_calls=history["tool_calls"]

    if task is None:
        print("Task not found.")
        raise SystemExit
    
    print("\n=== TASK ===")
    print(f"ID: {task['id']}")
    print (f"Prompt: {task['user_prompt']}")
    print(f"Status: {task['status']}")
    print(f"Final answer:{task['final_answer']}")

    print("\n=== ATTEMPTS ===")
    for attempt in attempts:
        print(f"\nAttempt {attempt['step_number']}")
        print(f"Model output:{attempt['model_output_text']}")

        related_tool_calls=[
            tool_call for tool_call in tool_calls
            if tool_call["attempt_id"]== attempt["id"]
        ]

        for tool_call in related_tool_calls:
            print(f"\nTool: {tool_call['tool_name']}")
            print("Arguments:")
            print(pretty_json(tool_call["arguments_json"]))
            print("Result:")
            print(pretty_json(tool_call["result_json"]))
