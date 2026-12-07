"""Native proprioception without constructing a whole-scene state dictionary."""

from unienv_sim.nodes import JointStateNode, LinkPoseNode
from unienv_sim.state import fields as f
from unienv_sim.state.kinematics import compose_pose, relative_pose


class JointState(JointStateNode):
    def get_observation(self):
        return {name: self.world._read_entity(self.entity, field)[:, self._ids[name]]
                for name, field in self._fields.items()}


class LinkPose(LinkPoseNode):
    def get_observation(self):
        world = self.world
        if self.entity in world.split_slots:
            pose = world._read_entity(self.entity, f.ROOT_POSE)[:, None, :]
        else:
            pose = world._read_entity(self.entity, f.BODY_POSE)
        pose = compose_pose(pose[:, self._ids], self._local, self.backend)
        if self.frame == "base":
            pose = relative_pose(world._read_entity(self.entity, f.ROOT_POSE)[:, None], pose, self.backend)
        return {"position": pose[..., :3], "orientation": pose[..., 3:]}
