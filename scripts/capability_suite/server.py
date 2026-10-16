"""The capability runner's ``llama-server`` session and its frozen-profile argv.

**One argv builder, one extension.** :func:`llama_server_command` calls
``external_benchmark_runner.llama_server_command`` -- the same base builder the external benchmark
already uses -- and appends only what that builder does not carry: ``--jinja`` and the load mode
(``-lm <load_mode>``), plus ``--no-cache-prompt`` when, and only when, caching was turned off. It
never passes ``--tools``: that flag enables the server's own built-in agent tools, a different
feature from the request-level ``tools`` array a BFCL item carries (resolution 10). It never passes
``--no-mmap`` either: build 11200 rejects it (resolution 9), and the load mode is ``-lm``.

**The per-model sampling override (R64).** ``sampling`` is a dict keyed by the four names in
:data:`SAMPLING_FLAGS`. When it is not ``None``, the base builder's ``--temp`` value is *replaced in
place* -- never appended a second time, because two ``--temp`` flags would make the recorded argv
ambiguous -- and one flag is appended for each of the other keys the dict names. A task that
carries no override produces the frozen argv untouched, which is what lets Jamba and LFM2.5 be
re-tested with Liquid's corrected sampling as a controlled change rather than a re-roll.

**``settings()`` states what ran.** :attr:`ServerSession.argv` returns the exact command
:meth:`ServerSession.start` hands to ``Popen``, and :meth:`ServerSession.settings` embeds that same
list under ``"argv"`` and the override verbatim under ``"sampling"``, so the recorded settings
cannot drift from the process (§9.3, §9.7). ``server_flags`` are the same seam for whole argv flags
(``--reasoning-format none`` for Jamba and Ministral): appended after the frozen profile, recorded
verbatim under ``"server_flags"``, and **absent** from ``settings()`` -- not ``None`` -- when the
model carries none, so an unflagged model's recorded settings are byte-identical to before.
"""

from __future__ import annotations

import subprocess
from pathlib import Path
from typing import Any

import external_benchmark_runner as external

#: llama.cpp's load mode, the replacement for the never-existed ``--no-mmap`` on build 11200.
DEFAULT_LOAD_MODE = "auto"
JINJA_FLAG = "--jinja"
LOAD_MODE_FLAG = "-lm"

#: The sampling override's vocabulary: the four keys a caller may name, and the flag each becomes.
SAMPLING_FLAGS: dict[str, str] = {
    "temperature": "--temp",
    "top_p": "--top-p",
    "top_k": "--top-k",
    "repetition_penalty": "--repeat-penalty",
}

__all__ = [
    "DEFAULT_LOAD_MODE",
    "JINJA_FLAG",
    "LOAD_MODE_FLAG",
    "SAMPLING_FLAGS",
    "ServerSession",
    "llama_server_command",
]


def llama_server_command(
    model: Path,
    alias: str,
    port: int,
    context: int,
    threads: int,
    *,
    cache_prompt: bool = True,
    load_mode: str = DEFAULT_LOAD_MODE,
    sampling: dict[str, Any] | None = None,
    server_flags: list[str] | tuple[str, ...] | None = None,
) -> list[str]:
    """Return the frozen-profile argv plus the capability runner's own flags.

    The base list is ``external.llama_server_command``'s, extended rather than re-derived. A
    sampling override replaces the frozen ``--temp`` value in place and appends the flags the dict
    names; an unknown key refuses rather than being silently dropped (R43). ``server_flags`` are
    appended verbatim after the frozen profile -- once, never twice.
    """
    command = list(external.llama_server_command(model, alias, port, context, threads))
    if sampling:
        for name, value in sampling.items():
            flag = SAMPLING_FLAGS.get(name)
            if flag is None:
                raise ValueError(f"Unknown sampling key: {name!r}")
            if flag in command:
                command[command.index(flag) + 1] = _flag_value(value)
            else:
                command.extend([flag, _flag_value(value)])
    command.extend([JINJA_FLAG, LOAD_MODE_FLAG, load_mode])
    if not cache_prompt:
        command.append("--no-cache-prompt")
    if server_flags:
        command.extend(server_flags)
    return command


def _flag_value(value: Any) -> str:
    """Render one sampling value as the argv token llama.cpp parses."""
    if isinstance(value, bool):
        raise ValueError("Sampling values must be numbers, not booleans")
    if isinstance(value, (int, float)):
        return str(value)
    raise ValueError(f"Sampling values must be numbers, got {value!r}")


class ServerSession:
    """Own one ``llama-server`` process and restart it after an interrupted request.

    ``start`` opens the log, spawns the process and waits for health; ``stop`` terminates it and
    closes the log; ``restart`` is ``stop`` then ``start``. Nothing is read from the host beyond the
    model file the caller named.
    """

    def __init__(
        self,
        model: Path,
        alias: str,
        port: int,
        context: int,
        threads: int,
        log_path: Path,
        *,
        cache_prompt: bool = True,
        load_mode: str = DEFAULT_LOAD_MODE,
        sampling: dict[str, Any] | None = None,
        server_flags: list[str] | tuple[str, ...] | None = None,
    ):
        self.model = Path(model)
        self.alias = alias
        self.port = port
        self.context = context
        self.threads = threads
        self.log_path = Path(log_path)
        self.cache_prompt = cache_prompt
        self.load_mode = load_mode
        self.sampling = sampling
        self.server_flags = server_flags
        self.process: subprocess.Popen | None = None
        self.handle: Any = None

    @property
    def argv(self) -> list[str]:
        """Return the command that will run (and, once started, the command that did)."""
        return llama_server_command(
            self.model,
            self.alias,
            self.port,
            self.context,
            self.threads,
            cache_prompt=self.cache_prompt,
            load_mode=self.load_mode,
            sampling=self.sampling,
            server_flags=self.server_flags,
        )

    @property
    def base_url(self) -> str:
        return f"http://127.0.0.1:{self.port}"

    @property
    def pid(self) -> int:
        """Return the running server's pid, refusing to invent one before it started."""
        if self.process is None:
            raise RuntimeError("llama-server has not been started")
        return self.process.pid

    def start(self) -> None:
        """Spawn the server, wait for health, and stop it again if it never becomes healthy."""
        self.log_path.parent.mkdir(parents=True, exist_ok=True)
        self.handle = self.log_path.open("a", encoding="utf-8")
        self.process = subprocess.Popen(
            self.argv, stdout=self.handle, stderr=subprocess.STDOUT, text=True
        )
        try:
            external.wait_for_server(self.port, self.process)
        except Exception:
            self.stop()
            raise

    def stop(self) -> None:
        """Terminate the process if it is alive and close the log; safe to call twice."""
        if self.process is not None and self.process.poll() is None:
            self.process.terminate()
            try:
                self.process.wait(timeout=10)
            except subprocess.TimeoutExpired:
                self.process.kill()
                self.process.wait()
        if self.handle is not None:
            self.handle.close()
            self.handle = None
        self.process = None

    def restart(self) -> None:
        """Stop and start, the recovery step for an interrupted request."""
        self.stop()
        self.start()

    def settings(self) -> dict[str, Any]:
        """Return §9.7's settings block: the argv verbatim, the profile, and the overrides."""
        payload = {
            "argv": self.argv,
            "threads": self.threads,
            "context": self.context,
            "ngl": 0,
            "parallel": 1,
            "temperature": 0,
            "seed": 42,
            "reasoning": "off",
            "jinja": True,
            "cache_prompt": self.cache_prompt,
            "load_mode": self.load_mode,
            "host": "127.0.0.1",
            "port": self.port,
            "alias": self.alias,
            "sampling": self.sampling,
        }
        # Only a model that actually carried server flags records a key: a session with none must
        # stay byte-identical to what it was before the seam existed.
        if self.server_flags is not None:
            payload["server_flags"] = self.server_flags
        return payload
