"""Shared collection backend selection; each B7 runtime runs in its own process."""

import json
import os
from pathlib import Path

import pytest
from unienv_sim_collection.testing import B7


def pytest_addoption(parser):
    parser.addoption("--collection-backend", default="mujoco", choices=B7)
    parser.addoption("--scene-hdri", help="use a local HDRI in the S1 table render")
    parser.addoption("--scene-renderer", help="override the renderer route for the S1 table render")
    parser.addoption("--scene-frames", help="save S1 render evidence to this directory")
    parser.addoption("--fr3", help="use a local Menagerie franka_fr3/fr3.xml in the P1 tracking test")


@pytest.fixture
def collection_backend(request):
    return request.config.getoption("--collection-backend")


@pytest.fixture
def fr3_parts(tmp_path):
    legacy = os.environ.get("UNIENV_SIM_LEGACY_GENESIS_ROBOTS")
    if not legacy:
        pytest.skip("set UNIENV_SIM_LEGACY_GENESIS_ROBOTS to the legacy checkout's collection assets/robots")
    legacy = Path(legacy).resolve()
    # Stage only new package metadata. Read the unmodified e8d0530 MJCFs and
    # their meshes in place, via links in the test workspace (no publication).
    refs = {}
    for name, directory, model, role, frames in (
        ("fr3", "franka_fr3_arm", "fr3_arm.xml", "arm", {
            "flange": {"link": "fr3_link7", "origin": {"position": [0, 0, .107],
                        "quat": [.9238795325112867, 0, 0, -.3826834323650898]}}}),
        ("franka_hand", "eef", "hand.xml", "eef", {
            "mount": {"link": "hand"}, "tcp": {"link": "hand", "origin": {"position": [0, 0, .1114]}}}),
    ):
        part = tmp_path / directory
        part.mkdir()
        # Copy the tiny XML so the manifest's source does not escape its root.
        (part / model).write_bytes((legacy / directory / model).read_bytes())
        (part / "manifest.json").write_text(json.dumps({"name": name, "sources": {"*": model},
            "interface": {"role": role, "frames": frames}, "package": {"id": f"robots/parts/{role}s/{name}"}}))
        refs[role] = part
    for directory in ("franka_fr3", "franka_emika_panda"):
        (tmp_path / directory).symlink_to(legacy / directory, target_is_directory=True)
    return refs
