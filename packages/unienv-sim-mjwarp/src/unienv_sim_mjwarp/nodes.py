"""Native proprioception without constructing a whole-scene state dictionary."""

from unienv_sim.nodes import JointStateNode, LinkPoseNode
from unienv_sim.state import fields as f


class JointState(JointStateNode):
    def get_observation(self):
        return self.read_joint_observations(lambda field: self.world._read_entity(self.entity, field))


class LinkPose(LinkPoseNode):
    def get_observation(self):
        world = self.world
        if self.entity in world.split_slots:
            pose = world._read_entity(self.entity, f.ROOT_POSE)[:, None, :]
        else:
            pose = world._read_entity(self.entity, f.BODY_POSE)
        return self.observe_link_poses(pose, lambda: world._read_entity(self.entity, f.ROOT_POSE))
