import numpy as np
import pytest
from unienv_interface.backends import NumpyComputeBackend

from unienv_sim import CameraSpec, Intrinsics, Pose
from unienv_sim.nodes.generic import resolve_names
from unienv_sim.nodes.sensors import native_sensor_prefix, normalized_sensor_pose
from unienv_sim.scene.sample import mask_ids
from unienv_sim.state.arrays import to_numpy
from unienv_sim.state.kinematics import cross, quaternion_product, rotate
from unienv_sim.world.camera_outputs import camera_output_space


def test_pose_math_returns_broadcast_arrays():
    xp = NumpyComputeBackend
    q = np.array([0., 0., 0., 1.])
    v = np.array([[1., 0., 0.], [0., 2., 3.]])
    np.testing.assert_array_equal(cross(v, np.array([0., 0., 1.]), xp), [[0, -1, 0], [2, 0, 0]])
    np.testing.assert_array_equal(rotate(q, v, xp), [[-1, 0, 0], [0, -2, 3]])
    np.testing.assert_array_equal(quaternion_product(q, q[None], xp), [[-1, 0, 0, 0]])


@pytest.mark.parametrize("dtype", [np.float32, np.float64])
@pytest.mark.parametrize("left,right", [((3,), (5, 3)), ((4, 1, 3), (5, 3)), ((4, 5, 3), (4, 1, 3)), ((0, 3), (3,))])
def test_torch_cross_matches_generic_broadcast(dtype, left, right):
    torch = pytest.importorskip("torch")
    from unienv_interface.backends.pytorch import PyTorchComputeBackend

    rng = np.random.default_rng(42)
    a, b = (rng.normal(size=shape).astype(dtype) for shape in (left, right))
    expected = cross(a, b, NumpyComputeBackend)
    actual = cross(torch.from_numpy(a), torch.from_numpy(b), PyTorchComputeBackend)
    # Native cross can fuse a multiply-subtract, unlike the componentwise reference.
    torch.testing.assert_close(actual, torch.from_numpy(expected))


def test_torch_cross_preserves_mixed_dtype_promotion():
    torch = pytest.importorskip("torch")
    from unienv_interface.backends.pytorch import PyTorchComputeBackend

    a = torch.tensor([[1., 2., 3.]], dtype=torch.float32)
    b = torch.tensor([[4., 5., 6.]], dtype=torch.float64)
    result = cross(a, b, PyTorchComputeBackend)
    torch.testing.assert_close(result, torch.tensor([[-3., 6., -3.]], dtype=torch.float64))


def test_backend_selection_and_sensor_helpers():
    assert resolve_names(('a1', 'a2', 'b'), ['a.*', 'a2']) == (0, 1)
    np.testing.assert_array_equal(mask_ids([True, False, True], 3), [0, 2])
    with pytest.raises(ValueError, match='boolean env mask'):
        mask_ids([0, 1], 2)
    pose = Pose((1, 2, 3))
    assert normalized_sensor_pose(pose) == pose
    with pytest.raises(ValueError, match='unit length'):
        normalized_sensor_pose(Pose(quat=(2, 0, 0, 0)))
    assert native_sensor_prefix('a/b') == '_sensor_612f62_'
    np.testing.assert_array_equal(to_numpy(pose), [1, 2, 3, 1, 0, 0, 0])
    camera = CameraSpec('c', (40, 30), Intrinsics(20, 20, 20, 15))
    assert camera_output_space(camera, 'depth', NumpyComputeBackend) == ((30, 40), np.float32)


def test_restitution_math_preserves_float_arrays():
    from unienv_sim.state.restitution import damping_ratio, restitution_coefficient

    coefficient = np.array([.00001, .25, .5, 1.], dtype=np.float32)
    decrement = -np.log(coefficient)
    ratio = damping_ratio(decrement, hypot=np.hypot)
    np.testing.assert_array_equal(ratio, decrement / np.hypot(np.pi, decrement))
    restored = restitution_coefficient(ratio, np.sqrt(1 - ratio**2), exp=np.exp)
    assert restored.dtype == coefficient.dtype
    np.testing.assert_allclose(restored, coefficient, rtol=3e-5)


def test_rotate_accepts_a_native_cross_kernel_without_converting_arrays():
    from unienv_sim.state.kinematics import rotate

    q = np.array([[0., 0., 0., 1.]], dtype=np.float32)
    v = np.array([[1., 2., 3.]], dtype=np.float32)
    turns = []

    def kernel(a, b):
        turns.append((a.shape, b.shape))
        return np.cross(a, b)

    result = rotate(q, v, cross_product=kernel)
    assert turns == [((1, 3), (1, 3)), ((1, 3), (1, 3))]
    assert result.dtype == np.float32
    np.testing.assert_array_equal(result, [[-1., -2., 3.]])


@pytest.mark.parametrize("axis", [(0., 0., 0.), (float("inf"), 0., 0.)])
def test_normalized_joint_axis_rejects_invalid_axis(axis):
    from unienv_sim.assets.ir import Joint
    from unienv_sim.state.kinematics import normalized_joint_axis

    with pytest.raises(ValueError, match="Invalid axis for joint 'slide'"):
        normalized_joint_axis(Joint("slide", "prismatic", "base", "tip", axis=axis))


def test_joint_motion_uses_normalized_axis_and_reference_coordinate():
    from unienv_sim.assets.ir import Joint
    from unienv_sim.state.kinematics import joint_motion, normalized_joint_axis

    joint = Joint("slide", "prismatic", "base", "tip", axis=(0., 3., 0.), default_position=.5)
    np.testing.assert_array_equal(normalized_joint_axis(joint), [0., 1., 0.])
    q = np.array([[.5], [1.]], dtype=np.float32)
    result = joint_motion(joint, q, NumpyComputeBackend, None)
    assert result.dtype == q.dtype
    np.testing.assert_array_equal(result, [[0., 0., 0., 1., 0., 0., 0.], [0., .5, 0., 1., 0., 0., 0.]])


def test_pose_components_only_unpacks_pose_objects():
    from unienv_sim.scene.sample import pose_components

    assert pose_components(Pose((1, 2, 3), (0, 1, 0, 0))) == (1, 2, 3, 0, 1, 0, 0)
    assert pose_components(None) is None
    value = np.zeros(7)
    assert pose_components(value) is value
