"""Compiled named drive admission, shared across the local/host boundary."""
from dataclasses import dataclass

from ..assets.actuators import ActuatorField
from ..errors import unsupported
from ..scene._codec import decode, encode
from ..scene.parity import ParityRules, ParityRule

RULE = 'world.actuator_action.unsupported'
RULES = ParityRules('world.actuator_action', (ParityRule(RULE, 'actuator_action', 'refused', 'reject'),))


@dataclass(frozen=True)
class ActuatorAdmission:
    field: ActuatorField
    implementation: str
    limits: tuple[str, ...] = ()

    def to_dict(self):
        return encode(self)

    @classmethod
    def from_dict(cls, value):
        return decode(value, cls)


def refuse_actuator(world, entity, name, detail):
    raise unsupported(RULES, RULE, f'entity/{entity}/actuator/{name}', detail,
                      consumer=f'{getattr(world, "backend_name", "functional")}:physics', role='physics')
