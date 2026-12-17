"""Native proprioception without constructing a whole-scene state dictionary."""

from unienv_sim.nodes import JointStateNode, LinkPoseNode
from unienv_sim.state import fields as f


class JointState(JointStateNode):
    interval_fusable = True
    reads_state_after_step = True

    def get_observation(self):
        if self.world.hosted_physics:
            return super().get_observation()
        return self.read_joint_observations(lambda field: self.world._read_entity(self.entity, field))


class LinkPose(LinkPoseNode):
    interval_fusable = True
    reads_state_after_step = True

    def get_observation(self):
        world = self.world
        if world.hosted_physics:
            return super().get_observation()
        if self.entity in world.split_slots:
            pose = world._read_entity(self.entity, f.ROOT_POSE)[:, None, :]
        else:
            pose = world._read_entity(self.entity, f.BODY_POSE)
        return self.observe_link_poses(pose, lambda: world._read_entity(self.entity, f.ROOT_POSE))
