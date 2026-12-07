"""JSON subprocess entry point for Vulkan discovery without loading MuJoCo."""

import json

from ._gpu import _vulkan_devices


if __name__ == "__main__":
    print(json.dumps(_vulkan_devices()))
