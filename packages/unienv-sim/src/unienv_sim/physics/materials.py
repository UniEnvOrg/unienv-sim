"""Representative dry, room-temperature material priors, SI units.

Density references below identify material families, not test certificates.
Friction is pair dependent (see OpenStax University Physics I, table 6.1,
https://openstax.org/books/university-physics-volume-1/pages/6-2-friction).
Contact values are rounded modelling estimates for dry contact, including
low-speed restitution, not measured constants for every pair or finish.
"""
from dataclasses import dataclass, replace
from types import MappingProxyType


@dataclass(frozen=True)
class PhysicalMaterial:
    density: float  # kg/m³
    static_friction: float
    dynamic_friction: float
    restitution: float
    source: str


_WOOD = 'USDA Wood Handbook, FPL-GTR-282 (2021), ch. 5, 12'
_BUILDING = 'ASHRAE Handbook Fundamentals (2021), ch. 26, thermal properties of building materials'
_METAL = 'ASM Handbook, vols. 1 and 2, properties of irons, steels and nonferrous alloys'
_POLYMER = 'Brydson, Plastics Materials, 7th ed., ABS and elastomers'
_FIBRE = 'ASHRAE Handbook Fundamentals (2021), ch. 26, insulation and finish materials'
_PAPER = 'Biermann’s Handbook of Pulp and Paper, 3rd ed., vol. 2, paper properties'
MATERIALS = MappingProxyType({
    'hardwood': PhysicalMaterial(700, .50, .30, .35, _WOOD),
    'softwood': PhysicalMaterial(450, .50, .30, .30, _WOOD),
    'laminate': PhysicalMaterial(800, .45, .30, .25, _WOOD),
    # Unspecified species or engineered wood: density between the two families above.
    'wood': PhysicalMaterial(600, .50, .30, .30, _WOOD),
    'ceramic_tile': PhysicalMaterial(2300, .60, .40, .40, _BUILDING),
    'carpet': PhysicalMaterial(200, .75, .60, .05, _FIBRE),
    'concrete': PhysicalMaterial(2300, .80, .60, .25, _BUILDING),
    'painted_drywall': PhysicalMaterial(800, .55, .40, .15, _BUILDING),
    'glass': PhysicalMaterial(2500, .94, .40, .50, _BUILDING),
    'steel': PhysicalMaterial(7850, .60, .30, .50, _METAL),
    'aluminium': PhysicalMaterial(2700, .61, .47, .40, _METAL),
    'abs': PhysicalMaterial(1050, .40, .30, .35, _POLYMER),
    'rubber': PhysicalMaterial(1100, 1., .80, .65, _POLYMER),
    'fabric': PhysicalMaterial(300, .65, .50, .08, _FIBRE),
    'cardboard': PhysicalMaterial(500, .55, .40, .10, _PAPER),
    'paper': PhysicalMaterial(800, .50, .35, .10, _PAPER),
})


def material_class(name):
    if not isinstance(name, str) or name not in MATERIALS:
        raise ValueError(f'Unknown material_class {name!r}')
    return MATERIALS[name]


@dataclass(frozen=True)
class ContactCompliance:
    """Per-contact, force-based normal spring (N/m) and damper (N·s/m)."""
    stiffness: float
    damping: float
    priority: int
    impedance: float

    @classmethod
    def parse(cls, data):
        if not isinstance(data, dict) or data.keys() != {'stiffness', 'damping', 'priority', 'impedance'}:
            raise ValueError('physics.compliance requires stiffness, damping, priority and impedance')
        c = cls(**data)
        # Coefficients must fit normal, positive PhysX float32 values.
        if (any(type(x) not in (int, float) or not 1.2e-38 <= x <= 3.4e38
                for x in (c.stiffness, c.damping, c.impedance))
                or type(c.priority) is not int or not 0 < c.priority <= 2147483647
                or not .0001 <= c.impedance <= .9999):
            raise ValueError('Invalid contact compliance: expected positive coefficients, positive integer priority '
                             'and impedance in [0.0001, 0.9999]')
        return c

    def apply(self, contact, mass):
        if contact.restitution not in (None, 0):
            raise ValueError('Contact compliance requires zero or absent restitution')
        native = contact.backends.get('mujoco', {})
        # The MJCF importer also reports compiled defaults for un-authored fields.
        defaults = {'priority': 0, 'solref': (.02, 1.), 'solimp': (.9, .95, .001, .5, 2.)}
        if any(native.get(k, v) != v for k, v in defaults.items()) or 'physx' in contact.backends:
            raise ValueError('Contact compliance conflicts with native contact tuning')
        # At zero acceleration with constant impedance d, the elliptic normal
        # row of a free body against a fixed surface has force m*(K*x+B*v)/(1-d).
        scale = (1 - self.impedance) / mass
        mj = dict(native, priority=self.priority, solimp=(self.impedance, self.impedance, .001, .5, 2.),
                  solref=(-scale * self.stiffness, -scale * self.damping))
        px = {'compliant_contact_stiffness': self.stiffness, 'compliant_contact_damping': self.damping}
        return replace(contact, restitution=0., backends=dict(contact.backends, mujoco=mj, physx=px))


def validate_physics(data):
    """Validate package compliance or hierarchical material-class defaults."""
    def visit(row, children):
        if not isinstance(row, dict) or not row or row.keys() - {'material_class', *children[:1]}:
            raise ValueError('Invalid material_class override')
        if 'material_class' in row:
            material_class(row['material_class'])
        if children and children[0] in row:
            entries = row[children[0]]
            if not isinstance(entries, dict) or not entries or not all(entries):
                raise ValueError('Expected named material_class overrides')
            for entry in entries.values():
                visit(entry, children[1:])
    if isinstance(data, dict) and 'compliance' in data:
        ContactCompliance.parse(data['compliance'])
        # This calibration is for a whole pad, not individual link overrides.
        if len(data) != 1:
            raise ValueError('Contact compliance cannot be mixed with material_class defaults')
    else:
        visit(data, ('links', 'colliders'))
    return data


def apply_physics(ir, physics, *, implicit_mass=()):
    """Fill absent properties without mutating the source. Return IR and field provenance.

    The shared contact model exposes one sliding coefficient, hence kinetic
    friction. Per-collider densities are integrated before combining inertias.
    ``implicit_mass`` identifies importer fallbacks, never user-specified masses.
    """
    from ..assets._resources import replace_ir, resolve
    from ..assets.repair import inertia_from_collisions
    from ..assets.ir import Plane

    validate_physics(physics)
    compliance = ContactCompliance(**physics['compliance']) if 'compliance' in physics else None
    if compliance and (sum(bool(l.collisions) for l in ir.links) != 1 or ir.joints):
        raise ValueError('Contact compliance requires a single rigid body with colliders')
    overrides = physics.get('links', {})
    if overrides.keys() - {l.name for l in ir.links}:
        raise ValueError('Unknown physics link')
    provenance, links = {}, []
    for link in ir.links:
        row = overrides.get(link.name, {})
        base = row.get('material_class', physics.get('material_class'))
        entries = row.get('colliders', {})
        if entries.keys() - {g.name for g in link.collisions}:
            raise ValueError(f'Unknown physics collider on {link.name}')
        collisions, densities = [], {}
        for geom in link.collisions:
            name = entries.get(geom.name, {}).get('material_class', base)
            if name:
                densities[geom.name] = name
                mat = MATERIALS[name]
                changes = {}
                for key, value in [('friction', mat.dynamic_friction), ('restitution', mat.restitution)]:
                    if getattr(geom.contact, key) is None:
                        changes[key] = value
                        provenance[f'{link.name}/{geom.name}/{key}'] = f'derived:material_class:{name}'
                if changes:
                    geom = replace(geom, contact=replace(geom.contact, **changes))
            if compliance:
                if not link.inertial or not link.inertial.mass > 0 or link.name in implicit_mass:
                    raise ValueError('Contact compliance requires an explicit positive mass')
                geom = replace(geom, contact=compliance.apply(geom.contact, link.inertial.mass))
                provenance[f'{link.name}/{geom.name}/compliance'] = 'derived:physics:compliance'
            collisions.append(geom)
        inertial = link.inertial
        solids = [g for g in collisions if not isinstance(g.geometry, Plane)]
        if (solids and not link.fixed_massless and (inertial is None or link.name in implicit_mass)
                and all(g.name in densities for g in solids)):
            inertial, _ = inertia_from_collisions(solids, None, resource=lambda ref: resolve(ir, ref),
                densities={key: MATERIALS[name].density for key, name in densities.items()})
            provenance[f'{link.name}/mass'] = sorted({f'derived:material_class:{densities[g.name]}' for g in solids})
        links.append(replace(link, inertial=inertial, collisions=tuple(collisions)))
    return (replace_ir(ir, links=tuple(links)) if provenance else ir), provenance
