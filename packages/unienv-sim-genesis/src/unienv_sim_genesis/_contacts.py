"""Read only consumed fields from Genesis's completed-step collider data."""
import torch
from genesis.utils.misc import qd_to_torch


def contact_fields(collider, fields):
    # This is the same fixed-capacity view as Genesis's padded getter, without
    # gathering unused scalar/vector columns or reading a contact count on host.
    native = getattr(collider, "_contact_data", None)
    if native is None:
        data = collider.get_contacts(is_padded=True)
        return {key: data[key] for key in fields}, data["n_contacts"]
    state = collider.collider_state
    counts = qd_to_torch(state.n_contacts, copy=False)
    if not (collider.collider_config.has_prunable_contacts or collider.collider_config.has_non_box_plane_convex_convex):
        return {key: native[key] for key in fields}, counts
    order = qd_to_torch(state.contact_sort_idx, transpose=True, copy=False)
    # Sort indices past n_contacts are stale. Validity is applied by consumers.
    order = order.clamp(0, order.shape[1] - 1)
    order_vec = order[..., None].expand(-1, -1, 3).contiguous()
    data = {key: native[key].gather(1, order_vec if native[key].ndim == 3 else order) for key in fields}
    return data, counts


def valid_contacts(data, counts):
    return torch.arange(data["link_a"].shape[1], device=counts.device)[None] < counts[:, None]
