"""Portable on-disk simulation episodes backed by UniEnv's segmented ReplayBuffer."""
from __future__ import annotations

import json
from collections.abc import Mapping
from contextlib import ExitStack, closing
from dataclasses import dataclass
from pathlib import Path

import numpy as np
from unienv_interface.backends import NumpyComputeBackend as NP
from unienv_interface.space import DictSpace, TextSpace
from unienv_interface.space.space_utils import batch_utils as batches

from ..state.arrays import to_numpy

SCHEMA_VERSION = 1


def numpy_tree(tree, backend):
    if isinstance(tree, Mapping):
        return {k: numpy_tree(v, backend) for k, v in tree.items()}
    if isinstance(tree, tuple):
        return tuple(numpy_tree(v, backend) for v in tree)
    if backend.is_backendarray(tree):
        return to_numpy(tree, backend=backend).copy()
    return tree


def row(tree, i, *, copy=False):
    if isinstance(tree, Mapping):
        return {k: row(v, i, copy=copy) for k, v in tree.items()}
    if isinstance(tree, tuple):
        return tuple(row(v, i, copy=copy) for v in tree)
    if isinstance(tree, np.ndarray):
        value = tree[i]
        return value.copy() if copy and isinstance(value, np.ndarray) else value
    return tree


def row_info(tree, i, n):
    if isinstance(tree, Mapping):
        return {k: row_info(v, i, n) for k, v in tree.items()}
    return tree[i] if isinstance(tree, np.ndarray) and tree.ndim and len(tree) == n else tree


def plain(value):
    """Stable JSON for event metadata; preserve non-finite numbers explicitly."""
    if hasattr(value, "to_metadata"):
        return plain(value.to_metadata())
    if isinstance(value, Mapping):
        return {str(k): plain(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [plain(v) for v in value]
    if isinstance(value, np.ndarray):
        return plain(value.tolist())
    if isinstance(value, np.generic):
        return plain(value.item())
    if isinstance(value, float) and not np.isfinite(value):
        return {"$float": str(value)}
    if isinstance(value, Path):
        return str(value)
    return value


def json_text(value):
    return json.dumps(plain(value), allow_nan=False, separators=(",", ":"))


def storage_packet(packet):
    # HDF5 paths use string keys, like the scene sampler.
    if isinstance(packet, Mapping):
        return {str(k): storage_packet(v) for k, v in packet.items()}
    return packet


def storage_space(space):
    if isinstance(space, DictSpace):
        return DictSpace(NP, {str(k): storage_space(space[k]) for k in space.keys()}, metadata=space.metadata)
    return space.to(NP)


def playback_packet(packet):
    # Empty groups can be omitted by HDF5 (e.g. a camera-only scene).
    return {"physics": {}, **packet}


def singleton_space(space):
    if isinstance(space, DictSpace):
        return DictSpace(NP, {k: singleton_space(space[k]) for k in space.keys()}, metadata=space.metadata)
    return next(iter(batches.unbatch_spaces(space.to(NP))))


@dataclass(frozen=True)
class Extras:
    """Per-lane schemas for staged step data and accepted episode records."""

    step: DictSpace | None = None
    episode: DictSpace | None = None

    def __post_init__(self):
        for space in (self.step, self.episode):
            if space is not None and not (isinstance(space, DictSpace) and space.backend is NP):
                raise TypeError("Extras fields must be single-lane NumPy DictSpaces")


@dataclass(frozen=True)
class EpisodeRef:
    """The ID of one ended episode within a recording dataset."""

    dataset: Path
    id: int


class _Dataset:
    """One reader and segment lookup shared by all episodes during export."""

    def __init__(self, path):
        from unienv_data.replay_buffer import ReplayBuffer

        self.path = Path(path)
        self.reader = ReplayBuffer.load_from(self.path, backend=NP, read_only=True)
        self.segments = {i: slice(start, end) for start, end, i in self.reader.get_episode_segments()}

    def close(self):
        self.reader.close()
        self.reader = None


class Episode:
    """One post-action segment, addressed by ref, (dataset, id), or legacy path."""

    def __init__(self, path, id=None, *, _dataset=None):
        if isinstance(path, EpisodeRef):
            if id is not None:
                raise ValueError("An EpisodeRef already specifies an id")
            path, id = path.dataset, path.id
        self.path = Path(path)
        self.ref = EpisodeRef(self.path, id) if id is not None else None
        self._dataset = _dataset or _Dataset(self.path)
        self._owns_dataset = _dataset is None
        try:
            reader, segments = self._dataset.reader, self._dataset.segments
            if id is None:
                if len(segments) != 1 or next(iter(segments.values())) != slice(0, len(reader)):
                    raise ValueError(f"{self.path}: expected one completed simulation episode; specify the episode id")
                id = next(iter(segments))
                self.buffer = reader
            else:
                if id not in segments:
                    raise IndexError(f"{self.path}: episode {id} not published")
                self.buffer = reader.get_slice(segments[id])
            self._episode = reader.get_episode_data(id)
            self.metadata = json.loads(self._episode["manifest"])
            if self.metadata.get("schema_version") != SCHEMA_VERSION:
                raise ValueError(f"Unsupported simulation episode version: {self.metadata.get('schema_version')!r}")
        except BaseException:
            self.close()
            raise

    def __len__(self):
        return len(self.buffer)

    @property
    def faults(self) -> tuple[str, ...] | None:
        """Physics labels at publication, empty when clean or None for unchecked legacy data."""
        labels = self.metadata.get("outcome", {}).get("faults")
        return None if labels is None else tuple(labels)

    @property
    def extras(self):
        """The segment's batched step extras and its single episode record extras."""
        step = {}
        if "extras" in self.buffer.single_space.keys():
            with closing(self._dataset.reader.get_column(["extras"])) as column:
                step = column[self._dataset.segments[self.ref.id] if self.ref else slice(None)]
        return {"step": step, "episode": self._episode.get("extras", {})}

    @property
    def initial(self):
        return playback_packet(self._episode.get("initial", {}))

    @property
    def state_space(self):
        try:
            return self.buffer.single_space["state"]["physics"]
        except KeyError:
            return DictSpace(NP, {})

    def frame(self, index):
        frame = self.buffer[index]
        return {**frame, "state": playback_packet(frame.get("state", {})), "info": json.loads(frame["info"])}

    def scene(self):
        from ..scene import SceneSpec

        return SceneSpec.from_dict(self.metadata["scene"])

    def close(self):
        self.buffer = None
        if self._owns_dataset and self._dataset is not None:
            self._dataset.close()
        self._dataset = None

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()


def _restore_groups(space, data):
    # Plain ReplayBuffer expects even the empty DictSpaces omitted by HDF5.
    if isinstance(space, DictSpace):
        return {key: _restore_groups(space[key], data.get(key, {})) for key in space.keys()}
    return data


def export_episode(ref, path):
    """Copy a published episode to a legacy, single-segment ReplayBuffer directory."""
    from unienv_data.replay_buffer import ReplayBuffer
    from unienv_data.storages.hdf5 import HDF5Storage

    with Episode(ref) as episode:
        Path(path).mkdir(parents=True, exist_ok=False)
        records = episode._dataset.reader.episode_space
        target = ReplayBuffer.create(HDF5Storage, episode.buffer.single_space, cache_path=path, text="vlen",
                                     episode_space=records, episode_storage_cls=HDF5Storage,
                                     episode_storage_kwargs={"text": "vlen"})
        with closing(target):
            for i in range(len(episode)):
                target.append(episode.buffer[i])
            target.mark_segment_end(episode_data=_restore_groups(records, episode._episode))
            target.dumps(path)


def _recorded_packages(scene):
    """Read legacy licence evidence from JSON only, without resolving asset refs."""
    def group(record, key):
        values = record.get(key, ())
        return values.get("_tuple", ()) if isinstance(values, Mapping) else values

    def packages(asset):
        if not isinstance(asset, Mapping):
            return
        if isinstance(package := asset.get("package"), Mapping):
            yield package
        if isinstance(recipe := asset.get("composition"), Mapping):
            parts = recipe.get("parts", {})
            for part in parts.get("_mapping", parts).values():
                yield from packages(part)

    for key in ("robots", "objects", "deformables"):
        for entity in group(scene, key):
            yield from packages(entity.get("asset"))
    for slot in group(scene, "slots"):
        for choice in group(slot, "choices"):
            yield from packages(choice.get("asset"))
    if isinstance(backdrop := scene.get("backdrop"), Mapping):
        for option in group(backdrop, "options"):
            if isinstance(value := option.get("value"), Mapping):
                yield from packages(value.get("asset"))


def _licence_metadata(episodes):
    from ..assets.manifest import license_labels, license_tier

    licenses, attribution = set(), {}
    non_commercial = False

    def collect(row):
        nonlocal non_commercial
        labels = license_labels(row.get("licenses"))
        licenses.update(labels)
        non_commercial |= row.get("tier") == "nc" or any(license_tier(label) == "nc" for label in labels)
        if credit := row.get("attribution"):
            attribution[json.dumps(credit, sort_keys=True)] = credit
        for part in row.get("parts", {}).values():
            collect(part)

    for episode in episodes:
        rows = episode.metadata.get("build_report", {}).get("assets_provenance")
        if rows is None:
            for package in _recorded_packages(episode.metadata.get("scene", {})):
                collect(package)
        else:
            for consumer in rows.values():
                for row in consumer.values():
                    collect(row)
    return {"licenses": sorted(licenses), "attribution": list(attribution.values()), "non_commercial": non_commercial}


def export_lerobot(episodes, root, *, task=None, features=None, videos=True, batch_frames=128, **options):
    """Export completed episodes through UniEnv's LeRobot writer; keep provenance alongside it.

    Pass a dataset path or an iterable of open episodes or refs of the same schema/control rate.
    The replay buffers remain the authoritative source (e.g. for frame info or
    unsupported LeRobot features). ``task`` overrides per-episode task text.
    """
    with ExitStack() as stack:
        datasets = {}

        def dataset(path):
            if path not in datasets:
                datasets[path] = stack.enter_context(closing(_Dataset(path)))
            return datasets[path]

        if isinstance(episodes, (str, Path)):
            source = dataset(Path(episodes))
            episodes = [EpisodeRef(source.path, i) for i in source.segments]
        opened = [Episode(ep, _dataset=dataset(ep.dataset)) if isinstance(ep, EpisodeRef) else ep for ep in episodes]
        return _export_lerobot(opened, root, task, features, videos, batch_frames, options)


def _extra_paths(space, path=("extras",)):
    if isinstance(space, DictSpace):
        for key in space.keys():
            yield from _extra_paths(space[key], (*path, key))
    else:
        yield path, isinstance(space, TextSpace)


def _export_lerobot(episodes, root, task, features, videos, batch_frames, options):
    from unienv_data.integrations.lerobot_writer import LeRobotDatasetWriter

    if not episodes or batch_frames < 1:
        raise ValueError("Provide at least one episode and a positive batch_frames")
    first = episodes[0]
    dt = first.metadata["scene"]["control_dt"]
    fps = round(1 / dt)
    if not np.isclose(fps * dt, 1):
        raise ValueError(f"LeRobot requires integer fps; episode control_dt is {dt}")
    for ep in episodes:
        if ep.metadata["scene"]["control_dt"] != dt or ep.buffer.single_space != first.buffer.single_space:
            raise ValueError("LeRobot export requires episodes with the same control rate and step space")
    space = first.buffer.single_space
    extras = list(_extra_paths(space["extras"])) if "extras" in space.keys() else []
    numeric = {".".join(path): path for path, text in extras if not text}
    if features is not None:
        features = {**features, **numeric}
    sidecar = []
    # Text info is not a LeRobot feature. Let the writer select supported numeric/image leaves.
    with LeRobotDatasetWriter.create(root, first.buffer.single_space, fps, features=features,
                                     videos=videos, **options) as writer:
        if numeric.keys() - writer.features.keys():
            raise ValueError(f"Unsupported LeRobot numeric extras: {numeric.keys() - writer.features.keys()}")
        for ep in episodes:
            strings = {".".join(path[1:]): [] for path, is_text in extras if is_text}
            sidecar.append({"step": strings, "episode": ep._episode.get("extras", {})})
            text = task if task is not None else ep.metadata.get("task", "")
            for start in range(0, len(ep), batch_frames):
                frames = ep.buffer[start:min(start + batch_frames, len(ep))]
                writer.add_frames(frames, text)
                for path, is_text in extras:
                    if is_text:
                        values = frames
                        for key in path:
                            values = values[key]
                        strings[".".join(path[1:])].extend(values)
            writer.save_episode()
    root = Path(root)
    if extras or any(item["episode"] for item in sidecar):
        (root / "meta" / "unienv_extras.json").write_text(json_text(sidecar) + "\n", encoding="utf-8")
    metadata = _licence_metadata(episodes)
    info = root / "meta" / "info.json"
    info.write_text(json.dumps({**json.loads(info.read_text(encoding="utf-8")), **metadata}, indent=4) + "\n",
                    encoding="utf-8")
    (root / "meta" / "unienv_episodes.json").write_text(json_text([ep.metadata for ep in episodes]) + "\n", encoding="utf-8")
    # Use the standard LeRobot card paths; asset licences are provenance,
    # not a blanket licence grant to the entire dataset.
    card = ("---\ntask_categories: [robotics]\ntags: [LeRobot, UniEnv]\nconfigs:\n"
            "- config_name: default\n  data_files: data/*/*.parquet\n")
    card += "".join(f"{key}: {json.dumps(value)}\n" for key, value in metadata.items())
    card += (f"---\n\n# LeRobot dataset\n\n{writer.num_episodes} episodes, {writer.num_frames} frames at {fps} fps.\n\n"
             "## Asset licences and attribution\n\n")
    card += "Asset licences: " + (", ".join(metadata["licenses"]) or "not recorded") + ".\n\n"
    if metadata["non_commercial"]:
        card += "This dataset includes assets with non-commercial restrictions.\n\n"
    for credit in metadata["attribution"]:
        card += "```json\n" + json.dumps(credit, indent=2, ensure_ascii=False) + "\n```\n\n"
    (root / "README.md").write_text(card, encoding="utf-8")
    return writer
