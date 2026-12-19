"""Reviewed public fixtures, as visuals for the room dressing's single link.

Dimensions and mounting datums are from visual vertices at the packages'
reference joint positions, not collision envelopes. All reviewed fronts face
package +X and have +Z up. The fitting transform is common to the whole kit.
"""

from dataclasses import dataclass, fields, replace
from functools import lru_cache
from hashlib import sha256
from math import sqrt
from struct import pack
from typing import ClassVar

from unienv_sim import Asset, Pose
from unienv_sim.assets import Mesh, VisualGeom
from unienv_sim.assets._resources import resolve as resource
from unienv_sim.assets.importers.primitives import compose_pose
from unienv_sim.state.kinematics import link_pose_map
from unienv_sim_assets import resolve
from unienv_sim_assets.resolver import PUBLIC


@dataclass(frozen=True)
class FixtureEntry:
    kind: str
    ref: str
    size: tuple[float, float, float]  # width, depth, height (m)
    back: tuple[float, float, float]  # centre of the back rectangle in package XYZ (m)
    licenses: tuple[str, ...]
    deck_base: tuple[float, float, float] | None = None  # package XYZ at centre of tap foot
    forward: ClassVar[str] = '+X'  # spout direction for faucets
    up: ClassVar[str] = '+Z'

    @property
    def normal(self):
        return self.up if self.deck_base is not None else self.forward

    @property
    def mount(self):
        """Mounting datum in package XYZ; wall fixtures clear the finish by 1 mm."""
        if self.deck_base is not None:
            return self.deck_base
        x, y, z = self.back
        return x - .001, y, z

    @property
    def bounds(self):
        """Visual AABB (lo, hi) relative to the mount, in right / back / up axes."""
        w, d, h = self.size
        x, y, z = self.back
        mx, my, mz = self.mount
        right, rear, up = y - my, mx - x, z - mz
        return ((right - w / 2, rear - d, up - h / 2), (right + w / 2, rear, up + h / 2))


_SIMREADY = ('BSD-3-Clause', 'CC-BY-4.0')
_MOLMO = ('CC-BY-4.0',)
_ABO = ('CC-BY-4.0', 'MIT')


def _entry(kind, package, digest, size, back, licenses, *, deck_base=None):
    return FixtureEntry(kind, f'hf://{PUBLIC}/{package}#sha256:{digest}', size, back, licenses, deck_base)


FIXTURES = (
    _entry('outlet', 'objects/simready/fixture_socket_a01@0.1.1',
           'df510bad84cba6cf3737b7f2131f5b04fbdabbea0ecb1f68a2d3a2b28415efb6',
           (0.089262, 0.01507, 0.089262), (0.0, 0.0, 0.0447215), _SIMREADY),
    _entry('outlet', 'objects/simready/fixture_socket_old_b01@0.1.1',
           '676da47dd27078b5d3e9e55eb34d4b4118e21228b9dc0a6d60e4b38ec6c0e6ea',
           (0.07011, 0.029548, 0.123246), (7.7e-05, 0.0, 0.0627461), _SIMREADY),
    # socket_a04 is a pair of rockers; fixture_switch_a01 also has a centre outlet.
    _entry('switch', 'objects/simready/socket_a04@0.1.2',
           '294bf11ef428ee639b905a66b1948ccfd9646c4e86dc70bd0a571a539f245031',
           (0.106686, 0.009156, 0.065803), (-0.0016199, 4.18e-05, 0.0329039), _SIMREADY),
    _entry('switch', 'objects/simready/fixture_switch_a01@0.1.0',
           'af4c16b2495bae91f9f25d61edfa0dcd25eea04d371e962e0a9145f4c2740fca',
           (0.11957, 0.031762, 0.082586), (-0.0231103, 0.0, 0.0414268), _SIMREADY),
    _entry('switch', 'fixtures/simready/fixture_switch_old_a01@0.1.1',
           '7417b16900daee60a0a88ffa99d94593bd5a21d9fc0b8439d4172b4fb7603502',
           (0.089988, 0.022001, 0.090001), (0.0, 0.0, 0.0450851), _SIMREADY),
    _entry('switch', 'objects/simready/fixture_switch_old_b01@0.1.1',
           '0299c5b1e2c6dd9663985b1387fb0023b55a6a0482e8314cbc51f0edf4a69d38',
           (0.083308, 0.01235, 0.142591), (0.000145, 0.0, 0.0722368), _SIMREADY),
    _entry('wall_cabinet', 'fixtures/molmospaces/cabinet_wall_60@0.1.1',
           '5ea0978d1274119e1b892262e87f38e0385e3e135958134d62400374d926b6b7',
           (0.600001, 0.361, 0.850001), (-0.182, 0.0, 0.425), _MOLMO),
    _entry('wall_cabinet', 'fixtures/simready/fixture_cabinet_top_a01@0.1.1',
           '52950b214e02ac4b1e3f5a0bf8dcaec45eefa979b54471eacea7dd05eb5f0390',
           (0.599998, 0.445664, 0.799097), (-8e-07, 0.2999975, 0.4001786), _SIMREADY),
    _entry('wall_cabinet', 'fixtures/simready/fixture_cabinet_top_a02@0.1.1',
           '774894f28dbe594a1c6d244a9414e38628b92855aeb5f7998a64246696559f3e',
           (0.600026, 0.445661, 0.599579), (-4e-07, 0.3000117, 0.2999398), _SIMREADY),
    _entry('wall_cabinet', 'fixtures/simready/fixture_cabinet_top_a03@0.1.1',
           'c33879d8e9d139325f5742811aa993aba2b17cbffcf915f09ee3963f44a6f6d1',
           (0.599996, 0.445661, 0.799778), (-2e-06, 0.2999952, 0.4001037), _SIMREADY),
    _entry('shelf_decor', 'objects/simready/decor_candle_c01@0.1.1',
           '199fb19935c0104d4923b70f07da1b4597fc66d320f25dde02d9d948f9391f59',
           (0.095568, 0.095597, 0.252893), (-0.0477983, 1e-07, 0.1266818), _SIMREADY),
    _entry('shelf_decor', 'objects/simready/decor_candle_i01@0.1.1',
           'de5f4c4a16e15eadbfa42a6eeeaf81bacffd1b14cb43a22ce7b402b6f250884a',
           (0.059796, 0.059796, 0.194232), (-0.0298978, 0.0, 0.0971175), _SIMREADY),
    _entry('shelf_decor', 'objects/simready/decor_vase_a01@0.1.1',
           'a6e3360de84dfb98caa4e2f9590cb0ddb2d9f04e92e949a7a7e113f634bff835',
           (0.125, 0.125001, 0.25), (-0.0625, 0.0, 0.1250162), _SIMREADY),
    _entry('shelf_decor', 'objects/simready/decor_vase_b01@0.1.1',
           '8c3bb476985ed0b6b0a9d6b814cbc883f34e88ffea68859ec33d057a1b92c69d',
           (0.119068, 0.129283, 0.255538), (-0.0619615, 0.0010558, 0.1278124), _SIMREADY),
    _entry('shelf_decor', 'objects/simready/decor_plant_potted_i01@0.1.0',
           'e99f044f8e494392d830f125ded0864aff5f50eff5319fa14dda385fde2b1bff',
           (0.126837, 0.118506, 0.137322), (-0.0592396, 0.0014801, 0.0686634), _SIMREADY),
    _entry('faucet', 'fixtures/simready/fixture_faucet_stainless_a01@0.1.0',
           'd41d2986a781a01abe07f9bf047efe7fd989877f4ea5aaa299e1657a71635fd5',
           (0.050615, 0.307589, 0.249698), (-0.0253012, 0.0, 0.1248516), _SIMREADY,
           deck_base=(0., 0., .0000026)),
    # The "closed" blind is gathered; "open" is fully drawn down.
    _entry('blinds', 'objects/simready/blinds_window_2m_closed_a01@0.1.1',
           '102bd0f675503d71da6bed639c13ba6aac791503d924ec2358fc5e826ab268ca',
           (1.892338, 0.05689, 0.441628), (-0.0027708, 0.0383179, 0.2209922), _SIMREADY),
    _entry('blinds', 'objects/simready/blinds_window_2m_open_a01@0.1.1',
           '26f426b50ecc2811438d58e4b194c5025d69bee33d4438b2f0d84effed6ea7e0',
           (1.892324, 0.056092, 2.567101), (-0.0277544, -0.0004208, 1.2835983), _SIMREADY),
    # Text-free photographic, graphic and painted designs. All under 40 mm installed.
    _entry('art', 'objects/abo/b073nzftgd@0.1.0',
           'be6556529ccb3d35ce3b49fb7d9f75d4b142740cbe209341fec376b95f50650d',
           (0.611031, 0.028667, 0.611031), (-0.0143333, 0.0, 0.3055153), _ABO),
    _entry('art', 'objects/abo/b073nzpnnl@0.1.0',
           '065ca7edb00268f38f28a1a0e653446886a0b92b4ad64e2fdb6b5244024e3a5d',
           (0.800863, 0.037152, 1.061535), (-0.0185759, 0.0, 0.5307674), _ABO),
    _entry('art', 'objects/abo/b073nztb8j@0.1.0',
           '4991e801adb1ca462bd5fb760d6b72f06e21ef2d788fc9d8cd52acc8c6632a21',
           (0.34925, 0.0381, 0.34925), (-0.01905, 0.0, 0.174625), _ABO),
    _entry('art', 'objects/abo/b073p117fz@0.1.0',
           'c4e4e953ffe73ffb10ef2fb7da2abb8d1daf4121eb93d9974b04e7c6a052178e',
           (0.349917, 0.038075, 0.349968), (-0.019037, 0.0, 0.1749838), _ABO),
    _entry('art', 'objects/abo/b073p13j43@0.1.0',
           '95d1b89f9291b1aab09d2d964b4d3ff22bf1d1b7199100097a96c80845c5ada7',
           (0.609292, 0.038703, 0.405891), (-0.0193513, 0.0, 0.202945), _ABO),
    _entry('art', 'objects/abo/b073p1bjkc@0.1.0',
           'ebc0f8adb9e139317c28dbc18b8e9a6cfe6f2633208d29e88268f6dfe24dd233',
           (0.455906, 0.006781, 0.455931), (-0.0033904, 0.0, 0.2279655), _ABO),
    _entry('art', 'objects/abo/b073p1d981@0.1.0',
           '3515423a00f4f2bcc40aec26678696bfde8b3d8733e85a006dc74de79fa2caf9',
           (0.608402, 0.030072, 0.406016), (-0.0150358, 0.0, 0.2030079), _ABO),
    _entry('art', 'objects/abo/b073p1f2gp@0.1.1',
           '2aaf19924b7530928ba6d647e41b5c9c1bc8b0d7dba46dbb6206a462466a5b33',
           (0.859993, 0.036754, 0.303355), (-0.0183765, 0.0, 0.1516771), _ABO),
    _entry('art', 'objects/abo/b073p1h7fl@0.1.0',
           '2953d24fae125b77693abcdc6e20f8c307bb4fda9f26fbcc997d23a6d9464856',
           (0.913611, 0.038165, 0.913692), (-0.0190822, 0.0, 0.4568457), _ABO),
    _entry('art', 'objects/abo/b073p1h7ms@0.1.0',
           '8d06e419782ce2bbcd580baf73f12e5ed5ccf73dbbc8cff21d1b6cd7ad21cb09',
           (0.756586, 0.028445, 0.761715), (-0.0142221, 0.0, 0.3808572), _ABO),
    _entry('art', 'objects/abo/b073p1hyfv@0.1.1',
           '6f4da33e659835795cd7c89252170079e3a156141571135237ef8fa30cd45cc3',
           (0.606784, 0.033025, 0.405068), (-0.0165125, 0.0, 0.202534), _ABO),
    _entry('art', 'objects/abo/b073p1lm6r@0.1.0',
           '3b9d27ec2e365deabc330ee8e572f72769f6aa61e7f0739cf16f698b0af0833f',
           (0.534329, 0.028399, 0.408677), (-0.0141993, 0.0, 0.2043381), _ABO),
    _entry('art', 'objects/abo/b073p51211@0.1.0',
           '75f864ef079c93be764dbf31a2de1d710fc5bfdab209ea0c67859eac8fb102b0',
           (0.507574, 0.037497, 0.507574), (-0.0187482, 0.0, 0.2537869), _ABO),
    _entry('art', 'objects/abo/b073p5dmvm@0.1.0',
           'f7303279961a552389f811a2a7abc36c319aa389beb196d108459e2132b3f1e4',
           (0.91714, 0.012359, 0.910057), (-0.0061791, 0.0, 0.4550281), _ABO),
    _entry('art', 'objects/abo/b073p5kyfy@0.1.0',
           '76e9d7d5dfc0ce0e8684dd16fad954912eae05944d3a2ed7e09a2b80bcf1bc15',
           (0.738514, 0.019964, 1.01634), (-0.0099816, 0.0, 0.5081698), _ABO),
    _entry('art', 'objects/abo/b073p5kyg3@0.1.0',
           'fc0ef34064de306a4af2d79cd3f5a3ed610814612cf9a1c6b0447be19ef3aa17',
           (0.762, 0.038101, 0.762001), (-0.01905, 0.0, 0.381), _ABO),
    _entry('art', 'objects/abo/b073p5l2tg@0.1.0',
           '1a1c7898d656cc6e7a38d17c9d5ab00799dacab322333809c5e1d3b2892f0c42',
           (0.906397, 0.018481, 0.904002), (-0.0092405, 0.0, 0.452001), _ABO),
    _entry('art', 'objects/abo/b073p5qj14@0.1.0',
           '41696e0385bebfdbf299b67a3e53bfda3420e9d09cb8baadd312e372eaadb3c8',
           (0.911241, 0.012353, 0.910156), (-0.0061762, 0.0, 0.455078), _ABO),
    _entry('art', 'objects/abo/b073p5qj3v@0.1.0',
           'c6402d1954105ac687498befa215afbdada01b9a2354c3de0720f6a743199d84',
           (0.405599, 0.01265, 0.507793), (-0.0063246, 0.0, 0.2538961), _ABO),
    _entry('art', 'objects/abo/b073p5qj5c@0.1.0',
           '456a62f13e7ef5606b6b5ee1deb81aabcbb704c4c4c5f7b709774ef9c70e1534',
           (0.508906, 0.036913, 0.506667), (-0.0184562, 0.0, 0.2533332), _ABO),
    _entry('art', 'objects/abo/b073p5qkl4@0.1.0',
           'e32bb79e588b3b73b270c05f1f56d566aa303f4036f08b5689ef7e2f599fd763',
           (0.458578, 0.012076, 0.607927), (-0.0060377, 0.0, 0.303963), _ABO),
    _entry('art', 'objects/abo/b073p5xjhy@0.1.0',
           '1833356f5862d06401b38b84eb8112a9cbe5585d8f3983cd56756b80360b4c4b',
           (0.305536, 0.037037, 0.304063), (-0.0185185, 0.0, 0.1520311), _ABO),
    _entry('art', 'objects/abo/b073p5y9hb@0.1.0',
           '7cd53f5353608c8e27bf274eeb79f8f6c6be53e893d7efe4abd00294fe8f1a55',
           (0.505404, 0.037441, 0.505404), (-0.0187205, 0.0, 0.2527016), _ABO),
    _entry('art', 'objects/abo/b073p6bg6m@0.1.0',
           '51fc823ab9056d2e0bd7fa734498eb1dcd31b45e523ae7338090a13b4c540728',
           (0.507611, 0.038771, 0.50808), (-0.0193854, 0.0, 0.2540398), _ABO),
    _entry('art', 'objects/abo/b073p6hgtv@0.1.0',
           '317566e980904f466eefd882dcbdd6d8dffdf263bb988e04495950a9c59f913d',
           (0.456243, 0.02802, 0.609369), (-0.0140099, 0.0, 0.3046841), _ABO),
    _entry('art', 'objects/abo/b073p6kmtg@0.1.0',
           '664b31ccc5916c85fa51aefe8fd0cdf8efd3ec41ffabaeb5be72722f8188a195',
           (1.032137, 0.030364, 1.032137), (-0.0151817, 0.0, 0.5160681), _ABO),
    _entry('art', 'objects/abo/b073p6lbbz@0.1.0',
           'bac914301b26bee9eecebab140e5b574b5e162b958a19c252bb165926bb3eaae',
           (0.507669, 0.011919, 0.408131), (-0.0059591, 0.0, 0.2040654), _ABO),
    _entry('art', 'objects/abo/b075hx2jjh@0.1.0',
           '7314fb1687f9268ce9d79d8939bc4d8c77da90d23463029ee7cb922f7d1209e8',
           (0.753141, 0.037636, 0.755441), (-0.0188176, 0.0, 0.3777202), _ABO),
    _entry('art', 'objects/abo/b075ylkb4b@0.1.0',
           'b777ed95661830fa236e701ab401e20e101177f48daae323e8b7cd0c4b6e2ee8',
           (0.3839, 0.011879, 0.384199), (-0.0059392, 0.0, 0.1920993), _ABO),
    _entry('art', 'objects/abo/b075yltf49@0.1.0',
           'bb14f1f2641e64cb43b4e58e0bbc0618129eee3e459cd04adc7d12d5d07e8542',
           (0.380038, 0.022081, 0.380334), (-0.0110404, 0.0, 0.1901668), _ABO),
    _entry('art', 'objects/abo/b075ylymjf@0.1.0',
           '0955a2ce166dd2094a9ff50eb6f7ab120cb25708ced0e95bc003b093a00500d7',
           (0.81248, 0.037977, 0.430771), (-0.0189882, 0.0, 0.215385), _ABO),
    _entry('art', 'objects/abo/b07661vj65@0.1.0',
           'afef3946f598670ce77e74b1e4eecc71dd96b9bc01daa61d2962e7eb12f7c216',
           (0.612547, 0.036162, 0.848028), (-0.0180808, 0.0, 0.424014), _ABO),
    _entry('art', 'objects/abo/b07hsk7b24@0.1.0',
           'd308a6df31bfb84cfaed58f257dfa5dff3a17e819288772953e37ce853f98cdf',
           (0.913343, 0.038167, 0.609363), (-0.0190832, 0.0, 0.3046814), _ABO),
    _entry('art', 'objects/abo/b07hsmqvlp@0.1.0',
           '9dab7fe7f57c23312dc0791d4b92a24bb25b07b465d9487ef7572487f4b86a07',
           (0.746675, 0.035355, 0.746675), (-0.0176774, 0.0, 0.3733371), _ABO),
    _entry('art', 'objects/abo/b07hsmvflg@0.1.0',
           '6b93618bffb7e764aa68067cd2b2c3e228f1f252774325297050ac9e5a383974',
           (0.761256, 0.038167, 1.014819), (-0.0190832, 0.0, 0.5074092), _ABO),
)


def by_kind(kind: str) -> tuple[FixtureEntry, ...]:
    return tuple(entry for entry in FIXTURES if entry.kind == kind)


# Keep the assets' mesh data shared for repeated outlets/cabinets. Resolve the
# pin before this lookup: never reuse a path from another (or evicted) store.
@lru_cache(maxsize=8)
def _mounted(entry, path):
    ir = Asset.load(path).ir
    # -90 degrees about Z: +X -> -Y and +Y -> +X.
    x, y, z = entry.mount
    c = sqrt(.5)
    poses = link_pose_map(ir, root=Pose((-y, x, -z), (c, 0., 0., -c)))
    result = []
    namespace = entry.ref.rsplit(':', 1)[1][:16]
    for link in ir.links:
        for visual in link.visuals:
            # The merged IR has no package-relative base. Absolute local paths
            # keep both exporters and the portable, content-based hash working.
            geometry = visual.geometry
            if isinstance(geometry, Mesh):
                geometry = replace(geometry, path=str(resource(ir, geometry.path)))
            material = visual.material
            if material is not None:
                textures = {f.name: str(resource(ir, value)) for f in fields(material)
                            if f.name.endswith('_texture') and (value := getattr(material, f.name))}
                material = replace(material, name=f'fixture_{namespace}_{material.name}', source=None, **textures)
            origin = compose_pose(poses[link.name], visual.origin)
            result.append(VisualGeom(f'{entry.kind}_{namespace}_{len(result)}', geometry, origin, material))
    return tuple(result)


def fixture_visuals(entry: FixtureEntry, pose: Pose) -> tuple[VisualGeom, ...]:
    """Place at the mount; +X right, -Y into room, +Z up.

    Wall mounts sit at the back centre on the finished surface, with 1 mm
    clearance. Faucets mount at the centre of the tap base on the sink deck.
    For shelf décor, place the back centre half a height above the shelf top.
    This operation is offline; prime the package cache before dressing a room.
    """
    visuals = _mounted(entry, resolve(entry.ref, offline=True).path)
    instance = sha256(pack('!7d', *pose.position, *pose.quat)).hexdigest()[:16]
    return tuple(replace(g, name=f'{g.name}_{instance}', origin=compose_pose(pose, g.origin)) for g in visuals)
