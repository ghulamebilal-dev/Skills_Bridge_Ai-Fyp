"""Execution monitoring: redaction + AiExecution/AiToolExecution records.

Logs/summaries never contain API keys, tokens or full user messages —
only truncated, redacted summaries. Full messages exist solely in
ai_messages, readable only by their owner.
"""
import json
import re
import time

from sqlalchemy.orm import Session

from app.db.models_phase3 import AiExecution, AiToolExecution

_SECRET_RE = re.compile(
    r"(sk-[A-Za-z0-9_\-]{8,}|Bearer\s+\S+|api[_-]?key\s*[:=]\s*\S+|"
    r"password\s*[:=]\s*\S+|eyJ[A-Za-z0-9_\-]+\.[A-Za-z0-9_\-]+\.[A-Za-z0-9_\-]+)",
    re.IGNORECASE)
_EMAIL_RE = re.compile(r"[\w.+-]+@[\w-]+\.[\w.]+")


def redact(text, limit: int = 300) -> str:
    s = text if isinstance(text, str) else json.dumps(text, default=str)
    s = _SECRET_RE.sub("[redacted]", s)
    s = _EMAIL_RE.sub("[email]", s)
    return s[:limit]


def summarize(value, limit: int = 300) -> str:
    """Shape-only summary for tool outputs (keys/counts, not payloads)."""
    if isinstance(value, dict):
        shape = {k: (f"list[{len(v)}]" if isinstance(v, list)
                     else "dict" if isinstance(v, dict) else type(v).__name__)
                 for k, v in value.items()}
        return redact(shape, limit)
    if isinstance(value, list):
        return f"list[{len(value)}]"
    return redact(str(value), limit)


class ExecutionRecorder:
    def __init__(self, db: Session, user_id: str | None, workflow: str = "assistant"):
        self.db = db
        self.started = time.monotonic()
        self.execution = AiExecution(user_id=user_id, workflow=workflow, status="OK")
        db.add(self.execution)
        db.flush()

    def tool(self, name: str, status: str, duration_ms: int,
             args=None, output=None) -> None:
        # Input summaries are shape-only too: free-text args (search query =
        # the user's message) must never land in monitoring logs.
        if isinstance(args, dict):
            safe_args = {k: (f"text[{len(v)}]" if isinstance(v, str)
                             else type(v).__name__) for k, v in args.items()}
            input_summary = redact(safe_args)
        elif args is not None:
            input_summary = summarize(args)
        else:
            input_summary = None
        self.db.add(AiToolExecution(
            execution_id=self.execution.id, tool_name=name, status=status,
            duration_ms=duration_ms,
            input_summary=input_summary,
            output_summary=summarize(output) if output is not None else None))

    def finish(self, *, intent=None, provider=None, model=None, mode=None,
               tools=None, retrieval_refs=None, error=None,
               prompt_tokens=None, completion_tokens=None) -> AiExecution:
        e = self.execution
        e.intent, e.provider, e.model = intent, provider, model
        if mode:
            e.mode = mode
        e.status = "ERROR" if error else "OK"
        e.error = redact(error) if error else None
        e.duration_ms = int((time.monotonic() - self.started) * 1000)
        e.prompt_tokens, e.completion_tokens = prompt_tokens, completion_tokens
        e.tools_json = json.dumps(tools or [])
        e.retrieval_refs_json = json.dumps(retrieval_refs or [])
        self.db.flush()
        return e
