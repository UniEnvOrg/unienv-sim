"""Opt-in table joinery. Decorative meshes never supply physics geometry."""

from dataclasses import replace
from itertools import product
from math import atan2, cos, pi, sin

import numpy as np

from unienv_sim import Pose
from unienv_sim.assets.ir import Box, CollisionGeom, Link, PBRMaterial

from ._table_mesh import Mesh

# Tile sizes are read from the corresponding pinned manifests, not from the preset.
_PINS = {
    'brushed_stainless': '0.1.0#sha256:80681b2af82fc19042ac999a0f8fa2104f5d9ec1579b5cc37836de383cb047e5',
    'granite': '0.1.1#sha256:9f0c398bea391f2ae5d8cc88a6346ee7c29f798914afe3592fa23c1d56affc0f',
    'linoleum': '0.1.0#sha256:ee45e5fb4f268d9c7d2ab104854ee05c0fe6b764a994d41e885de8db7ed3b9a4',
    'melamine': '0.1.0#sha256:87cf10a2ab6af4e9ba062f49dc6e55114da6361b7b7aba11b0fe1dc5838d0dd5',
    'oak_veneer_03': '0.1.0#sha256:bd4c3d81dd41b57900b6e80c1f4ad63ea5c1bf727abc0b262f5191df3692a630',
    'powder_coat': '0.1.0#sha256:26654d82df582e10b73292dd174f8e90cd4bfe2f7a4d6752212638485656345a',
    'quartz': '0.1.1#sha256:383ef7ef6d029fa4c6567431dbc92d463040fc40521e72b1204e3d950c7f1253',
    'rough_linen': '0.1.0#sha256:9015c4d54acd81d46b3f95777fd9829c4b400d7c042124b38f37a58a9275df80',
    'walnut_veneer': '0.1.0#sha256:628e2f50af1c52f17d93b31db981fea3b222bd8581080e1fdab5a1d83c6b470c',
    'white_laminate': '0.1.1#sha256:c3ab1089ee6b26a1ae048541916fa88db6d3412bfbd3e8e0e0c4c4ca7d1312e6',
    'white_maple_veneer': '0.1.0#sha256:dcc89bec5a914365a6820d3bd3593bfa9f3770af2ba524c4bf952edcd08f15da',
    'wood_end_grain': '0.1.0#sha256:37e143109e9a81256e89687de48e06d8d1d0161b101dd67e6c4d45b6a06603fb',
    'woven_linen': '0.1.0#sha256:d8d6cb835023623452114cf70e752b9aeff46059d9af00c3f1cbc600bca2a138',
}
_PRESETS = {'oak': 'oak_veneer_03', 'walnut': 'walnut_veneer', 'maple': 'white_maple_veneer',
            'laminate': 'white_laminate', 'stainless': 'brushed_stainless'}
_LINEN = {
    'linen_oatmeal': (.79, .68, .53),
    'linen_white': (1., 1., 1.),
    'linen_grey': (.38, .39, .39),
    'linen_blue': (.33, .43, .53),
}
_SIDES = (-1, 1)
_CHROME = PBRMaterial('hardware', (.61, .63, .65, 1), metallic=.89, roughness=.24, classic=(.68, .72, 0))
_RUBBER = PBRMaterial('pads', (.028, .025, .024, 1), roughness=.83)


def _batch(label, finish, phase, tint=None):
    if isinstance(finish, PBRMaterial):
        return Mesh(label, finish, 1., phase)
    from .shell import surface

    key = _PRESETS.get(finish, finish)
    if key in _PINS:
        ref = f'hf://UniEnvOrg/unienv-sim-assets/material/{key}@{_PINS[key]}'
    else:
        ref = finish
        key = ref.split('@', 1)[0].rsplit('/', 1)[-1]
    material, tile = surface(ref, label)
    # The classic renderer doesn't sample metal/roughness maps. Keep reflectance
    # off: MuJoCo implements a mirror there rather than a specular lobe.
    gloss = key in ('quartz', 'granite', 'brushed_stainless')
    if key == 'walnut_veneer' and tint is None:
        tint = (.78, .625, .54)
    if key in ('walnut_veneer', 'white_maple_veneer', 'oak_veneer_03'):
        # A satin finish, retaining the source ORM's local roughness variation.
        scale = .54 if key == 'white_maple_veneer' else .69
        material = replace(material, roughness=scale)
        classic = (.38, .43, 0.)
    else:
        classic = (.56, .63, 0.) if gloss else (.16, .29, 0.)
    material = replace(material, base_color=(*tint, 1) if tint else material.base_color, classic=classic)
    return Mesh(label, material, tile, phase, key == 'walnut_veneer')


def _strips(width, top, end_grain, batches, *, maple):
    """Edge-grain block: five timber tones, irregular stave widths and flush glue lines."""
    def tone(mesh, index, rgb):
        name = f'{mesh.name}_{index}'
        tint = tuple(a * b for a, b in zip(mesh.material.base_color, rgb))
        material = replace(mesh.material, name=name, base_color=(*tint, 1))
        result = Mesh(name, material, mesh.tile, mesh.offset, mesh.vertical)
        batches.append(result)
        return result

    tones = [(top, end_grain)]
    stains = ((.83, .74, .65), (.95, .91, .88), (.71, .58, .44), (.97, .94, .86)) if maple else (
        (.90, .84, .79), (.95, .91, .88), (.84, .76, .68), (.97, .94, .88))
    for i, rgb in enumerate(stains):
        tones.append((tone(top, i, rgb), tone(end_grain, i, rgb)))
    glue = tone(top, 'glue', (.63, .55, .49))
    count = int(width / .029) if maple else round(width / .036)
    if count > 1000:
        raise ValueError('Too many countertop strips for the 20k triangle budget')
    weights = [32 + (i * 7 % 9) for i in range(count)]
    left = -float('inf')
    strips = []
    for i, boundary in enumerate(np.cumsum(weights) / sum(weights)):
        right = float('inf') if i + 1 == count else width * (boundary - .5) - .000375
        phase = (i * .381966 + top.offset[0]) % 1
        # Alternate darker and lighter maple to keep separate staves legible.
        index = (0, 1, 2, 3, 4, 1, 0, 3, 2, 1, 4, 3)[i % 12] if maple else int(phase * len(tones))
        strips.append((left, right, *tones[index], phase))
        if i + 1 < count:
            left = right + .00075
            strips.append((right, left, glue, glue, 0.))
    return strips


def _frame(recipe, top):
    if recipe.frame_material is not None:
        return _batch('frame', recipe.frame_material, recipe.uv_offset)
    kind, finish = recipe.archetype, recipe.finish
    if (kind in ('coffee', 'dining') and finish != 'granite') or (kind == 'workbench' and finish == 'maple'):
        return top
    if finish in ('granite', 'stainless') or (kind in ('office_desk', 'folding') and finish == 'oak'):
        return _batch('frame', 'stainless', recipe.uv_offset)
    tint = (.055, .061, .073)
    if kind == 'kitchen_island':
        tint = (.37, .38, .39) if finish == 'butcher_block' else (.038, .072, .13)
    elif kind == 'lab_bench':
        tint = (.022, .14, .39)
    elif kind == 'folding':
        tint = (.16, .16, .16)
    return _batch('frame', 'powder_coat', recipe.uv_offset, tint)


def _tilt(angle):
    c, s = cos(angle), sin(angle)
    return np.array(((1., 0., 0.), (0., c, -s), (0., s, c)))


def _legs(recipe, frame, pads, metal, boxes, x, y, z):
    t, style = recipe.leg, recipe.leg_style
    if style == 'pedestal':
        r = min(x, y) * .82
        frame.turned((0, 0, 0), [(0., r), (.014, r), (.03, r * .92), (.061, t),
                                 (.072, t), (.082, t * .86), (z - .055, t * .86), (z, r * .72)], segments=36)
        boxes.extend([CollisionGeom('foot', Box((2 * r, 2 * r, .036)), Pose((0, 0, .018))),
                      CollisionGeom('pillar', Box((2 * t, 2 * t, z)), Pose((0, 0, z / 2)))])
        return
    for i, sx in enumerate(_SIDES):
        if style == 'trestle':
            for base, height, width in ((.022, .03, 1.), (z - .016, .032, .82)):
                frame.block((sx * x, 0, base), (t * 1.15, 2 * y * width, height), .005)
            for sy in _SIDES:
                pads.turned((sx * x, sy * (y - .04), 0), [(0, .019), (.007, .021)])
            frame.block((sx * x, .18 * y, z * .31), (t, 1.6 * t, .62 * z), .004)
            pads.block((sx * x, .18 * y, z * .62), (t * 1.02, 1.62 * t, .009))
            frame.block((sx * x, .18 * y, z * .81), (t * .86, 1.45 * t, .38 * z), .003)
            boxes.extend([CollisionGeom(f'leg_{i}', Box((t, 1.6 * t, z)), Pose((sx * x, .18 * y, z / 2))),
                          CollisionGeom(f'foot_{i}', Box((1.15 * t, 2 * y, .037)), Pose((sx * x, 0, .0185)))])
            continue
        if recipe.archetype in ('workbench', 'lab_bench'):
            frame.block((sx * x, 0, z * .29), (.72 * t, y * 2, .85 * t))
        for j, sy in enumerate(_SIDES):
            center = (sx * x, sy * y, z / 2)
            length, angle = z, 0.
            if style in ('a_frame', 'folding_x'):
                reach = 1.87 if style == 'folding_x' else .77
                angle = sy * atan2(reach * y, z)
                length = (z - t * abs(sin(angle))) / cos(angle)
                dx = sy * .52 * t if style == 'folding_x' else 0
                center = (sx * x + dx, sy * y * (1 - reach / 2), z / 2)
                frame.turned(center, [(-length / 2, .5 * t), (length / 2, .5 * t)], rot=_tilt(angle), segments=14)
                pads.turned(center, [(-length / 2 + .002, .54 * t), (.028 - length / 2, .54 * t)], rot=_tilt(angle))
                if j == 0 and style == 'folding_x':
                    metal.turned((sx * x, 0, z / reach), [(-1.15 * t, .01), (1.15 * t, .01)],
                                 rot=np.array(((0, 0, 1), (0, 1, 0), (-1, 0, 0))))
            elif style == 'turned' and recipe.archetype == 'coffee':
                angle = sy * .14
                length = (z - t * abs(sin(angle))) / cos(angle)
                center = (sx * .91 * x, sy * (y - z * .07), z / 2)
                frame.turned(center, [(-length / 2, .22 * t), (.32 * length, .49 * t), (.5 * length, .5 * t)],
                             rot=_tilt(angle))
            elif style == 'turned':
                profile = [(0., .23), (.04, .25), (.45, .34), (.76, .47), (.80, .49), (.82, .49), (1., .5)]
                if recipe.archetype == 'kitchen_island':
                    profile = [(0., .34), (.08, .42), (.6, .36), (.66, .54), (.7, .42), (.73, .56), (.76, .5), (1., .5)]
                frame.turned((sx * x, sy * y, 0), [(f * z, r * t) for f, r in profile])
            else:
                if recipe.archetype == 'lab_bench' and recipe.finish == 'stainless':
                    frame.turned((sx * x, sy * y, 0), [(0, .45 * t), (z - .062, .45 * t),
                                                          (z - .057, .59 * t), (z, .59 * t)])
                elif recipe.archetype == 'workbench' and recipe.finish != 'maple':
                    frame.block(center, (.88 * t, .88 * t, z), .003)
                    frame.block((sx * x, sy * y, .6 * z), (t, t, .8 * z), .003)
                    pads.block((sx * x, sy * y, .2 * z), (1.02 * t, 1.02 * t, .009))
                else:
                    frame.block(center, (t, t, z), min(.003, .06 * t))
                if recipe.archetype in ('workbench', 'lab_bench', 'coffee'):
                    pads.block((sx * x, sy * y, .006), (t + .002, t + .002, .012))
            pose = Pose(center, (cos(angle / 2), sin(angle / 2), 0, 0))
            boxes.append(CollisionGeom(f'leg_{i}_{j}', Box((t, t, length)), pose))


def _cabinet(recipe, frame, shelf_finish, hardware, x, y, z):
    # Open side shelves flanking a recessed pair of shaker doors.
    t = recipe.leg
    shelf = .14 * z
    slats = max(4, round(y * 2 / .068))
    for j in range(slats):
        shelf_finish.block((0, y * (2 * j + 1 - slats) / slats, shelf), (2 * x, y * 1.89 / slats, .026), .002)
    for s in _SIDES:
        frame.block((s * x, 0, shelf - .013), (t * .62, 2 * y, .043))
    if recipe.finish == 'butcher_block':
        return
    w, h = max(.73 * x, 3.25 * t), z - recipe.apron - shelf - .018
    mid = shelf + .013 + h / 2
    frame.block((0, 0, mid), (w, 2 * y, h))
    for s in _SIDES:
        for xx in (s * (w / 2 - t * .33), s * (.004 + t * .33)):
            frame.block((xx, -y - .01, mid), (.66 * t, .021, h))
        for zz in (mid - h / 2 + t * .4, mid + h / 2 - t * .4):
            frame.block((s * (w / 4 + .002), -y - .01, zz), (w / 2 - 1.32 * t - .004, .021, .8 * t))
        hardware.turned((s * .38 * t, -y - .02, mid + h * .28), [(0, .009), (.019, .008), (.029, .016), (.033, .013)],
                        rot=_tilt(pi / 2))


def _drawers(recipe, frame, metal, x, y, z):
    height = max(.085, recipe.apron)
    span = 2 * x / recipe.drawers
    for i in range(recipe.drawers):
        cx, cy, cz = -x + span * (i + .5), -y - .016, z - height / 2
        frame.block((cx, cy, cz), (span - .005, .024, height - .006), .0025)
        length = min(.18, .57 * span)
        for sign in _SIDES:
            metal.block((cx + sign * length * .43, cy - .024, cz), (.009, .026, .009))
        metal.block((cx, cy - .04, cz), (length, .012, .012), .003)


def _fasteners(recipe, metal, pads, x, y, z):
    """Socket heads, rubber levelling pads and folding cross-braces."""
    t = recipe.leg
    for sx, sy in product(_SIDES, repeat=2):
        if recipe.leg_style == 'square':
            for zz in (z - max(.018, recipe.apron * .5), .29 * z):
                tube = recipe.archetype == 'lab_bench' and recipe.finish == 'stainless'
                extent = (.59 if zz > z - .057 else .45) if tube else .5
                cap = (sx * x, sy * (y + t * extent), zz)
                metal.turned(cap, [(-.001, .007), (.002, .007), (.004, .005)],
                             rot=_tilt(-sy * pi / 2), segments=10)
                pads.turned(cap, [(.004, .003), (.0044, .0027)], rot=_tilt(-sy * pi / 2), segments=6)
        elif recipe.leg_style in ('folding_x', 'a_frame'):
            # Diagonal folding stays meet a centre rail on the underside.
            crossed = recipe.leg_style == 'folding_x'
            x0 = sx * x + (sy * .52 * t if crossed else 0)
            y0 = sy * y * (1 - (.62 * (1.87 if crossed else .77)))
            start = np.array((x0, y0, z * .62))
            delta = np.array((x0 * .39, y0, z - .025)) - start
            length = np.linalg.norm(delta)
            axis = delta / length
            rot = np.array(((axis[2], 0, axis[0]), (0, 1, 0), (-axis[0], 0, axis[2])))
            metal.turned(start, [(0, .006), (length, .006)], rot=rot, segments=10)
            metal.block((x0 * .39, y0, z - .014), (.023, .017, .028))


def _linen(recipe):
    finish = recipe.layer_material or ('linen_oatmeal' if recipe.layer == 'cloth' else 'linen_grey')
    if not isinstance(finish, str) or finish not in _LINEN:
        return _batch('cloth', finish, recipe.uv_offset)
    return _batch('cloth', 'woven_linen', recipe.uv_offset, _LINEN[finish])


def _cloth(cloth, hem, w, d, h):
    """A hemmed runner with shallow flutes extending down the long sides."""
    drop = .14
    cloth.block((0, 0, h + .00065), (w + .006, d + .006, .0012), .0005)
    xs = np.linspace(-w / 2 - .003, w / 2 + .003, round(w / .009))
    for sign in _SIDES:
        # Folded binding along the short edge and two inlaid woven stripes
        # above the hem. The skirts are decoration and never collide.
        hem.block((sign * (w / 2 - .005), 0, h + .0014), (.015, d + .006, .0007), .0003)
        folds = .011 * np.sin(39 * xs + sign * np.sin(11 * xs)) + .005 * np.cos(57 * xs)
        for height, fabric, lip in ((0, cloth, 0), (.38, cloth, 0), (.71, cloth, 0),
                                    (.74, hem, 0), (.78, cloth, 0), (.85, hem, 0),
                                    (.94, cloth, 0), (1, hem, .0015)):
            ys = sign * (d / 2 + .003 + (.018 + folds) * height**2 + lip)
            zs = h + .0005 - height * (drop + folds * .22)
            row = np.column_stack((xs, ys, zs))
            if height:
                for j in range(1, len(row)):
                    quad = np.asarray((last[j - 1], last[j], row[j], row[j - 1]))[::sign]
                    n = np.cross(quad[1] - quad[0], quad[3] - quad[0])
                    fabric.patch(quad, np.column_stack((quad[:, 0], quad[:, 2])), n)
            last = row


def table_link(recipe):
    w, d, h = recipe.size
    t, z, apron = recipe.leg, h - recipe.top, recipe.apron
    x, y = (w - t) * .445, (d - t) * .44
    species = recipe.finish
    if species == 'butcher_block':
        species = 'maple' if recipe.archetype == 'workbench' else 'walnut'
    # A warm oil finish on workbench maple and a honey stain on office oak.
    tint = None if recipe.top_material else {
        ('workbench', 'maple'): (.94, .80, .61),
        ('office_desk', 'oak'): (.98, .98, .84),
    }.get((recipe.archetype, species))
    top = _batch('top', recipe.top_material or species, recipe.uv_offset, tint)
    frame = _frame(recipe, top)
    edge = top
    if recipe.edge_material is not None:
        edge = _batch('edge', recipe.edge_material, recipe.uv_offset)
    elif recipe.finish in ('laminate', 'melamine'):
        tint = top.material.base_color
        edge = Mesh('edge', replace(top.material, name='edge', base_color=(*(v * .83 for v in tint[:3]), 1)),
                    top.tile, recipe.uv_offset)
    pads, metal = Mesh('pads', _RUBBER, 1., (0, 0)), Mesh('hardware', _CHROME, 1., (0, 0))
    batches = [top, frame, edge, pads, metal]
    size, center = (w, d, recipe.top), (0, 0, h - recipe.top / 2)
    boxes = [CollisionGeom('top', Box(size), Pose(center))]
    end_grain, strips = None, ()
    if species in ('maple', 'oak', 'walnut') and not (recipe.top_material or recipe.edge_material):
        if tint is None:
            tint = (.44, .32, .29) if species == 'walnut' else (.96, .96, .97)
        end_grain = _batch('end_grain', 'wood_end_grain', recipe.uv_offset, tint)
        batches.append(end_grain)
        if recipe.finish == 'butcher_block':
            strips = _strips(min(w, d), top, end_grain, batches, maple=species == 'maple')
    top.block(center, size, recipe.edge_radius, edge=edge, rounded=recipe.edge_profile == 'round',
              end_grain=end_grain, strips=strips)
    _legs(recipe, frame, pads, metal, boxes, x, y, z)
    if apron:
        for sign in _SIDES:
            frame.block((0, sign * (y - .01), z - apron / 2), (2 * x, .02, apron))
            if recipe.leg_style not in ('trestle', 'folding_x'):
                frame.block((sign * (x - .01), 0, z - apron / 2), (.02, 2 * y, apron))
    if recipe.archetype == 'kitchen_island':
        shelf = top
        if recipe.finish != 'butcher_block':
            shelf = frame if recipe.frame_material else _batch('shelf', 'oak', recipe.uv_offset)
            batches.append(shelf)
        _cabinet(recipe, frame, shelf, metal, x, y, z)
    if recipe.archetype == 'coffee' and recipe.finish == 'granite':
        metal.block((0, 0, z - .008), (w - .007, d - .007, .016), .002)
    if recipe.archetype in ('workbench', 'lab_bench', 'folding'):
        _fasteners(recipe, metal, pads, x, y, z)
    if recipe.archetype == 'workbench' and recipe.finish == 'maple':
        # Wooden tail vise and sliding tommy bar, under the front overhang.
        xx = -.55 * x
        frame.block((xx, -y - .013, z - .056), (.55 * x, .035, .11), .004)
        metal.turned((xx, -y - .03, z - .054), [(0, .031), (.012, .031), (.014, .019), (.044, .019)],
                     rot=_tilt(pi / 2))
        frame.turned((xx, -y - .06, z - .054), [(-.189, .013), (-.178, .013), (-.175, .009),
                                                  (.025, .009), (.028, .013), (.036, .013)])
    if recipe.archetype == 'office_desk':
        # Flush cable port: no holes through the support collider.
        for sx in _SIDES:
            p = (sx * .81 * x, y * .86, h - .001)
            metal.turned(p, [(-.002, .034), (.001, .034), (.0015, .032)], segments=28)
            pads.turned(p, [(.0011, .03), (.0017, .03)], segments=28)
            frame.block((p[0], p[1] + .014, h + .0009), (.039, .013, .0008))
    if recipe.drawers:
        _drawers(recipe, frame, metal, x, y, z)
    if recipe.modesty_panel:
        frame.block((0, y - .04, z * .69), (1.96 * x, .016, .51 * z), .003)
    if recipe.archetype in ('workbench', 'lab_bench'):
        frame.block((0, y, .29 * z), (2 * x, t * .7, t * .85))
        if recipe.finish == 'maple':
            frame.block((0, -y, .29 * z), (2 * x, t * .7, t * .85))
    if recipe.layer:
        cloth = _linen(recipe)
        if recipe.layer == 'cloth':
            rgb = tuple(.53 * x for x in cloth.material.base_color[:3])
            binding = replace(cloth.material, name='hem', base_color=(*rgb, 1.))
            hem = Mesh('hem', binding, cloth.tile, recipe.uv_offset)
            _cloth(cloth, hem, w, d, h)
            batches.append(hem)
        else:
            cloth.block((0, -.17 * d, h + .002), (min(w * .8, .44), min(d * .57, .31), .004),
                        .0017, rounded=True, corner_radius=.021)
        batches.append(cloth)
    visuals = tuple(batch.visual() for batch in dict.fromkeys(batches) if batch.faces)
    if sum(len(geom.geometry.faces) for geom in visuals) > 20_000:
        raise ValueError('Detailed table exceeds 20k triangles; reduce size or choose a larger tile')
    return Link('base', visuals=visuals, collisions=tuple(boxes))
