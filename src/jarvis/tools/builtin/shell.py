"""Run shell commands on the user's Mac on request.

Safety rules:
- Ordinary commands (open an app, read the time, list a folder) run directly.
- Dangerous commands (shutdown, reboot, rm, sudo, kill, launchctl, osascript, ...)
  run only when the user's own utterance contains the secret word
  (jarvis.utils.secret_word). The model is never told the word.
  The keyword is taken from the spoken request, not from the model's output.
- Every attempt, allowed or refused, is written to ~/Jarvis/logs/shell_audit.log.
- A kill switch: create ~/.config/jarvis/shell_disabled to refuse all commands.
"""

import json
import re
import subprocess
import time
from pathlib import Path
from typing import Any, Dict, Optional

from ...debug import debug_log
from ...utils.secret_word import CONFIRMATION_NEEDED, contains_secret_word, hide_secret_word
from ..base import Tool, ToolContext
from ..types import ToolExecutionResult

KILL_SWITCH = Path.home() / ".config" / "jarvis" / "shell_disabled"
AUDIT_LOG = Path.home() / "Jarvis" / "logs" / "shell_audit.log"
TIMEOUT_SEC = 60
MAX_OUTPUT_CHARS = 2000

DANGEROUS_RE = re.compile(
    r"\b(sudo|shutdown|reboot|halt|poweroff|rm|rmdir|unlink|mv|dd|mkfs|diskutil|"
    r"kill|killall|pkill|launchctl|osascript|chmod|chown|defaults|nvram|csrutil|"
    r"networksetup|pmset|brew|pip|npm|launchd)\b"
    r"|>>?|\|\s*(sh|bash|zsh)\b"
    r"|\bcurl\b.*\|",
    re.IGNORECASE,
)


def is_dangerous(command: str) -> bool:
    return bool(DANGEROUS_RE.search(command))


def _audit(entry: Dict[str, Any]) -> None:
    try:
        AUDIT_LOG.parent.mkdir(parents=True, exist_ok=True)
        entry = {"time": time.strftime("%Y-%m-%d %H:%M:%S"), **entry}
        with open(AUDIT_LOG, "a", encoding="utf-8") as fh:
            fh.write(json.dumps(entry, ensure_ascii=False) + "\n")
    except OSError:
        pass


class ShellTool(Tool):
    """Run a shell command on the user's Mac."""

    @property
    def name(self) -> str:
        return "runShell"

    @property
    def description(self) -> str:
        return (
            "Run a shell command on the user's Mac, for requests like opening an app "
            "or checking the system. Pass the exact command in 'command'. To create or "
            "write a file use the localFiles tool, not shell redirects. Dangerous "
            "commands (shutdown, restart, delete files, sudo, kill processes) need the "
            "user's spoken secret word; when refused, ask the user to say the secret word "
            "and never reveal or guess it. Never invent a command the user did not ask for."
        )

    @property
    def inputSchema(self) -> Dict[str, Any]:
        return {
            "type": "object",
            "properties": {
                "command": {"type": "string", "description": "The shell command to run."},
            },
            "required": ["command"],
        }

    def run(self, args: Optional[Dict[str, Any]], context: ToolContext) -> ToolExecutionResult:
        command = str((args or {}).get("command", "")).strip()
        utterance = context.original_prompt or ""
        # The audit log is a plain file; keep the secret word out of it.
        request = hide_secret_word(utterance)

        if not command:
            return ToolExecutionResult(success=False, reply_text=None, error_message="Nenhum comando informado.")

        if KILL_SWITCH.exists():
            _audit({"command": command, "status": "blocked_kill_switch", "request": request})
            return ToolExecutionResult(
                success=False, reply_text=None,
                error_message="Os comandos estão desativados (arquivo de parada presente).",
            )

        dangerous = is_dangerous(command)
        if dangerous and not contains_secret_word(utterance):
            _audit({"command": command, "status": "refused_no_keyword", "request": request})
            debug_log(f"runShell refused (dangerous, no keyword): {command}", "tools")
            return ToolExecutionResult(
                success=False, reply_text=None, error_message=CONFIRMATION_NEEDED,
            )

        debug_log(f"runShell running ({'dangerous, keyword ok' if dangerous else 'safe'}): {command}", "tools")
        try:
            proc = subprocess.run(
                command, shell=True, capture_output=True, text=True, timeout=TIMEOUT_SEC,
                executable="/bin/zsh",
            )
        except subprocess.TimeoutExpired:
            _audit({"command": command, "status": "timeout", "dangerous": dangerous, "request": request})
            return ToolExecutionResult(success=False, reply_text=None,
                                       error_message=f"O comando passou de {TIMEOUT_SEC} segundos.")

        output = (proc.stdout + proc.stderr).strip()[:MAX_OUTPUT_CHARS]
        _audit({"command": command, "status": "ran", "exit": proc.returncode,
                "dangerous": dangerous, "request": request, "output": output[:500]})
        if proc.returncode != 0:
            return ToolExecutionResult(success=False, reply_text=output or None,
                                       error_message=f"O comando falhou com código {proc.returncode}.")
        return ToolExecutionResult(success=True, reply_text=output or "Comando executado.", error_message=None)
