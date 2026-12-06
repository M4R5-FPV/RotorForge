"""Render the existing Whoop assembly without rebuilding its CAD geometry."""
from ..render_presets import source_palette, hardware_surface
from . import document, parameters as model
from .references import COLORS
from . import finishes


def visible_parts(settings):
    return [(role, obj) for role, obj in document.components(settings).items()
            if obj.ViewObject.Visibility and not obj.Shape.isNull()]


def _spinning_prop(p, role, base, alpha):
    name = role.removeprefix('WhoopPropeller')
    centres = model.motors(p)
    if name not in centres:
        return None  # Older aggregate references are rendered as ordinary meshes.
    x, y = centres[name]
    hub = max(.65, p.prop*.075)
    r = (model.motor_reference_dimensions(p)[0] if p.detail_motors else
         (p.motor_ref_d or p.motor_pad_d))/2
    shaft = min((p.motor_shaft_d or (1 if p.prop<=40 else 1.5 if p.prop<63.5 else 3))/2,
                hub*.75, r*.45)
    return dict(center=[x*.001, y*.001, model.reference_prop_z(p)*.001],
                radius=p.prop*.0005, hub=hub*.001, hub_height=p.prop_hub_h*.001,
                bore=shaft*.001, color=base, detailed=p.detail_props, alpha=alpha,
                optics=finishes.prop_render_optics(p))


def scene_payload(settings, parts, options):
    p = document.read(settings)
    result, props = [], []
    metal_colours = {COLORS[key] for key in ('WhoopMotorMetal', 'WhoopMotorCopper',
                    'WhoopAIOMetal', 'WhoopAIOPads', 'WhoopBatteryContacts', 'WhoopBatteryFoil',
                    'WhoopCameraMetal', 'WhoopAntennaWhip', 'WhoopFasteners', 'WhoopFastenerNuts')}
    for role, obj in parts:
        faces = obj.Shape.Faces
        view = obj.ViewObject
        base, colors = source_palette(view, len(faces))
        alpha = 1-float(view.Transparency)/100
        prop = role.startswith('WhoopPropeller')
        optics = finishes.prop_render_optics(p) if prop else None
        if prop and p.detail_props and p.prop_colour!=finishes.ORIGINAL:
            base,transparency=finishes.prop_finish(p);colors=();alpha=1-transparency/100
        surface = ('metal' if hardware_surface(role, obj.PropertiesList) or role=='WhoopAIOFasteners'
                   else 'prop' if prop else 'generic')
        if prop and options.get('spinning') and options.get('blur', 0)>0:
            spin = _spinning_prop(p, role, base, alpha)
            if spin is not None:
                props.append(spin)
                continue
        verts, tris, groups, mats, indices = [], [], [], [], {}
        for i, face in enumerate(faces):
            color = colors[i] if len(colors)==len(faces) else base
            planar = type(face.Surface).__name__=='Plane'
            bell = role in ('WhoopMotor'+name for name in model.MOTORS) and p.motor_colour!=finishes.ORIGINAL and color==finishes.motor_finish(p)
            metal = bell or surface=='metal' or (not prop and not document.printable(role) and color in metal_colours)
            finish = 'motor_bell' if bell else 'metal' if metal else surface
            key = (color, finish, metal)
            if key not in indices:
                indices[key] = len(mats)
                mats.append(dict(color=color, kind='plain', metal=metal, surface=finish))
            points, triangles = face.tessellate(options['deflection'])
            start = len(verts)
            verts.extend((float(v.x)*.001, float(v.y)*.001, float(v.z)*.001) for v in points)
            for tri in triangles:
                if len(set(tri)) != 3:continue
                tris.append([start+int(k) for k in tri])
                groups.append([indices[key], not planar])
        if tris:
            result.append(dict(name=obj.Label, role=role, vertices=verts, triangles=tris,
                               groups=groups, materials=mats, alpha=alpha, angle=0.,
                               side=False, surface=surface, optics=optics))
    if not result and not props:raise ValueError('No visible renderable parts in the selected Whoop.')
    return dict(parts=result, propellers=props, options=options, texture='', edge_texture='',
                tile=.008, texture_opacity=0.)
