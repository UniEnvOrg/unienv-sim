from unienv_sim.nodes import JointStateNode
from unienv_sim.nodes.fusion import FusionPolicy, fusion_policy


def test_fusion_policy_requires_concrete_opt_in_and_can_read_properties():
    class Override(JointStateNode):
        pass

    class Custom:
        interval_fusable = True

        @property
        def reads_state_after_step(self):
            return True

    assert fusion_policy(object.__new__(JointStateNode)) == FusionPolicy(True, True)
    assert fusion_policy(object.__new__(Override)) == FusionPolicy(False, False)
    assert fusion_policy(Custom()) == FusionPolicy(True, True)
