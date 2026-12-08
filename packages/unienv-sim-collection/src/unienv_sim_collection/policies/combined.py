"""Compose independent batched programs under distinct action keys."""

from unienv_interface.policy import FuncPolicy
from unienv_interface.space import DictSpace


class Combined(FuncPolicy):
    """Children read the same observation/context and write disjoint top-level action keys."""

    def __init__(self, policies):
        self._policies = dict(policies)
        if not self._policies:
            raise ValueError("Combined requires at least one policy")
        head = next(iter(self._policies.values()))
        fields = ("backend", "device", "batch_size", "observation_space", "context_space")
        for attr in fields:
            setattr(self, attr, getattr(head, attr))
        for key, child in self._policies.items():
            if any(getattr(child, attr) is not getattr(head, attr) and
                   getattr(child, attr) != getattr(head, attr) for attr in fields):
                raise ValueError(f"Combined child {key!r} does not share the observation/context spaces and batch")
        self.action_space = DictSpace(self.backend, {k: p.action_space for k, p in self._policies.items()},
                                      device=self.device)
        self._leaves = {}
        for policy in self._policies.values():
            for name, leaf in policy.leaves().items():
                if name in self._leaves and self._leaves[name] != leaf:
                    raise ValueError(f"Conflicting declarations of privileged leaf {name!r}")
                self._leaves[name] = leaf

    def leaves(self):
        return dict(self._leaves)

    def initial(self, context, observation, *, seed=None):
        return {k: p.initial(context, observation, seed=seed) for k, p in self._policies.items()}

    def reset(self, state, context, observation, *, seed=None, mask=None):
        return {k: p.reset(state[k], context, observation, seed=seed, mask=mask) for k, p in self._policies.items()}

    def observe_transition(self, state, action_taken, new_observation, dt):
        return {k: p.observe_transition(state[k], action_taken[k], new_observation, dt)
                for k, p in self._policies.items()}

    def get_action(self, state):
        out = {k: p.get_action(state[k]) for k, p in self._policies.items()}
        return {k: row[0] for k, row in out.items()}, {k: row[1] for k, row in out.items()}

    def _frames(self, state, observation):
        for key, child in self._policies.items():
            yield from child._frames(state[key], observation)

    def status(self, state):
        xp = self.backend
        rows = {k: p.status(state[k]) for k, p in self._policies.items()}
        return dict(phase={k: row["phase"] for k, row in rows.items()},
                    success=xp.all(xp.stack([row["success"] for row in rows.values()]), axis=0),
                    failure=xp.any(xp.stack([row["failure"] for row in rows.values()]), axis=0),
                    timeout=xp.any(xp.stack([row["timeout"] for row in rows.values()]), axis=0))
