"""Reviewed work-surface annotations shared by procgen and pinned layout replay."""

# V3 records supports, not their catalog classes. Keep the same decisions for
# build_room callers that do not install procgen. Series default to ^0.1.0.
WORK_SURFACES = {
    # Flat collision tops spanning at least 0.95 x 0.55 m on the 0.1.1 releases.
    'objects/abo/b07dbffg9z': ('floor_furniture', 'coffee_tables', 'hardwood'),
    'objects/abo/b072zn4nds': ('floor_furniture', 'coffee_tables', 'wood'),
    'objects/abo/b07qc861l7': ('floor_furniture', 'coffee_tables', 'wood'),
    'fixtures/molmospaces/bed_3': ('floor_furniture', 'bed', 'hardwood'),
    'fixtures/molmospaces/bed_17': ('floor_furniture', 'bed', 'hardwood'),
    'fixtures/molmospaces/dining_table_203_1': ('floor_furniture', 'dining_table', 'hardwood'),
    'fixtures/molmospaces/dining_table_204_1': ('floor_furniture', 'dining_table', 'hardwood'),
    'fixtures/molmospaces/cabinet_base_60': ('floor_furniture', 'base_60', 'laminate'),
    'fixtures/molmospaces/cabinet_drawers_60': ('floor_furniture', 'drawers_60', 'laminate'),
    'objects/simready/desk_a01': ('floor_furniture', 'desk', 'laminate'),
    'objects/simready/fixture_countertop_laminatedbrown_a01': ('floor_furniture', 'countertop', 'laminate'),
}
WORK_SURFACE_SERIES = {
    'objects/simready/desk_a01': '^0.2.0',  # Level worktop and feet; same datum and front.
}


def reviewed_material(package):
    from unienv_sim_assets.ref import AssetRef, Version

    pid = package['id']
    if pid in WORK_SURFACES:
        version = Version.parse(package['version'])
        extra = WORK_SURFACE_SERIES.get(pid)
        if AssetRef(pid, '^0.1.0').matches(version) or (extra and AssetRef(pid, extra).matches(version)):
            return WORK_SURFACES[pid][2]
    return package.get('metadata', {}).get('material_class')
