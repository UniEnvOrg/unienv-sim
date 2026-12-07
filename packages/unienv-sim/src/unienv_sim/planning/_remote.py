"""A cuRobo service lease over the same trusted RPC transport as simulator hosts."""
from types import SimpleNamespace
from uuid import uuid4

from .. import __version__
from ..plugins.spec import Hosting
from ..remote.endpoint import Endpoint
from ..remote.launch import Session
from ._curobo import Engine

_WIRE = 1
SPEC = SimpleNamespace(name="curobo", hosting=Hosting(extras=None))


class PlanningEndpoint(Endpoint):
    """Only the planner operations are exposed, not arbitrary solver methods."""

    def dispatch(self, op, args, kw):
        if op == "open":
            if self.obj is not None:
                raise RuntimeError("This lease already owns a cuRobo planner")
            wire, version, document = args
            if wire != _WIRE or version != __version__:
                raise ValueError("cuRobo host and client must use the same planning protocol and UniEnv Sim release")
            self.obj = Engine(document, **kw)
            self.lease = uuid4().hex
            return self.lease
        if self.lease is None or not args or args[0] != self.lease:
            raise RuntimeError("This client does not own the cuRobo planner lease")
        if op == "solve":
            return self.obj.solve(*args[1:], **kw)
        if op == "reset_mpc":
            return self.obj.reset_mpc()
        if op == "close":
            return self._close()
        raise ValueError(f"Unknown cuRobo host operation {op!r}")


class RemoteEngine:
    def __init__(self, config, document, **options):
        self._session = Session(SPEC, config)
        try:
            self._lease = self._session.call("open", _WIRE, __version__, document, **options)
            self._session.client.timeout = config.call_timeout
        except BaseException:
            self._session.close()
            raise

    def solve(self, *args, **kwargs):
        return self._session.call("solve", self._lease, *args, **kwargs)

    def reset_mpc(self):
        return self._session.call("reset_mpc", self._lease)

    def close(self):
        try:
            self._session.call("close", self._lease)
        finally:
            self._session.close()
