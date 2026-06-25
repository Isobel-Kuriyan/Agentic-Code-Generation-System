import json 
import sqlite3
from pathlib import Path
from typing import Any

DB_PATH=Path("agent_memory.db").resolve()

def get_connection()->sqlite3.Connection:
    conn=sqlite3.connect(DB_PATH)
    conn.row_factory=sqlite3.Row
    return conn

def init_db()-> None:
    conn=get_connection()
    cursor=conn.cursor()
    cursor.execute(
        """
        CREATE TABLE IF NOT EXISTS tasks(
            id  INTEGER PRIMARY KEY AUTOINCREMENT,
            user_prompt TEXT NOT NULL,
            status TEXT NOT NULL DEFAULT 'running',
            final_answer TEXT,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
        """
    )

    cursor.execute(
        """
        CREATE TABLE IF NOT EXISTS attempts (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            task_id INTEGER NOT NULL,
            step_number INTEGER NOT NULL,
            model_output_text TEXT,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY(task_id) REFERENCES tasks(id)
        )
        """
    )

    cursor.execute(
        """
        CREATE TABLE IF NOT EXISTS tool_calls(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            task_id INTEGER NOT NULL,
            attempt_id INTEGER NOT NULL, 
            tool_name TEXT NOT NULL,
            arguments_json TEXT NOT NULL,
            result_json TEXT NOT NULL,
            ok INTEGER NOT NULL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (task_id) REFERENCES tasks(id),
            FOREIGN KEY (attempt_id) REFERENCES attemps(id)
        )
        """
    )

    conn.commit()
    conn.close()

def create_task(user_prompt: str)->int:
    conn=get_connection()
    cursor=conn.cursor()

    cursor.execute(
        """
        INSERT INTO tasks (user_prompt, status)
        VALUES(?,?)
        """,
        (user_prompt,"running"),
    )

    task_id=cursor.lastrowid

    conn.commit()
    conn.close()

    return int(task_id)

def update_task_status(
        task_id: int, 
        status: str,
        final_answer: str | None=None,
)-> None:
    conn =get_connection()
    cursor=conn.cursor()

    cursor.execute(
        """
        UPDATE tasks
        SET status = ?,
            final_answer = ?,
            updated_at = CURRENT_TIMESTAMP
        WHERE id =?
        """,
        (status,final_answer,task_id),
    )

    conn.commit()
    conn.close()

def create_attempt(
        task_id : int,
        step_number: int,
        model_output_text: str,
)-> int:
    conn=get_connection()
    cursor= conn.cursor()

    cursor.execute(
        """
        INSERT INTO attempts (task_id, step_number, model_output_text)
        VALUES(?,?,?)
        """,
        (task_id, step_number, model_output_text),
    )

    attempt_id=cursor.lastrowid

    conn.commit()
    conn.close()

    return int(attempt_id)


def log_tool_call(
    task_id: int,
    attempt_id: int,
    tool_name: str,
    arguments: dict[str, Any],
    result: dict[str,Any],
)-> None:
    conn=get_connection()
    cursor=conn.cursor()

    ok=1 if result.get("ok") is True else 0

    cursor.execute(
        """
        INSERT INTO tool_calls(
            task_id,
            attempt_id,
            tool_name,
            arguments_json,
            result_json,
            ok
        )
        VALUES(?,?,?,?,?,?)
        """,
        (
            task_id,
            attempt_id,
            tool_name,
            json.dumps(arguments),
            json.dumps(result),
            ok,
        ),

    )

    conn.commit()
    conn.close()

def get_task_history(task_id: int)-> dict[str,Any]:
    conn=get_connection()
    cursor=conn.cursor()

    task=cursor.execute(
        """
        SELECT* 
        FROM tasks
        WHERE id=?
        """,
        (task_id,),
    ).fetchone()

    attempts=cursor.execute(
        """
        SELECT *
        FROM attempts
        WHERE task_id=?
        ORDER BY step_number ASC
        """,
        (task_id,),
    ).fetchall()

    tool_calls=cursor.execute(
        """
        SELECT * 
        FROM tool_calls
        WHERE task_id =?
        ORDER BY id ASC
        """,
        (task_id,),
    ).fetchall()

    conn.close()

    return {
        "task": dict(task) if task else None,
        "attempts": [dict(row) for row in attempts],
        "tool_calls": [dict(row) for row in tool_calls],
    }