"""CPU MuJoCo physics eligibility checks, without importing the simulator."""
from unienv_sim.world._speed_limits import UnsupportedPhysicalSpeed


physics_speed = UnsupportedPhysicalSpeed("mujoco")
validate_scene = physics_speed.validate_scene
validate_build = physics_speed.validate_build
