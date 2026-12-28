"""Make the two Wuji Hand 2.2 fabric intakes for one side. No downloads or renderer changes.

See library/robots/parts/eefs/wuji2-fabric.md for inputs and versions. Offline tool only:
no runtime dependency on Blender, trimesh or the SuperDex model.
"""

import argparse
import json
import struct
from hashlib import sha256
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory

import bpy  # noqa: F401  # initializes mathutils.bvhtree
import mujoco as mj
import numpy as np
import trimesh
from mathutils.bvhtree import BVHTree
from PIL import Image
from scipy.ndimage import map_coordinates
from scipy.sparse import csr_matrix
from scipy.spatial import cKDTree

EEF = Path("robots/parts/eefs")
LIBRARY = Path(__file__).resolve().parents[1] / "library"
SKINS = {
    "left": "2e6622aa6ca4ecf4784cd7c091b70080068c0d56208b2d92631f47fc8caa17cf",
    "right": "afd313028c9f077b0ea9ed81df297ab1c6ad0d3b476af9234c156224df4b05a4",
}
BASE = {
    "left": "sha256:967043ec485b723b3fa0245f1112191bba4fce625fa7bbb0ab155d8d80f6a42d",
    "right": "sha256:d71fdf693bd40ccd763cc026a2fcc82c41b89cf48dad772b23f4fc5b03981a99",
}
# Fixed free-space samples for the thumb-saddle cut: half fist, closed fist, opposition.
POSES = np.array(
    [
        [0.5, -0.44, 0.35, 0.35] + [0.7, 0, 0.9, 0.55] * 4,
        [
            1.04,
            -1.08,
            0.58,
            0.6,
            1.43665,
            -0.0814,
            1.78,
            1.1,
            1.39041,
            -0.00757,
            1.78664,
            1.10008,
            1.41292,
            0.0126,
            1.7802,
            1.1,
            1.4361,
            0.08058,
            1.78,
            1.1,
        ],
        [1.27, -0.86, 1.0, 0.86] + [0] * 16,
    ]
)


def model(side, tree):
    name = "wuji2_glove_" + side
    lock = json.loads((LIBRARY / EEF / name / "package.lock.json").read_bytes())
    if lock["digest"] != BASE[side]:
        raise ValueError("Expected padded Wuji Hand 2.2 @ 0.3.0")
    for files in [lock["files"], *(x["files"] for x in lock["external"].values())]:
        for path, digest in files.items():
            if sha256((tree / path).read_bytes()).hexdigest() != digest:
                raise ValueError(f"Unexpected source: {path}")
    m = mj.MjModel.from_xml_path(str(tree / (name + ".xml")))
    d = mj.MjData(m)
    mj.mj_forward(m, d)
    return m, d


def skin_data(side, path):
    # Read ONLY the two pinned, tightly packed GLBs. No external buffers or scene execution.
    b = path.read_bytes()
    if sha256(b).hexdigest() != SKINS[side]:
        raise ValueError("Wrong SuperDex skin, side or revision")
    n = struct.unpack_from("<I", b, 12)[0]
    g = json.loads(b[20 : 20 + n])
    buf = memoryview(b)[28 + n :]

    def view(i):
        v = g["bufferViews"][i]
        o = v.get("byteOffset", 0)
        return buf[o : o + v["byteLength"]]

    def acc(i):
        a = g["accessors"][i]
        return np.frombuffer(
            view(a["bufferView"]), {5126: "<f4", 5121: "u1", 5123: "<u2"}[a["componentType"]]
        ).reshape(a["count"], -1)

    axis = np.eye(4)
    axis[1:3, 1:3] = [[0, -1], [1, 0]]
    v, norm, uv, j, w, f, ibm = map(acc, [0, 1, 2, 6, 7, 8, 10])
    v = v @ axis[:3, :3].T
    norm = norm @ axis[:3, :3].T
    bind = axis @ np.linalg.inv(ibm.reshape(-1, 4, 4).transpose(0, 2, 1).astype(float)) @ axis.T
    names = [
        g["nodes"][i]["name"][8:].replace("_finger", "").replace("_nail", "_distal")
        for i in g["skins"][0]["joints"]
    ]
    # Emissive is black. Alpha is constant opaque.
    maps = {
        key: Image.open(BytesIO(view(i))).convert("RGB") for i, key in enumerate(("normal", "color", "mr"), 10)
    }
    return (v, norm, uv, f.reshape(-1, 3).astype(int)), (names, bind, j, w), maps


def link_frames(m, d, ids):
    frames = np.tile(np.eye(4), (len(ids), 1, 1))
    frames[:, :3, :3] = d.xmat[ids].reshape(-1, 3, 3)
    frames[:, :3, 3] = d.xpos[ids]
    return frames


def weights(m, d, ids, T, names, bind, J, W):
    # Collapse tip sites and fixed nails, sensors and covers to their moving ancestor.
    S = np.zeros((len(J), len(ids)))
    poses = np.empty_like(bind)
    parents = []
    for i, k in enumerate(names):
        if k.endswith(("_tip", "imu_frame")):
            s = d.site(k)
            bid = m.site(k).bodyid[0]
        else:
            s = d.body(k)
            bid = s.id
        while bid not in ids and bid > 0:
            bid = m.body_parentid[bid]
        j = list(ids).index(bid) if bid else 0
        parents.append(j)
        z = (W * (J == i)).sum(axis=1)
        S[:, j] += z
        t = np.eye(4)
        t[:3, 3] = s.xpos
        t[:3, :3] = s.xmat.reshape(3, 3)
        poses[i] = t
        # The vendor IMU and tip sites have different bases. Only the index tip
        # has any influence among those sites (0.00118 total weight).
        if not k.endswith(("_tip", "imu_frame")) and not np.allclose(t, bind[i], atol=5e-6, rtol=0):
            raise ValueError(f"Unexpected bind frame {k}")
    S /= S.sum(1)[:, None]
    frames = []
    for q in POSES:
        d.qpos[:] = q
        mj.mj_forward(m, d)
        frames.append(link_frames(m, d, ids))
    mj.mj_resetData(m, d)
    mj.mj_forward(m, d)
    D = np.array(frames) @ np.linalg.inv(T)
    return S, D, D[:, parents] @ poses @ np.linalg.inv(bind)


def shell_maps(maps, folder):
    # Filter in linear light. Renormalize tangent normals after resizing.
    def down(c):
        t = np.array(c, dtype=np.float32) / 255
        t = np.where(t <= 0.04045, t / 12.92, ((t + 0.055) / 1.055) ** 2.4)
        t = np.array(Image.fromarray(t).resize((1024, 1024), Image.Resampling.LANCZOS)).clip(0, 1)
        return Image.fromarray(
            np.rint(np.where(t <= 0.0031308, t * 12.92, 1.055 * t ** (1 / 2.4) - 0.055) * 255).astype("u1")
        )

    for key, im in maps.items():
        if key == "color":
            x = Image.merge("RGB", list(map(down, im.split())))
        else:
            x = im.resize((1024, 1024), Image.Resampling.LANCZOS)
        if key == "normal":
            t = np.array(x, dtype="f") / 127.5 - 1
            x = Image.fromarray(
                np.rint((t / np.maximum(np.linalg.norm(t, axis=2, keepdims=True), 1e-6) + 1) * 127.5).astype("u1")
            )
        x.save(folder / (key + ".png"))


def swatch(maps, folder):
    # Dorsal patch, axes aligned to the ribs. The median UV differential on the
    # source is 0.2327 x 0.2136 mm/texel. Rib pitch ~1.24 mm; tile = nine ribs.
    size = 512
    w, h = 47.75, 46.25
    x, y = 450, 614
    a = np.deg2rad(68.426)
    c, s = np.cos(a), np.sin(a)
    R = np.array([[c, s], [-s, c]])
    color, normal, mr = [
        np.asarray(maps[k], float)[y - 100 : y + 100, x - 100 : x + 100, :3] for k in ("color", "normal", "mr")
    ]

    def sample(a, b, im):
        return map_coordinates(im, [100 + s * a + c * b - 0.5, 100 + c * a - s * b - 0.5], order=3)

    b, a = (np.indices((size, size)) + 0.5) / size - 0.5

    def periodic(t):
        # wrap with 10% cosine feather spanning 20% of the swatch
        q = np.clip((np.abs(t) - 0.40) / 0.20, 0, 1)
        k = (1 - np.cos(q * np.pi)) * 0.5
        return ((t, 1 - k), (t - np.sign(t), k))

    wt = np.zeros_like(a)
    im = np.zeros((size, size, 7))
    for u, wu in periodic(a):
        for v, wv in periodic(b):
            k = wu * wv
            idx = k > 0
            wt += k * k
            for j, chan in enumerate([color[:, :, 0], *normal.transpose(2, 0, 1), *mr.transpose(2, 0, 1)]):
                im[:, :, j][idx] += sample(u[idx] * w, v[idx] * h, chan) * k[idx]
    z = im[:, :, 0]
    z = 1.22 * (z.mean() + (z - z.mean()) / np.sqrt(wt))
    n = im[:, :, 1:4] / 127.5 - 1
    n[:, :, :2] = n[:, :, :2] @ R
    n /= np.maximum(1e-6, np.linalg.norm(n, axis=2, keepdims=True))
    maps = [np.repeat(z[:, :, None], 3, 2), (n + 1) * 127.5, im[:, :, 4:7]]
    # Slight sRGB lift for knit visibility in classic GL, linear normals and ORM.
    for key, data in zip(["color", "normal", "mr"], maps):
        Image.fromarray(np.rint(data.clip(0, 255)).astype("u1")).save(folder / (key + ".png"))


def norms(x):
    return np.linalg.norm(x, axis=-1)


def unit(x):
    return x / np.maximum(1e-16, norms(x))[..., None]


def charts(name, v, f, T):
    pitch = np.array([11.111360526739974, 9.878226808960633])
    mm = v * 1e3
    mm = mm @ T[1, :3, :3].T + T[1, :3, 3] * 1e3 if name == "thumb_palm_cover" else mm
    tri = mm[f]
    a, b, c = tri.transpose(1, 0, 2)
    ab, ac = b - a, c - a
    fn = np.cross(ab, ac)
    area = norms(fn) * 0.5
    fn = unit(fn)
    idx = np.arange(len(f))
    axis = np.argmax(abs(fn), axis=1)
    sgn = np.where(fn[idx, axis] >= 0, 1, -1)
    # Planar mapping of the six face charts. V points along +Z for side faces.
    basis = np.eye(3)[axis] * sgn[:, None]
    vaxis = np.eye(3)[np.where(axis == 2, 1, 2)]
    uaxis = np.cross(vaxis, basis)
    tex = np.einsum("fij,fkj->fik", tri, np.stack([uaxis, vaxis], axis=1))
    # Cylindrical projection about the joint Z axis. Put longitudinal cut on the inner lateral edge, towards thumb for pinky.
    if (
        name not in ["wrist", "thenar_cover", "midpalm_cover", "hypothenar_cover", "adductor_pollicis_cover"]
        and not name.startswith("palm_")
        and not name.endswith("palm_cover")
        and not name.endswith("nail_cap")
    ):
        radius = 10.2 if name.endswith("cover") else (9.3 if "thumb" in name else 8.1)
        x, y, z = mm.T
        # seam at -X (+X on little finger)
        side = -1 if name.startswith("pinky") else 1
        angle = np.arctan2(y * side, x * side)[f]
        wrap = np.ptp(angle, axis=1) > np.pi
        angle[(angle < 0) & wrap[:, None]] += 2 * np.pi
        uv = np.stack([radius * angle, z[f]], axis=2)
        da, db = (uv[:, 1:] - uv[:, 0:1]).transpose(1, 0, 2)
        # Positive UV Jacobian and bounded scale. Use box charts for caps, reentrant grooves or badly distorted triangles.
        la = norms(ab)
        xproj = np.sum(unit(ab) * ac, axis=1)
        height = 2 * area / np.maximum(la, 1e-14)
        jx = da / np.maximum(la, 1e-14)[:, None]
        jy = (db - jx * xproj[:, None]) / np.maximum(height, 1e-14)[:, None]
        sv = np.linalg.svd(np.stack([jx, jy], axis=1), compute_uv=False)
        cyl = (
            (sv[:, 0] < 1.35)
            & (sv[:, 1] > 0.70)
            & ((jx[:, 0] * jy[:, 1] - jx[:, 1] * jy[:, 0]) > 0)
            & (abs(fn[:, 2]) < 0.68)
        )
        tex[cyl] = uv[cyl]
    # Unique by source-index and continuous UV. Preserve original normals across UV splits.
    pairs, fi = np.unique(np.column_stack((f.ravel(), (tex / pitch).reshape(-1, 2))), axis=0, return_inverse=True)
    fi = fi.reshape(-1, 3)
    vi = pairs[:, 0].astype(int)
    uv = pairs[:, 1:]
    a, b, c = uv[fi].transpose(1, 0, 2)
    det = (b[:, 0] - a[:, 0]) * (c[:, 1] - a[:, 1]) - (c[:, 0] - a[:, 0]) * (b[:, 1] - a[:, 1])
    if not np.all(det[area > 1e-8] > 0):
        raise ValueError(f"Mirrored UV chart on {name}")
    return vi, uv, fi


def save(path, v, n, u, f):
    """Write ordinary OBJ with shared position/normal/UV indices and bottom-origin V."""
    with path.open("w", encoding="ascii", newline="\n") as stream:
        for data, key in [(v, "v"), (n, "vn"), (u * [1, -1] + [0, 1], "vt")]:
            np.savetxt(stream, data.astype(np.float32), fmt=key + " " + " ".join(["%.9g"] * data.shape[1]))
        np.savetxt(stream, np.repeat(f + 1, 3, axis=1), fmt="f %d/%d/%d %d/%d/%d %d/%d/%d")


def fabric_meshes(m, d, T, folder):
    # Source positions and smooth normals from MuJoCo, not a second STL importer.
    for i in np.where(m.geom_group == 2)[0]:
        k = m.geom_dataid[i]
        name = m.mesh(k).name
        if name == "mount":
            continue
        start = m.mesh_vertadr[k]
        count = m.mesh_vertnum[k]
        begin = m.mesh_faceadr[k]
        rot = d.geom_xmat[i].reshape(3, 3)
        v = m.mesh_vert[start : start + count] @ rot.T + d.geom_xpos[i]
        f = m.mesh_face[begin : begin + m.mesh_facenum[k]]
        b = m.geom_bodyid[i]
        R = d.xmat[b].reshape(3, 3)
        v = (v - d.xpos[b]) @ R
        p = m.mesh_normaladr[k]
        n = m.mesh_normal[p : p + len(v)] @ rot.T @ R
        if m.mesh_normalnum[k] != len(v):
            raise ValueError(f"Expected one normal per vertex on {name}")
        ix, u, g = charts(name, v, f, T)
        save(folder / (name + ".obj"), v[ix], n[ix], u * [1, -1] + [0, 1], g)


def ownership(V, N, F, S, D, M, J, W, face, T, palm):
    """Assign triangles by bone weights, with a pose-aware cut around the thumb.

    Index zero is the wrist. Each finger has four moving links (thumb first,
    then index through pinky). Palm is the side-specific sign of the Y axis.
    """
    LBS = np.einsum("va,pvaij,vj->pvi", W / W.sum(1, dtype=float)[:, None], M[:, J, :3, :3], V) + np.einsum(
        "va,pvaij->pvi", W / W.sum(1, dtype=float)[:, None], M[:, J, :3, 3:]
    )
    LN = np.einsum("va,pvaij,vj->pvi", W, M[:, J, :3, :3], N)
    LN /= np.linalg.norm(LN, axis=-1, keepdims=True)
    # Thumb saddle has unusually distributed weights; place seam where a rigid patch is least proud across motions.
    w = S[F].mean(1)
    label = w.argmax(1)
    target = np.isin(label, [0, 1, 2]) & ((w[:, 1] + w[:, 2]) > 0.012)
    r = V[F].mean(1)[target]
    h = w[target]
    loss = []
    for p in range(len(POSES)):
        pos = LBS[p][F].mean(1)
        nr = LN[p][F].mean(1)
        q = r @ np.swapaxes(D[p, :3, :3, :3], 1, 2) + D[p, :3, :3, 3][:, None, :]
        _, k = cKDTree(pos).query(q, k=4)
        dot = ((q[..., None, :] - pos[k]) * nr[k]).sum(-1).mean(-1) * 1000
        loss.append(np.maximum(dot, 0.05 * -dot))
    # penalize assigning unrelated faces and favor the smoothest coherent boundary
    err = np.mean(loss, 0).T + np.max(loss, 0).T * 0.7 + np.array([0.1, 0.8, 0.25]) + (1 - h[:, :3]) ** 2 * 1.7
    err[(h[:, 2] < 0.02), 2] += 12
    err[(h[:, 0] < 0.015), 0] += 12
    err[(h[:, 0] < 0.01), 1] += 12
    edge = np.sort(np.concatenate([face[:, [0, 1]], face[:, [1, 2]], face[:, [2, 0]]]), axis=1)
    inds = np.lexsort(edge.T).reshape(-1, 2) % len(face)
    rows, cols = inds.T
    A2 = csr_matrix((np.ones(len(rows)), (rows, cols)), (len(face),) * 2)
    A2 = A2 + A2.T
    label[target] = err.argmin(1)
    for _ in range(8):
        neigh = A2 @ np.eye(21)[label, :3]
        label[target] = (err - neigh[target] * 1.2).argmin(1)
    # Snap dorsal MCP seams to joint planes; split inter-finger webs along nearest proximal segment.
    cent = V[F].mean(1)
    mcp = np.arange(5, 21, 4)
    rel = np.einsum("nki,kij->nkj", cent[:, None] - T[mcp, :3, 3], T[mcp, :3, :3]) * 1000
    x, y, z = np.moveaxis(rel, -1, 0)
    y *= palm
    dist = x * x + np.minimum(0, y + 10) ** 2 + np.maximum(0, z - 2) ** 2
    ii = np.arange(len(F))
    k = dist.argmin(1)
    j = mcp[k]
    original = label.copy()
    area = (
        (np.isin(original, mcp) | (original == 0))
        & (y[ii, k] < -3)
        & (np.abs(x[ii, k]) < 15)
        & (z[ii, k] < 10)
        & (z[ii, k] > -25)
    )
    label[area] = np.where(z[ii, k] < -1.8, j, 0)[area]
    for k in range(5, 21, 4):
        # limit dorsal DIP scoop
        rel = (cent - T[k + 3, :3, 3]) @ T[k + 3, :3, :3] * 1000
        label[(original == k + 3) & (rel[:, 1] * palm < 0) & (rel[:, 2] > 1.0)] = k + 2
    # Index and middle abduct very differently. Only allow the part nearest the index shaft to swivel with it.
    xyz = cent * 1000
    local = np.isin(label, [6, 10]) & (xyz[:, 0] < 19.8) & (xyz[:, 0] > 13) & (xyz[:, 2] > -130.5)
    label[local] = 10

    return label


def cut(V, N, U, F, label, weld, face, P, A):
    # Smooth piece ownership on the welded surface. Clip only mixed triangles on the interpolated boundary,
    # preserving every source position, UV and normal on each side of the cut.
    prob = np.zeros((len(P), 21))
    np.add.at(prob, (face, label[:, None]), 1.0)
    prob /= prob.sum(1, keepdims=True)
    L = A + A.T
    L.data[:] = 1.0
    counts = L.sum(1).A
    for _ in range(5):
        prob = 0.4 * prob + 0.6 * (L @ prob) / counts
    ix = prob.argmax(1)
    mixed = np.ptp(ix[face], axis=1) > 0
    out = F[~mixed].tolist()
    classes = ix[face[~mixed, 0]].tolist()
    v = list(V)
    n = list(N)
    uv = list(U)
    cache = {}

    def interp(idx, wt):
        p = len(v)
        v.append(wt @ V[idx])
        nor = wt @ N[idx]
        n.append(nor / np.linalg.norm(nor))
        uv.append(wt @ U[idx])
        return p

    def edgeid(a, b):
        a, b = sorted((a, b))
        if (a, b) not in cache:
            r, s = weld[[a, b]]
            i, j = ix[r], ix[s]
            ar = prob[r, i] - prob[r, j]
            bs = prob[s, j] - prob[s, i]
            t = np.clip(ar / (ar + bs), 0.04, 0.96)
            cache[a, b] = interp([a, b], np.array([1 - t, t]))
        return cache[a, b]

    for tr in F[mixed]:
        cat = ix[weld[tr]]
        multi = len(set(cat)) == 3
        if multi:
            mid = interp(tr, np.full(3, 1 / 3))
        for i in range(3):
            if cat[i] == cat[i - 1]:
                continue
            a, b, c = np.roll(tr, -i)
            poly = [edgeid(c, a), a]
            poly += [b, edgeid(b, c)] if cat[i] == cat[(i + 1) % 3] else [edgeid(a, b)]
            if multi:
                poly.append(mid)
            for k in range(1, len(poly) - 1):
                out.append([poly[0], poly[k], poly[k + 1]])
                classes.append(cat[i])
    V = np.asarray(v)
    F = np.asarray(out)
    N = np.asarray(n)
    U = np.asarray(uv)
    label = np.array(classes)
    # Weld coincident rim endpoints across UVs for the turn-under.
    _, keep, weld = np.unique(np.round(V, 8), axis=0, return_index=True, return_inverse=True)
    P = V[keep]
    weld = weld.ravel()
    mean = np.zeros_like(P)
    np.add.at(mean, weld, N)
    mean /= np.linalg.norm(mean, axis=1, keepdims=True)
    return V, N, U, F, label, weld, P, mean


def lip(v, n, u, f, x, j, T, weld, P, mean):
    # Open boundaries across welded UVs; curl edges into nearby joint
    edges = np.concatenate((f[:, [0, 1]], f[:, [1, 2]], f[:, [2, 0]]))
    wx = weld[x]
    ids = wx[edges]
    _, first, count = np.unique(np.sort(ids, axis=1), axis=0, return_counts=True, return_index=True)
    rim = edges[first[count == 1]]
    q, e = np.unique(rim, return_inverse=True)
    e = e.reshape(-1, 2)
    inds = wx[q]
    r = v[q]
    norm = mean[inds]
    # Smooth boundary curves in local gltf rest space, then turn in
    a, b = wx[rim].T
    A = csr_matrix((np.ones(len(a)), (a, b)), shape=(len(P),) * 2)
    A = A + A.T
    pts = P.copy()
    pts[inds] = r
    nb = np.maximum(A.sum(1).A, 1.0)
    for _ in range(5):
        pts[inds] = (0.4 * pts + 0.6 * (A @ pts) / nb)[inds]
    avg = pts[inds]
    z = np.linalg.norm(avg - r, axis=-1, keepdims=True)
    avg = r + (avg - r) * np.minimum(0.004 / np.maximum(z, 1e-8), 1.0)
    # Tangent towards the exterior of each cut-patch
    tangent = np.zeros_like(P)
    delta = v[rim[:, 1]] - v[rim[:, 0]]
    np.add.at(tangent, a, delta)
    np.add.at(tangent, b, delta)
    tangent = tangent[inds]
    out = np.cross(tangent, norm)
    out /= np.maximum(np.linalg.norm(out, axis=1, keepdims=True), 1e-8)
    joint = T[1:, :3, 3]
    dist = np.linalg.norm(avg[:, None] - joint[None], axis=2)
    if j == 0:
        rj = np.arange(0, len(joint), 4)
        target = joint[rj[dist[:, rj].argmin(1)]]
    else:
        target = T[j, :3, 3]
        if j % 4 != 0:
            segment = T[j + 1, :3, 3] - target
            target = target + segment * np.clip((avg - target) @ segment / (segment @ segment), 0.0, 1.0)[:, None]
    diff = target - avg
    # The turn-under uses a dark knit swatch. Project it in the seam direction, let UV split from surface.
    m = len(v)
    last = e + m
    v = np.vstack([v, r])
    n = np.vstack([n, norm])
    u = np.vstack([u, 0.28 + (r[:, :2] - r[:, :2].mean(0)) * 1.3])
    for i, (width, rise, turn, blend) in enumerate(
        [(0.0010, 0.00048, 0.006, 0.32), (0.0019, 0.00085, 0.23, 0.9), (0, 0, 0.92, 1.0)]
    ):
        now = e + len(v)
        p = (
            r
            + (avg - r) * blend
            + out * width * (1.55 if j < 3 or j % 4 == 1 else (0.45 if j in [6, 10] else 1))
            - norm * rise
            + diff * turn
        )
        vn = out * (0.34 + 0.4 * i) + norm * (1.0 - turn)
        vn /= np.maximum(np.linalg.norm(vn, axis=1, keepdims=True), 1e-8)
        t = 0.28 + (p[:, :2] - r[:, :2].mean(0)) * 1.3 + (p[:, 2:] - r[:, 2:].mean(0)) * np.array([0.8, -1.1])
        t[:, 1] += i * 0.006
        v = np.vstack([v, p])
        n = np.vstack([n, vn])
        u = np.vstack([u, t])
        f = np.vstack([f, np.c_[last[:, 1], last[:, 0], now[:, 0]], np.c_[last[:, 1], now[:, 0], now[:, 1]]])
        last = now
    return v, n, u, f, j


def trim(tree, v, f):
    # Remove loft and filler faces protruding from the *unmodified* rest scan.
    def outside(x):
        w = np.array([0.741129, 0.552222, 0.563729])
        hits = 0
        for _ in range(25):
            a, _, _, _ = tree.ray_cast(x, w)
            if a is None:
                break
            hits += 1
            x = np.array(a) + w * 1e-7
        return hits % 2 == 0

    free = np.array([tree.find_nearest(x)[3] > 2e-7 for x in v])
    surface = np.flatnonzero(free[f].any(1))
    surftree = BVHTree.FromPolygons(v, f[surface], all_triangles=True)
    pairs = surftree.overlap(tree)
    cand = np.unique(np.array(pairs)[:, 0])
    skip = []
    for fi in surface[cand]:
        p = v[f[fi]]
        t = np.linspace(0.04, 0.96, 7)
        q = np.vstack(
            [p.mean(0), p, np.vstack([p[i] * t[:, None] + p[i - 1] * (1 - t)[:, None] for i in range(3)])]
        )
        if any(tree.find_nearest(x)[3] > 3e-6 and outside(x) for x in q):
            skip.append(fi)
    skip.extend(np.flatnonzero(np.array([outside(x) if a else False for a, x in zip(free, v)])[f].any(1)))
    f = np.delete(f, np.unique(np.array(skip, dtype=int)), axis=0)
    return f


def glove_meshes(m, d, ids, T, surface, skin, folder, palm):
    V, N, U, F = surface
    tree = BVHTree.FromPolygons(V, F, all_triangles=True)
    S, D, M = weights(m, d, ids, T, *skin)
    P, weld = np.unique(V, axis=0, return_inverse=True)
    weld = weld.ravel()
    face = weld[F]
    E = np.unique(np.sort(np.concatenate([face[:, [0, 1]], face[:, [1, 2]], face[:, [2, 0]]]), axis=1), axis=0)
    A = csr_matrix((np.ones(len(E)), E.T), shape=(len(P),) * 2)
    label = ownership(V, N, F, S, D, M, *skin[-2:], face, T, palm)
    V, N, U, F, label, weld, P, mean = cut(V, N, U, F, label, weld, face, P, A)
    mesh = []
    for j in range(len(ids)):
        x, f = np.unique(F[label == j], return_inverse=True)
        mesh.append(lip(V[x], N[x], U[x], f.reshape(-1, 3), x, j, T, weld, P, mean))
    # Only the three webs need fillers; all other seams show the knit underlayer.
    for pos, radii, body in [
        ([18.0, -6.0, -113.0], [9.0, 8.0, 10.5], 9),
        ([-6.0, -6.0, -111.0], [9.0, 8.0, 10.5], 13),
        ([-26.0, -3.0, -103.0], [8.0, 7.0, 10.5], 17),
    ]:
        s = trimesh.creation.icosphere(subdivisions=2)
        v = (s.vertices * radii + np.array(pos) * [1, palm, 1]) * 0.001
        n = s.vertices / radii
        n /= np.linalg.norm(n, axis=1, keepdims=True)
        uv = 0.26 + (v - v.mean(0))[:, :2] * 2.0
        mesh.append((v, n, uv, s.faces.copy(), body))
    v, n, u, f, k = zip(*mesh)
    f = np.vstack([a + b for a, b in zip(f, np.cumsum([0] + list(map(len, v))))])
    idx = np.repeat(k, list(map(len, v)))
    v = np.vstack(v)
    n = np.vstack(n)
    u = np.vstack(u)
    f = trim(tree, v, f)
    for j, k in enumerate(ids):
        rows = f[idx[f[:, 0]] == j]
        if not len(rows) or not (idx[rows] == j).all():
            raise ValueError(f"Empty or disconnected assignment for {m.body(k).name}")
        ix, remap = np.unique(rows, return_inverse=True)
        save(
            folder / (m.body(k).name + ".obj"),
            (v[ix] - T[j, :3, 3]) @ T[j, :3, :3],
            n[ix] @ T[j, :3, :3],
            u[ix],
            remap.reshape(-1, 3),
        )


def prepare(side, tree, skin, out):
    m, d = model(side, tree)
    ids = np.r_[m.body("wrist").id, m.jnt_bodyid]
    T = link_frames(m, d, ids)
    surface, bones, maps = skin_data(side, skin)
    if out.exists():
        raise ValueError(f"Use a fresh output directory: {out}")
    out.parent.mkdir(exist_ok=True, parents=True)
    with TemporaryDirectory(prefix=".wuji-fabric-", dir=out.parent) as tmp:
        intake = Path(tmp) / "intake"
        base = intake / EEF
        fabric = base / ("wuji2_fabric_" + side) / "fabric"
        glove = base / ("wuji2_fabric_glove_" + side) / "glove"
        fabric.mkdir(parents=True)
        glove.mkdir(parents=True)
        swatch(maps, fabric)
        fabric_meshes(m, d, T, fabric)
        shell_maps(maps, glove)
        glove_meshes(m, d, ids, T, surface, bones, glove, 1 if side == "right" else -1)
        # Both recipes use the same intake files for the knit underlayer.
        for recipe in base.iterdir():
            lock = LIBRARY / EEF / recipe.name / "package.lock.json"
            if lock.exists():
                files = json.loads(lock.read_bytes())["files"]
                for path, digest in files.items():
                    if path.endswith((".obj", ".png")):
                        src = (glove.parent if path.startswith("glove/") else fabric.parent) / path
                        if sha256(src.read_bytes()).hexdigest() != digest:
                            raise ValueError(f"Intake differs from lock: {src}")
        intake.rename(out)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("side", choices=SKINS)
    parser.add_argument("tree", type=Path, help="plain wuji2_glove_SIDE@0.3.0 tree")
    parser.add_argument("skin", type=Path, help="SuperDex skin_render.glb")
    parser.add_argument("out", type=Path, help="new intake directory")
    prepare(**vars(parser.parse_args()))
