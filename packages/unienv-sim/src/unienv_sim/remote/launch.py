"""Host selection and ownership. UniEnv owns the network connection and framing."""
from __future__ import annotations

import logging
import os
import signal
import socket
import subprocess
import sys
import time
from dataclasses import dataclass
from math import isfinite
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event, Thread
from typing import Mapping
from uuid import uuid4

from ..assets._cache import root as cache_root
from ..errors import UnienvSimError
from ..plugins._config import load_config


@dataclass(frozen=True)
class HostConfig:
    """Select exactly one host. An empty config launches the current interpreter."""

    address: str | None = None
    # Temporary compatibility with callers migrating to interpreter=. Never launches an env manager.
    env: str | None = None
    interpreter: str | None = None
    docker: str | bool | None = None
    mounts: tuple[str, ...] = ()
    docker_args: tuple[str, ...] = ()
    startup_timeout: float = 90.
    call_timeout: float | None = 120.
    send_timeout: float = 15.
    gpus: str | None = None

    def __post_init__(self):
        if sum(x is not None for x in (self.address, self.env, self.interpreter, self.docker)) > 1:
            raise ValueError("Select only one of address, env, interpreter or docker")
        if self.docker is False:
            raise ValueError("Use docker=True for the image declared in Hosting")
        timeouts = (self.startup_timeout, self.send_timeout, self.call_timeout if self.call_timeout is not None else 1.)
        if any(t is None or not isfinite(t) or t <= 0 for t in timeouts):
            raise ValueError("Host timeouts must be positive")
        if not self.docker and (self.mounts or self.docker_args or self.gpus is not None):
            raise ValueError("mounts, docker_args and gpus are only for Docker hosts")


def _env_interpreter(name):
    """Locate the Python executable for legacy env-name callers without activation."""
    roots = [Path(location).expanduser() for location in os.environ.get("CONDA_ENVS_PATH", "").split(os.pathsep)
             if location]
    for variable in ("MAMBA_ROOT_PREFIX", "CONDA_ROOT"):
        if location := os.environ.get(variable):
            roots.append(Path(location).expanduser() / "envs")
    prefix = Path(sys.prefix)
    roots.append(prefix.parent if prefix.parent.name == "envs" else prefix / "envs")
    python = Path("python.exe") if os.name == "nt" else Path("bin/python")
    for root in roots:
        executable = root / name / python
        if executable.is_file():
            return str(executable.absolute())
    raise ValueError(f"No Python executable found for host env {name!r}; specify HostConfig(interpreter=...)")


def by_backend(name, config, *, configured=None):
    if config is None:
        if configured is None:
            configured = load_config().get("hosting", {})
        config = configured.get(name)
    if isinstance(config, str):
        config = HostConfig(address=config)
    if isinstance(config, Mapping):
        config = HostConfig(**config)
    if config is not None and not isinstance(config, HostConfig):
        raise TypeError(f"{name}: expected HostConfig, an endpoint URL, or a hosting table")
    return config


def _bound_websocket_send(transport):
    # UniEnv's stream transport already supports send_timeout, but its WebSocket
    # transport does not. Close only this client's socket on a stuck send.
    send = transport.send

    def bounded(parts, size):
        finished = Event()
        failures = []

        def worker():
            try:
                send(parts, size)
            except BaseException as exc:
                failures.append(exc)
            finally:
                finished.set()

        Thread(target=worker, name="unienv-sim-websocket-send", daemon=True).start()
        if not finished.wait(transport.send_timeout):
            try:
                transport.connection.socket.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass
            raise TimeoutError(f"Simulator WebSocket send exceeded {transport.send_timeout} s")
        if failures:
            raise failures[0]

    transport.send = bounded


class HostCallUncertain(UnienvSimError, ConnectionError):
    """The host lost the transport/acknowledgement; the operation may have committed."""


class Session:
    def __init__(self, spec, config, *, kill_on_owner_exit=False, disposable_asset_audit=False):
        from unienv_interface.remote import RemoteClient
        from unienv_interface.remote.transport import WebSocketTransport, connect

        self.client = self.process = self.directory = self.log = self.cid = None
        self.config = config
        self._kill_on_owner_exit = kill_on_owner_exit
        self._disposable_asset_audit = disposable_asset_audit
        if disposable_asset_audit and (config.address or config.docker or not kill_on_owner_exit or spec.name != "isaaclab"):
            raise ValueError("RepX requires an owned disposable Kit host")
        self.failure = None
        self.container = None
        try:
            self.address = config.address or self._launch(spec)
            transport = connect(self.address, timeout=config.startup_timeout)
            transport.send_timeout = min(config.startup_timeout, config.send_timeout)
            if isinstance(transport, WebSocketTransport):
                _bound_websocket_send(transport)
            try:
                self.client = RemoteClient(transport, timeout=config.startup_timeout)
            except BaseException:
                transport.close()
                raise
            self.proxy = self.client.transformation(spec.name)
        except BaseException:
            self.close()
            raise

    def _launch(self, spec):
        cfg = self.config
        self.directory = TemporaryDirectory(prefix="unienv-host-", dir="/tmp" if os.name == "posix" else None)
        run = Path(self.directory.name)
        ready = run / "ready"
        # A private UDS avoids both port allocation races and exposing the RPC on the network.
        address = f"unix://{run / 'rpc'}" if os.name == "posix" else "tcp://127.0.0.1:0"
        args = ["-u", "-m", "unienv_sim", "host", spec.name, "--address", address,
                "--ready-file", str(ready), "--parent-stdin"]
        if self._disposable_asset_audit:
            args.insert(-1, "--disposable-asset-audit")
        if cfg.docker:
            image = spec.hosting.docker if cfg.docker is True else cfg.docker
            if not image:
                raise ValueError(f"{spec.name!r} has no default Docker image; specify one in HostConfig")
            root = cache_root().resolve()
            root.mkdir(parents=True, exist_ok=True)
            self.cid = run / "cid"
            self.container = f"unienv-sim-{uuid4().hex}"
            if any(arg == "--name" or arg.startswith("--name=") for arg in cfg.docker_args):
                raise ValueError("Docker host names are reserved for owned-container cleanup")
            cmd = ["docker", "run", "--rm", "-i", "--name", self.container, "--cidfile", str(self.cid),
                   "--user", f"{os.getuid()}:{os.getgid()}", "-v", f"{run}:{run}",
                   "-v", f"{root}:{root}:ro", "-e", f"XDG_CACHE_HOME={run}/cache"]
            for path in cfg.mounts:
                p = Path(path).resolve(strict=True)
                cmd.extend(("-v", f"{p}:{p}:ro"))
            if "CUDA_VISIBLE_DEVICES" in os.environ:
                cmd.extend(("-e", "CUDA_VISIBLE_DEVICES"))
            if cfg.gpus is not None:
                cmd += ["--gpus", cfg.gpus]
                if spec.name == "blender":
                    cmd += ["-e", "NVIDIA_DRIVER_CAPABILITIES=compute,utility,graphics"]
            cmd += [*cfg.docker_args, "--entrypoint", "python", image, *args]
        else:
            interpreter = cfg.interpreter or (_env_interpreter(cfg.env) if cfg.env else sys.executable)
            cmd = [interpreter, *args]
        if not cfg.docker and self._kill_on_owner_exit:
            cmd[-1] = "--kill-on-parent-stdin"
            if sys.platform == "linux":
                cmd = [sys.executable, "-m", "unienv_sim._owned_process", str(os.getpid()), *cmd]
        self.log = (run / "host.log").open("w+b")
        self.process = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=self.log, stderr=self.log,
                                        start_new_session=os.name == "posix")
        deadline = time.monotonic() + cfg.startup_timeout
        while not ready.exists():
            if self.process.poll() is not None or time.monotonic() >= deadline:
                self.log.seek(max(0, self.log.seek(0, os.SEEK_END) - 32_768))
                detail = self.log.read().decode(errors="replace")
                raise RuntimeError(f"{spec.name} host did not start (exit={self.process.poll()}).\n{detail}")
            time.sleep(.025)
        return ready.read_text().strip()

    def steady_state(self):
        self.client.timeout = self.config.call_timeout
        self.client.transport.send_timeout = self.config.send_timeout

    def check(self):
        if self.failure is not None:
            raise HostCallUncertain(self.failure)
        if self.client is None:
            raise ConnectionError("This simulator host is closed")

    def call(self, op, *args, **kwargs):
        self.check()
        try:
            return self.proxy.transform(None, (op, args, kwargs))
        except (ConnectionError, TimeoutError) as exc:
            self.failure = (f"Simulator host lost acknowledgement for {op!r}: {exc}. "
                            "The operation may have committed. This lease is unusable; do not retry it. "
                            "Close or restart from an explicit checkpoint.")
            if self.log is not None:
                self.log.seek(max(0, self.log.seek(0, os.SEEK_END) - 32_768))
                self.failure += f"\nHost log:\n{self.log.read().decode(errors='replace')}"
            self.client.close()
            self.client = None
            raise HostCallUncertain(self.failure) from exc

    def _remove_container(self):
        try:
            result = subprocess.run(["docker", "rm", "-f", self.container], timeout=5, capture_output=True)
            if result.returncode and b"No such container" not in result.stderr:
                logging.getLogger(__name__).warning("Could not remove simulator container %s: %r",
                                                    self.container, result.stderr)
        except (OSError, subprocess.SubprocessError):
            logging.getLogger(__name__).exception("Could not remove simulator container %s", self.container)

    def close(self):
        if self.client is not None:
            self.client.close()  # release factory lease, also on an attaching client
            self.client = None
        proc, self.process = self.process, None
        if proc is not None:
            if proc.stdin is not None:
                proc.stdin.close()  # parent death also closes this pipe
            try:
                proc.wait(timeout=3)
            except subprocess.TimeoutExpired:
                if self.container is not None:
                    self._remove_container()
                for sig in (signal.SIGTERM, getattr(signal, "SIGKILL", signal.SIGTERM)):
                    if proc.poll() is not None:
                        break
                    try:
                        if os.name == "posix":
                            os.killpg(proc.pid, sig)
                        elif sig == signal.SIGTERM:
                            proc.terminate()
                        else:
                            proc.kill()
                        proc.wait(timeout=2)
                    except (ProcessLookupError, subprocess.TimeoutExpired):
                        pass
                if proc.poll() is None:
                    # An uninterruptible native call can outlive even SIGKILL.
                    # Reap eventually without hanging the caller indefinitely.
                    Thread(target=proc.wait, daemon=True, name="unienv-host-reaper").start()
            # Also cover a CLI that died before EOF or before writing a cidfile.
            if self.container is not None:
                self._remove_container()
        if self.log is not None:
            self.log.close()
            self.log = None
        if self.directory is not None:
            self.directory.cleanup()
            self.directory = None
