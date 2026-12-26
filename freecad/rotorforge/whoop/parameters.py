"""Pure metric parameter model. No dependency on FreeCAD or modular frames."""
from dataclasses import dataclass, field, asdict, replace
import math, json
from contextlib import contextmanager
from contextvars import ContextVar
from functools import wraps
from copy import copy
from .finishes import APPEARANCE_FIELDS, MOTOR_CHOICES, PROP_CHOICES, ANTENNA_CHOICES, HOLDER_CHOICES, PRINTED_FINISHES

# Scoped pure-coordinate cache. Default lifetime is one operation; an editor
# may retain one geometry-keyed cache across non-geometric edits. Validation
# itself always includes the full parameter snapshot. Never cache CAD objects.
_evaluation = ContextVar('whoop_evaluation', default=None)

@contextmanager
def evaluation_scope(p, cache=None):
    current = _evaluation.get()
    if current is not None and current[0] is p:
        yield
        return
    token = _evaluation.set((p, {} if cache is None else cache))
    try:
        yield
    finally:
        _evaluation.reset(token)


def _memo_profile(fn):
    @wraps(fn)
    def evaluate(p, *args, **kwargs):
        scope = _evaluation.get()
        if scope is None or scope[0] is not p:
            return fn(p, *args, **kwargs)
        key = (fn, args, tuple(sorted(kwargs.items())))
        cache = scope[1]
        if key not in cache:
            cache[key] = fn(p, *args, **kwargs)
        # These profiles are flat lists of immutable coordinate tuples.
        # Preserve the existing fresh-list/dict contract for callers.
        return copy(cache[key])
    return evaluate


PAD_SHAPES = ('Round', 'Rounded bolt pattern', 'Lobed bolt pattern', 'Hexagonal', 'Rounded triangle', 'Rounded square', 'Smooth lobed')
INFILL_FIELDS = (('fill_centre','Central AIO gap'), ('fill_front','Front guard gap'), ('fill_rear','Rear guard gap'), ('fill_left','Left guard gap'), ('fill_right','Right guard gap'), ('fill_fl','Front-left AIO-to-duct gap'), ('fill_fr','Front-right AIO-to-duct gap'), ('fill_rl','Rear-left AIO-to-duct gap'), ('fill_rr','Rear-right AIO-to-duct gap'))
BRIDGE_TIE_FIELDS = (('tie_front','Front','FL','FR'), ('tie_rear','Rear','RL','RR'),
                     ('tie_left','Left','FL','RL'), ('tie_right','Right','FR','RR'))
INFILL_STYLES = ('Solid fill', 'Crossed struts', 'Solid fill + crossed struts')
INFILL_STYLE_FIELDS = tuple((k+'_style',label+' style') for k,label in INFILL_FIELDS)
MAX_REINFORCEMENT_HEIGHT = 45.0

PROFILES = ('Flat', 'Print-optimized ramp', 'Curved')
SUPPORT_PATTERNS = ('Radial', 'Angled pairs')
SUPPORT_ATTACHMENTS = ('Lower rim (automatic)', 'Outer duct wall', 'Straight to duct')
# Individual fields are sparse: an omitted field inherits the current global value.
# Offsets are signed world-plan angles relative to the generated nominal spoke.
SUPPORT_OVERRIDE_FIELDS = {
    'root_angle': ('Pad-end angle offset (°)', -180., 180., 1.),
    'duct_angle': ('Duct-end angle offset (°)', -180., 180., 1.),
    'support_width': ('Support width', .3, 10., .1),
    'support_tip_width': ('Width at guard', .3, 10., .1),
    'support_h': ('Support thickness', .3, 45., .1),
    'support_end_h': ('Height at guard', .3, 45., .1),
    'support_sweep': ('Sweep / curvature', -30., 30., .5),
    'support_attach_z': ('Joint Z / underside overlap', 0., 30., .1),
    'support_outer_height': ('Outer reinforcement height (0 = full duct)', 0., 45., .1),
    'support_outer_depth': ('Outer reinforcement depth', .3, 5., .1),
    'support_pair_fillet': ('Pair root fillet radius', 0., 3., .1),
    'support_taper': ('Taper this strut',),
    'support_junctions': ('Widen junctions',),
    'support_ribs': ('Add reinforcement rib',),
    'rib_width': ('Rib width', 0., 6., .1),
    'rib_h': ('Rib height', 0., 45., .1),
}
SUPPORT_ANGLE_FIELDS = ('root_angle','duct_angle')

AIO_FASTENING = ('Through screws and nuts', 'Top screws into plastic')
# Stable serialized values; display wording is independent of existing projects.
AIO_FASTENING_LABELS = dict(zip(AIO_FASTENING, ('Bottom-up screws + top nuts', 'Top-down screws into plastic')))
BATTERY_MOUNTS = ('Screw-on (shared AIO holes)', 'Integrated')
BATTERY_HOLDER_STYLES = ('Twin bands', 'Compact ladder', 'Open rung cradle', 'Frame ladder', 'Suspended ladder')
BATTERY_REINFORCEMENT_STYLES = ('None',) + INFILL_STYLES
SCULPTED_CANOPY='Sculpted canopy'
FLEX_CANOPY=SCULPTED_CANOPY  # legacy internal aliases
SHELL_CANOPY=SCULPTED_CANOPY
SIDE_CANOPY='Side-screw shell'  # saved-project migration only
OPEN_CANOPY='Open structural canopy'
ARCH_CANOPY='Twin-arch lens canopy'
TRUSS_CANOPY=ARCH_CANOPY  # internal compatibility alias
TRUSS_RETENTION=('Side screws','Lens press fit')
SCREWLESS_CAMERAS=('BETAFPV C03',)
CAMERA_MOUNTS=('Auto','Side screws','Press fit')
TRIPOD_CANOPY='Three-point channel lens canopy'
SPLIT_CANOPY="Vented shell + 3-point cradle"
CANOPY_STYLES=('None',SPLIT_CANOPY)
VENT_SHAPES=('Rounded slots','Ellipses','Rectangles','Hexagons','Circles','Closed')
VENT_LIMITS={'side':(2.4,7.,.8,1.8),'rear':(3.,11.,.8,2.2)}
SIDE_SHAPES=('Follow panel',)+VENT_SHAPES
FIN_OPTIONS=('None','Centre fin','Twin fins')

def rear_vent_rows(p):
    """Fit whole rows into the back panel, retaining a web around the angled bore."""
    if p.canopy_rear_shape=='Closed' or not p.canopy_vent_scale:return ()
    w=p.canopy_rear_width*p.canopy_vent_scale
    web=max(.8,2*p.extrusion)
    lo,hi=4.95+w/2,14.05-w/2
    bands=[(lo,hi)]
    if antenna_enabled(p):
        a=math.radians(p.canopy_antenna_angle)
        gap=w/2+web+p.canopy_antenna_bore/(2*math.cos(a))
        z=p.canopy_antenna_height
        bands=[(lo,min(hi,z-gap-1.25*max(p.canopy_wall,p.canopy_strip_h)*math.tan(a))),
               (max(lo,z+gap),hi)]
    pitch=w+web
    for n in range(min(5,int(p.canopy_rear_count)),0,-1):
        for step in (max(3.,pitch),pitch):
            for centre in (9.,(lo+hi)/2):
                rows=tuple(centre+(i-(n-1)/2)*step for i in range(n))
                if all(any(a<=z<=b for a,b in bands) for z in rows):return rows
        rows=[]
        for a,b in bands:
            count=min(n-len(rows),max(0,1+math.floor((b-a+1e-8)/pitch)))
            rows.extend((a+b)/2+(i-(count-1)/2)*pitch for i in range(count))
        if len(rows)==n:return tuple(rows)
    return ()

PROP_DIRECTIONS = ('Props in', 'Props out')
AIO_CONNECTIONS = ('Solder pads', 'Motor connectors')
REFERENCE_FIELDS = (('detail_motors','Detailed motors'), ('detail_props','Detailed propellers'), ('detail_aio','Detailed AIO'), ('detail_battery','Detailed battery'), ('detail_camera','Detailed FPV camera'), ('detail_antenna','Detailed VTX antenna'))

TEMPLATES = ('Diamond', 'Perimeter', 'Continuous braces', 'Reinforced web')

# Nominal editable grams, independent of presentation geometry.
MASS_FIELDS = ('mass_motor','mass_prop','mass_aio','mass_camera','mass_vtx',
               'mass_battery','mass_motor_screw','mass_aio_fastener','mass_canopy_fastener','mass_top_aio','mass_top_canopy','mass_holder_screw','mass_camera_screw','mass_other')

# No geometry algorithm consumes these three finishing values.
MASS_ONLY_FIELDS = ('material','density','target_mass')

MOTORS = ('FL','FR','RL','RR')
POSTS = ('Front','Right','Rear','Left')
AIO_MOUNT_FIELDS = tuple((f'aio_mount_{k.lower()}', k) for k in POSTS)
AIO_PLATFORM_FIELDS = tuple((f'aio_platform_{k.lower()}', k) for k in POSTS)
MATERIALS = {'PP':0.90,'ASA':1.07,'PETG':1.27,'PA12':1.02,'PA-CF':1.15,'Custom':0.90}
# Multi-size regression fixtures; not exposed as editor choices.
PRESETS = {'65 mm / 31 mm':(65,31,6.6,4.0,1.3,1.2,0.8,5,12,52),
           '75 mm / 40 mm':(75,40,7.6,5.5,1.4,1.4,0.8,6,12,60),
           '85 mm / 51 mm':(85,51,9,6.6,1.5,1.6,0.9,7,14,65),
           '2 inch':(95,50.8,15.2,9,1.8,2,1.2,9,18,65),
           '2.5 inch':(118,63.5,19.5,12,2.2,2.5,1.4,12,23,75),
           '3 inch':(140,76.2,19.5,12,2.8,3,1.6,15,28,85),
           '3.5 inch':(160,88.9,25.2,16,3,3.5,1.8,18,32,90)}

def defaults_links():
    pairs=[('Front','Right'),('Right','Rear'),('Rear','Left'),('Left','Front'),
           ('FL:ring:Front','Front'),('FL:ring:Left','Left'),
           ('FR:ring:Front','Front'),('FR:ring:Right','Right'),
           ('RL:ring:Rear','Rear'),('RL:ring:Left','Left'),
           ('RR:ring:Rear','Rear'),('RR:ring:Right','Right'),
           ('FL:ring:FR','FR:ring:FL'),('RL:ring:RR','RR:ring:RL'),
           ('FL:ring:RL','RL:ring:FL'),('FR:ring:RR','RR:ring:FR')]
    return [dict(start=a,end=b,width=0,height=0,bend=0,rib=True) for a,b in pairs]

def structure_template(name):
    """Editable links; every AIO post and guard has a load path."""
    base=defaults_links()
    if name=='Diamond':return base
    if name=='Perimeter':return base[4:]
    if name=='Continuous braces':
        rows=base[4:]
        # Short curved braces join each post to two adjacent guards.
        for row in rows[:8]:
            row['bend']=.6 if row['start'].startswith(('FL','RR')) else -.6
        return rows
    if name=='Reinforced web':
        rows=base
        for a,b in [('Front','Rear'),('Left','Right')]:
            rows.append(dict(start=a,end=b,width=0,height=0,bend=0,rib=True))
        return rows
    raise ValueError('Unknown structural template')

@dataclass
class Parameters:
    front_spacing: float=53.033
    rear_spacing: float=53.033
    length: float=53.033
    front_shift: float=0
    rear_shift: float=0
    prop: float=40
    clearance: float=1.0
    wall: float=0.8
    guard_height: float=6
    guard_wall_tilt: float=0  # wall inclination from vertical; bottom opening stays fixed
    guard_z: float=0
    inlet_flare: float=0
    outlet_flare: float=0
    upper_rim_extra: float=0.2
    upper_rim_height: float=0.6
    lower_rim_extra: float=0.2
    lower_rim_height: float=0.6
    top_lip_enabled: bool=False
    top_lip_extension: float=0.6  # added radial material at the top
    top_lip_thickness: float=0.4  # full-extension band below the top
    top_lip_taper: float=0.6  # underside transition into original wall
    # Flat preserves legacy geometry. Non-flat profiles support signed motor platform Z.
    structure_profile: str='Flat'
    smooth_struts: bool=True  # continuous curved faces; sectional fallback remains selectable
    guard_lift: float=1.2
    motor_pad_z: float=0
    support_attach_z: float=0.25  # side Z or underside joint penetration
    bridge_attach_z: float=0.25
    support_end_h: float=1.0
    vertical_curve: float=1.0  # blend linear ramp into curved profile
    junction_extra: float=0.35  # extra width at end of loft
    junction_length: float=2.0
    # Motor pad, spokes and prop plane
    motor_pad_shape: str='Round'
    motor_pad_d: float=7.6
    motor_pad_h: float=1.4
    motor_mount: str='3-hole'
    motor_pattern: float=5.5  # bolt circle diameter for 3-hole, square pitch for 4-hole
    motor_hole: float=1.4
    motor_rotation: float=0
    motor_hole_layout: str='Mirrored'
    motor_bore: float=2
    motor_bore_shape: str='Round'
    motor_base_d: float=7.0  # actual stationary motor base, not rotating bell
    motor_screw_protection: bool=False
    motor_head_d: float=2.4
    motor_foot_wall: float=0.55
    motor_foot_h: float=0.8
    support_attachment: str=SUPPORT_ATTACHMENTS[0]
    support_outer_height: float=0.0  # 0 = full duct height
    support_outer_depth: float=0.8
    support_pattern: str=SUPPORT_PATTERNS[0]
    support_pair_count: int=3  # independent of radial support count
    support_pair_rotation: float=0.0  # additional rotation in local motor coordinates
    support_pair_root_angle: float=32.0  # half-angle from the bolt lobe
    support_pair_duct_angle: float=30.0  # half-angle at duct
    support_pair_fillet: float=0.5  # 0 disables root fillets
    support_overrides: dict=field(default_factory=dict)  # pattern:motor:slot -> sparse settings
    support_count: int=3
    support_layout: str='Mirrored inward'
    support_rotation: float=0
    support_width: float=1.4
    support_taper: bool=False  # uniform width and thickness unless requested
    support_junctions: bool=False  # optional local widening on motor spokes
    support_ribs: bool=False  # separate from ribs on custom structural links
    support_tip_width: float=1.2
    support_h: float=1.2
    support_sweep: float=0
    rib_width: float=0.65
    rib_h: float=0.5
    prop_z: float=4.5
    # AIO
    aio_x: float=0
    aio_y: float=0
    aio_pitch_x: float=25.5
    aio_pitch_y: float=25.5
    aio_rotation: float=45
    aio_w: float=29
    aio_l: float=29
    aio_h: float=2
    aio_mount_front: bool=True
    aio_mount_right: bool=True
    aio_mount_rear: bool=True
    aio_mount_left: bool=True
    aio_guard_relief: bool=False  # opt-in external clearance, never cut the throat
    aio_guard_clearance_xy: float=0.2
    aio_guard_clearance_z: float=0.0
    aio_platform_front: bool=False
    aio_platform_right: bool=False
    aio_platform_rear: bool=False
    aio_platform_left: bool=False
    aio_platform_width: float=.8
    aio_platform_height: float=.8
    post_d: float=3.6
    post_h: float=3
    post_hole: float=1.8
    aio_fastening: str=AIO_FASTENING[0]
    post_pilot_d: float=1.2
    post_top_depth: float=1.5
    post_bottom_depth: float=1.0
    aio_nut_af: float=0.0  # across flats; zero keeps the original scaled reference
    aio_nut_h: float=0.0  # zero keeps the original scaled reference
    aio_thread_extra: float=0.0  # additional shaft beyond the nut
    bridge_width: float=1.5
    bridge_h: float=1.2
    links: list=field(default_factory=defaults_links)
    tie_front: bool=False
    tie_rear: bool=False
    tie_left: bool=False
    tie_right: bool=False
    tie_width: float=1.2
    tie_height: float=1.5
    tie_flare: float=0.6
    fill_centre: bool=False
    fill_front: bool=False
    fill_rear: bool=False
    fill_left: bool=False
    fill_right: bool=False
    fill_fl: bool=False
    fill_fr: bool=False
    fill_rl: bool=False
    fill_rr: bool=False
    fill_centre_style: str=INFILL_STYLES[0]
    fill_front_style: str=INFILL_STYLES[0]
    fill_rear_style: str=INFILL_STYLES[0]
    fill_left_style: str=INFILL_STYLES[0]
    fill_right_style: str=INFILL_STYLES[0]
    fill_fl_style: str=INFILL_STYLES[0]
    fill_fr_style: str=INFILL_STYLES[0]
    fill_rl_style: str=INFILL_STYLES[0]
    fill_rr_style: str=INFILL_STYLES[0]
    fill_cross_width: float=1.2
    fill_cross_h: float=2.0
    fill_h: float=0.8
    fill_z: float=0.0
    # Detachable screw-on underside battery bands
    battery_enabled: bool=True
    battery_align_motor_pads: bool=False
    battery_auto_route: bool=True  # locally raise low braces around the battery/holder
    battery_mount: str=BATTERY_MOUNTS[0]
    battery_holder_style: str=BATTERY_HOLDER_STYLES[0]
    battery_ladder_spacing: float=18.0
    battery_ladder_band: float=2.4
    battery_ladder_rung: float=2.0
    battery_ladder_middle: bool=True
    battery_open_spacing: float=18.0
    battery_open_width: float=1.8
    battery_open_count: int=3
    battery_frame_spacing: float=18.0
    battery_frame_rung: float=1.6
    battery_frame_count: int=2
    battery_frame_top_count: int=2
    battery_frame_top_width: float=1.6
    battery_suspended_inset: float=3.0  # inset of lower step crossbars from the upper ends
    battery_suspended_rail_h: float=1.2  # constant section height along the entire stepped rail
    battery_suspended_lower_h: float=0.0  # 0 = match holder wall (legacy floor thickness)
    battery_suspended_upper_h: float=1.2  # independent upper crossbar stock height
    battery_suspended_upper_offset: float=0.0  # outward travel from the downward bend
    battery_frame_lip: float=1.5
    battery_frame_anchor_width: float=2.6
    battery_frame_anchor_height: float=2.4  # legacy key: vertical strut thickness
    battery_frame_anchor_z: float=0.1  # lower edge of landing above duct bottom
    battery_frame_corner_z: float=0.1  # lower edge above duct bottom
    battery_frame_corner_h: float=1.2  # duct-end vertical thickness only
    battery_frame_anchor_count: int=1
    battery_frame_anchor_angle_1: float=0.0
    battery_frame_anchor_angle_2: float=15.0
    battery_frame_anchor_angle_3: float=30.0
    battery_frame_aio_left: bool=False
    battery_frame_aio_front: bool=False
    battery_frame_aio_right: bool=False
    battery_frame_aio_rear: bool=False
    battery_w: float=12
    battery_l: float=60
    battery_h: float=6
    battery_clearance: float=0.25
    battery_wall: float=0.8
    battery_band: float=4
    battery_spacing: float=28
    battery_y: float=0
    battery_mount_width: float=3.6
    battery_tab_h: float=1.5
    battery_head_gap: float=0.8  # space for screw head below mounting web
    battery_tool_d: float=3.2  # screwdriver / screw head access envelope
    battery_side_reinforcement: str='None'
    battery_bottom_reinforcement: str='None'
    battery_side_extra: float=0.8
    battery_bottom_extra: float=0.8
    battery_cross_width: float=1.2
    battery_web_extra: float=0.0
    material: str='PP'
    density: float=0.90
    nozzle: float=0.4
    extrusion: float=0.42
    target_mass: float=5
    mass_motor: float=2.0
    mass_prop: float=0.35
    mass_aio: float=4.0
    mass_camera: float=1.5
    mass_vtx: float=0.0  # separate VTX only; integrated VTX is part of AIO
    mass_battery: float=12.0
    mass_motor_screw: float=0.05
    mass_aio_fastener: float=0.15  # screw, nut and grommet per mounting point
    mass_top_aio: float=0.10  # screw and grommet
    mass_top_canopy: float=0.06  # screw only
    mass_holder_screw: float=0.05
    mass_canopy_fastener: float=0.12  # screw and nut without board grommet
    mass_camera_screw: float=0.05
    mass_other: float=0.5
    colour: str='Magenta'
    holder_colour: str='Match frame'
    motor_colour: str='Original'
    prop_colour: str='Original'
    antenna_tip_colour: str='Original'
    references: bool=True
    detail_motors: bool=False
    detail_props: bool=False
    detail_aio: bool=False
    detail_battery: bool=False
    detail_camera: bool=False
    detail_antenna: bool=False
    detail_fasteners: bool=False
    motor_ref_d: float=0  # zero derives nominal bell diameter from mounting pattern
    motor_shaft_d: float=0  # 0 = automatic reference size
    motor_bell_h: float=0  # 0 = automatic, independent of prop height
    motor_neck_h: float=0  # 0 = automatic exposed stationary neck
    motor_ref_foot_h: float=0  # 0 = automatic mounting foot thickness
    motor_total_h: float=0  # underside of foot to main bell top, excluding shaft boss
    motor_shaft_h: float=0  # shaft height above main bell top; 0 = physical automatic length
    prop_direction: str='Props in'
    aio_motor_connection: str='Solder pads'
    prop_blades: int=3
    prop_hub_h: float=1.5
    battery_cells: int=1
    canopy_style: str='None'
    canopy_truss_retention: str=TRUSS_RETENTION[0]
    camera_profile: str='Custom camera'
    camera_mount: str='Auto'
    aio_profile: str='Custom AIO'
    camera_w: float=12
    camera_h: float=12
    camera_d: float=5
    camera_lens_d: float=9.8
    camera_lens_l: float=5
    camera_tilt: float=25
    camera_x: float=0
    camera_y: float=3
    camera_z: float=10  # camera body centre above board top
    camera_side_pitch: float=0.
    camera_support_width: float=0.  # zero preserves the original automatic width
    camera_side_hole: float=2.0  # side screw clearance
    camera_side_y: float=0.0  # from camera centre along optical axis
    camera_side_z: float=0.0  # from camera centre upwards in camera coordinates
    canopy_gap: float=0.8 # integral spacer height above AIO mounting plane
    canopy_wall: float=1.0
    canopy_rail: float=2.8  # ribbon width
    canopy_strip_h: float=.85  # minimum shell thickness
    canopy_side_count: int=3
    canopy_side_rows: int=1
    canopy_rear_count: int=3
    canopy_panel_inset: float=1.6
    canopy_panel_height: float=0.
    canopy_panel_length: float=0.
    canopy_side_y: float=0.
    canopy_side_z: float=0.
    canopy_fin_style: str='None'
    canopy_fin_height: float=4.
    canopy_fin_thickness: float=1.2
    canopy_fin_setback: float=.65
    canopy_fin_extension: float=-.65
    canopy_fin_rear_width: float=0.
    canopy_fin_spacing: float=0.
    canopy_side_shape: str='Rounded slots'
    canopy_side_width: float=1.5
    canopy_side_length: float=5.6
    canopy_rear_shape: str='Rounded slots'
    canopy_rear_width: float=1.6
    canopy_rear_length: float=9.6
    canopy_antenna_height: float=15.1
    canopy_vent_scale: float=1.0
    canopy_roof: str='Automatic'
    canopy_lens_fit: float=-.10  # diametric adjustment to measured barrel; negative = interference
    canopy_cradle_h: float=.9
    canopy_cradle_wall: float=.85
    canopy_cradle_clearance: float=.18
    canopy_tab_d: float=4.2
    canopy_tab_h: float=1.2
    canopy_fit: float=0.15
    canopy_arch_width: float=3.0
    canopy_arch_depth: float=1.8
    canopy_arch_curve: float=0.65
    canopy_arch_base_curve: float=0.80
    canopy_arch_split: float=0.9
    canopy_ring_l: float=1.6
    canopy_tripod_rib_width: float=2.1
    canopy_tripod_rib_depth: float=2.0
    canopy_tripod_front_tab: bool=False  # legacy setting; no extension is generated
    canopy_four_mounts: bool=True  # legacy key, all four always used
    canopy_hood_extra: float=0.8
    canopy_hood_l: float=5
    canopy_colour: str='Black'
    canopy_antenna: bool=False
    canopy_antenna_bore: float=2.0
    canopy_antenna_wall: float=.8
    canopy_antenna_length: float=5.0
    canopy_antenna_angle: float=30.0 # elevation above horizontal
    canopy_antenna_position: float=88.0 # closed hole height, percent of shell
    canopy_antenna_side_entry: bool=False
    canopy_antenna_slot: float=.75 # fraction of bore diameter; <1 retains clip lips
    canopy_antenna_zip_tie: bool=False
    canopy_antenna_zip_width: float=2.0
    canopy_antenna_zip_depth: float=.4

    def to_dict(self): return asdict(self)

    @classmethod
    def from_dict(cls, raw):
        if not isinstance(raw,dict): raise ValueError('Whoop parameters must be an object.')
        # Legacy projects used one shared reinforcement for both rims.
        # Explicit new values take precedence, including zero.
        raw=dict(raw)
        if 'camera_mount' not in raw:
            from .fpv_profiles import SIDE_MOUNTS
            mount=SIDE_MOUNTS.get(raw.get('camera_profile'))
            if mount and not raw.get('camera_side_y') and not raw.get('camera_side_z'):
                raw['camera_side_y']=mount[1]
                if raw.get('camera_side_hole',2.)==2.:raw['camera_side_hole']=mount[0]
        # Older files stored an inactive tube setting measured from vertical.
        if 'canopy_side_count' not in raw and 'canopy_antenna_position' in raw:
            raw['canopy_antenna_angle']=30.
        if 'aio_platform' in raw:
            for key,name in AIO_PLATFORM_FIELDS:
                raw.setdefault(key, bool(raw['aio_platform'] and raw.get('aio_mount_'+name.lower(), True)))
        raw.pop('canopy_tripod_front_tab',None)
        for edge in ('upper','lower'):
            for field_name in ('extra','height'):
                old='rim_'+field_name
                if old in raw:raw.setdefault(edge+'_'+old,raw[old])
        # Upgrade the original default three-rung floor to the lighter two-end layout.
        # Explicit non-default counts and projects already using the new controls survive.
        if raw.get('battery_holder_style')=='Frame ladder' and 'battery_frame_top_count' not in raw and raw.get('battery_frame_count')==3:
            raw['battery_frame_count']=2
        base=cls(); data={k:v for k,v in raw.items() if k in base.__dataclass_fields__}
        for k,v in data.items():
            d=getattr(base,k)
            if isinstance(d,bool):
                if not isinstance(v,bool): raise ValueError(f'{k}: expected boolean')
            elif isinstance(d,(float,int)):
                if isinstance(v,bool) or not isinstance(v,(int,float)) or not math.isfinite(v): raise ValueError(f'{k}: expected finite number')
                if k in ('support_count','support_pair_count','prop_blades','battery_cells','battery_open_count','battery_frame_count','battery_frame_top_count','battery_frame_anchor_count','canopy_side_count','canopy_side_rows','canopy_rear_count'):
                    if int(v)!=v: raise ValueError(f'{k} must be an integer')
                    data[k]=int(v)
            elif isinstance(d,str) and not isinstance(v,str): raise ValueError(f'{k}: expected text')
            elif k=='support_overrides':
                data[k]=clean_support_overrides(v)
            elif k=='links':
                if not isinstance(v,list) or len(v)>64: raise ValueError('Expected at most 64 structural links')
                clean=[]
                for row in v:
                    if not isinstance(row,dict): raise ValueError('Invalid structural link')
                    x={'start':row.get('start',''),'end':row.get('end',''),'width':row.get('width',0),'height':row.get('height',0),'bend':row.get('bend',0),'rib':row.get('rib',False)}
                    for key in ('start','end'):
                        if not isinstance(x[key],str) or len(x[key])>100: raise ValueError('Invalid link anchor')
                    for key in ('width','height','bend'):
                        if isinstance(x[key],bool) or not isinstance(x[key],(int,float)) or not math.isfinite(x[key]): raise ValueError('Invalid link dimension')
                    if not isinstance(x['rib'],bool): raise ValueError('Invalid rib flag')
                    clean.append(x)
                data[k]=clean
        # Legacy auto upper height followed the saved side rail height.
        # Freeze that effective value once at load, so later rail edits
        # never change the independent upper crossbar setting.
        if data.get('battery_suspended_upper_h',0.)==0.:
            data['battery_suspended_upper_h']=data.get('battery_suspended_rail_h',base.battery_suspended_rail_h)
        # Older holders used separate screws. Migrate their usual AIO pilot
        # sizes to through-clearance sizes; preserve explicitly custom sizes.
        if 'battery_head_gap' not in raw:
            if data.get('battery_enabled',base.battery_enabled):
                hole=data.get('post_hole',base.post_hole)
                if abs(hole-1.4)<1e-8:data['post_hole']=1.8
                elif abs(hole-2.0)<1e-8:data['post_hole']=2.2
            data['battery_band']=max(4,data.get('battery_band',4))
            data['battery_mount_width']=max(data.get('battery_mount_width',base.battery_mount_width),data.get('post_hole',base.post_hole)+1)
            if data.get('prop',base.prop)>=50 and abs(data.get('aio_rotation',base.aio_rotation))<1e-8 and data.get('battery_spacing',base.battery_spacing)<=20:
                data['battery_spacing']=32
        if 'support_layout' not in raw:data['support_layout']='Global'
        if 'motor_hole_layout' not in raw:data['motor_hole_layout']='Global'
        data['canopy_four_mounts']=True
        if 'canopy_style' in data:
            style=data['canopy_style']
            # Removed experimental style: restore an existing supported canopy.
            if style=='Teardrop shell + 3-point cradle':style=SPLIT_CANOPY
            if style=='Spider canopy':style=OPEN_CANOPY
            if style=='Truss camera pod':style=ARCH_CANOPY
            data['canopy_style']={'Sculpted lens canopy':SCULPTED_CANOPY,'Lens cradle':SCULPTED_CANOPY,'Side-screw bridge':SCULPTED_CANOPY,'Air-style lens mount':SCULPTED_CANOPY,'Open protective cage':SCULPTED_CANOPY,'Meteor-style hood':SCULPTED_CANOPY,'Low-profile flex strap':SCULPTED_CANOPY,'Open camera shell':SCULPTED_CANOPY,'Digital camera bridge':SCULPTED_CANOPY,'Open crown lens mount':SCULPTED_CANOPY,'Vented lens shell':SCULPTED_CANOPY,'Side-screw shell':SCULPTED_CANOPY}.get(style,style)
        if data.get('canopy_style') in (SCULPTED_CANOPY,OPEN_CANOPY,ARCH_CANOPY,TRIPOD_CANOPY):
            data['canopy_style']=SPLIT_CANOPY
            # A former sleeve or angled hole cannot be carried over as a horizontal bore.
            data['canopy_antenna']=False
            data['detail_antenna']=False
        if data.get('canopy_style','None')=='None':
            data['canopy_antenna']=False
            data['detail_antenna']=False
        if data.get('canopy_truss_retention')=='Lens collar / adapter':
            data['canopy_truss_retention']=TRUSS_RETENTION[1]
        if data.get('camera_profile') in SCREWLESS_CAMERAS:
            data['canopy_truss_retention']=TRUSS_RETENTION[1]
        if 'canopy_strip_h' not in raw and 'canopy_rail' in raw:data['canopy_rail']=min(8,2*data['canopy_rail'])
        return cls(**data)


def new_frame_parameters():
    """Single editable starting configuration, preserving the previous New Whoop defaults."""
    return Parameters(guard_lift=0, motor_pad_z=-4.8,
                      support_tip_width=1.4*.85, support_h=1.4*.85)

def preset(name):
    wb,prop,pad,pattern,padh,spoke,wall,height,bw,bl=PRESETS[name]
    pitch=round(wb/math.sqrt(2),3)
    p=Parameters(front_spacing=pitch,rear_spacing=pitch,length=pitch,prop=prop,motor_pad_d=pad,motor_pattern=pattern,motor_pad_h=padh,support_width=spoke,support_tip_width=spoke*.85,support_h=padh*.85,wall=wall,guard_height=height,prop_z=height*.75,battery_w=bw,battery_l=bl)
    # Keep the centre/guard datum fixed; lower motor seats when switching to non-flat.
    p.guard_lift=0
    p.motor_pad_z=-round(height*.8,1)
    if prop>=50 and pad>=12:
        p.battery_cells=4 if prop>=63.5 else 2
        p.camera_w=p.camera_h=14;p.camera_d=8;p.camera_lens_d=10;p.camera_lens_l=7;p.camera_z=13;p.canopy_four_mounts=True;p.canopy_tab_d=5.5;p.canopy_rail=4;p.canopy_strip_h=1.2;p.canopy_wall=1.4;p.canopy_hood_l=8
        p.motor_mount='4-hole';p.motor_hole=2;p.motor_bore=4;p.aio_pitch_x=p.aio_pitch_y=20;p.aio_rotation=0;p.aio_w=p.aio_l=25;p.post_d=4.5;p.post_hole=2.2;p.bridge_width=max(2,spoke);p.bridge_h=padh*.85;p.post_h=max(4,padh+1);p.battery_h=12;p.battery_wall=1.2;p.battery_band=5;p.battery_spacing=32;p.battery_mount_width=4.5;p.battery_tab_h=2;p.battery_head_gap=1.2;p.battery_tool_d=3.8;p.target_mass=15 if prop<60 else 30
    elif prop==31:
        p.motor_pattern=6.6;p.motor_pad_d=8.6;p.motor_bore=1.5;p.motor_hole=1.4;p.target_mass=3;p.battery_spacing=28
        p.guard_height=3.8;p.prop_z=2.8;p.guard_lift=0;p.motor_pad_z=-8.0;p.structure_profile='Curved';p.links=structure_template('Continuous braces')
    return p


def motors(p):
    return {'FL':(-p.front_spacing/2+p.front_shift,p.length/2),'FR':(p.front_spacing/2+p.front_shift,p.length/2),
            'RL':(-p.rear_spacing/2+p.rear_shift,-p.length/2),'RR':(p.rear_spacing/2+p.rear_shift,-p.length/2)}

def rotated(x,y,deg):
    a=math.radians(deg);return (x*math.cos(a)-y*math.sin(a),x*math.sin(a)+y*math.cos(a))

def posts(p):
    pts=[rotated(x,y,p.aio_rotation) for x,y in [(-p.aio_pitch_x/2,p.aio_pitch_y/2),(p.aio_pitch_x/2,p.aio_pitch_y/2),(p.aio_pitch_x/2,-p.aio_pitch_y/2),(-p.aio_pitch_x/2,-p.aio_pitch_y/2)]]
    # At 45 degrees the corners sit on the cardinal axes. Stable names at other rotations.
    return {k:(x+p.aio_x,y+p.aio_y) for k,(x,y) in zip(('Left','Front','Right','Rear'),pts)}

def aio_posts(p):
    """Only board attachments; posts() always retains the four frame axes."""
    return {k:xy for k,xy in posts(p).items() if getattr(p,'aio_mount_'+k.lower())}


def unused_aio_posts(p):
    return {k:xy for k,xy in posts(p).items() if not getattr(p,'aio_mount_'+k.lower())}


def canopy_mount_posts(p):
    axes=posts(p)
    return axes if p.canopy_style!='None' else {}

def shared_fastener_posts(p):
    # Separate holder still needs all four; the three-point canopy does not.
    if p.battery_enabled and not integrated_battery_holder(p):return posts(p)
    return {**aio_posts(p),**canopy_mount_posts(p)}


def camera_side_fastening(p):
    from .fpv_profiles import SIDE_MOUNTS
    return p.canopy_style==SPLIT_CANOPY and (p.camera_mount=='Side screws' or
        (p.camera_mount=='Auto' and p.camera_profile in SIDE_MOUNTS))

def camera_hole_offsets(p):
    z=p.camera_side_z
    h=p.camera_side_pitch/2
    return (z-h,z+h) if h else (z,)

def camera_support_width(p):
    # Keep the original material allowance around each bore.
    minimum=p.camera_side_hole+2*max(1.1,2*p.extrusion)
    return max(minimum,p.camera_support_width)

def check_camera_axis(p):
    if not 0<=p.camera_support_width<=12:
        raise ValueError('Camera screw support width must be 0–12 mm.')
    r=p.camera_side_hole/2
    if not 0<=p.camera_side_pitch<=40 or (p.camera_side_pitch and p.camera_side_pitch<2*p.camera_side_hole+.6):
        raise ValueError('Increase screw spacing or use zero for one screw per side.')
    if not 1<=p.camera_side_hole<=4 or abs(p.camera_side_y)+r>p.camera_d/2 or abs(p.camera_side_z)+p.camera_side_pitch/2+r>p.camera_h/2:
        raise ValueError('Side hole falls outside the camera body. Check diameter and offsets.')


def antenna_supported(p):return p.canopy_style==SPLIT_CANOPY

def antenna_enabled(p):return antenna_supported(p) and p.canopy_antenna

def top_fastening(p): return p.aio_fastening==AIO_FASTENING[1]

def aio_nut_radius(p):
    return p.aio_nut_af/math.sqrt(3) if p.aio_nut_af>0 else p.post_hole*.92


def aio_nut_height(p):
    return p.aio_nut_h if p.aio_nut_h>0 else min(.65,p.post_hole*.35)


def aio_access_radius(p,cut=False):
    if top_fastening(p):return p.post_hole*.86+(.22 if cut else .12)
    return max(p.canopy_tab_d/2,aio_nut_radius(p)) + (.3 if cut else .1)


def canopy_stack(p):
    return p.canopy_gap+p.canopy_tab_h+(p.canopy_cradle_h if p.canopy_style==SPLIT_CANOPY else 0.)

def aio_fastener_spans(p,drop=0.):
    """Nominal shaft lengths under the head, by axis (excluding head)."""
    top=top_fastening(p)
    axes=top_fastener_posts(p) if top else shared_fastener_posts(p)
    lower=0.
    result={}
    for key in axes:
        lower=battery_fastener_bottom(p,key,drop)
        land=p.post_h+(p.aio_h if key in aio_posts(p) else 0.)
        if key in canopy_mount_posts(p):land=p.post_h+p.aio_h+canopy_stack(p)
        result[key]=(land-(p.post_h-p.post_top_depth) if top else land-lower+aio_nut_height(p)+p.aio_thread_extra)
    return result


def separate_holder_screws(p):
    return top_fastening(p) and p.battery_enabled and not integrated_battery_holder(p)

def top_fastener_posts(p):
    return {**aio_posts(p),**canopy_mount_posts(p)}

def paired_support(p): return p.support_pattern==SUPPORT_PATTERNS[1]

def supports_per_motor(p): return 2*p.support_pair_count if paired_support(p) else p.support_count

def support_key(p,index):
    n=supports_per_motor(p)
    return f'{p.support_pattern}:{MOTORS[index//n]}:{index%n+1}'


def clean_support_overrides(value):
    if not isinstance(value,dict) or len(value)>64:raise ValueError('Expected at most 64 individual motor strut settings.')
    out={}
    for key,row in value.items():
        parts=key.split(':') if isinstance(key,str) else []
        if len(parts)!=3 or parts[0] not in SUPPORT_PATTERNS or parts[1] not in MOTORS or parts[2] not in tuple(str(i) for i in range(1,9)) or not isinstance(row,dict):
            raise ValueError('Invalid individual motor strut identifier.')
        clean={}
        for name,v in row.items():
            if name not in SUPPORT_OVERRIDE_FIELDS:raise ValueError(f'Unknown individual strut setting: {name}')
            spec=SUPPORT_OVERRIDE_FIELDS[name]
            if len(spec)==1:
                if not isinstance(v,bool):raise ValueError(f'{key}: {name} must be a boolean.')
            elif isinstance(v,bool) or not isinstance(v,(int,float)) or not math.isfinite(v) or not spec[1]<=v<=spec[2]:
                raise ValueError(f'{key}: {name} is outside the permitted range.')
            clean[name]=v
        if clean:out[key]=clean
    return out


def support_defaults(p,key):
    return 0. if key in SUPPORT_ANGLE_FIELDS else getattr(p,key)


def support_context(p,index):
    """Effective settings for a single strut. Preserve membership of the
    original beam list for the shared profile and CAD routines."""
    if index>=len(MOTORS)*supports_per_motor(p) or not p.support_overrides:return p
    row=p.support_overrides.get(support_key(p,index),{})
    if not row:return p
    q=copy(p)
    for name,val in row.items():
        if name not in SUPPORT_ANGLE_FIELDS:setattr(q,name,val)
    q._support_parent=p
    # An individually edited spoke keeps its requested profile. The exact
    # solid builder subtracts the LiPo holder cavity instead of raising this
    # spoke. Detachable holders retain their independent routing behaviour.
    if p.battery_enabled and integrated_battery_holder(p):
        q.battery_auto_route=False
    # An explicit end dimension is useful even if the global taper is off.
    if 'support_taper' not in row and any(k in row for k in ('support_tip_width','support_end_h')):q.support_taper=True
    return q


def support_motor_center(p,beam):
    return min(motors(p).values(),key=lambda pt:math.dist(pt,beam[0]))

@_memo_profile
def pad_ray_radius(p,motor,angle):
    if p.motor_pad_shape=='Round':return p.motor_pad_d/2
    poly=pad_outline(p,motor);u,v=math.cos(angle),math.sin(angle)
    lo,hi=0.,p.motor_pad_d/2+.001
    for _ in range(24):
        mid=(lo+hi)/2
        if _pad_contains(poly,mid*u,mid*v):lo=mid
        else:hi=mid
    return lo

def motor_pad_landing(p,beam):
    """Flat full-height root through the motor seating envelope.

    Non-round pads are inscribed in this envelope. Carry the entire
    section, not just its centreline, outside the protected motor seat
    before starting the rise or reducing the height. The small extra
    projection accounts for swept/wide sections on curved paths.
    """
    a,b,w1,w2,bend,_,_=beam
    length=math.dist(a,b)
    if length<.05:raise ValueError('Motor support endpoints are too close.')
    ux,uy=(b[0]-a[0])/length,(b[1]-a[1])/length
    cx,cy=support_motor_center(p,beam)
    projection=(cx-a[0])*ux+(cy-a[1])*uy+p.motor_pad_d/2
    width=max(w1,w2)+(p.junction_extra if p.support_junctions else 0.)
    sweep=abs(bend)*width/math.hypot(length,2*bend)
    return min(length-.025,max(.025,projection+sweep+.12))


@_memo_profile
def paired_landing(p,beam):
    # Preserve the previous fillet landing as well as the new full-seat
    # boundary. The pad outline may be well inside that round envelope.
    a,b=beam[:2];c=support_motor_center(p,beam);motor=min(motors(p),key=lambda k:math.dist(c,motors(p)[k]))
    poly=pad_outline(p,motor);length=math.dist(a,b);ux,uy=(b[0]-a[0])/length,(b[1]-a[1])/length
    lo,hi=0.,min(length*.45,p.motor_pad_d)
    for _ in range(24):
        t=(lo+hi)/2
        if _pad_contains(poly,a[0]-c[0]+t*ux,a[1]-c[1]+t*uy):lo=t
        else:hi=t
    former=min(length*.45,max(.15,lo+.12+p.support_pair_fillet))
    return max(motor_pad_landing(p,beam),former)


def outer_support(p): return p.support_attachment==SUPPORT_ATTACHMENTS[1]


def straight_support(p): return p.support_attachment==SUPPORT_ATTACHMENTS[2]


def straight_support_end(p):
    return guard_bottom(p)+p.support_attach_z, p.support_end_h if p.support_taper else p.support_h


@_memo_profile
def straight_support_sections(p,beam,z1,z2,h2,rib=False):
    """Flat full-height motor landing followed by a straight incline.

    Both faces of the root stay at the pad's base and seat through the
    seating envelope, even when the actual pad edge is scalloped or
    polygonal. The exposed incline retains the selected duct-end section.
    """
    a,b,w1,w2,_,h,_=beam
    length=math.dist(a,b)
    if length<.05:raise ValueError('Straight motor support endpoints are too close.')
    ux,uy=(b[0]-a[0])/length,(b[1]-a[1])/length
    nx,ny=-uy,ux
    c=support_motor_center(p,beam)
    motor=min(motors(p),key=lambda k:math.dist(c,motors(p)[k]))
    outline=pad_outline(p,motor) if p.motor_pad_shape!='Round' else None
    radius=p.motor_pad_d/2
    def inside(t):
        x,y=a[0]+ux*t-c[0],a[1]+uy*t-c[1]
        return _pad_contains(outline,x,y) if outline is not None else math.hypot(x,y)<=radius
    if not inside(0.):raise ValueError('Straight motor support root is outside the motor pad.')
    low,high=0.,length
    for _ in range(32):
        mid=(low+high)/2
        if inside(mid):low=mid
        else:high=mid
    root=max(0.,low-min(.85,max(.3,w1*.4)))
    anchor=(c[0]-a[0])*ux+(c[1]-a[1])*uy+radius+.012
    if length-anchor<.05:raise ValueError('Straight motor support has no exposed span.')
    if anchor-root<.05:raise ValueError('Straight motor support has no pad landing.')
    base=z1;seat=base+p.motor_pad_h
    lo,hi=(seat-.05,seat) if rib else (base,seat)
    end_lo=z2+h2-.05 if rib else z2
    end_hi=z2+h2+(p.rib_h if rib else 0.)
    sections=[]
    for t,bottom,top in ((root,lo,hi),(anchor,lo,hi),(length,end_lo,end_hi)):
        x,y=a[0]+ux*t,a[1]+uy*t
        w=w1+(w2-w1)*(t-root)/(length-root)
        if rib:w=min(w,p.rib_width)
        sections.append(((x+nx*w/2,y+ny*w/2,bottom),(x-nx*w/2,y-ny*w/2,bottom),
                         (x-nx*w/2,y-ny*w/2,top),(x+nx*w/2,y+ny*w/2,top)))
    return sections


def outer_support_blend_top(p,end_h):
    """Height of the gradual brace-to-stem transition, in global Z."""
    lo=guard_bottom(p);height=p.support_outer_height or p.guard_height
    depth=p.support_outer_depth;ro=guard_radii_at(p,lo)[1]
    r_out=ro+.045+max(depth,end_h);taper=min(.7,height*.35)
    shoulder=min(height-taper,max(.8,2.*abs(r_out-(guard_radii_at(p,lo+height-taper)[1]+depth))))
    return lo+shoulder


@_memo_profile
def outer_support_sections(p,beam,rib=False):
    """Continuous curved brace, horizontal at the pad and rising outside the duct.
    Section order: outer/bottom L,R then inner/top R,L.
    """
    a,b,w1,w2,bend,h,_=beam
    length=math.dist(a,b);ux=(b[0]-a[0])/length;uy=(b[1]-a[1])/length
    nx,ny=-uy,ux;lo=guard_bottom(p);base=pad_bottom(p)
    center=support_motor_center(p,beam) if paired_support(p) else a
    # The paired chord may not cross the motor axis. Convert true ring radii
    # to distances along that chord while retaining the offset shoulder.
    start_r=(a[0]-center[0])*ux+(a[1]-center[1])*uy
    offset=(a[0]-center[0])*nx+(a[1]-center[1])*ny
    def along(r):return math.sqrt(max(0.,r*r-offset*offset))-start_r if paired_support(p) else r
    ri,ro=guard_radii_at(p,lo);depth=p.support_outer_depth
    height=p.support_outer_height or p.guard_height;join=lo-.12
    # Flat landing extends beyond the pad perimeter for the root fillets.
    land=max(motor_pad_landing(p,beam),min(ri*.72,max(.15,p.motor_pad_d/2+outer_root_radius(p)+.25)))
    if paired_support(p):land=paired_landing(p,beam)
    # The buried/level root takes the full pad height. Retain the former
    # exposed brace profile after a short transition from that landing.
    thick=min(h,p.motor_pad_h);root_h=p.motor_pad_h;end_h=p.support_end_h if p.support_taper else h
    # The brace wraps around the lower rim; the tall stem is the main
    # exterior wall attachment.
    gap=.045
    # The lower lip is not a mounting seat in exterior mode. Approach the
    # outer radius tangentially below it, then establish positive-volume
    # overlap exclusively above the rim, within the outer part of the wall.
    penetration0=0. if underside_joint(p) else min(.06,(ro-ri)*.18)
    r_in=along(ro-penetration0);r_out=along(ro+gap+max(depth,end_h))
    run=max(.1,r_in-land);lead=.63+.12*p.vertical_curve
    turn=max(.85,abs(join-base)*.72,end_h*.7)
    def edge(t,r0,z0,r1,z1):
        u=1-t;rr=r0+(r1-r0)*lead
        return (u**3*r0+3*u*u*t*rr+(3*u*t*t+t**3)*r1,
                (u**3+3*u*u*t)*z0+3*u*t*t*(z1-turn)+t**3*z1)
    regions=battery_route_regions(p)
    def section(low,high,t,w,lateral=0.):
        derivative=96*bend*t*t*(1-t)**2*(1-2*t)
        radial_derivative=max(.00001,run*(3*(1-t)**2*lead+6*(1-t)*t*(1-lead)))
        tx,ty=ux*radial_derivative+nx*derivative,uy*radial_derivative+ny*derivative
        n=math.hypot(tx,ty);ox,oy=-ty/n,tx/n
        def pt(edge,side):
            r,z=edge
            if paired_support(p) and t>=.8:
                # Match true circle radii at the off-axis terminal chord.
                q=min(1.,(t-.8)/.2);q=q*q*(3.-2.*q)
                target=math.hypot(start_r+r,offset)
                side_offset=offset+lateral+side*(ox*nx+oy*ny)*w/2
                exact=math.sqrt(max(0.,target*target-side_offset*side_offset))-start_r-side*(ox*ux+oy*uy)*w/2
                r=r+(exact-r)*q
            return (a[0]+ux*r+nx*lateral+side*ox*w/2,
                    a[1]+uy*r+ny*lateral+side*oy*w/2,z)
        return (pt(low,1),pt(low,-1),pt(high,-1),pt(high,1))
    def width(t):
        q=max(0.,1-min(t,1-t)*run/max(.1,p.junction_length)) if p.support_junctions else 0.
        return w1+(w2-w1)*t+p.junction_extra*q*q*(3-2*q)
    sections=[section((0.,base),(0.,base+root_h),0.,width(0.))]
    root_blend=min(.45,max(.6,min(2.,abs(root_h-thick)*2.))/run)
    for i in range(25):
        t=i/24;low=edge(t,land,base,r_out,join);high=edge(t,land,base+thick,r_in,join)
        q=max(0.,1.-t/max(root_blend,1e-9));q=q*q*(3.-2.*q)
        high=(high[0],high[1]+(root_h-thick)*q)
        lateral=32*bend*t**3*(1-t)**3
        if regions and 0<t<1:
            r=(low[0]+high[0])/2;x=a[0]+ux*r+nx*lateral;y=a[1]+uy*r+ny*lateral
            target=_route_floor(x,y,width(t),min(low[1],high[1]),regions,max(1.5,min(3.,p.junction_length)))
            fade=min(1.,t*run/1.5,(1-t)*run/1.5);dz=(target-min(low[1],high[1]))*fade*fade*(3-2*fade)
            low=(low[0],low[1]+dz);high=(high[0],high[1]+dz)
        sections.append(section(low,high,t,width(t),lateral))
    if rib:
        result=[];end=18
        for i,face in enumerate(sections[:end+1]):
            fade=max(.015,min(1.,(end-i)/5));fade=fade*fade*(3-2*fade)
            l,r=face[3],face[2];ratio=min(1.,p.rib_width/max(math.dist(l,r),1e-8))
            middle=tuple((x+y)/2 for x,y in zip(l,r));low=[];high=[]
            for k in (3,2):
                vec=tuple(face[k][j]-face[3-k][j] for j in range(3));norm=math.sqrt(sum(v*v for v in vec))
                point=tuple(middle[j]+(face[k][j]-middle[j])*ratio for j in range(3))
                low.append(tuple(point[j]-.045*vec[j]/norm for j in range(3)))
                high.append(tuple(point[j]+max(.012,p.rib_h*fade)*vec[j]/norm for j in range(3)))
            result.append(tuple(low+high[::-1]))
        return result
    # Start with an outside-only station at the lower rim. Ramp into the
    # SIDE of the wall above it, then retain depth until a short top taper.
    # Full height uses the same path, including the inlet flare and upper rim.
    ramp=min(.35,height*.35)
    taper=min(.7,height*.35)
    # Decouple the inner contact ramp from the exterior thickness blend.
    # The outer edge continues from the curved brace with a gradual taper.
    blend_end=outer_support_blend_top(p,end_h)
    shoulder=blend_end-lo
    def ease(t):
        t=max(0.,min(1.,t));return t*t*(3.-2.*t)
    stations={lo,lo+ramp,blend_end,lo+height-taper,lo+height}
    stations.update(lo+shoulder*i/12 for i in range(1,12))
    stations.update(z for z,_,_ in guard_profile(p) if lo<z<lo+height)
    for z in sorted(set(round(z,9) for z in stations)):
        ri,ro=guard_radii_at(p,z);dz=max(0.,z-lo)
        blend=min(1.,dz/max(ramp,1e-8))
        # Do not begin the wall landing at a tangent. At a rectangular
        # landing the corners are further out than the centre, so a
        # zero-penetration first station leaves a triangular gap before
        # the stem enters the wall. Embed the first section by an amount
        # bounded by the local wall; retain the exterior shoulder.
        penetration=min(.22,(ro-ri)*.45)
        half=width(1.)/2
        sagitta=ro-math.sqrt(max(0.,ro*ro-half*half))
        entry=min((ro-ri)*.45,max(penetration0,min(.12,(ro-ri)*.25)+sagitta))
        inside=along(ro-entry*(1-blend)-max(entry,penetration)*blend)
        t=ease((z-join)/max(.001,blend_end-join))
        outer_wall=along(ro)
        outside=(1.-t)*r_out+t*along(ro+depth)
        fade=max(0.,min(1.,(height-dz)/max(taper,1e-8)))
        if fade<1.:
            if paired_support(p):
                outside=outer_wall+(outside-outer_wall)*fade-min(.025,(ro-ri)*.12)*(1.-fade)
            else:outside=outer_wall+max(.015,(outside-outer_wall)*fade)
        outside=max(outside,inside+.015)
        sections.append(section((outside,z),(inside,z),1.,width(1.)))
    return sections


def outer_root_radius(p):
    """Small automatic root blend; bounded by actual brace and pad sizes."""
    if paired_support(p):return min(p.support_pair_fillet,p.motor_pad_d*.25)
    return min(.65,p.support_width*.55,p.motor_pad_h*.55,p.motor_pad_d*.12)


@_memo_profile
def outer_root_fillets(p,beam):
    """Tangent circular root fillets in the motor seating plane.

    Find the exterior of the pad expanded by the fillet radius. The centre
    of the fillet is tangent to the brace side and the actual pad outline.
    Return a pair of concave arcs plus buried overlap points; no screw or
    seating-height changes. Works for circular and polygonal pad styles.
    """
    a,b,w1,_,_,_,_=beam
    length=math.dist(a,b);ux,uy=(b[0]-a[0])/length,(b[1]-a[1])/length
    nx,ny=-uy,ux
    motor=min(motors(p),key=lambda k:math.dist(a,motors(p)[k]))
    half=(w1+(p.junction_extra if p.support_junctions else 0.))/2
    r=outer_root_radius(p);R=p.motor_pad_d/2
    if r<.02 or half+r>=R:return []
    out=[]
    for sign in (-1,1):
        cy=half+r
        if p.motor_pad_shape=='Round' and not paired_support(p):
            cx=math.sqrt(max(0.,(R+r)**2-cy*cy));px,py=cx*R/(R+r),cy*R/(R+r)
        else:
            mx,my=motors(p)[motor]
            ox,oy=(mx-a[0],my-a[1]) if paired_support(p) else (0.,0.)
            poly=[((x+ox)*ux+(y+oy)*uy,sign*((x+ox)*nx+(y+oy)*ny)) for x,y in pad_outline(p,motor)]
            candidates=[]
            # Expanded polygon boundary: translated line segments and
            # vertex circles. Select the outermost contact in the arm direction.
            for i,(x,y) in enumerate(poly):
                xx,yy=poly[(i+1)%len(poly)];dx,dy=xx-x,yy-y;d=math.hypot(dx,dy)
                if d>1e-9:
                    for k in (-1,1):
                        ox,oy=k*(-dy/d)*r,k*(dx/d)*r
                        if abs(dy)>1e-9:
                            t=(cy-y-oy)/dy
                            if 0<=t<=1:candidates.append((x+dx*t+ox,x+dx*t,y+dy*t))
                        elif abs(cy-y-oy)<1e-8:
                            q=max(x,xx);candidates.append((q+ox,q,y))
                if abs(cy-y)<=r:
                    candidates.append((x+math.sqrt(max(0.,r*r-(cy-y)**2)),x,y))
            if not candidates:continue
            cx,px,py=max(candidates)
        if cx<=.2 or px<=0 or py<half-.02:continue
        angle=math.atan2(py-cy,px-cx)
        # Arc from pad contact to arm contact. At the arm the tangent is
        # parallel to its side; at the pad it is tangent to the boundary.
        if angle>0:angle-=2*math.pi
        if not -1.5*math.pi+.001<=angle<=-math.pi/2+.001:continue
        def xy(x,y):return (a[0]+x*ux+sign*y*nx,a[1]+x*uy+sign*y*ny)
        arc=[xy(cx+r*math.cos(angle+(-math.pi/2-angle)*i/16),cy+r*math.sin(angle+(-math.pi/2-angle)*i/16)) for i in range(17)]
        # Extend only into existing pad/arm material so the Boolean join
        # has positive overlap and the visible portion is the circular arc.
        overlap=min(.15,r*.35)
        # Close along a radial line inside the star-shaped pad and the straight
        # spoke, rather than a short chord that can leave a tiny void at
        # a concave lobe. The visible boundary remains the same arc.
        tail=[xy(cx,half-overlap),xy(px*(half-overlap)/max(py,1e-8),half-overlap)]
        out.append((arc,tail))
    return out


def canopy_spacer_base(p,x,y):
    return p.post_h if any(math.dist((x,y),q)<1e-6 for q in unused_aio_posts(p).values()) else p.post_h+p.aio_h


def inner_radius(p): return p.prop/2+p.clearance

def ring_mid(p): return inner_radius(p)+p.wall/2


def underside_joint(p):
    """Use the lower rim when the entire motor seat is below the guard."""
    return p.structure_profile!='Flat' and pad_bottom(p)+p.motor_pad_h<guard_bottom(p)-.05


def lower_ring_mid(p):
    """Actual lower-rim radius, including the outlet flare and reinforced rim."""
    ri,ro=guard_radii_at(p,guard_bottom(p))
    return (ri+ro)/2


def underside_overlap(p,attachment,height):
    # Positive volume overlap, not a tangent or face-only contact. Keep most
    # of the support below the rim even if an old side-Z setting is large.
    return min(max(.10,attachment),height*.5,p.guard_height*.25)


def lower_ring_point(p, name, xy):
    x,y=motors(p)[name.split(':ring:',1)[0]]
    dx,dy=xy[0]-x,xy[1]-y;length=math.hypot(dx,dy)
    r=lower_ring_mid(p)
    return x+r*dx/length,y+r*dy/length


def anchor(p, name):
    ms=motors(p)
    if name in ms: return ms[name]
    ps=posts(p)
    if name in ps: return ps[name]
    if ':ring:' in name:
        m,a=name.split(':ring:',1);x,y=ms[m];targets={**ms,**ps}
        if a in targets:
            tx,ty=targets[a];a=math.atan2(ty-y,tx-x)
        else:a=math.radians(float(a))
        r=ring_mid(p)
        q=(x+r*math.cos(a),y+r*math.sin(a))
        if not all(map(math.isfinite,q)): raise ValueError('Non-finite anchor')
        return q
    x,y=map(float,name.split(','))
    if not all(map(math.isfinite,(x,y))) or max(abs(x),abs(y))>250: raise ValueError('Custom anchor outside ±250 mm')
    return x,y

def motor_cable_angle(p,motor):
    """Inward direction toward the actual electronics centre, in frame XY."""
    x,y=motors(p)[motor]
    dx,dy=p.aio_x-x,p.aio_y-y
    if math.hypot(dx,dy)<1e-9:
        dx,dy=-x,-y
    return math.degrees(math.atan2(dy,dx))


def motor_local_point(p,motor,x,y):
    """Local +X is the nominal cable exit. Mirror the trim at each corner.

    FR is the reference corner. A left/right or front/rear reflection
    reverses the local rotation; a double reflection preserves it.
    """
    if motor and p.motor_hole_layout=='Mirrored':
        sign=(1 if motor.endswith('R') else -1)*(1 if motor.startswith('F') else -1)
        return rotated(x,sign*y,motor_cable_angle(p,motor)+sign*p.motor_rotation)
    return rotated(x,y,p.motor_rotation)


def motor_exit_direction(p,motor):
    """Nominal exit ray used by the preview, not a physical cable model."""
    return motor_local_point(p,motor,1,0)


def holes(p,motor=None):
    if p.motor_mount=='3-hole':
        # A cable-facing gap, rather than a screw, on local +X.
        phase=60 if motor and p.motor_hole_layout=='Mirrored' else 0
        pts=[rotated(p.motor_pattern/2,0,phase+i*120) for i in range(3)]
    elif p.motor_mount=='4-hole':
        pts=[(x,y) for x in (-p.motor_pattern/2,p.motor_pattern/2) for y in (-p.motor_pattern/2,p.motor_pattern/2)]
    else:return []
    return [motor_local_point(p,motor,x,y) for x,y in pts]


BORE_SHAPES=('Round','Three-lobed')


def lobed_bore(p):
    return p.motor_mount=='3-hole' and p.motor_bore_shape=='Three-lobed' and p.motor_bore>0


def bore_arcs(p,motor):
    """Six tangent arcs in pad coordinates. The valleys touch the clear circle."""
    r=p.motor_bore/2
    x,y=holes(p,motor)[0]
    phase=math.degrees(math.atan2(y,x))+60
    # Tip and valley circle centres are 60 degrees apart. External tangency
    # gives |Ctip-Cvalley| = tip radius + valley radius.
    d,t=1.5*r,.65*r
    v=(d*d+r*r-d*r-t*t)/(2*t+d-2*r)
    a=t/(t+v)
    u=d+a*((r+v)*.5-d)
    w=a*(r+v)*math.sqrt(3)/2
    starts=[rotated(u,-w,phase+120*i) for i in range(3)]
    for i,start in enumerate(starts):
        angle=phase+120*i
        end=rotated(u,w,angle)
        yield start,rotated(d+t,0,angle),end
        yield end,rotated(r,0,angle+60),starts[(i+1)%3]


def bore_outline(p,motor):
    """Sample the same circular arcs for the plan view and clearance checks."""
    pts=[]
    for start,mid,end in bore_arcs(p,motor):
        # Symmetric endpoints about the radial line through the arc midpoint.
        length=math.hypot(*mid)
        ux,uy=mid[0]/length,mid[1]/length
        h=length-start[0]*ux-start[1]*uy
        radius=((start[0]-mid[0])**2+(start[1]-mid[1])**2)/(2*h)
        angle=math.atan2((ux*start[1]-uy*start[0])/radius,1-h/radius)
        for i in range(32):
            theta=angle*(1-i/16)
            x=length+radius*(math.cos(theta)-1)
            y=radius*math.sin(theta)
            pts.append((ux*x-uy*y,uy*x+ux*y))
    return pts


def convex_hull(points):
    pts=sorted(set(points))
    def cross(a,b,c):return (b[0]-a[0])*(c[1]-a[1])-(b[1]-a[1])*(c[0]-a[0])
    def half(seq):
        out=[]
        for p in seq:
            while len(out)>1 and cross(out[-2],out[-1],p)<=1e-10:out.pop()
            out.append(p)
        return out
    return half(pts)[:-1]+half(reversed(pts))[:-1]


def _disc_points(x,y,r,n=24):
    return [(x+r*math.cos(i*math.tau/n),y+r*math.sin(i*math.tau/n)) for i in range(n)]


@_memo_profile
def pad_outline(p,motor,shape=None,radius=None):
    """Local centred outline; bolt-pattern styles track the actual mirrored holes.
    Diameter is the bounding circle, not the across-flats size.
    """
    kind=shape or p.motor_pad_shape;r=p.motor_pad_d/2 if radius is None else radius
    if kind=='Round':return _disc_points(0,0,r,72)
    if kind=='Hexagonal':return [motor_local_point(p,motor,r*math.cos(i*math.tau/6),r*math.sin(i*math.tau/6)) for i in range(6)]
    hs=holes(p,motor)
    if not hs:hs=[motor_local_point(p,motor,r*.52*math.cos(i*math.tau/3),r*.52*math.sin(i*math.tau/3)) for i in range(3)]
    # The outer circle is preserved at every bolt lobe. Add a central hub so
    # the bore and all screw lugs remain linked by continuous material.
    reach=max(math.hypot(*h) for h in hs);lobe=max(.01,r-reach)
    hub=min(r,max(r*.43,p.motor_bore/2+.24,lobe))
    discs=[_disc_points(*h,lobe) for h in hs];centre=_disc_points(0,0,hub)
    if kind in ('Rounded triangle','Rounded square'):
        n=3 if kind=='Rounded triangle' else 4
        phase=math.atan2(hs[0][1],hs[0][0]);corner=r*(.16 if n!=len(hs) else .36)
        # For a mismatched bolt count soften the corners as needed instead
        # of sacrificing the narrow ligament around any mounting hole.
        for _ in range(10):
            rounding=r-corner
            outline=convex_hull([q for i in range(n) for q in _disc_points(corner*math.cos(phase+i*math.tau/n),corner*math.sin(phase+i*math.tau/n),rounding,48)])
            if n==len(hs) or (all(pad_edge_clearance(outline,x,y)>=p.motor_hole/2+.12 for x,y in hs) and pad_edge_clearance(outline,0,0)>=p.motor_bore/2+.15):break
            corner*=.7
        return outline
    if kind=='Smooth lobed':
        n=len(hs);phase=math.atan2(hs[0][1],hs[0][0])
        waist=min(r,max(r*.68,p.motor_bore/2+.24))
        return [(rr*math.cos(a),rr*math.sin(a)) for i in range(120)
                for a in [phase+i*math.tau/120]
                for rr in [waist+(r-waist)*(.5+.5*math.cos(n*(a-phase)))]]
    if kind=='Rounded bolt pattern':return convex_hull(centre+[q for d in discs for q in d])
    # The union of convex hub-to-lug webs is star-shaped about the axis.
    # Sample its exact polygon radial envelope; no self-intersecting outline.
    webs=[convex_hull(centre+d) for d in discs];out=[]
    for i in range(96):
        a=i*math.tau/96;u,v=math.cos(a),math.sin(a);rr=0.
        for poly in webs:
            for j,(x,y) in enumerate(poly):
                xx,yy=poly[(j+1)%len(poly)];dx,dy=xx-x,yy-y;det=u*dy-v*dx
                if abs(det)<1e-10:continue
                t=(x*dy-y*dx)/det;k=(x*v-y*u)/det
                if -1e-9<=k<=1+1e-9 and t>=0:rr=max(rr,t)
        out.append((u*rr,v*rr))
    return out


def _pad_contains(poly,x,y):
    """Same sign test as pad_edge_clearance, without computing every distance.

    On a boundary (including floating-point near misses) defer to the original
    signed-distance implementation so its zero/edge convention is retained.
    """
    inside=False
    a,b=poly[-1]
    for c,d in poly:
        if (b>y)!=(d>y):
            crossing=(c-a)*(y-b)/(d-b)+a
            if x<crossing:inside=not inside
        if (a-1e-12<=x<=c+1e-12 or c-1e-12<=x<=a+1e-12) and (b-1e-12<=y<=d+1e-12 or d-1e-12<=y<=b+1e-12):
            if abs((c-a)*(y-b)-(d-b)*(x-a))<=1e-11:
                return pad_edge_clearance(poly,x,y)>=0
        a,b=c,d
    return inside


def pad_edge_clearance(poly,x,y):
    # Signed distance to the polygon boundary (inside positive).
    inside=False;dist=float('inf')
    for i,(a,b) in enumerate(poly):
        c,d=poly[(i+1)%len(poly)];dx,dy=c-a,d-b;den=dx*dx+dy*dy
        t=max(0,min(1,((x-a)*dx+(y-b)*dy)/den)) if den else 0
        dist=min(dist,math.hypot(x-a-t*dx,y-b-t*dy))
        if (b>y)!=(d>y) and x<(c-a)*(y-b)/(d-b)+a:inside=not inside
    return dist if inside else -dist


def infill_regions(p):
    """Return enabled region, solid outline and diagonal landing points.

    Original panel footprints are unchanged. Corner regions span the two
    neighboring AIO posts and their common duct, using actual layout anchors.
    """
    ps=posts(p);out=[]
    if p.fill_centre:
        pts=[ps[k] for k in POSTS]
        out.append(('fill_centre','Centre',convex_hull(pts),pts))
    for key,label,a,b in [('fill_front','Front','FL','FR'),('fill_rear','Rear','RL','RR'),('fill_left','Left','FL','RL'),('fill_right','Right','FR','RR')]:
        if not getattr(p,key):continue
        pts=[anchor(p,a+':ring:'+label),anchor(p,a+':ring:'+b),anchor(p,b+':ring:'+a),anchor(p,b+':ring:'+label)]
        out.append((key,label,convex_hull([ps[label]]+pts),pts))
    for key,m,a,b in [('fill_fl','FL','Front','Left'),('fill_fr','FR','Front','Right'),('fill_rl','RL','Rear','Left'),('fill_rr','RR','Rear','Right')]:
        if not getattr(p,key):continue
        pts=[ps[a],anchor(p,m+':ring:'+a),anchor(p,m+':ring:'+b),ps[b]]
        out.append((key,m+' AIO-to-duct',convex_hull(pts),pts))
    return out


def infill_polygons(p):
    return [(label,pts) for _,label,pts,_ in infill_regions(p)]


def infill_layers(p):
    """Grouped plan profiles with exact extrusion dimensions, shared by CAD and preview."""
    for key,label,outline,anchors in infill_regions(p):
        style=getattr(p,key+'_style');layers=[]
        if style in (INFILL_STYLES[0],INFILL_STYLES[2]):
            layers.append((outline,p.fill_z,p.fill_h))
        if style in (INFILL_STYLES[1],INFILL_STYLES[2]):
            cx=sum(q[0] for q in anchors)/4;cy=sum(q[1] for q in anchors)/4
            corners=sorted(anchors,key=lambda q:math.atan2(q[1]-cy,q[0]-cx))
            # Extend ends a little into the landing surfaces. Exact CAD trims
            # the duct opening and component envelopes before fusing.
            for a,b in ((corners[0],corners[2]),(corners[1],corners[3])):
                d=math.dist(a,b)
                if d<.05:raise ValueError(label+' reinforcement has coincident anchors.')
                ux=(b[0]-a[0])/d;uy=(b[1]-a[1])/d;e=min(.25,p.fill_cross_width*.2)
                a=(a[0]-e*ux,a[1]-e*uy);b=(b[0]+e*ux,b[1]+e*uy)
                z=p.fill_z;h=p.fill_cross_h
                if style==INFILL_STYLES[2]:h+=p.fill_h
                layers.append((beam_polygon(a,b,p.fill_cross_width,p.fill_cross_width),z,h))
        yield label,layers


def infill_bounds(p):
    if not any(getattr(p,k) for k,_ in INFILL_FIELDS):return None
    tops=[]
    for k,_ in INFILL_FIELDS:
        if not getattr(p,k):continue
        style=getattr(p,k+'_style')
        tops.append(p.fill_h if style==INFILL_STYLES[0] else p.fill_cross_h if style==INFILL_STYLES[1] else p.fill_h+p.fill_cross_h)
    return p.fill_z,p.fill_z+max(tops)


@_memo_profile
def motor_base_outline(p,motor):
    """Stationary foot outline for the hardware reference.

    Bolt lugs use the real configured hole layout, not the bell diameter.
    The entered base diameter is a bounding diameter, with a minimum around
    each bolt lug to retain the existing reference's screw engagement.
    """
    hs=holes(p,motor)
    if hs:
        radius=max(p.motor_base_d/2,max(math.hypot(*pt) for pt in hs)+p.motor_hole*.65)
        return pad_outline(p,motor,'Lobed bolt pattern',radius)
    return _disc_points(0,0,p.motor_base_d/2,120)


def beam_polygon(a,b,w1,w2,bend=0):
    dx,dy=b[0]-a[0],b[1]-a[1];l=math.hypot(dx,dy)
    if l<.05: raise ValueError('Connection endpoints are too close')
    nx,ny=-dy/l,dx/l
    # quadratic Bezier with control displaced perpendicular to the chord
    n=12 if abs(bend)>.001 else 1
    left=[];right=[]
    for i in range(n+1):
        t=i/n;cx=a[0]+dx*t+2*(1-t)*t*bend*nx;cy=a[1]+dy*t+2*(1-t)*t*bend*ny
        tx=dx+2*(1-2*t)*bend*nx;ty=dy+2*(1-2*t)*bend*ny;ll=math.hypot(tx,ty);ox,oy=-ty/ll,tx/ll
        w=(w1+(w2-w1)*t)/2
        left.append((cx+ox*w,cy+oy*w));right.append((cx-ox*w,cy-oy*w))
    return left+right[::-1]

@_memo_profile
def support_beams(p):
    parent=getattr(p,'_support_parent',None)
    if parent is not None:return support_beams(parent)
    result=[]
    for m,(x,y) in motors(p).items():
        if paired_support(p):
            if p.motor_mount!='3-hole':raise ValueError('Angled pairs require a three-hole motor mounting pattern.')
            if not isinstance(p.support_pair_count,int) or not 1<=p.support_pair_count<=4:
                raise ValueError('Use 1–4 angled support pairs per motor.')
            if max(p.support_pair_root_angle,p.support_pair_duct_angle)>=180/p.support_pair_count:
                raise ValueError('Pair half-angles must be smaller than half the spacing between pairs.')
            if p.support_pair_count==3:
                axes=holes(p,m)
            else:
                phase=60 if p.motor_hole_layout=='Mirrored' else 0
                axes=[motor_local_point(p,m,*rotated(1.,0.,phase+i*360/p.support_pair_count))
                      for i in range(p.support_pair_count)]
            sign=((1 if m.endswith('R') else -1)*(1 if m.startswith('F') else -1)
                  if p.motor_hole_layout=='Mirrored' else 1)
            trim=math.radians(sign*p.support_pair_rotation)
            for hx,hy in axes:
                phase=math.atan2(hy,hx)+trim
                for side in (-1,1):
                    idx=len(result);q=support_context(p,idx);row=p.support_overrides.get(support_key(p,idx),{})
                    r=motor_support_radius(q)
                    root_angle=phase+math.radians(side*p.support_pair_root_angle+row.get('root_angle',0.))
                    tip_angle=phase+math.radians(side*p.support_pair_duct_angle+row.get('duct_angle',0.))
                    edge=pad_ray_radius(p,m,root_angle)
                    root=max(edge*.35,edge-min(edge*.48,max(.45,q.support_width*.65)))
                    start=(x+root*math.cos(root_angle),y+root*math.sin(root_angle))
                    end=(x+r*math.cos(tip_angle),y+r*math.sin(tip_angle))
                    result.append((start,end,q.support_width,q.support_tip_width if q.support_taper else q.support_width,(0. if straight_support(q) else side*q.support_sweep),q.support_h,q.support_ribs))
            continue
        for i in range(int(p.support_count)):
            idx=len(result);q=support_context(p,idx);row=p.support_overrides.get(support_key(p,idx),{})
            if p.support_layout=='Mirrored inward':
                sx=1 if m.endswith('R') else -1;sy=1 if m.startswith('F') else -1
                a0=math.atan2(-p.length/2,-abs((p.front_spacing if sy>0 else p.rear_spacing)/2))
                a=a0+math.radians(p.support_rotation+i*360/p.support_count)
                ux,uy=sx*math.cos(a),sy*math.sin(a);bend=q.support_sweep*sx*sy
            else:
                a=math.radians(p.support_rotation+i*360/p.support_count);ux,uy=math.cos(a),math.sin(a);bend=q.support_sweep
            offset=row.get('duct_angle',0.)
            if offset:ux,uy=rotated(ux,uy,offset)
            r=motor_support_radius(q)
            start=(x,y);end=(x+r*ux,y+r*uy)
            result.append((start,end,q.support_width,q.support_tip_width if q.support_taper else q.support_width,0. if straight_support(q) else bend,q.support_h,q.support_ribs))
    return result

def exterior_duct_link(row):
    """A structural link to a duct, distinct from an inboard motor spoke."""
    start,end=row['start'],row['end']
    return (':ring:' in start or ':ring:' in end) and start not in MOTORS and end not in MOTORS


def exterior_link_radius(p):
    # Extend the hidden end into the bore at every height, even with a
    # flared lower rim. Exact CAD subtracts the bore before fusing the
    # unchanged duct, leaving a continuous positive-volume wall junction.
    return min(ri for _,ri,_ in guard_profile(p))-min(.10,p.wall*.20)


@_memo_profile
def beams(p):
    result=support_beams(p)
    for row in p.links:
        start,end=row['start'],row['end'];a,b=anchor(p,start),anchor(p,end)
        if underside_joint(p):
            if start in MOTORS and ':ring:' in end:b=lower_ring_point(p,end,b)
            if end in MOTORS and ':ring:' in start:a=lower_ring_point(p,start,a)
        # Follow the wall at each actual bridge attachment, even with flare.
        h=row['height'] or p.bridge_h
        z=0. if p.structure_profile=='Flat' else guard_bottom(p)+p.bridge_attach_z
        r=exterior_link_radius(p) if exterior_duct_link(row) else guard_attachment_radius(p,z,h)
        def fit(name,pt):
            x,y=motors(p)[name.split(':ring:',1)[0]]
            dx,dy=pt[0]-x,pt[1]-y;length=math.hypot(dx,dy)
            return x+r*dx/length,y+r*dy/length
        if ':ring:' in start and not (underside_joint(p) and end in MOTORS):a=fit(start,a)
        if ':ring:' in end and not (underside_joint(p) and start in MOTORS):b=fit(end,b)
        result.append((a,b,row['width'] or p.bridge_width,row['width'] or p.bridge_width,row['bend'],h,row['rib']))
    return result

def aio_platform_posts(p):
    return {name:xy for name,xy in posts(p).items() if getattr(p,'aio_platform_'+name.lower())}

def aio_platform_outlines(p):
    """Post centres and widened footprints of their direct duct links."""
    active=aio_platform_posts(p)
    if not active:return {}
    paths={name:[] for name in active}
    n=len(MOTORS)*supports_per_motor(p)
    for row,beam in zip(p.links,beams(p)[n:]):
        if not exterior_duct_link(row):continue
        name=row['start'] if row['start'] in active else row['end']
        if name not in active:continue
        a,b,w1,w2,bend=beam[:5]
        extra=2*p.aio_platform_width
        paths[name].append(beam_polygon(a,b,w1+extra,w2+extra,bend))
    return {name:(xy,paths[name]) for name,xy in active.items()}


def guard_bottom(p):
    return p.guard_z+(p.guard_lift if p.structure_profile!='Flat' else 0)


def pad_bottom(p):
    return p.motor_pad_z if p.structure_profile!='Flat' else 0

def motor_reference_dimensions(p):
    """Independent physical motor dimensions; only the shaft reaches the prop.
    The nominal frame-design prop plane is never changed by a presentation model.
    """
    if p.motor_ref_d>0:d=p.motor_ref_d
    elif p.motor_mount=='3-hole':d=p.motor_pattern+max(2.2,p.motor_hole*1.5)
    elif p.motor_mount=='4-hole':d=p.motor_pattern*1.35+max(2.0,p.motor_hole)
    else:d=p.motor_base_d
    foot=p.motor_ref_foot_h or d*.11
    neck=p.motor_neck_h or d*.16
    bell=p.motor_bell_h or d*.44
    if p.motor_total_h>0:
        neck=p.motor_total_h-foot-bell
    seat=pad_bottom(p)+p.motor_pad_h
    bottom=seat+foot+neck
    top=bottom+bell
    boss=min(.5,d*.045,bell*.18)
    return d,foot,neck,bell,seat,bottom,top,boss



def motor_shaft_height(p):
    """Physical exposed shaft length, measured from main bell top."""
    return p.motor_shaft_h or motor_reference_dimensions(p)[0]*.55


def reference_prop_z(p):
    """Physical hub centre when a detailed motor is used, otherwise design Z.
    The hub underside sits on the raised rotor crown boss, not inside the bell.
    This is presentation-only; the nominal frame clearance plane remains editable.
    """
    if not p.detail_motors:return p.prop_z
    dims=motor_reference_dimensions(p)
    return dims[6]+dims[7]+p.prop_hub_h/2


def endpoint_z(p,name,attachment):
    if name in MOTORS:return pad_bottom(p)
    if ':ring:' in name:return guard_bottom(p)+attachment
    return 0.0  # AIO post and free X,Y point at frame datum


def beam_specs(p):
    return iter(_beam_specs_tuple(p))

@_memo_profile
def _beam_specs_tuple(p):
    return tuple(_iter_beam_specs(p))

def _iter_beam_specs(p):
    """Extend legacy plan beams with independent Z and endpoint heights."""
    for i,beam in enumerate(beams(p)):
        a,b,w1,w2,bend,h,rib=beam
        n=len(MOTORS)*supports_per_motor(p)
        q=support_context(p,i) if i<n else p
        if straight_support(p) and i<n:
            z2,h2=straight_support_end(q)
            yield beam,pad_bottom(p),z2,h2
            continue
        if outer_support(p) and i<n:
            h2=q.support_end_h if q.support_taper and p.structure_profile!='Flat' else h
            yield beam,pad_bottom(p),guard_bottom(p)-h2-.05,h2
            continue
        if i>=n and exterior_duct_link(p.links[i-n]):
            row=p.links[i-n]
            # Flush with the actual lower rim, irrespective of motor-pad Z
            # or legacy link offset. Keep the other end at its own datum.
            z1=guard_bottom(p) if ':ring:' in row['start'] else endpoint_z(p,row['start'],0.)
            z2=guard_bottom(p) if ':ring:' in row['end'] else endpoint_z(p,row['end'],0.)
            yield beam,z1,z2,h
            continue
        if p.structure_profile=='Flat':yield beam,0.,0.,h;continue
        if i<n:
            z1,z2=pad_bottom(p),guard_bottom(p)+q.support_attach_z
            h2=q.support_end_h if q.support_taper else h
            if underside_joint(p):z2=guard_bottom(p)-h2+underside_overlap(p,q.support_attach_z,h2)
        else:
            row=p.links[i-n]
            z1=endpoint_z(p,row['start'],p.bridge_attach_z)
            z2=endpoint_z(p,row['end'],p.bridge_attach_z)
            h2=h
            if underside_joint(p):
                start,end=row['start'],row['end']
                if start in MOTORS and ':ring:' in end:z2=guard_bottom(p)-h2+underside_overlap(p,p.bridge_attach_z,h2)
                if end in MOTORS and ':ring:' in start:z1=guard_bottom(p)-h+underside_overlap(p,p.bridge_attach_z,h)
        yield beam,z1,z2,h2


def bridge_tie_specs(p):
    """One independent post-to-bridge tie per selected inter-duct gap.

    Use the actual edited bridge centreline, including its bend and elevation.
    If several bridges span the same ducts, use the outermost midpoint in
    that side's outward direction. Never synthesize a missing bridge.
    """
    active=[(label,m1,m2) for key,label,m1,m2 in BRIDGE_TIE_FIELDS if getattr(p,key)]
    if not active:return
    n=len(MOTORS)*supports_per_motor(p)
    specs=list(beam_specs(p))[n:]
    ps=posts(p)
    for label,m1,m2 in active:
        outward={'Front':(0,1),'Rear':(0,-1),'Left':(-1,0),'Right':(1,0)}[label]
        candidates=[]
        for i,row in enumerate(p.links):
            ends=(row['start'],row['end'])
            if not all(':ring:' in end for end in ends):continue
            if {end.split(':ring:',1)[0] for end in ends}!={m1,m2}:continue
            beam,z1,z2,h2=specs[i]
            a,b,w1,w2,bend,h,rib=beam
            dx,dy=b[0]-a[0],b[1]-a[1];l=math.hypot(dx,dy)
            if l<.05:continue
            x=(a[0]+b[0])/2-bend*dy/(2*l);y=(a[1]+b[1])/2+bend*dx/(2*l)
            z=(z1+z2)/2;bh=(h+h2)/2
            if p.structure_profile!='Flat' or abs(z1-z2)>1e-8:
                # t=0.5 is always sampled; its normal is perpendicular to
                # the chord, even for a bent quadratic centreline.
                st=min(beam_sections(p,beam,z1,z2,h2),key=lambda q:math.hypot(q[0]-x,q[1]-y))
                x,y,z,bh=st[0],st[1],st[4],st[5]
            candidates.append((x*outward[0]+y*outward[1],i,(x,y),z,bh))
        if not candidates:raise ValueError(label+' bridge tie needs an existing ring-to-ring connection between '+m1+' and '+m2+'.')
        _,idx,b,z,bh=max(candidates,key=lambda q:(q[0],-q[1]))
        a=ps[label];length=math.dist(a,b)
        if length<=p.post_d/2+.05:raise ValueError(label+' bridge midpoint is already within the AIO post; move the bridge outward or disable its tie.')
        # The endpoints are buried in the existing post and bridge; the
        # screw bore is cut after fusion. The bottom follows both landings.
        ux,uy=(b[0]-a[0])/length,(b[1]-a[1])/length
        nx,ny=-uy,ux
        blend=min(length*.45,max(p.tie_width,p.tie_flare*2))
        ts=sorted({round(t,10) for t in [*(i/12 for i in range(13)),blend/length,1-blend/length]})
        sections=[]
        for t in ts:
            x,y=a[0]+(b[0]-a[0])*t,a[1]+(b[1]-a[1])*t
            f=t if p.structure_profile!='Curved' else t+(t*t*(3-2*t)-t)*p.vertical_curve
            base=z*f
            # Independent nominal height, capped only at the two landings
            # so the strut does not protrude over either mounting surface.
            q0=max(0.,1-t*length/blend);q1=max(0.,1-(1-t)*length/blend)
            ease=lambda q:q*q*(3-2*q)
            height=p.tie_height-(p.tie_height-min(p.tie_height,p.post_h))*ease(q0)-(p.tie_height-min(p.tie_height,bh))*ease(q1)
            width=p.tie_width+p.tie_flare*(ease(q0)+ease(q1))
            sections.append(((x+nx*width/2,y+ny*width/2,base),
                             (x-nx*width/2,y-ny*width/2,base),
                             (x-nx*width/2,y-ny*width/2,base+height),
                             (x+nx*width/2,y+ny*width/2,base+height)))
        yield label,idx,sections


def bridge_tie_outline(sections):
    return [q[0][:2] for q in sections]+[q[1][:2] for q in reversed(sections)]


def underside_ends(p,beam,z1,z2,h2):
    """Identify the actual lower-rim endpoint of a recessed support."""
    if (outer_support(p) or straight_support(p)) and beam in support_beams(p):return False,False
    if not underside_joint(p):return False,False
    a,b,w1,w2,bend,h,rib=beam;lo=guard_bottom(p)
    def at_rim(pt,z,height):
        return z<lo-1e-8 and z+height>lo and any(abs(math.dist(pt,m)-lower_ring_mid(p))<1e-5 for m in motors(p).values())
    return at_rim(a,z1,h),at_rim(b,z2,h2)


def rib_extra_height(p,beam,z1,z2,h2,station):
    """Blend the reinforcing rib into the lower-rim landing, not up the wall."""
    start,end=underside_ends(p,beam,z1,z2,h2)
    factor=1.
    for enabled,pt in zip((start,end),beam[:2]):
        if enabled:
            t=min(1.,math.dist(station[:2],pt)/max(.8,p.junction_length,p.wall))
            factor=min(factor,t*t*(3-2*t))
    return p.rib_h*factor


def _segment_distance(x,y,a,b):
    dx,dy=b[0]-a[0],b[1]-a[1]
    t=max(0.,min(1.,((x-a[0])*dx+(y-a[1])*dy)/max(1e-12,dx*dx+dy*dy)))
    return math.hypot(x-a[0]-t*dx,y-a[1]-t*dy)


@_memo_profile
def battery_route_regions(p):
    """Plan keep-outs with a minimum brace-bottom Z, not global frame lift.

    Integrated holder can join frame material; only the LiPo needs its
    own space. Detachable holder also needs space for its flange and bands.
    """
    if not p.battery_enabled or not p.battery_auto_route:return []
    a=p.battery_w/2+p.battery_clearance
    regions=[('rect',(0.,p.battery_y,a,p.battery_l/2),battery_top(p)+p.battery_clearance+.15)]
    if not integrated_battery_holder(p):
        for cy,b in battery_retaining_bands(p):
            for side in (-1,1):
                regions.append(('rect',(side*(a+p.battery_wall/2),cy,p.battery_wall/2,b/2),0.))
        for aa,bb,width in battery_web(p):
            regions.append(('line',(aa,bb,width/2),0.))
        for x,y in battery_mounts(p).values():
            regions.append(('circle',(x,y,p.battery_mount_width/2),0.))
        for pts in battery_reinforcement_footprints(p):
            x0=min(x for x,y in pts);x1=max(x for x,y in pts)
            y0=min(y for x,y in pts);y1=max(y for x,y in pts)
            regions.append(('rect',((x0+x1)/2,(y0+y1)/2,(x1-x0)/2,(y1-y0)/2),0.))
    return regions


def _route_floor(x,y,w,z,regions,blend):
    """Conservative cross-section footprint and smooth approach to clearance."""
    result=z
    for kind,data,floor in regions:
        if floor<=z:continue
        if kind=='rect':
            cx,cy,hx,hy=data
            d=math.hypot(max(0.,abs(x-cx)-hx),max(0.,abs(y-cy)-hy))
        elif kind=='line':
            a,b,r=data;d=_segment_distance(x,y,a,b)-r
        else:
            cx,cy,r=data;d=math.hypot(x-cx,y-cy)-r
        # Margin covers brace width, loft interpolation and fit tolerance.
        t=max(0.,min(1.,1.-(d-w/2-.25)/blend))
        weight=t*t*(3.-2.*t)
        result=max(result,z+(floor-z)*weight)
    return result


def beam_sections(p,beam,z1,z2,h2):
    return iter(_beam_sections_tuple(p,beam,z1,z2,h2))

@_memo_profile
def _beam_sections_tuple(p,beam,z1,z2,h2):
    return tuple(_iter_beam_sections(p,beam,z1,z2,h2))

def _iter_beam_sections(p,beam,z1,z2,h2):
    """Ruled loft stations in vertical planes normal to the plan curve.
    Width blends into each attachment; Z is linear or smoothstep.
    The endpoint positions remain exact, including custom plan bends.
    """
    a,b,w1,w2,bend,h,rib=beam
    dx,dy=b[0]-a[0],b[1]-a[1];l=math.hypot(dx,dy)
    if l<.05:raise ValueError('Connection endpoints are too close')
    nx,ny=-dy/l,dx/l
    # Add stations at the blend transitions, even for long supports.
    is_spoke=beam in support_beams(p)
    blend=min(.45,p.junction_length/l) if not is_spoke or p.support_junctions else 0.
    if p.structure_profile=='Flat' and is_spoke:blend=0.
    ts=set(i/8 for i in range(9))
    if blend>1e-6:ts.update((blend/2,blend,1-blend,1-blend/2))
    # Keep a flat landing inside each motor pad. Start the rise only at
    # its outer edge, for both spokes and custom motor-to-motor links.
    centres=tuple(motors(p).values())
    start_pad=any(math.dist(a,c)<1e-6 for c in centres)
    end_pad=any(math.dist(b,c)<1e-6 for c in centres)
    start_rim,end_rim=underside_ends(p,beam,z1,z2,h2)
    if is_spoke and paired_support(p):start_pad=True
    t0=(paired_landing(p,beam) if is_spoke and paired_support(p) else motor_pad_landing(p,beam))/l if start_pad else 0.
    reverse=(b,a,w2,w1,-bend,h2,rib)
    t1=1.-motor_pad_landing(p,reverse)/l if end_pad else 1.
    if t1<=t0+1e-8:raise ValueError('Motor pad landings leave no structural link span.')
    ts.update((t0,t1))
    # Transition only immediately after the level landing, without
    # imposing motor-pad thickness on the duct end or the entire strut.
    root_blend=min((t1-t0)*.45,max(.6,min(2.,abs(p.motor_pad_h-h)*2.))/l) if start_pad else 0.
    end_blend=min((t1-t0)*.45,max(.6,min(2.,abs(p.motor_pad_h-h2)*2.))/l) if end_pad else 0.
    if root_blend:ts.update((t0+root_blend/2,t0+root_blend))
    if end_blend:ts.update((t1-end_blend/2,t1-end_blend))
    if (start_rim or end_rim) and p.structure_profile=='Curved':
        # Denser sections at the steep end of the quarter-arc-like sweep.
        for u in (.85,.93,.97,.99):
            ts.add(t0+(t1-t0)*(1-u if start_rim else u))
    regions=battery_route_regions(p) if min(z1,z2)<0 else []
    route_blend=max(1.5,min(3.,p.junction_length))
    # Only refine sampling for beams that actually approach the keep-out.
    def station(t):
        cx=a[0]+dx*t+2*(1-t)*t*bend*nx;cy=a[1]+dy*t+2*(1-t)*t*bend*ny
        tx=dx+2*(1-2*t)*bend*nx;ty=dy+2*(1-2*t)*bend*ny;ll=math.hypot(tx,ty)
        ox,oy=-ty/ll,tx/ll
        u=max(0.,min(1.,(t-t0)/(t1-t0)))
        ease=u*u*(3-2*u)
        if start_rim or end_rim:
            # Nearly horizontal at the pad, steep toward the bottom rim.
            # Rounded, finite-slope quarter-ellipse approximation, reversed
            # for ring-to-motor links. The short rim landing bonds to the foot.
            v=1-u if start_rim else u
            arc=(1-math.sqrt(max(0.,1-.96*v*v)))/.8
            ease=1-arc if start_rim else arc
        f=u if p.structure_profile=='Print-optimized ramp' else u+(ease-u)*p.vertical_curve
        z=z1+(z2-z1)*f
        height=h+(h2-h)*t
        def landing_weight(distance,blend):
            q=max(0.,min(1.,1.-distance/max(blend,1e-9)))
            return q*q*(3.-2.*q)
        if start_pad:
            weight=landing_weight(t-t0,root_blend)
            height+=(p.motor_pad_h-height)*weight
        if end_pad:
            weight=landing_weight(t1-t,end_blend)
            height+=(p.motor_pad_h-height)*weight
        extra=0
        if blend>1e-6:
            q=max(0,1-min(t,1-t)/blend);extra=p.junction_extra*q*q*(3-2*q)
        width=w1+(w2-w1)*t+extra
        return cx,cy,ox,oy,z,height,width
    def routed(t,st):
        cx,cy,ox,oy,z,height,width=st
        if not regions or t<=t0+1e-8 or t>=t1-1e-8:return st
        target=_route_floor(cx,cy,width,z,regions,route_blend)
        # Never move a fixed attachment or motor landing. Smoothly ramp
        # from it; a remaining real collision is handled by exact validation.
        # No fade near a post or guard whose fixed height already clears
        # the region: that would dip the brace into the mounting flange.
        edge_distance=min((t-t0)*l if z1<target-1e-8 else float('inf'),
                          (t1-t)*l if z2<target-1e-8 else float('inf'))
        edge=max(0.,min(1.,edge_distance/max(.6,min(1.5,route_blend))))
        edge=edge*edge*(3-2*edge)
        return cx,cy,ox,oy,z+(target-z)*edge,height,width
    if regions:
        samples=[i/16 for i in range(17)]
        if any(routed(t,station(t))[4]>station(t)[4]+1e-6 for t in samples):
            ts.update(samples)
    for t in sorted(set(round(v,9) for v in ts)):
        yield routed(t,station(t))


@_memo_profile
def guard_profile(p):
    """Stations of the revolved guard: absolute Z, inner and outer radii."""
    lo=guard_bottom(p);hi=lo+p.guard_height;ir=inner_radius(p)
    # Aerodynamic flare changes the bore and the base outer wall together,
    # keeping constant radial wall thickness. Its axial span is independent
    # of the reinforcement height and of motor/bridge attachment settings.
    # A quarter-height taper avoids the former very short lower flare lip.
    span=p.guard_height*.25
    tilt=math.tan(math.radians(p.guard_wall_tilt))
    low_end=lo+span;upper_start=hi-span
    lower_h=min(p.guard_height,max(0.,p.lower_rim_height)) if p.lower_rim_extra>0 else 0.
    upper_h=min(p.guard_height,max(0.,p.upper_rim_height)) if p.upper_rim_extra>0 else 0.
    # Build the optional lip into the same revolved profile, never as a
    # separate Boolean ring. Keep the existing bore and top Z unchanged.
    lip_on=p.top_lip_enabled and p.top_lip_extension>0 and p.guard_height>0
    lip_band=min(p.guard_height,max(0.,p.top_lip_thickness)) if lip_on else 0.
    lip_taper=min(max(0.,p.guard_height-lip_band),max(0.,p.top_lip_taper)) if lip_on else 0.
    lip_shoulder=hi-lip_band
    lip_start=lip_shoulder-lip_taper
    def lip_extra(z):
        if not lip_on or lip_taper<=0:return 0.
        return p.top_lip_extension*max(0.,min(1.,(z-lip_start)/lip_taper))
    def flare(z):
        if z<low_end:return p.outlet_flare*(low_end-z)/span
        if z>upper_start:return p.inlet_flare*(z-upper_start)/span
        return 0.
    def wall_tilt(z):
        # Explicit lower-rim datum: neither rim diameter nor axis is translated.
        return tilt*(z-lo)
    def extra(z):
        lower=p.lower_rim_extra*max(0.,1-(z-lo)/lower_h) if lower_h>0 else 0.
        upper=p.upper_rim_extra*max(0.,1-(hi-z)/upper_h) if upper_h>0 else 0.
        return lower+upper
    stations=[lo,hi]
    if p.outlet_flare:stations.append(low_end)
    if p.inlet_flare:stations.append(upper_start)
    if lower_h:stations.append(lo+lower_h)
    if upper_h:stations.append(hi-upper_h)
    if lip_on and lip_taper>0:stations.extend((lip_start,lip_shoulder))
    # Merge numerical duplicates to avoid zero-length revolved edges.
    zs=[]
    for z in sorted(stations):
        if not zs or z-zs[-1]>1e-8:zs.append(z)
    return [(z,ir+wall_tilt(z)+flare(z),ir+wall_tilt(z)+flare(z)+p.wall+extra(z)+lip_extra(z)) for z in zs]


def guard_outer_radius(p):
    return max(ro for _,_,ro in guard_profile(p))


def guard_radius_range(p,z0,z1):
    """Extrema of the actual piecewise-linear profile over a Z interval."""
    lo,hi=sorted((z0,z1))
    rows=[guard_radii_at(p,lo),guard_radii_at(p,hi)]
    rows.extend((ri,ro) for z,ri,ro in guard_profile(p) if lo<z<hi)
    return min(ri for ri,_ in rows),max(ro for _,ro in rows)


def propeller_guard_clearance(p):
    # The exact assembly uses a 0.2 mm swept disc centred on design prop_z.
    # Keep a radial safety margin; the upper/lower mouth need not fit the
    # entire prop diameter when it is outside this swept height.
    return guard_radius_range(p,p.prop_z-.1,p.prop_z+.1)[0]-p.prop/2


def guard_attachment_radius(p,z,height):
    """Keep the old nominal anchor when safely inside the actual wall."""
    lo=guard_bottom(p);hi=lo+p.guard_height
    a=max(lo,z);b=min(hi,z+height)
    ri,ro=guard_radii_at(p,(a+b)/2 if b>=a else max(lo,min(hi,z)))
    nominal=ring_mid(p);margin=min(.1,(ro-ri)*.2)
    return nominal if ri+margin<=nominal<=ro-margin else (ri+ro)/2


def motor_support_radius(p):
    if straight_support(p):
        z,h=straight_support_end(p)
        return guard_attachment_radius(p,z,h)
    if outer_support(p):return guard_radii_at(p,guard_bottom(p))[1]+p.support_outer_depth*.65
    if underside_joint(p):return lower_ring_mid(p)
    z=0. if p.structure_profile=='Flat' else guard_bottom(p)+p.support_attach_z
    h=p.support_end_h if p.support_taper and p.structure_profile!='Flat' else p.support_h
    return guard_attachment_radius(p,z,h)


def guard_radii_at(p,z):
    profile=guard_profile(p)
    if z<=profile[0][0]:return profile[0][1:]
    for (a,ri,ro),(b,ri2,ro2) in zip(profile,profile[1:]):
        if z<=b:
            t=(z-a)/(b-a);return ri+(ri2-ri)*t,ro+(ro2-ro)*t
    return profile[-1][1:]


def uniform_recessed_spoke(p,beam,z1,z2,h2):
    """The nominal motor spokes are uniform unless taper/widening is requested."""
    return (p.structure_profile=='Curved' and beam in support_beams(p)
            and not p.support_taper and not p.support_junctions
            and underside_ends(p,beam,z1,z2,h2)==(False,True))


def _uniform_spoke_profiles(p,beam,z1,z2,h2,rib=False):
    """One smooth centreline and true perpendicular, constant-size sections.

    Use a cubic quarter-arc centreline with horizontal pad and vertical rim
    tangents. Do not mix the former near-rim fitting/rotation blends into
    the exposed profile. The exact solid builder clips only the penetration
    above the bottom of the guard if the selected section exceeds the rim.
    """
    a,b,w1,w2,bend,h,_=beam
    dx,dy=b[0]-a[0],b[1]-a[1];length=math.hypot(dx,dy)
    ux,uy=dx/length,dy/length;nx,ny=-uy,ux
    # Keep the full-height landing level through the motor seat before
    # beginning the curve. The seating cutter remains unchanged.
    landing=motor_pad_landing(p,beam)
    startz=z1+h/2;endz=z2+h2;rise=endz-startz
    c=.18+.3722847498*p.vertical_curve
    run=length-landing
    regions=battery_route_regions(p)
    route_blend=max(1.5,min(3.,p.junction_length))
    root_blend=min(.45,max(.6,min(2.,abs(p.motor_pad_h-h)*2.))/run)
    def root_weight(t):
        q=max(0.,min(1.,1.-t/max(root_blend,1e-9)))
        return q*q*(3.-2.*q)
    def centre(t):
        u=1-t
        r=landing+run*(3*u*u*t*c+3*u*t*t+t*t*t)
        z=startz+rise*(3*u*t*t*(1-c)+t*t*t)+(p.motor_pad_h-h)*.5*root_weight(t)
        lateral=32*bend*t**3*(1-t)**3
        x=a[0]+ux*r+nx*lateral;y=a[1]+uy*r+ny*lateral
        if regions and 0<t<1:
            # Keep automatic battery routing, but never move either joint.
            target=_route_floor(x,y,w1,z-h/2,regions,route_blend)+h/2
            edge=min(1.,t*run/max(.6,route_blend),(1-t)*run/max(.6,route_blend))
            z+=(target-z)*edge*edge*(3-2*edge)
        return x,y,z
    result=[]
    t_end=.88 if rib else 1.
    def section(x,y,z,tx,ty,tz,at_pad=False,t=0.):
        plan=math.hypot(tx,ty)
        if plan<1e-10:tx,ty,plan=ux,uy,1.
        sx,sy=tx/plan,ty/plan;angle=math.atan2(tz,plan)
        if t==1.:sx,sy,angle=ux,uy,math.pi/2
        ox,oy=-sy,sx
        vx,vy,vz=-sx*math.sin(angle),-sy*math.sin(angle),math.cos(angle)
        width=w1;thick=h+(p.motor_pad_h-h)*root_weight(t)
        if at_pad:thick=p.motor_pad_h;z=z1+thick/2
        if rib:
            width=min(width,p.rib_width)
            # Taper the explicitly requested rib before the guard contact.
            fade=max(0.,min(1.,(t_end-t)*run/max(.8,p.junction_length,p.wall)))
            fade=fade*fade*(3-2*fade)
            low=thick/2-.08;high=thick/2-.02+(p.rib_h+.02)*fade
        else:low,high=-thick/2,thick/2
        return tuple((x+side*ox*width/2+vx*offset,y+side*oy*width/2+vy*offset,z+vz*offset)
                     for side,offset in ((1,low),(-1,low),(-1,high),(1,high)))
    # The first flat section lies within the motor pad; the second is the
    # tangent start of the arc. Straight-in-plan profiles use a separate
    # straight landing edge in the CAD face, not an interpolated kink.
    result.append(section(a[0],a[1],startz,ux,uy,0.,True))
    ts=sorted(set([t_end*i/24 for i in range(25)]+[t for t in (root_blend/2,root_blend) if 0<t<t_end]))
    for i,t in enumerate(ts):
        x,y,z=centre(t)
        if i==0:tx,ty,tz=ux,uy,0.
        elif t==1. and not rib:
            # Explicit vertical tangent, radial section at the lower rim.
            tx,ty,tz=ux*1e-10,uy*1e-10,max(rise,1e-6)
        else:
            prev=centre(t-1e-4);nxt=centre(t+1e-4)
            tx,ty,tz=(nxt[k]-prev[k] for k in range(3))
        result.append(section(x,y,z,tx,ty,tz,i==0,t))
    return result


@_memo_profile
def underside_profiles(p,beam,z1,z2,h2,rib=False):
    """Turn the end section into a horizontal landing INSIDE the rim.

    The normal of the rectangular section rotates progressively, so the
    final station is not a vertical block dangling from the guard. Match
    the true revolved rim radii at the penetration height. Keep the pad
    landing and other fixed attachments unchanged. Same sections feed CAD
    and preview. The rib tapers into the base before the terminal station.
    """
    start,end=underside_ends(p,beam,z1,z2,h2)
    if not (start or end):return []
    is_pair=paired_support(p) and beam in support_beams(p)
    if uniform_recessed_spoke(p,beam,z1,z2,h2) and not is_pair:
        return _uniform_spoke_profiles(p,beam,z1,z2,h2,rib)
    rim=beam[0 if start else 1]
    mx,my=(support_motor_center(p,beam) if beam in support_beams(p)
           else min(motors(p).values(),key=lambda m:abs(math.dist(m,rim)-lower_ring_mid(p))))
    rr=math.dist((mx,my),rim);rx,ry=(rim[0]-mx)/rr,(rim[1]-my)/rr
    sign=-1. if start else 1.
    h_end=beam[5] if start else h2
    z_end=(z1 if start else z2)+h_end
    ri,ro=guard_radii_at(p,z_end)
    # Cap uses an inscribed rectangle, not a wide tangential chord that
    # can poke through the curved outer wall. Width remains user-driven
    # elsewhere; only the concealed landing is constrained by actual rim.
    st=list(beam_sections(p,beam,z1,z2,h2))
    result=[]
    uniform=beam in support_beams(p) and not p.support_taper and not p.support_junctions and not is_pair
    blend=max(1.2,min(math.dist(*beam[:2])*.40,max(2.,h_end*2,p.junction_length)))
    prepared=[]
    for section in st:
        x,y,ox,oy,z,h,w=section
        dist=math.dist((x,y),rim)
        q=max(0.,min(1.,1.-dist/blend));q=q*q*(3.-2.*q)
        # Tangent in direction of the beam, and ring radial tangent at cap.
        tx,ty=oy,-ox
        tx,ty=tx*(1-q)+sign*rx*q,ty*(1-q)+sign*ry*q
        norm=math.hypot(tx,ty)
        if norm<1e-8:tx,ty=sign*rx,sign*ry
        else:tx,ty=tx/norm,ty/norm
        ox,oy=-ty,tx
        # Inscribed rectangular section at exact joint height. A modest
        # margin avoids coplanar side faces in the final Boolean union.
        capw=min(w,2*math.sqrt(max(0.,(ro-.02)**2-(ri+.02)**2))*.85)
        outer=math.sqrt(max((ri+.025)**2,(ro-.02)**2-(capw/2)**2))
        thick=min(h_end,max(.025,outer-ri-.04))
        target_r=ri+.02+thick/2
        x+=(target_r-rr)*rx*q;y+=(target_r-rr)*ry*q
        cz=z+h/2+q*h/2
        # A uniform spoke only narrows where the real rim cannot contain
        # its full section. Keep this transition local to the joint, not
        # throughout the visible curve.
        fit=q
        if uniform:
            distance=math.hypot(math.hypot(x-(mx+target_r*rx),y-(my+target_r*ry)),cz-z_end)
            fit=max(0.,min(1.,1.-distance/max(.6,h_end)))
            fit=fit*fit*(3.-2.*fit)
        w=w+(capw-w)*fit;hh=h+(thick-h)*fit
        prepared.append((section,x,y,cz,tx,ty,ox,oy,w,hh,q))
    for i,(section,x,y,cz,tx,ty,ox,oy,w,hh,q) in enumerate(prepared):
        # A perpendicular cross-section maintains actual thickness on the
        # steep part of a curved spoke. An always-vertical section looks
        # thinner as the slope increases, even with identical input sizes.
        theta=math.pi/2*q
        if uniform:
            if q>=1.-1e-8:theta=math.pi/2
            else:
                before=prepared[max(0,i-1)];after=prepared[min(len(prepared)-1,i+1)]
                theta=math.atan2(sign*(after[3]-before[3]),math.hypot(after[1]-before[1],after[2]-before[2]))
                # Preserve the flat mounting landing even at its boundary.
                if abs(cz-(z1+beam[5]/2 if end else z2+h2/2))<1e-8:theta=0.
        nx,ny,nz=-sign*tx*math.sin(theta),-sign*ty*math.sin(theta),math.cos(theta)
        if rib:
            w=min(w,p.rib_width);extra=rib_extra_height(p,beam,z1,z2,h2,section)*(1-q)
            low,high=hh/2-.05,hh/2+extra
            # At the cap, contain the rib within the base section rather
            # than creating a thin projecting lip outside the ring.
            if q>0:high-=min(.02,hh*.2)*q
            low=min(low,high-.015)
        else:low,high=-hh/2,hh/2
        # For a reversed beam the top direction must remain geometrically
        # upward; the radial direction is inward in either traversal.
        result.append(tuple((x+side*ox*w/2+nx*offset,y+side*oy*w/2+ny*offset,cz+nz*offset)
                     for side,offset in ((1,low),(-1,low),(-1,high),(1,high))))
    return result


@_memo_profile
def beam_outline(p,beam,z1,z2,h2):
    if straight_support(p) and beam in support_beams(p):
        sections=straight_support_sections(p,beam,z1,z2,h2)
        first,last=sections[0],sections[-1]
        return [first[0][:2],last[0][:2],last[1][:2],first[1][:2]]
    if p.structure_profile=='Flat':return beam_polygon(*beam[:5])
    profiles=underside_profiles(p,beam,z1,z2,h2)
    if profiles:
        # Plan projection of the two longitudinal outside edges and cap.
        def middle(a,b):return ((a[0]+b[0])/2,(a[1]+b[1])/2)
        return ([middle(f[0],f[3]) for f in profiles[:-1]]+
                [profiles[-1][i][:2] for i in (3,0,1,2)]+
                [middle(f[1],f[2]) for f in reversed(profiles[:-1])]) if not underside_ends(p,beam,z1,z2,h2)[0] else (
                [pt[:2] for pt in (profiles[0][0],profiles[0][3])]+[middle(f[0],f[3]) for f in profiles[1:]]+
                [middle(f[1],f[2]) for f in reversed(profiles[1:])]+[pt[:2] for pt in (profiles[0][2],profiles[0][1])])
    stations=list(beam_sections(p,beam,z1,z2,h2))
    return [(x+ox*w/2,y+oy*w/2) for x,y,ox,oy,z,h,w in stations]+[(x-ox*w/2,y-oy*w/2) for x,y,ox,oy,z,h,w in reversed(stations)]


def compact_battery_holder(p):
    return p.battery_holder_style==BATTERY_HOLDER_STYLES[1]


def open_battery_holder(p):
    return p.battery_holder_style==BATTERY_HOLDER_STYLES[2]


def frame_battery_holder(p):
    return p.battery_holder_style==BATTERY_HOLDER_STYLES[3]


def suspended_battery_holder(p):
    return p.battery_holder_style==BATTERY_HOLDER_STYLES[4]


def duct_ladder_holder(p):
    return frame_battery_holder(p) or suspended_battery_holder(p)


def integrated_battery_holder(p):
    return duct_ladder_holder(p) or p.battery_mount=='Integrated'


def battery_fastener_bottom(p,key,drop=0.):
    return -p.battery_tab_h-drop if p.battery_enabled and key in battery_mounts(p) else 0.


def frame_ladder_angles(p):
    return tuple(getattr(p,f'battery_frame_anchor_angle_{i}') for i in range(1,p.battery_frame_anchor_count+1))


def _frame_ladder_reference_root(y, end, outer, w, y0, y1):
    """Choose a rail station using ONLY the nominal slot geometry.

    Preserve the previous default landing where possible. If the nominal
    duct point cannot fit, use a rail-based fallback; the actual angle is
    validated separately and must never reposition this station.
    """
    dx=end[0]-outer
    if abs(dx)<1e-8:
        return max(y0+w/2,min(y1-w/2,y))
    k=(w/(2*abs(dx)))**2
    cuts=[y0,y1]
    for edge in (y0,y1):
        A=1-k;B=2*(k*end[1]-edge);C=edge*edge-k*(end[1]*end[1]+dx*dx)
        if abs(A)<1e-12:
            if abs(B)>1e-12:cuts.append(-C/B)
        else:
            disc=B*B-4*A*C
            if disc>=0:
                q=math.sqrt(disc);cuts.extend(((-B-q)/(2*A),(-B+q)/(2*A)))
    cuts=sorted(set(max(y0,min(y1,c)) for c in cuts))
    def fits(c):
        half=w/2*math.hypot(dx,end[1]-c)/abs(dx)
        return c-half>=y0-1e-8 and c+half<=y1+1e-8
    candidates=[c for c in cuts if fits(c)]
    for l,r in zip(cuts,cuts[1:]):
        if fits((l+r)/2):candidates.append(max(l,min(r,y)))
    if candidates:return min(candidates,key=lambda c:abs(c-y))
    return max(y0+w/2,min(y1-w/2,y))


def frame_ladder_anchors(p):
    """Independent duct angles with fixed, mirrored holder-side stations.

    Slot 1/2/3 retain their nominal 0/15/30 degree rail stations regardless
    of the selected duct angle or number of active attachments.
    """
    a=p.battery_w/2+p.battery_clearance+p.battery_wall/2
    lo,hi=battery_stations(p);band=battery_band_width(p)
    y0,y1=lo-band/2,hi+band/2
    # Fixed holder stations must not move when changing landing height or thickness.
    ref_z=guard_bottom(p)+min(.12,p.guard_height*.04)
    ref_h=min(2.4,p.guard_height-2*(ref_z-guard_bottom(p)))
    # Derive holder roots from the untilted reference, not the adjustable wall.
    reference=replace(p,guard_wall_tilt=0) if p.guard_wall_tilt else p
    _,ro=guard_radii_at(reference,ref_z+ref_h/2)
    radius=ro+frame_ladder_anchor_depth(p)*.45
    # Keep the original radius for the fixed holder-side reference stations.
    # Aim the actual duct endpoint at the selected angle inside the real wall.
    bars=suspended_flat_top_bars(p) if suspended_battery_holder(p) else frame_ladder_top_bars(p)
    result=[]
    for key,(mx,my) in motors(p).items():
        side=-1 if key.endswith('L') else 1
        front=1 if key.startswith('F') else -1
        y=hi if front==1 else lo
        dx,dy=side*a-mx,y-my
        if math.hypot(dx,dy)<1e-6:raise ValueError('Ladder rail end coincides with motor axis.')
        theta=math.atan2(-front*dy,-side*dx)
        ref_y=my-front*radius*math.sin(theta)
        root_y=bars[-1 if front==1 else 0][0] if len(bars)>=2 else y
        outer=side*(a+p.battery_wall/2)
        for slot,offset in enumerate(frame_ladder_angles(p)):
            z,h=frame_ladder_landing_height(p,slot)
            landing_radius=frame_ladder_landing_radius(p,z,h)
            nominal=theta+math.radians(15*slot)
            nominal_end=(mx-side*radius*math.cos(nominal),my-front*radius*math.sin(nominal))
            target=root_y+nominal_end[1]-ref_y
            # Corner roots coincide with the actual end upright (or floor rung).
            if slot==0:
                cy=frame_ladder_corner_root(p,key)[0]
            else:
                r0,r1=suspended_step_bounds(p) if suspended_battery_holder(p) else (y0,y1)
                cy=_frame_ladder_reference_root(target,nominal_end,outer,p.battery_frame_anchor_width,r0,r1)
            angle=theta+math.radians(offset)
            end=(mx-side*landing_radius*math.cos(angle),my-front*landing_radius*math.sin(angle))
            result.append((key,(side*a,cy),end,z,h,slot))
    return result


def frame_ladder_corner_root(p,key):
    """Fixed end-band section: full upright height when an end bar exists."""
    front=key.startswith('F')
    if suspended_battery_holder(p):
        y,w=suspended_end_station(p,1 if front else -1)
        return y,w,p.battery_suspended_rail_h
    bars=frame_ladder_top_bars(p)
    if len(bars)>=2:
        y,w=bars[-1 if front else 0]
        height=battery_top(p)+p.battery_clearance+p.battery_wall-battery_floor(p)
    else:
        lo,hi=battery_stations(p);y=hi if front else lo
        w=battery_band_width(p);height=p.battery_wall+p.battery_frame_lip
    return y,w,height


def frame_ladder_transition(p,key,start,end,slot=0):
    """Constant perpendicular width with a locked rail centre.

    The oblique intersection changes the projected rail-contact length,
    never the station. Reject impossible landings instead of sliding them.
    Corner roots follow the end upright; additional roots follow the lower rail.
    """
    side=-1 if key.endswith('L') else 1
    a=p.battery_w/2+p.battery_clearance;t=p.battery_wall
    lo,hi=battery_stations(p);band=battery_band_width(p)
    y0,y1=lo-band/2,hi+band/2
    root,outer=side*(a+t*.35),side*(a+t)
    dx=end[0]-outer;w=p.battery_frame_anchor_width
    if side*dx<=1e-7:raise ValueError('Frame ladder needs space between the rail and duct anchor.')
    cy=start[1]
    length=math.hypot(dx,end[1]-cy)
    # Corner uses the actual front/rear band width at its fixed rail face.
    # Its perpendicular width is the projection of that band onto the strip.
    span=frame_ladder_corner_root(p,key)[1] if slot==0 else w*length/abs(dx)
    w=span*abs(dx)/length
    if suspended_battery_holder(p):
        sl,sr=suspended_step_bounds(p)
        if slot:
            y0,y1=sl,sr
        elif key.startswith('F'):
            y0=sr-band
        else:
            y1=sl+band
    if cy-span/2<y0-1e-8 or cy+span/2>y1+1e-8:
        raise ValueError('Frame ladder anchor does not fit its fixed rail landing at this angle. Adjust duct angle, anchor width or rung spacing.')
    dy=end[1]-cy;length=math.hypot(dx,dy)
    nx,ny=-dy/length,dx/length
    if ny<0:nx,ny=-nx,-ny
    if abs(dx)<=abs(nx)*w/2+1e-7:raise ValueError('Frame ladder anchor is too wide for the available duct-to-rail gap.')
    left,right=cy-span/2,cy+span/2
    # Holder-side heights follow only the physical holder sections. Neither
    # corner nor additional roots depend on duct-end thickness or height.
    root_h=p.battery_suspended_rail_h if suspended_battery_holder(p) else frame_ladder_corner_root(p,key)[2] if slot==0 else t+p.battery_frame_lip
    return root,outer,(nx,ny),[(left,right,-.5,.5,root_h)]


def frame_ladder_width(p,key,start,end,slot=0):
    if slot:return p.battery_frame_anchor_width
    side=-1 if key.endswith('L') else 1
    outer=side*(p.battery_w/2+p.battery_clearance+p.battery_wall)
    dx=end[0]-outer;dy=end[1]-start[1]
    return frame_ladder_corner_root(p,key)[1]*abs(dx)/math.hypot(dx,dy)


def frame_ladder_landing_ceiling(p):
    """No landing in the outward top lip, including its underside taper."""
    available=p.guard_height
    if p.top_lip_enabled and p.top_lip_extension>0 and p.top_lip_taper>0:
        available-=min(p.guard_height,max(0.,p.top_lip_thickness))
        available-=min(available,max(0.,p.top_lip_taper))
    return max(0.,available-.02)


def frame_ladder_landing_height(p,slot=0):
    """Separate duct-side Z intervals. Neither changes the holder roots."""
    h=p.battery_frame_corner_h if slot==0 else p.battery_frame_anchor_height
    requested=p.battery_frame_corner_z if slot==0 else p.battery_frame_anchor_z
    available=frame_ladder_landing_ceiling(p)
    name='Corner' if slot==0 else 'Additional'
    if h<=0 or h>available:
        raise ValueError(f'{name} battery strut thickness must fit below the duct lip/top ({available:.2f} mm available). Reduce thickness or lip size.')
    z=guard_bottom(p)+min(max(0.,requested),available-h)
    return z,h


def frame_ladder_landing_radius(p,z,h):
    zs=[z,z+h]+[row[0] for row in guard_profile(p) if z<row[0]<z+h]
    radii=[guard_radii_at(p,zz) for zz in zs]
    return min(ro-min(.24,(ro-ri)*.35) for ri,ro in radii)


def frame_ladder_terminal(p,key,start,end,z,h,floor=None,slot=0):
    """A straight strip, with a level terminal portion at the selected Z.

    Find the first wall contact over the full strip width and extend to the
    buried near-wall surface. A level terminal ensures every duct landing
    has the same height regardless of strut length or approach angle.
    """
    _,outer,(nx,ny),bands=frame_ladder_transition(p,key,start,end,slot)
    origin=(outer,start[1]);dx,dy=end[0]-origin[0],end[1]-origin[1]
    length=math.hypot(dx,dy);ux,uy=dx/length,dy/length
    mx,my=motors(p)[key];w=frame_ladder_width(p,key,start,end,slot)
    floor=ladder_root_z(p,slot) if floor is None else floor
    radius=frame_ladder_landing_radius(p,z,h)
    # Earliest outer-wall contact anywhere in the rising transition.
    low=min(floor,z);high=max(floor+bands[0][4],z+h)
    profile_z=[low,high]+[v[0] for v in guard_profile(p) if low<v[0]<high]
    outer_radius=max(guard_radii_at(p,v)[1] for v in profile_z)
    x,y=origin[0]-mx,origin[1]-my
    along=x*ux+y*uy;cross=x*uy-y*ux
    cross_min=max(0.,abs(cross)-w/2)
    earliest=-along-math.sqrt(max(0.,outer_radius**2-cross_min**2))
    reach=0.;limit=float('inf');hits=0
    for offset in (-w/2,0.,w/2):
        xx,yy=x+nx*offset,y+ny*offset
        proj=xx*ux+yy*uy;perp=xx*uy-yy*ux
        disc=radius*radius-perp*perp
        if disc<=1e-8:continue
        near=-proj-math.sqrt(disc);far=-proj+math.sqrt(disc)
        if far<=0:continue
        hits+=1;reach=max(reach,near);limit=min(limit,far)
    if hits==0:raise ValueError('Battery strut misses the duct wall at this angle.')
    # The end section must lie beyond the oblique rail face and stop on
    # the near side of the duct centre; bore tools remove remaining excess.
    rail_limit=abs(nx*w/(2*ux))+.015
    reach=min(limit,max(reach,length,rail_limit+.035))
    if reach<=rail_limit+.02:raise ValueError('Battery strut has insufficient space for a direct duct landing.')
    approach=max(rail_limit,min(earliest-.03,reach-.025))
    # For very short links the flat terminal starts as soon as the strip
    # clears the rail. Never reverse or overlap loft sections.
    return ((origin[0]+ux*approach,origin[1]+uy*approach),
            (origin[0]+ux*reach,origin[1]+uy*reach))


def suspended_corner_sections(p,key,start,end,z,h,drop=0.):
    """Fixed longitudinal rail end -> smooth outward turn -> level duct landing.

    Every section is normal to the plan path. Its width matches the side
    rail, so the duct connector is a continuation, not a lateral tab.
    """
    t=p.battery_wall
    f=1 if key.startswith('F') else -1
    side=-1 if key.endswith('L') else 1
    x=start[0];y=suspended_end_face(p,f)
    root_z=ladder_root_z(p)-drop
    rail_h=p.battery_suspended_rail_h
    dx=side*(end[0]-x)
    if dx<=t*.45:
        raise ValueError('Suspended ladder needs space for its continuous duct connection. Reduce the battery width or choose another duct angle.')
    # Quadratic turn tangent to both the longitudinal rail and terminal line.
    # Increase the control distance until the inside radius can carry the
    # complete rail width. The rail-side station never changes.
    d=max(t*1.3,math.sqrt(dx*t)*1.3)
    mx,my=motors(p)[key];r=frame_ladder_landing_radius(p,z,h)
    zs=[min(root_z,z),max(root_z+rail_h,z+h)]
    zs+= [row[0] for row in guard_profile(p) if zs[0]<row[0]<zs[1]]
    ro=max(guard_radii_at(p,zz)[1] for zz in zs)
    _,w=suspended_end_station(p,f);embed=min(.3,w*.35)
    def row(px,py,tx,ty,zz,hh):
        mag=math.hypot(tx,ty);ox,oy=-ty/mag*t/2,tx/mag*t/2
        return [(px-ox,py-oy,zz),(px+ox,py+oy,zz),
                (px+ox,py+oy,zz+hh),(px-ox,py-oy,zz+hh)]
    def make_rows(curve,terminal,tangent):
        rows=[row(x,y-f*embed,0,f,root_z,rail_h)]
        # Sample the turn more finely than one extrusion path. Reject
        # inside-radius collapse and pre-terminal duct crossings; otherwise
        # an angular choice could send the strut across the prop bore.
        prev=None
        for i in range(25):
            k=i/24;px,py,tx,ty,cx,cy=curve(k)
            speed=math.hypot(tx,ty)
            if speed<=1e-8:return None
            cross=abs(tx*cy-ty*cx)
            if cross>1e-10 and speed**3/cross<=t/2+.015:return None
            if prev is not None and side*(px-prev[0])<-.001:return None
            prev=(px,py)
            blend=k*k*(3-2*k)
            rrow=row(px,py,tx,ty,root_z+(z-root_z)*blend,rail_h+(h-rail_h)*blend)
            if min(math.hypot(q[0]-mx,q[1]-my) for q in rrow)<ro-.001:return None
            # 13 sections for the CAD loft, with the extra samples used
            # only to test the physical inside radius and plan clearance.
            if i%2==0:rows.append(rrow)
        rows.append(row(*terminal,*tangent,z,h))
        return rows
    factors=(1.,1.3,.8,1.6,.6,2.,.45)
    for factor in factors:
        c=(x,y+f*d*factor)
        vx,vy=end[0]-c[0],end[1]-c[1]
        length=math.hypot(vx,vy)
        if length<=.1:continue
        ux,uy=vx/length,vy/length;nx,ny=-uy,ux
        # Find the first outside contact across the full strip and embed
        # its flat terminal to the actual selected radial wall landing.
        earliest=float('inf');reach=0.;limit=float('inf')
        for q in (-t/2,0.,t/2):
            xx,yy=c[0]+nx*q-mx,c[1]+ny*q-my
            along=xx*ux+yy*uy;perp=xx*uy-yy*ux
            if ro*ro<=perp*perp or r*r<=perp*perp:break
            outer=-along-math.sqrt(ro*ro-perp*perp)
            near=-along-math.sqrt(r*r-perp*perp)
            far=-along+math.sqrt(r*r-perp*perp)
            earliest=min(earliest,outer);reach=max(reach,near);limit=min(limit,far)
        else:
            # At large angles the target can be on the far side of the
            # circle along this ray. Never extend the terminal through it.
            if length>reach+max(.2,t*.5):continue
            approach=earliest-.06;reach=min(limit,max(reach,length))
            if approach<=.06 or reach<=approach+.025:continue
            ax,ay=c[0]+ux*approach,c[1]+uy*approach
            ex,ey=c[0]+ux*reach,c[1]+uy*reach
            def curve(k):
                v=1-k
                px=v*v*x+2*v*k*c[0]+k*k*ax
                py=v*v*y+2*v*k*c[1]+k*k*ay
                tx=2*(v*(c[0]-x)+k*(ax-c[0]));ty=2*(v*(c[1]-y)+k*(ay-c[1]))
                cx=2*(ax-2*c[0]+x);cy=2*(ay-2*c[1]+y)
                return px,py,tx,ty,cx,cy
            rows=make_rows(curve,(ex,ey),(ux,uy))
            if rows:return rows,embed
    # Wider angular travel: tangent cubic with a radial terminal. This
    # approaches the selected wall point from outside instead of cutting
    # diagonally across the duct to reach it.
    radial=math.hypot(mx-end[0],my-end[1])
    ux,uy=(mx-end[0])/radial,(my-end[1])/radial
    # Use the same embedded radial envelope for the entire strip width.
    rr=math.sqrt(max(.01,r*r-(t/2)**2))
    ax,ay=mx-ux*(ro+.08),my-uy*(ro+.08)
    ex,ey=mx-ux*rr,my-uy*rr
    gap=math.hypot(ax-x,ay-y)
    for factor in factors:
        for lead in (max(.45,gap*.20),max(.4,gap*.10),max(.6,gap*.32)):
            c=(x,y+f*d*factor);q=(ax-ux*lead,ay-uy*lead)
            def curve(k):
                v=1-k
                px=v**3*x+3*v*v*k*c[0]+3*v*k*k*q[0]+k**3*ax
                py=v**3*y+3*v*v*k*c[1]+3*v*k*k*q[1]+k**3*ay
                tx=3*(v*v*(c[0]-x)+2*v*k*(q[0]-c[0])+k*k*(ax-q[0]))
                ty=3*(v*v*(c[1]-y)+2*v*k*(q[1]-c[1])+k*k*(ay-q[1]))
                cx=6*(v*(q[0]-2*c[0]+x)+k*(ax-2*q[0]+c[0]))
                cy=6*(v*(q[1]-2*c[1]+y)+k*(ay-2*q[1]+c[1]))
                return px,py,tx,ty,cx,cy
            rows=make_rows(curve,(ex,ey),(ux,uy))
            if rows:return rows,embed
    raise ValueError('Not enough room for a smooth longitudinal duct connection at this angle. Adjust the angle, holder spacing or rail width.')


def suspended_corner_arch_landmarks(p,key,rows,drop=0.):
    """Geometry of the common outer arch, independent of crossbar positions."""
    f=1 if key.startswith('F') else -1
    _,upper,r,theta=suspended_bend_geometry(p,f)
    rail_h=p.battery_suspended_rail_h
    roof=ladder_root_z(p)-drop
    R=r+rail_h/2
    y0=upper-f*R*math.sin(theta)
    z0=roof+rail_h-R*(1-math.cos(theta))
    end_y=suspended_end_face(p,f)
    shelf=f*(end_y-y0)
    def centre(row):
        return ((row[0][0]+row[1][0])/2,(row[0][1]+row[1][1])/2)
    distances=[shelf-f*(end_y-centre(rows[0])[1]),shelf]
    for a,b in zip(rows[1:-2],rows[2:-1]):
        distances.append(distances[-1]+math.dist(centre(a),centre(b)))
    return f,upper,R,theta,roof,rail_h,y0,z0,shelf,distances,distances[-1],rows[-1][2][2]


def suspended_corner_arch(p,key,rows,drop=0.):
    """Raise the upper edge into a continuous arch from duct to stair.

    The existing width, plan path, lower face and exact terminal section
    stay unchanged. Curve height is evaluated along the combined shelf
    and connector, from the end of the upper rail's downward bend to the
    level duct landing. The shelf reinforcement is the same width as the
    rail and ends at the original curve, not in the battery opening.
    """
    f,upper,R,theta,roof,rail_h,y0,z0,shelf,distances,L,end_z=suspended_corner_arch_landmarks(p,key,rows,drop)
    if shelf<=1e-8 or L<=1e-8 or end_z<=z0:return rows,[]
    # Quarter-elliptic silhouette: vertical tangent at the stair, level
    # tangent at the duct. Preserve the existing stock wherever larger.
    def arch(s):
        u=max(0.,min(1.,s/L))
        return z0+(end_z-z0)*math.sqrt(max(0.,u*(2-u)))
    def raised(row,s):
        top=max(row[2][2],arch(s))
        return row[:2]+[(q[0],q[1],top) for q in row[2:]]
    reinforced=[raised(row,s) for row,s in zip(rows[:-1],distances)]+[rows[-1]]
    # The pre-terminal and buried cross-sections are the original height.
    reinforced[-2]=rows[-2]
    # Sample the elliptical parameter, not only y, near the nearly
    # vertical beginning of the arch. Include the exact tangent and root.
    a=math.acos(max(-1.,min(1.,1-shelf/L)))
    stations=sorted(set([0.,shelf,f*(upper-y0)]+[L*(1-math.cos(a*i/18)) for i in range(1,18)]))
    stations=[v for j,v in enumerate(stations) if 0<=v<=shelf and (j==0 or v-stations[j-1]>1e-7)]
    if not stations or abs(stations[-1]-shelf)>1e-8:stations.append(shelf)
    shelf_rows=[];gain=0.
    x0,x1=rows[1][0][0],rows[1][1][0]
    for dist in stations:
        yy=y0+f*dist
        offset=max(0.,f*(upper-yy))
        old=roof+rail_h-R+math.sqrt(max(0.,R*R-offset*offset))
        top=max(old,arch(dist))
        gain=max(gain,top-old)
        # Embed inside the original rail: the original lower/side walls
        # stay the same even on the curved part of the upright.
        bottom=old-min(.28,rail_h*.45)
        shelf_rows.append([(x0,yy,bottom),(x1,yy,bottom),
                           (x1,yy,top),(x0,yy,top)])
    return reinforced,shelf_rows if gain>.005 else []


def frame_ladder_embedded_end(p,key,start,end,z,h,slot=0):
    if suspended_battery_holder(p) and slot==0:
        rows,_=suspended_corner_sections(p,key,start,end,z,h)
        return tuple((rows[-1][0][i]+rows[-1][1][i])/2 for i in range(2))
    return frame_ladder_terminal(p,key,start,end,z,h,slot=slot)[1]


def frame_ladder_ramp_footprints(p,key,start,end,z=None,h=None,slot=0):
    """Constant-width footprint of the direct transition."""
    if suspended_battery_holder(p) and slot==0:
        if z is None or h is None:z,h=frame_ladder_landing_height(p,slot)
        rows,_=suspended_corner_sections(p,key,start,end,z,h)
        return [[row[0][:2] for row in rows]+[row[1][:2] for row in reversed(rows)]]
    root,outer,(nx,ny),bands=frame_ladder_transition(p,key,start,end,slot)
    w=frame_ladder_width(p,key,start,end,slot)/2
    if z is not None and h is not None:end=frame_ladder_embedded_end(p,key,start,end,z,h,slot)
    lo,hi=bands[0][0],bands[-1][1]
    return [[(root,lo),(outer,lo),(end[0]-nx*w,end[1]-ny*w),
              (end[0]+nx*w,end[1]+ny*w),(outer,hi),(root,hi)]]


def frame_ladder_anchor_depth(p):
    return max(.55,min(1.2,p.battery_wall))


def battery_band_width(p):
    if duct_ladder_holder(p):return p.battery_frame_rung
    if open_battery_holder(p):return p.battery_open_width
    return p.battery_ladder_band if compact_battery_holder(p) else p.battery_band


def battery_band_spacing(p):
    if duct_ladder_holder(p):return p.battery_frame_spacing
    if open_battery_holder(p):return p.battery_open_spacing
    return p.battery_ladder_spacing if compact_battery_holder(p) else p.battery_spacing


def battery_stations(p):
    spacing=battery_band_spacing(p)
    return (p.battery_y-spacing/2,p.battery_y+spacing/2)


def battery_retaining_bands(p):
    """Transverse retaining bands (flat floor rungs for the stepped ladder)."""
    lo,hi=battery_stations(p);b=battery_band_width(p)
    if not (open_battery_holder(p) or duct_ladder_holder(p)):return [(lo,b),(hi,b)]
    if suspended_battery_holder(p):
        sl,sr=suspended_step_bounds(p)
        # Measure the end bars from the lower bend, rather than from the
        # beginning of the flat floor. Keep the requested full top width.
        lo=sl+b/2
        hi=sr-b/2
        try:
            lo-=suspended_lower_bar_reach(p,-1)
            hi+=suspended_lower_bar_reach(p,1)
        except ValueError:
            # Validation / the exact profile builder reports invalid steps.
            pass
    n=max(2,min(5,int(p.battery_frame_count if duct_ladder_holder(p) else p.battery_open_count)))
    return [(lo+(hi-lo)*i/(n-1),b) for i in range(n)]


def suspended_min_bend_run(p):
    # A two-bend stair has centreline radius of half its axial run.
    # Reserve 0.1 mm inside radius rather than allowing a nearly sharp edge.
    return p.battery_suspended_rail_h+.2


def suspended_effective_inset(p):
    """Fit the lower bars between the rounded rises without narrowing them.

    Preserve the saved nominal inset whenever possible. A wider upper or
    lower bar (or more upper bars) can otherwise run into the constant-
    thickness bend. Move the lower end stations inward only as much as
    necessary, keeping the full crossbar widths and an exact bend radius.
    The general rung-spacing validation still requires an open floor gap.
    """
    b=battery_band_width(p)
    w=p.battery_frame_top_width if p.battery_frame_top_count else b
    shift=max(0.,(w-b)/2)
    per_end=max(1,(p.battery_frame_top_count+1)//2)
    gap=max(.08,p.extrusion*.25)
    min_inset=b/2+shift+w/2+(per_end-1)*(w+gap)+suspended_min_bend_run(p)
    return max(p.battery_suspended_inset,min_inset)


def suspended_step_bounds(p):
    """Flat lower-rail tangent stations before the rounded rises."""
    lo,hi=battery_stations(p);b=battery_band_width(p)
    inset=suspended_effective_inset(p)
    return lo+inset-b/2,hi-inset+b/2


def suspended_end_station(p,f):
    """Centre and width of the outer upper crossbar or unbarred end landing."""
    lo,hi=battery_stations(p);b=battery_band_width(p)
    w=p.battery_frame_top_width if p.battery_frame_top_count else b
    inset=max(0.,(w-b)/2)
    return (hi-inset if f>0 else lo+inset),w


def suspended_end_face(p,f):
    y,w=suspended_end_station(p,f)
    return y+f*w/2


def suspended_end_inner(p,f):
    y,w=suspended_end_station(p,f)
    bars=[(yy,ww) for yy,ww in suspended_flat_top_bars(p) if f*(yy-p.battery_y)>0]
    return (min(bars,key=lambda v:f*v[0])[0]-f*w/2) if bars else y-f*w/2


def suspended_bend_geometry(p,f):
    """Lower flat tangent, upper flat tangent, centreline radius and bend angle."""
    sl,sr=suspended_step_bounds(p)
    lower=sr if f>0 else sl;upper=suspended_end_inner(p,f)
    h=p.battery_suspended_rail_h
    H=battery_top(p)+p.battery_clearance-battery_floor(p)
    if H<=h+.02:raise ValueError('Side rail height must leave room for the rounded rise.')
    D=f*(upper-lower)
    r=min(D,H)/2
    if r<=h/2+.01:
        raise ValueError('Rounded step needs space between the upper and lower crossbars. Increase lower step inset or reduce crossbar/rail height.')
    if D<=H:theta=math.pi/2
    else:
        lo,hi=0.,math.pi/2
        for _ in range(48):
            mid=(lo+hi)/2
            if D*math.sin(mid)-H*math.cos(mid)-2*r*(1-math.cos(mid))>0:hi=mid
            else:lo=mid
        theta=(lo+hi)/2
    return lower,upper,r,theta


def suspended_lower_bar_reach(p,f):
    """End rung reaches into the rounded foot, without an overhanging box.

    The outside follows the lower rail's outside bend. At thin floor
    settings the bar ends at the furthest point on that curve that
    leaves a real edge thickness, rather than a zero-thickness feather.
    """
    _,_,r,theta=suspended_bend_geometry(p,f)
    R=r+p.battery_suspended_rail_h/2
    height=battery_floor_thickness(p)
    # Reserve material at the end of the bar; the rest of the rung
    # retains its requested planar top and nominal stock thickness.
    tip=min(.2,height*.25)
    angle=min(theta,math.acos(max(-1.,min(1.,1-(height-tip)/R))))
    return R*math.sin(angle)


def suspended_lower_bar_profile(p,cy,w,drop=0.):
    """Closed YZ profile: planar battery-contact face, rounded outer foot.

    Clip the lower curve to the crossbar's exact selected top width,
    sharing the rail's circular profile wherever the rung spans a bend.
    Interior rungs stay rectangular.
    """
    floor=battery_floor(p)-drop
    top=floor+battery_floor_thickness(p)
    y0,y1=cy-w/2,cy+w/2
    sl,sr=suspended_step_bounds(p)
    segments=[]
    def line(a,b):
        if math.dist(a,b)>1e-8:segments.append((a,b))
    def boundary(f,a,b):
        lower,_,r,_=suspended_bend_geometry(p,f)
        R=r+p.battery_suspended_rail_h/2
        def angle(y):return math.asin(max(0.,min(1.,f*(y-lower)/R)))
        q0,q1=angle(a),angle(b)
        def pt(q):return (lower+f*R*math.sin(q),floor+R*(1-math.cos(q)))
        if abs(q1-q0)>1e-9:segments.append((pt(q0),pt((q0+q1)/2),pt(q1)))
    if y0<sl:
        boundary(-1,y0,min(y1,sl))
    if min(y1,sr)>max(y0,sl):
        line((max(y0,sl),floor),(min(y1,sr),floor))
    if y1>sr:
        boundary(1,max(y0,sr),y1)
    if not segments:raise ValueError('Lower crossbar has no valid rail landing.')
    start,end=segments[0][0],segments[-1][-1]
    line(end,(y1,top))
    line((y1,top),(y0,top))
    line((y0,top),start)
    return segments


def suspended_step_profile(p,drop=0.,outer_ends=None):
    """Closed YZ outline with reinforced concave stair transitions.

    Preserve both convex outside curves and the rail end stations; only
    the inside corners are filled with tangent, asymmetric Bézier fillets.
    The upper underside has the longer transition down the riser and the
    lower inside corner has a more compact fillet into the floor rail.
    """
    floor=battery_floor(p)-drop;roof=battery_top(p)+p.battery_clearance-drop
    h=p.battery_suspended_rail_h;H=roof-floor
    sl,sr=suspended_step_bounds(p)
    def quadratic_as_cubic(a,k,b):
        # Exact quadratic Bézier expressed as cubic poles. Four points
        # are controls, not interpolation points; a smooth exact tangent
        # at each straight landing is retained in the CAD wire.
        return (a,tuple(a[i]+2*(k[i]-a[i])/3 for i in range(2)),
                  tuple(b[i]+2*(k[i]-b[i])/3 for i in range(2)),b)
    def outward(f,offset):
        lower,upper,r,theta=suspended_bend_geometry(p,f)
        z0=floor+h/2;z1=roof+h/2
        def arc1(q):return (lower+f*(r-offset)*math.sin(q),z0+r-(r-offset)*math.cos(q))
        def arc2(q):return (upper-f*(r+offset)*math.sin(q),z1-r+(r+offset)*math.cos(q))
        a,m,b=arc1(0.),arc1(theta/2),arc1(theta)
        c,n,d=arc2(theta),arc2(theta/2),arc2(0.)
        e=(suspended_end_face(p,f),z1+offset)
        lower_curve=(a,m,b);upper_curve=(c,n,d)
        run=math.dist(b,c)
        rho=r-h/2
        setback=rho*math.tan(theta/2)
        ux,uz=f*math.cos(theta),math.sin(theta)
        if run>.02:
            if offset>0:
                # The inside at the lower step: fill the small re-entrant
                # corner with a compact blend onto the horizontal floor.
                flat_extension=min(max(0.,(sr-sl)*.22),max(.3,h*.75))
                rise_extension=min(run*.32,max(.3,h*.9))
                k=(a[0]+f*setback,a[1])
                a=(k[0]-f*(setback+flat_extension),k[1])
                b=(k[0]+ux*(setback+rise_extension),k[1]+uz*(setback+rise_extension))
                lower_curve=quadratic_as_cubic(a,k,b)
            else:
                # The upper underside: a longer, vertically stretched
                # blend reaches down the riser while remaining tangent
                # to the original battery-facing shelf and fixed root.
                shelf=max(0.,f*(e[0]-upper))
                flat_extension=min(shelf*.94,max(h*1.35,H*.30))
                rise_extension=min(run*.64,max(h*1.7,H*.45))
                k=(d[0]-f*setback,d[1])
                c=(k[0]-ux*(setback+rise_extension),k[1]-uz*(setback+rise_extension))
                d=(k[0]+f*(setback+flat_extension),k[1])
                upper_curve=quadratic_as_cubic(c,k,d)
        if offset>0 and outer_ends and outer_ends.get(f):
            # The existing outside duct arch remains exactly as before.
            points=outer_ends[f]
            return [lower_curve,(b,c),tuple([c]+list(points[1:]))]
        return [lower_curve,(b,c),upper_curve,(d,e)]
    def reverse(segs):return [tuple(reversed(seg)) for seg in reversed(segs)]
    def boundary(offset):
        rear=outward(-1,offset);front=outward(1,offset)
        return reverse(rear)+[(rear[0][0],front[0][0])]+front
    low=boundary(-h/2);high=boundary(h/2)
    segments=low+[(low[-1][-1],high[-1][-1])]+reverse(high)+[(high[0][0],low[0][0])]
    return [seg for seg in segments if math.dist(seg[0],seg[-1])>1e-8]



def suspended_flat_top_bars(p):
    """Nominal flat stations define the upper tangents and fixed duct roots.

    Keep these independent of the inward shift of the finished crossbars
    (which is calculated from the exact bends at these stations).
    """
    n=p.battery_frame_top_count
    if n<=0:return []
    lo,hi=battery_stations(p);w=p.battery_frame_top_width
    b=battery_band_width(p)
    inset=max(0.,(w-b)/2)
    lo+=inset;hi-=inset
    sl,sr=suspended_step_bounds(p)
    rear,front=n//2,n-n//2
    bars=[]
    min_run=suspended_min_bend_run(p)
    for count,outer,inner,direction in ((rear,lo,sl-min_run-w/2,1),(front,hi,sr+min_run+w/2,-1)):
        if not count:continue
        travel=direction*(inner-outer)
        if travel<-1e-8 or (count>1 and travel<=w*(count-1)+1e-8):
            raise ValueError('Top crossbars do not fit on the raised end steps. Increase the step inset or reduce the bar count/width.')
        bars.extend((outer+(inner-outer)*i/max(1,count-1),w) for i in range(count))
    return sorted(bars)


def suspended_upper_bar_reach(p,f):
    """Inward reach of the actual outside rail at the bar's bottom plane.

    Independent of the selected upper stock height: intersect the
    descending side-rail profile with the original battery roof datum.
    The CAD builder repeats this intersection on its exact spline face.
    """
    lower,upper,r,theta=suspended_bend_geometry(p,f)
    h=p.battery_suspended_rail_h
    floor=battery_floor(p);roof=battery_top(p)+p.battery_clearance
    R=r+h/2
    y0=upper-f*R*math.sin(theta)
    z0=roof+h-R*(1-math.cos(theta))
    if roof<z0-1e-9:
        # The bottom plane crosses the straight section of the rise.
        r_inner=r-h/2
        y_start=lower+f*r_inner*math.sin(theta)
        z_start=floor+h/2+r-r_inner*math.cos(theta)
        q=max(0.,min(1.,(roof-z_start)/(z0-z_start)))
        return f*(upper-(y_start+(y0-y_start)*q))
    base=R*math.sin(min(theta,math.acos(max(-1.,min(1.,1-h/R)))))
    reaches=[]
    # The arch can extend the silhouette farther inward than the
    # original circular bend. Use the common available reach at both
    # rail ends, preserving the transverse bar's symmetry.
    try:
        for key,start,end,z,th,slot in frame_ladder_anchors(p):
            if slot or (1 if key.startswith('F') else -1)!=f:continue
            rows,_=suspended_corner_sections(p,key,start,end,z,th)
            _,_,_,_,_,_,_,az,shelf,_,L,end_z=suspended_corner_arch_landmarks(p,key,rows)
            reach=base
            if end_z>roof and end_z>az and L>0 and shelf>0:
                v=max(0.,min(1.,(roof-az)/(end_z-az)))
                travel=L*(1-math.sqrt(max(0.,1-v*v)))
                if travel<=shelf:reach=max(base,R*math.sin(theta)-travel)
            reaches.append(reach)
    except ValueError:
        pass
    return min(reaches,default=base)


def suspended_upper_bar_profile(p,cy,w,drop=0.):
    """Flat rectangular crossbar section, positioned at the upper bend.

    This is the flat stock before trimming the inward edge against the
    descending rail. The bottom width, height setting and battery-facing
    datum are independent of rail height.
    """
    roof=battery_top(p)+p.battery_clearance-drop
    top=roof+suspended_upper_thickness(p)
    y0,y1=cy-w/2,cy+w/2
    pts=[(y0,roof),(y1,roof),(y1,top),(y0,top),(y0,roof)]
    return list(zip(pts,pts[1:]))


def suspended_upper_bar_movement(p,bars,reaches=None):
    """Innermost bar indices, bend reach and maximum outward travel.

    Original shelf tangents, outer bars and duct roots never move. Keep
    a positive gap to an additional outer bar, or stop at the rail end.
    """
    movement=[]
    gap=max(.08,p.extrusion*.25)
    for f in (-1,1):
        ids=sorted((i for i,(y,w) in enumerate(bars) if f*(y-p.battery_y)>0),
                   key=lambda i:f*bars[i][0])
        if not ids:continue
        i=ids[0];y,w=bars[i]
        try:reach=reaches[f] if reaches is not None and f in reaches else suspended_upper_bar_reach(p,f)
        except ValueError:reach=0.
        outer_edge=f*y-reach+w/2
        limit=f*suspended_end_face(p,f)-outer_edge
        if len(ids)>1:
            y2,w2=bars[ids[1]]
            limit=min(limit,f*y2-w2/2-gap-outer_edge)
        movement.append((i,f,reach,max(0.,limit)))
    return movement


def suspended_upper_offset_limit(p):
    """Common available travel on the two ends of the suspended holder."""
    if not suspended_battery_holder(p) or p.battery_frame_top_count<=0:return 0.
    try:return min((v[3] for v in suspended_upper_bar_movement(p,suspended_flat_top_bars(p))),default=0.)
    except ValueError:return 0.


def suspended_upper_effective_offset(p):
    return min(max(0.,p.battery_suspended_upper_offset),suspended_upper_offset_limit(p))


def frame_ladder_top_bars(p,reaches=None):
    """Independent upper retaining bars with axial battery insertion."""
    if not duct_ladder_holder(p):return []
    n=p.battery_frame_top_count
    if n<=0:return []
    if suspended_battery_holder(p):
        bars=suspended_flat_top_bars(p)
        # Default alignment at the downward bend. The user's positive
        # offset moves those bars outward by the same physical distance.
        # Extra outer bars and the rail tangents remain fixed.
        movement=suspended_upper_bar_movement(p,bars,reaches)
        offset=min(max(0.,p.battery_suspended_upper_offset),min((v[3] for v in movement),default=0.))
        for i,f,reach,limit in movement:
            y,w=bars[i]
            bars[i]=(y+f*(offset-reach),w)
        return sorted(bars)
    lo,hi=battery_stations(p);w=p.battery_frame_top_width
    # Keep upper rungs within the rail-end envelope, even when wider than the floor rungs.
    b=battery_band_width(p)
    inset=max(0.,(w-b)/2)
    lo+=inset;hi-=inset
    if n==1:return [(p.battery_y,w)]
    return [(lo+(hi-lo)*i/(n-1),w) for i in range(n)]


def battery_ladder_footprints(p):
    """Continuous side-rail footprints at the floor or roof, depending on style."""
    if not (compact_battery_holder(p) or duct_ladder_holder(p)):return []
    a=p.battery_w/2+p.battery_clearance;t=p.battery_wall
    lo,hi=battery_stations(p)
    def rect(x0,x1,y0,y1):return [(x0,y0),(x1,y0),(x1,y1),(x0,y1)]
    # Stepped rails span both elevations; their top-view footprint is continuous.
    if suspended_battery_holder(p):
        lo=suspended_end_face(p,-1);hi=suspended_end_face(p,1)
    # Full wall-width rails connect both end loops and any interior rungs.
    result=[rect(-a-t,-a,lo,hi),rect(a,a+t,lo,hi)]
    if compact_battery_holder(p) and p.battery_ladder_middle:
        h=p.battery_ladder_rung/2
        result.append(rect(-a-t,a+t,p.battery_y-h,p.battery_y+h))
    return result


def battery_band_footprints(p):
    a=p.battery_w/2+p.battery_clearance+p.battery_wall
    return [[(-a,cy-b/2),(a,cy-b/2),(a,cy+b/2),(-a,cy+b/2)] for cy,b in battery_retaining_bands(p)+frame_ladder_top_bars(p)] + battery_ladder_footprints(p)

def battery_floor_thickness(p):
    """Lower crossbar stock, keeping the battery fit and floor datum separate."""
    if suspended_battery_holder(p) and p.battery_suspended_lower_h>0:
        return p.battery_suspended_lower_h
    return p.battery_wall


def suspended_upper_thickness(p):
    return p.battery_suspended_upper_h


def battery_floor(p):
    """Exterior holder floor; optionally follows the motor pads."""
    if p.battery_enabled and p.battery_align_motor_pads:return pad_bottom(p)
    return _nominal_battery_top(p)-p.battery_h-p.battery_clearance-battery_floor_thickness(p)


def battery_top(p):
    if p.battery_enabled and p.battery_align_motor_pads:
        return battery_floor(p)+battery_floor_thickness(p)+p.battery_clearance+p.battery_h
    return _nominal_battery_top(p)


def ladder_root_z(p,slot=0):
    """Fixed holder-side datum; corner anchors join the raised end steps."""
    return battery_top(p)+p.battery_clearance if suspended_battery_holder(p) and slot==0 else battery_floor(p)


def _nominal_battery_top(p):
    return -(p.battery_tab_h if not duct_ladder_holder(p) or battery_mounts(p) else 0.)-p.battery_head_gap-p.battery_clearance

def battery_mounts(p):
    """The only fastener axes are the original AIO mounting axes."""
    return {k:xy for k,xy in posts(p).items() if getattr(p,"battery_frame_aio_"+k.lower())} if duct_ladder_holder(p) else posts(p)

def battery_web(p):
    """Flat mounting web on the underside: two rails and arms to AIO posts.
    All members lie within the same printable flange plane. No body additions.
    """
    a=p.battery_w/2+p.battery_clearance+p.battery_wall/2
    lo,hi=battery_stations(p)
    width=p.battery_wall
    # The U bands already join the rails across the battery. Do not add
    # redundant crossbars across the opening or rail ends beyond the bands.
    links=[] if duct_ladder_holder(p) else [((-a,lo),(-a,hi),width),((a,lo),(a,hi),width)]
    for x,y in battery_mounts(p).values():
        yy=max(lo,min(hi,y))
        # For a post on the centreline attach symmetrically to both rails.
        # Otherwise use the nearest rail; a short overlap joins the flange.
        sides=(-1,1) if abs(x)<.01 else ((-1,) if x<0 else (1,))
        for side in sides:
            end=(side*a,yy)
            if math.dist((x,y),end)>.05:links.append(((x,y),end,min(p.battery_mount_width,max(p.battery_wall,p.battery_mount_width*.55))))
    if p.battery_web_extra>0:
        links=[(a,b,w+p.battery_web_extra) for a,b,w in links]
    return links


def _holder_cross(u0,u1,v0,v1,width,embed):
    """Full-width diagonals with flat end landings inside both bands.

    u runs along the battery and v runs across the floor or up a wall.
    Instead of clipping a diagonal centred on the bay corner, put its
    complete end section at each corner and extend it into the U band.
    """
    span=v1-v0;gap=u1-u0
    if min(span,gap)<.05 or width<=0 or embed<=0:return []
    # Normal width of the exposed diagonal, projected onto v. Cap only
    # at the available in-plane bay height/width.
    if width>=span:
        return [[(u0-embed,v0),(u1+embed,v0),(u1+embed,v1),(u0-embed,v1)]]
    low=width;high=span
    for _ in range(32):
        w=(low+high)/2
        if w<width*math.hypot(1.,(span-w)/gap):low=w
        else:high=w
    w=(low+high)/2
    rising=[(u0-embed,v0),(u0,v0),(u1,v1-w),(u1+embed,v1-w),
            (u1+embed,v1),(u1,v1),(u0,v0+w),(u0-embed,v0+w)]
    falling=[(u,v0+v1-v) for u,v in reversed(rising)]
    return [rising,falling]


def battery_reinforcement_layers(p):
    """Infill the U-band side and floor bays within the original envelope.

    Crosses retain their selected in-plane width and have full-width roots
    embedded halfway into the bands, including the underside corners.
    Thickness remains limited to the wall depth to preserve the battery fit.
    """
    if duct_ladder_holder(p):return []
    a=p.battery_w/2+p.battery_clearance;t=p.battery_wall
    floor=battery_floor(p)
    bands=battery_retaining_bands(p)
    embed=battery_band_width(p)/2
    result=[]
    def layers(style,v0,v1,thickness,emit):
        if style=='None' or min(hi-lo,v1-v0)<.05:return
        depth=min(t,thickness)
        if depth<=0:return
        start=t-depth
        combined=style==INFILL_STYLES[2]
        panel=depth*.6 if combined else depth
        if style in (INFILL_STYLES[0],INFILL_STYLES[2]):
            overlap=min(.15,battery_band_width(p)*.2,t*.4)
            emit([(lo-overlap,v0),(hi+overlap,v0),(hi+overlap,v1),(lo-overlap,v1)],start,panel)
        if style in (INFILL_STYLES[1],INFILL_STYLES[2]):
            join=min(.05,depth*.1) if combined else 0.
            offset=panel-join if combined else 0.
            for pts in _holder_cross(lo,hi,v0,v1,p.battery_cross_width,embed):
                emit(pts,start+offset,depth-offset)
    for (c0,_),(c1,_) in zip(bands,bands[1:]):
        lo,hi=c0+embed,c1-embed
        if hi<=lo:continue
        for side in (-1,1):
            def side_layer(pts,start,depth):
                inner=a+start;outer=inner+depth
                result.append(('YZ',pts,inner if side>0 else -outer,depth))
            layers(p.battery_side_reinforcement,floor,0.,p.battery_side_extra,side_layer)
        def bottom_layer(pts,start,depth):
            # Canonical u/v is length/width; transpose for the XY floor.
            result.append(('XY',[(v,u) for u,v in reversed(pts)],floor+t-start-depth,depth))
        layers(p.battery_bottom_reinforcement,-a-t,a+t,p.battery_bottom_extra,bottom_layer)
    return result


def battery_reinforcement_footprints(p):
    result=[]
    for plane,pts,start,depth in battery_reinforcement_layers(p):
        if plane=='XY':result.append(pts)
        else:
            lo=min(y for y,z in pts);hi=max(y for y,z in pts)
            result.append([(start,lo),(start+depth,lo),(start+depth,hi),(start,hi)])
    return result


def battery_tool_blocked(p,x,y):
    """Conservative check of vertical access from below with battery removed."""
    a=p.battery_w/2+p.battery_clearance;t=p.battery_wall
    r=p.battery_tool_d/2
    # Each U band spans the entire width at its bottom. Neither the bands
    # nor lower reinforcement are drilled to create screwdriver access.
    for cy,b in battery_retaining_bands(p):
        dx=max(0,abs(x)-(a+t));dy=max(0,abs(y-cy)-b/2)
        if math.hypot(dx,dy)<r-.00001:return True
    for footprint in battery_ladder_footprints(p):
        if pad_edge_clearance(footprint,x,y)>-r+.00001:return True
    # Conservatively project reinforcement below the mounting web onto XY.
    for plane,pts,start,depth in battery_reinforcement_layers(p):
        if plane=='XY':
            if start>=-p.battery_tab_h:continue
            footprint=pts
        else:
            if min(z for _,z in pts)>=-p.battery_tab_h:continue
            lo,hi=min(y for y,_ in pts),max(y for y,_ in pts)
            footprint=[(start,lo),(start+depth,lo),(start+depth,hi),(start,hi)]
        if pad_edge_clearance(footprint,x,y)>-r+.00001:return True
    return False

def anchor_choices():
    out=[(k, 'AIO '+k.lower()+' post') for k in POSTS]
    names={'FL':'Front left','FR':'Front right','RL':'Rear left','RR':'Rear right'}
    for k in MOTORS:
        out.append((k,names[k]+' motor centre'))
        for target in POSTS+MOTORS:
            if target!=k:
                out.append((k+':ring:'+target,names[k]+' guard → '+(names[target] if target in names else 'AIO '+target.lower())))
        for angle in range(0,360,45):out.append((k+':ring:'+str(angle),names[k]+' guard @ '+str(angle)+'°'))
    return out

def mirror_anchor(name,axis,p=None):
    swap=({'FL':'FR','FR':'FL','RL':'RR','RR':'RL','Left':'Right','Right':'Left'} if axis=='X' else {'FL':'RL','RL':'FL','FR':'RR','RR':'FR','Front':'Rear','Rear':'Front'})
    def reflect(x,y):return (-x,y) if axis=='X' else (x,-y)
    if p is not None:
        ps=posts(p)
        for k,pt in ps.items():
            target=reflect(*pt);nearest=min(ps,key=lambda a:math.dist(ps[a],target))
            if math.dist(ps[nearest],target)<.01:swap[k]=nearest
            else:swap[k]=f'{target[0]:.6g},{target[1]:.6g}'
    if name in MOTORS+POSTS:return swap.get(name,name)
    if ':ring:' in name:
        m,a=name.split(':ring:',1)
        if a in MOTORS+POSTS:
            target=swap.get(a,a)
            if ',' not in target:return swap.get(m,m)+':ring:'+target
            x,y=motors(p)[m];u,v=anchor(p,name);dx,dy=reflect(u-x,v-y);a=math.degrees(math.atan2(dy,dx))%360
        else:
            val=float(a);a=(180-val if axis=='X' else -val)%360
        return swap.get(m,m)+':ring:'+f'{a:.6g}'
    x,y=map(float,name.split(','));x,y=reflect(x,y);return f'{x:g},{y:g}'

def mirrored_link(row,axis,p=None):
    return dict(row,start=mirror_anchor(row['start'],axis,p),end=mirror_anchor(row['end'],axis,p),bend=-row['bend'])

def pick_anchor(p,x,y):
    pt=(x,y);ms=motors(p);ps=posts(p);points={**ms,**ps}
    closest=min(points,key=lambda k:math.dist(pt,points[k]))
    if math.dist(pt,points[closest])<=max(1.7,p.post_d/2):return closest
    motor=min(ms,key=lambda k:abs(math.dist(pt,ms[k])-ring_mid(p)))
    mx,my=ms[motor];r=math.dist(pt,(mx,my))
    nominal_hit=abs(r-ring_mid(p))<=max(1.7,p.wall/2+max(p.upper_rim_extra,p.lower_rim_extra))
    lip_hit=p.top_lip_enabled and ring_mid(p)<=r<=guard_outer_radius(p)+.1
    if nominal_hit or lip_hit:
        angle=math.degrees(math.atan2(y-my,x-mx))%360
        return f'{motor}:ring:{angle:.3f}'
    return f'{x:.3f},{y:.3f}'

def clip_aio_outline(p,points,margin=0.):
    """Trim absent PCB corners to clear a full-height canopy spacer.

    This is a generic board envelope, not manufacturer-specific PCB geometry.
    Positive margin expands the clearance envelope towards the missing corner.
    """
    points=list(points)
    for x,y in unused_aio_posts(p).values():
        dx,dy=x-p.aio_x,y-p.aio_y; norm=math.hypot(dx,dy)
        if norm<1e-8:continue
        nx,ny=dx/norm,dy/norm
        radius=max(p.post_d/2,p.post_hole/2+.4)
        limit=norm-radius-.25+margin
        def dist(q):return (q[0]-p.aio_x)*nx+(q[1]-p.aio_y)*ny-limit
        out=[]
        for a,b in zip(points,points[1:]+points[:1]):
            da,db=dist(a),dist(b)
            if da<=0:out.append(a)
            if (da<0<db) or (db<0<da):
                f=da/(da-db);out.append((a[0]+f*(b[0]-a[0]),a[1]+f*(b[1]-a[1])))
        points=out
    return points


def board_corners(p,margin=0.):
    w,l=p.aio_w/2+margin,p.aio_l/2+margin
    return clip_aio_outline(p,[(x+p.aio_x,y+p.aio_y) for x,y in (rotated(a,b,p.aio_rotation) for a,b in [(-w,-l),(w,-l),(w,l),(-w,l)])],margin)


def board_distance(p,x,y,margin=0.):
    if not unused_aio_posts(p):
        u,v=rotated(x-p.aio_x,y-p.aio_y,-p.aio_rotation)
        return math.hypot(max(0.,abs(u)-p.aio_w/2-margin),max(0.,abs(v)-p.aio_l/2-margin))
    poly=board_corners(p,margin)
    if len(poly)<3:return math.inf
    edges=list(zip(poly,poly[1:]+poly[:1]))
    if all((b[0]-a[0])*(y-a[1])-(b[1]-a[1])*(x-a[0])>=-1e-9 for a,b in edges):return 0.
    return min(_segment_distance(x,y,a,b) for a,b in edges)



@_memo_profile
def guard_aio_clearances(p,margin=0.,vertical_margin=None,*,open_to_rim=False):
    """Analytic intersection of the rotated board footprint and guard radii.

    Return (motor, outer penetration, remaining radial wall bound). The
    relief opens to the upper rim, without touching the inner surface.
    """
    vertical=margin if vertical_margin is None else vertical_margin
    lo=max(guard_bottom(p),p.post_h-vertical)
    hi=guard_bottom(p)+p.guard_height
    if hi<=lo+1e-7 or p.post_h+p.aio_h+vertical<=guard_bottom(p)+1e-7:return []
    if not open_to_rim:hi=min(hi,p.post_h+p.aio_h+vertical)
    if hi<=lo+1e-7:return []
    zs=[lo,hi]+[z for z,_,_ in guard_profile(p) if lo<z<hi]
    radii=[guard_radii_at(p,z) for z in zs]
    ri=max(a for a,b in radii);ro=max(b for a,b in radii)
    out=[]
    for name,(x,y) in motors(p).items():
        distance=board_distance(p,x,y,margin)
        if distance<ro-1e-7:out.append((name,ro-distance,distance-ri))
    return out


def guard_relief_clearances(p):
    return guard_aio_clearances(p,p.aio_guard_clearance_xy,p.aio_guard_clearance_z,open_to_rim=True)


def guard_relief_possible(p):
    rows=guard_relief_clearances(p)
    return bool(rows) and all(remaining>=max(.8,2*p.extrusion)-1e-7 for _,_,remaining in rows)


def validate(p):
    scope=_evaluation.get()
    if scope is None or scope[0] is not p:
        errors,warnings=_validation_result(p)
    else:
        cache=scope[1];snapshot=p.to_dict();entry=cache.get('validation')
        if entry is None or entry[0]!=snapshot:
            entry=(snapshot,_validation_result(p));cache['validation']=entry
        errors,warnings=entry[1]
    return list(errors),list(warnings)


def _validation_result(p):
    errors=[];warnings=[]
    if not (0<=p.aio_guard_clearance_xy<=3 and 0<=p.aio_guard_clearance_z<=3):errors.append('AIO guard clearances must be 0–3 mm.')
    if not -20<=p.guard_wall_tilt<=20:errors.append('Duct wall inclination must be between -20 and 20 degrees.')
    if p.top_lip_enabled:
        if not (.1<=p.top_lip_extension<=5 and .1<=p.top_lip_thickness<=10 and .1<=p.top_lip_taper<=15):
            errors.append('Top duct lip: extension must be 0.1–5 mm, thickness 0.1–10 mm and underside taper 0.1–15 mm.')
        elif p.top_lip_thickness+p.top_lip_taper>p.guard_height+1e-8:
            errors.append('Top duct lip: thickness plus underside taper must fit within the guard height.')
    if p.support_pattern not in SUPPORT_PATTERNS:errors.append('Unknown motor support pattern.')
    if paired_support(p):
        if p.motor_mount!='3-hole':errors.append('Angled pairs require three motor mounting holes. Select Radial for other motor patterns.')
        if not isinstance(p.support_pair_count,int) or not 1<=p.support_pair_count<=4:errors.append('Use 1–4 angled support pairs per motor.')
        elif max(p.support_pair_root_angle,p.support_pair_duct_angle)>=180/p.support_pair_count:errors.append('Pair half-angles must be smaller than half the spacing between pairs (45° for four pairs).')
        if not 10<=p.support_pair_root_angle<=50 or not 10<=p.support_pair_duct_angle<=50:errors.append('Pair half-angles must be between 10 and 50 degrees.')
        if not -180<=p.support_pair_rotation<=180:errors.append('Pair arrangement rotation must be between -180 and 180 degrees.')
        if not 0<=p.support_pair_fillet<=3:errors.append('Paired support fillet radius must be 0–3 mm.')
    if p.support_attachment not in SUPPORT_ATTACHMENTS:errors.append('Unknown motor support attachment.')
    try:clean_support_overrides(p.support_overrides)
    except ValueError as exc:errors.append(str(exc))
    if not errors and p.support_overrides and p.support_count>0:
        for i in range(len(MOTORS)*supports_per_motor(p)):
            q=support_context(p,i)
            if q is p:continue
            label=support_key(p,i)
            if outer_support(q) and q.support_outer_height!=0 and not .3<=q.support_outer_height<=q.guard_height:errors.append(label+': outer reinforcement height must fit the duct.')
            if straight_support(q):continue  # checked with every straight support below
            if q.structure_profile=='Flat' and not outer_support(q) and guard_bottom(q)+q.guard_height<q.support_h+.05:errors.append(label+': support thickness exceeds guard height.')
            if q.structure_profile!='Flat' and not outer_support(q) and not underside_joint(q) and q.support_attach_z+(q.support_end_h if q.support_taper else q.support_h)>q.guard_height:errors.append(label+': support end extends above guard.')
    if p.aio_fastening not in AIO_FASTENING:errors.append('Unknown AIO fastening method.')
    if straight_support(p):
        warnings.append('Straight motor supports use direct pad-to-wall inclines; sweep, curved root blends, junction widening and automatic spoke rerouting are bypassed. Check print orientation and battery clearance.')
    if outer_support(p):
        if p.support_outer_height!=0 and not .3<=p.support_outer_height<=p.guard_height:errors.append('Outer support height must be zero (automatic) or between 0.3 mm and the guard height.')
        if not .3<=p.support_outer_depth<=5:errors.append('Outer support depth must be 0.3–5 mm.')
        warnings.append('Outer duct supports curve past the lower rim and attach to the exterior wall above its lower edge. Check adjacent duct clearance, print orientation and impact strength.')
    if top_fastening(p):
        if not .3<=p.post_pilot_d<p.post_hole*.86:errors.append('Plastic pilot diameter must be smaller than the screw reference diameter (86% of shared clearance).')
        if p.post_top_depth<.5 or p.post_top_depth>p.post_h-.4:errors.append('Top screw engagement must leave at least 0.4 mm of post below its pilot.')
        if separate_holder_screws(p) and (p.post_bottom_depth<.5 or p.post_top_depth+p.post_bottom_depth>p.post_h-.4+1e-8):errors.append('Opposing holder and AIO pilot holes need at least 0.4 mm of solid post between them. Increase post height or shorten engagement.')
        warnings.append('Top-driven screws: match pilot diameter and engagement to the actual plastic screw and material. Threads are not modelled. Verify pull-out strength; the sculpted shell may require a real driver access opening.')
    else:
        if not 0<=p.aio_nut_af<=12 or not 0<=p.aio_nut_h<=8 or not 0<=p.aio_thread_extra<=5:errors.append('Nut width, nut height or thread protrusion is out of range.')
        if aio_nut_radius(p)*math.cos(math.pi/6)<=p.post_hole*.43:errors.append('Nut across-flats size must exceed the screw shaft diameter.')
        if p.canopy_style!='None' and aio_nut_radius(p)>p.canopy_tab_d/2:warnings.append('Top nuts extend beyond the canopy mounting seats. Verify bearing area or increase the mounting tab diameter.')
        if p.canopy_style=='None' and p.aio_nut_af>0 and aio_nut_radius(p)>p.post_d/2:warnings.append('Top nut extends beyond the frame post radius; verify the AIO grommet or washer bearing surface.')
        warnings.append('Bottom-up screws: install through the frame and AIO/canopy, then secure with nuts on top. Verify actual nut dimensions, thread engagement and underside tool access.')
    if len(aio_posts(p))<3:errors.append('Select at least three AIO board mounting points. All four frame mounting axes remain available.')
    if unused_aio_posts(p):
        if len(board_corners(p))<3:errors.append('AIO corner clearance leaves no board footprint.')
        warnings.append('Unused AIO corner: generic clipped board reference; verify the real PCB outline and verify the extended integral canopy spacer and screw stack. All four frame mounting axes are retained.')
    for key,choices in (('colour',PRINTED_FINISHES),('canopy_colour',PRINTED_FINISHES),
                        ('holder_colour',HOLDER_CHOICES),('motor_colour',MOTOR_CHOICES),
                        ('prop_colour',PROP_CHOICES),('antenna_tip_colour',ANTENNA_CHOICES)):
        if getattr(p,key) not in choices:errors.append(f'{key}: unsupported finish')
    for key in MASS_FIELDS:
        if not 0 <= getattr(p,key) <= 500:errors.append(f'{key}: mass must be between 0 and 500 g')
    positive=('front_spacing','rear_spacing','length','prop','clearance','wall','guard_height','motor_pad_d','motor_pad_h','motor_pattern','motor_hole','support_width','support_tip_width','support_h','prop_z','aio_pitch_x','aio_pitch_y','aio_w','aio_l','aio_h','post_d','post_h','post_hole','bridge_width','bridge_h','battery_w','battery_l','battery_h','battery_wall','battery_band','battery_spacing','battery_mount_width','battery_tab_h','battery_tool_d','density','nozzle','extrusion','target_mass')
    for k in positive:
        if not 0<getattr(p,k)<=500: errors.append(f'{k}: must be positive and ≤500')
    for k in ('upper_rim_extra','upper_rim_height','lower_rim_extra','lower_rim_height','rib_width','rib_h','motor_bore','battery_clearance','battery_head_gap'):
        if getattr(p,k)<0: errors.append(f'{k}: must not be negative')
    if not 1<=p.support_count<=8: errors.append('Use 1–8 motor supports.')
    if p.motor_hole_layout not in ('Mirrored','Global'):errors.append('Unknown motor hole orientation.')
    if p.support_layout not in ('Mirrored inward','Global'):errors.append('Unknown support layout.')
    if p.motor_pad_shape not in PAD_SHAPES:errors.append('Unknown motor pad shape.')
    if not .2<=p.fill_h<=MAX_REINFORCEMENT_HEIGHT or not -45<=p.fill_z<=45 or not .3<=p.fill_cross_width<=12 or not .2<=p.fill_cross_h<=MAX_REINFORCEMENT_HEIGHT:errors.append('Invalid gap reinforcement dimensions.')
    if any(getattr(p,k) not in INFILL_STYLES for k,_ in INFILL_STYLE_FIELDS):errors.append('Unknown gap reinforcement style.')
    if p.motor_mount not in ('3-hole','4-hole','No holes'): errors.append('Unknown motor mount.')
    if p.structure_profile not in PROFILES:errors.append('Unknown structural profile.')
    if p.battery_enabled and p.battery_mount not in BATTERY_MOUNTS:errors.append('Unknown battery holder mounting method.')
    if p.material not in MATERIALS: errors.append('Unknown material.')
    if p.canopy_style not in CANOPY_STYLES:errors.append('Unknown canopy style.')
    if not 2<=p.prop_blades<=5 or not 1<=p.battery_cells<=8:errors.append('Reference blade or cell count is out of range.')
    if p.prop_direction not in PROP_DIRECTIONS or p.aio_motor_connection not in AIO_CONNECTIONS:errors.append('Unknown hardware reference configuration.')
    if not 0<=p.motor_shaft_d<=10:errors.append('Invalid motor shaft reference diameter.')
    if not 0<=p.motor_ref_d<=60 or not .1<=p.prop_hub_h<=12 or any(not 0<=v<=30 for v in (p.motor_bell_h,p.motor_neck_h,p.motor_ref_foot_h)) or not 0<=p.motor_total_h<=90 or not 0<=p.motor_shaft_h<=60:errors.append('Invalid hardware reference dimensions.')
    from .fpv_profiles import CAMERAS, AIOS
    if p.camera_mount not in CAMERA_MOUNTS:errors.append('Unknown camera mounting method.')
    if camera_side_fastening(p):
        try:check_camera_axis(p)
        except ValueError as exc:errors.append(str(exc))
    if p.camera_profile not in CAMERAS or p.aio_profile not in AIOS:errors.append('Unknown FPV hardware profile.')
    if p.camera_profile in CAMERAS and CAMERAS[p.camera_profile].note:warnings.append(CAMERAS[p.camera_profile].note)
    if p.canopy_style!='None':
        for k in ('camera_w','camera_h','camera_d','camera_lens_d','camera_lens_l','camera_z','canopy_gap','canopy_wall','canopy_rail','canopy_strip_h','canopy_tab_d','canopy_tab_h','canopy_hood_l'):
            if not 0<getattr(p,k)<=100:errors.append(f'{k}: must be positive and ≤100')
        if antenna_enabled(p):
            if not 1<=p.canopy_antenna_bore<=5:errors.append('Rear antenna hole diameter must be 1–5 mm.')
            if not 5<=p.canopy_antenna_height<=17.5:errors.append('Check rear antenna hole height.')
            if not 20<=p.canopy_antenna_angle<=35:errors.append('VTX elevation must be 20–35 degrees.')
        if p.canopy_fin_style not in FIN_OPTIONS or not (2<=p.canopy_fin_height<=10 and .8<=p.canopy_fin_thickness<=2.4):
            errors.append('Check fin style, height and thickness.')
        if not (0<=p.canopy_fin_setback<=15 and -3<=p.canopy_fin_extension<=12 and
                0<=p.canopy_fin_rear_width<=8 and 0<=p.canopy_fin_spacing<=12):
            errors.append('Check fin setback, rear extension, width and spacing.')
        if not (0<=p.canopy_panel_height<=25 and 0<=p.canopy_panel_length<=25
                and -15<=p.canopy_side_y<=15 and -15<=p.canopy_side_z<=15):
            errors.append('Check side window height, length and offsets.')
        if not 1<=p.canopy_panel_inset<=3:errors.append('Side panel inset must be 1–3 mm.')
        if type(p.canopy_side_rows)!=int or not 1<=p.canopy_side_rows<=3:
            errors.append('Side rows must be an integer from 1 to 3.')
        if any(type(n)!=int or not 0<=n<=5 for n in (p.canopy_side_count,p.canopy_rear_count)):
            errors.append('Vent counts must be integers from 0 to 5.')
        if not errors and p.canopy_vent_scale:
            if len(rear_vent_rows(p))<p.canopy_rear_count and p.canopy_rear_shape!='Closed':
                warnings.append('Rear vent count reduced to fit the panel and antenna clearance.')
        if not 0<=p.canopy_vent_scale<=1:errors.append('Canopy opening scale must be 0–1.')
        for zone,(l0,l1,w0,w1) in VENT_LIMITS.items():
            shape=getattr(p,'canopy_'+zone+'_shape')
            width=getattr(p,'canopy_'+zone+'_width')
            length=getattr(p,'canopy_'+zone+'_length')
            if shape not in (SIDE_SHAPES if zone=="side" else VENT_SHAPES) or not (l0<=length<=l1 and w0<=width<=w1):
                errors.append('Invalid '+zone+' vent dimensions or shape.')
            if shape not in ('Closed','Follow panel') and 0<width*p.canopy_vent_scale<p.extrusion:
                warnings.append(zone.title()+' vents are narrower than the extrusion width.')
        if not 0<=p.camera_tilt<=65 or not 0<=p.canopy_fit<=2 or not 0<=p.canopy_hood_extra<=20:errors.append('Invalid canopy tilt or clearance.')
        if p.canopy_tab_d<p.post_hole+.8:errors.append('Canopy mounting tabs need material around shared AIO holes.')
        wall=max(p.canopy_wall,p.canopy_strip_h)
        if max(p.canopy_wall,p.canopy_strip_h)<2*p.extrusion:warnings.append('Canopy shell dimensions are below two extrusion widths; verify perimeter continuity in the slicer.')
        if p.canopy_style==SPLIT_CANOPY:
            if not (.6<=p.canopy_cradle_h<=3 and .6<=p.canopy_cradle_wall<=3 and .05<=p.canopy_cradle_clearance<=.6):
                errors.append('Check cradle thickness, wall and side clearance.')
            if abs(p.aio_rotation-45)>1e-5:
                errors.append('Vented shell requires the 45° diamond AIO layout.')
            if camera_side_fastening(p):
                warnings.append('Verify the camera hole offsets and screw length. Screw the camera to the cradle before fitting the shell. Use the left, right and front AIO screws for the cradle.')
            elif p.canopy_fit>=.15:warnings.append('The channel ribs have no nominal grip. For a flexible C03 cradle try 0.09 mm camera body fit clearance and verify the printed fit.')
            if not camera_side_fastening(p):warnings.append('Slide the camera down the angled channels before fitting the shell. Fit the shell over it and share the front, left and right AIO screws. Rear screw holds the shell only. Verify screw length, channel grip and tool access.')
    if p.references and p.prop_z-pad_bottom(p)-p.motor_pad_h<=p.prop_hub_h: warnings.append('Reference propeller hub is taller than available motor-to-prop distance; adjust propeller plane or hub height for a realistic motor reference.')
    if p.detail_motors:
        d,foot,neck,bell,seat,bottom,top,boss=motor_reference_dimensions(p)
        if neck<.15:errors.append('Motor total height must exceed the foot thickness plus bell height by at least 0.15 mm.')
        if motor_shaft_height(p)<=boss:warnings.append('Shaft ends inside the motor crown boss. Increase shaft height above bell.')
        actual=reference_prop_z(p)
        if abs(actual-p.prop_z)>.05:
            warnings.append(f'Seated propeller reference plane Z = {actual:.3f} mm differs from design plane Z = {p.prop_z:.3f} mm. Match the design plane to the seated reference, or adjust motor dimensions / platform height. Frame clearance checks use the design plane.')
        if not guard_bottom(p)<actual<guard_bottom(p)+p.guard_height:
            warnings.append('Seated propeller reference plane is outside the guard height. Adjust motor platform or guard height; the reference is not moved into the bell.')
        if top+motor_shaft_height(p)<actual+p.prop_hub_h/2-.05:
            warnings.append('Motor shaft does not reach the full seated propeller hub. Adjust shaft height or hub height; references are not stretched.')
    if errors:return errors,warnings
    profile=guard_profile(p)
    ir=min(ri for _,ri,_ in profile);ro=max(r for _,_,r in profile)
    if p.guard_wall_tilt:
        radial_gap=propeller_guard_clearance(p)
        if radial_gap<.1-1e-8:
            errors.append(f'Duct wall at propeller height leaves {radial_gap:.2f} mm radial clearance; at least 0.10 mm is required. Increase lower opening clearance, reduce inward inclination or lower the propeller plane.')
        elif radial_gap<.8:
            warnings.append(f'Duct wall at propeller height: only {radial_gap:.2f} mm radial clearance. Allow for prop flex and printing tolerances.')
        if ir<p.prop/2+.1 and radial_gap>=.1-1e-8:
            warnings.append('A duct opening away from the propeller plane is narrower than the propeller fit envelope. Verify installation/removal, blade flex and axial clearance before flight.')
        if ir<=0:errors.append('Duct inclination closes the bore; reduce inward inclination.')
    elif ir<p.prop/2+.1: errors.append('Guard profile intrudes into propeller clearance.')
    lo=guard_bottom(p);hi=lo+p.guard_height
    if p.top_lip_enabled:
        lip_start=hi-p.top_lip_thickness-p.top_lip_taper
        profile=guard_profile(p)
        if any(z2>lip_start+1e-8 and r2-r1>z2-z1+1e-8 for (z1,_,r1),(z2,_,r2) in zip(profile,profile[1:])):
            warnings.append('Top duct lip: the combined outer profile exceeds a 45° outward overhang from vertical; inspect print orientation and supports in your slicer.')
    if p.structure_profile=='Flat':
        if p.guard_z>0 or (not straight_support(p) and hi<p.support_h+.05):errors.append('Guard must overlap the motor support base at Z=0 and extend above it.')
    else:
        if min(p.guard_lift,p.support_attach_z,p.bridge_attach_z,p.junction_extra,p.junction_length)<0 or not 0<=p.vertical_curve<=1 or p.support_end_h<=0:errors.append('Guard lift, attachment heights and junction dimensions must be nonnegative; curvature must be between 0 and 1.')
        if p.support_attach_z>=p.guard_height-.05 and not (outer_support(p) or straight_support(p)) and not underside_joint(p):errors.append('Motor support attachment height must be below the upper rim.')
        if any(not exterior_duct_link(row) and ':ring:' in (row['start']+row['end']) for row in p.links) and not underside_joint(p) and p.bridge_attach_z>=p.guard_height-.05:errors.append('Motor link attachment height must be below the upper rim.')
        if not (outer_support(p) or straight_support(p)) and not underside_joint(p) and p.support_attach_z+(p.support_end_h if p.support_taper else p.support_h)>p.guard_height:errors.append('Motor support end extends above guard; reduce attachment height or end height.')
        # Exterior links use the actual duct bottom, not the motor-link offset.
        if p.motor_pad_z+p.motor_pad_h>=p.prop_z:errors.append('Motor platform must be below the propeller plane.')
        warnings.append('Non-planar supports are not guaranteed support-free. Inspect both orientations and layer overhangs in your slicer.')
    if not lo < p.prop_z < hi: errors.append('Propeller plane must be inside the guard height.')
    upper_h=p.upper_rim_height if p.upper_rim_extra>0 else 0.
    lower_h=p.lower_rim_height if p.lower_rim_extra>0 else 0.
    if upper_h+lower_h>p.guard_height+1e-8: errors.append('Active upper and lower rim reinforcement heights exceed the guard height.')
    ms=list(motors(p).values());gap=min(math.dist(a,b) for i,a in enumerate(ms) for b in ms[i+1:])
    if gap<2*ro+.05:
        if p.guard_wall_tilt:
            errors.append(f'Inclined duct outer envelopes need {2*ro+.05:.2f} mm motor spacing; available {gap:.2f} mm. Reduce outward inclination, lip/flare or increase spacing.')
        elif p.top_lip_enabled:errors.append('Guard outer envelopes overlap (including the top duct lip); increase motor spacing or reduce the lip extension or guard diameter.')
        else:errors.append('Guard outer envelopes overlap; increase motor spacing or reduce guard diameter.')
    pad_ir=guard_radius_range(p,pad_bottom(p),pad_bottom(p)+p.motor_pad_h)[0] if p.guard_wall_tilt else ir
    if p.motor_pad_d/2>=pad_ir: errors.append('Motor pad is larger than guard opening.')
    for x,y in holes(p):
        if math.hypot(x,y)+p.motor_hole/2+.15>p.motor_pad_d/2: errors.append('Motor holes extend outside pad. Increase pad diameter or reduce pattern.');break
        if p.motor_bore and math.hypot(x,y)<(p.motor_bore+p.motor_hole)/2+.15: errors.append('Motor screw holes intersect centre bore.');break
    if p.motor_pad_shape!='Round':
        for name in MOTORS:
            outline=pad_outline(p,name)
            if any(pad_edge_clearance(outline,x,y)<p.motor_hole/2+.12 for x,y in holes(p,name)):
                errors.append('Selected motor pad shape leaves insufficient material around screw holes. Increase pad diameter or choose another outline.');break
            if p.motor_bore and pad_edge_clearance(outline,0,0)<p.motor_bore/2+.15:
                errors.append('Selected motor pad shape leaves insufficient material around centre bore.');break
    if any(getattr(p,k) for k,_,_,_ in BRIDGE_TIE_FIELDS):
        if not .3<=p.tie_width<=12 or not .2<=p.tie_height<=45 or not 0<=p.tie_flare<=5:
            errors.append('Invalid bridge tie dimensions.')
        else:
            try:list(bridge_tie_specs(p))
            except (ValueError,TypeError,KeyError,OverflowError) as e:errors.append('Bridge ties: '+str(e))
        if p.tie_width<p.extrusion:warnings.append('Bridge ties are narrower than one extrusion path.')
    if any(getattr(p,k) for k,_ in INFILL_FIELDS):
        if p.fill_h<p.extrusion:warnings.append('Reinforcement panel is thinner than the extrusion width.')
        if infill_bounds(p)[1]>=p.prop_z-.15:warnings.append('Gap reinforcement is near the propeller plane; exact clearance is checked.')
        if any(getattr(p,k) and getattr(p,k+'_style')!=INFILL_STYLES[0] for k,_ in INFILL_FIELDS) and p.fill_cross_width<p.extrusion:warnings.append('Crossed struts are narrower than the extrusion width.')
        warnings.append('Gap reinforcement adds material and mass; check print orientation and rigidity. Connectivity is checked during build.')
        try:
            for label,layers in infill_layers(p):
                if any(len(pts)<3 for pts,_,_ in layers):raise ValueError(label+' reinforcement has no area.')
        except (ValueError,TypeError,KeyError,OverflowError) as e:errors.append('Gap reinforcement: '+str(e))
    if p.motor_bore_shape not in BORE_SHAPES:errors.append('Unknown motor bore shape.')
    if lobed_bore(p):
        for motor in MOTORS:
            profile=bore_outline(p,motor)
            pad=pad_outline(p,motor) if p.motor_pad_shape!='Round' else None
            if pad is None:
                edge=p.motor_pad_d/2-2.15*p.motor_bore/2
            else:
                edge=min(pad_edge_clearance(pad,x,y) for x,y in profile)
            gap=min(-pad_edge_clearance(profile,x,y)-p.motor_hole/2 for x,y in holes(p,motor))
            if min(edge,gap)<.16:
                errors.append('Three-lobed bore too close to the pad edge or screw holes. Reduce the bore diameter.')
                break
            if min(edge,gap)<p.extrusion and motor==MOTORS[0]:
                warnings.append('Three-lobed bore leaves less than one extrusion width of material.')
    if p.motor_bore>=p.motor_pad_d-.3:errors.append('Motor bore leaves no pad wall.')
    if p.motor_screw_protection and p.motor_mount!='No holes':
        if min(p.motor_head_d,p.motor_foot_wall,p.motor_foot_h)<=0 or p.motor_head_d<=p.motor_hole:errors.append('Screw protection needs positive dimensions and head clearance larger than the screw hole.')
        for x,y in holes(p):
            rr=math.hypot(x,y)
            if rr-p.motor_head_d/2-p.motor_foot_wall>=p.motor_pad_d/2-.1:errors.append('Screw protection must overlap the motor pad.');break
            foot_ir=guard_radius_range(p,pad_bottom(p)-p.motor_foot_h,pad_bottom(p))[0] if p.guard_wall_tilt else ir
            if rr+p.motor_head_d/2+p.motor_foot_wall>=foot_ir:errors.append('Screw protection reaches the guard.');break
        warnings.append('Screw protection: size head diameter and height for the actual screws and driver; inspect underside printability.')
    if aio_platform_posts(p):
        if not .1<=p.aio_platform_width<=8:errors.append('Platform width must be 0.1–8 mm per side.')
        if not .1<=p.aio_platform_height<=p.post_h:errors.append('Platform height must be at least 0.1 mm and no higher than the AIO posts.')
        if p.aio_platform_height<=guard_bottom(p) or guard_bottom(p)+p.guard_height<=0:
            errors.append('AIO platform must overlap the duct wall vertically. Raise the platform or adjust duct elevation.')
        if p.aio_platform_width<p.extrusion:warnings.append('AIO platform extension is narrower than one extrusion path.')
        if any(not any(name in (r['start'],r['end']) and exterior_duct_link(r) for r in p.links) for name in aio_platform_posts(p)):
            warnings.append('An AIO post without a direct duct link receives a circular platform only.')
    if p.post_d<p.post_hole+.4:errors.append('AIO posts need more material around the screw hole.')
    # Link height is independent of post height. Actual AIO intersection is
    # checked by the solid builder, not by a global default-height limit.
    try:
        bs=beams(p)
        for a,b,w1,w2,bend,h,rib in bs:
            if min(w1,w2,h)<=0 or max(w1,w2,h)>50 or abs(bend)>math.dist(a,b): raise ValueError('Invalid link dimensions or excessive bend')
            beam_polygon(a,b,w1,w2,bend)
        n=len(MOTORS)*supports_per_motor(p)
        for row in p.links:
            h=row['height'] or p.bridge_h
            if exterior_duct_link(row) and h>p.guard_height+1e-8:
                raise ValueError('Exterior duct link height exceeds the duct height; reduce its height or increase the duct height.')
            if not exterior_duct_link(row) and ':ring:' in (row['start']+row['end']) and p.structure_profile!='Flat' and not underside_joint(p) and p.bridge_attach_z+h>p.guard_height:
                raise ValueError('Motor link end extends above the guard.')
        if p.structure_profile=='Flat' and not (outer_support(p) or straight_support(p)):
            tops=[p.motor_pad_h]
            for i,(a,b,w1,w2,bend,h,rib) in enumerate(bs):
                if i>=n and not any(k in MOTORS for k in (p.links[i-n]['start'],p.links[i-n]['end'])):continue
                q=support_context(p,i) if i<n else p
                tops.append(max(h,p.motor_pad_h)+(q.rib_h if rib and q.rib_width>0 else 0))
        else:
            tops=[pad_bottom(p)+p.motor_pad_h]
            for i,(beam,z1,z2,h2) in enumerate(beam_specs(p)):
                # Exterior/central links are checked against the real swept
                # volumes in CAD; their height alone cannot imply a clash.
                if i>=n and not any(k in MOTORS for k in (p.links[i-n]['start'],p.links[i-n]['end'])):continue
                q=support_context(p,i) if i<n else p
                if straight_support(q) and i<n:
                    label=support_key(p,i)
                    if q.support_attach_z<0 or z2+h2>hi+1e-8:
                        raise ValueError(label+': straight attachment and end height must fit inside the duct.')
                    sections=straight_support_sections(q,beam,z1,z2,h2)
                    if beam[-1] and q.rib_width>0 and q.rib_h>0:
                        if z2+h2+q.rib_h>hi+1e-8:raise ValueError(label+': straight support rib extends above the duct.')
                        sections+=straight_support_sections(q,beam,z1,z2,h2,True)
                    tops.extend(pt[2] for face in sections for pt in face)
                    continue
                if outer_support(q) and i<len(MOTORS)*supports_per_motor(p):
                    profiles=outer_support_sections(q,beam)
                    if beam[-1] and q.rib_width>0 and q.rib_h>0:profiles+=outer_support_sections(q,beam,True)
                    centre=support_motor_center(q,beam)
                    for face in profiles:
                        tops.extend(q[2] for q in face if math.dist(q[:2],centre)<p.prop/2+.1)
                    continue
                profiles=underside_profiles(q,beam,z1,z2,h2)
                if profiles:
                    tops.extend(pt[2] for face in profiles for pt in face)
                    if beam[-1] and q.rib_width>0 and q.rib_h>0:
                        tops.extend(pt[2] for face in underside_profiles(q,beam,z1,z2,h2,True) for pt in face)
                else:
                    for st in beam_sections(q,beam,z1,z2,h2):
                        tops.append(st[4]+st[5]+(rib_extra_height(q,beam,z1,z2,h2,st) if beam[-1] and q.rib_width>0 else 0))
        if max(tops)>=p.prop_z-.15:errors.append('Motor pad / structural supports reach propeller plane.')
    except (ValueError,KeyError,TypeError,OverflowError) as e: errors.append('Structural connection: '+str(e))
    for x,y in posts(p).values():
        if any(math.hypot(x-mx,y-my)<p.prop/2+p.post_d/2 for mx,my in ms) and p.post_h>=p.prop_z-.15: errors.append('AIO post reaches propeller swept volume.');break
    # Report the guard/board clash while editing, not only after an exact build.
    overlaps=guard_aio_clearances(p)
    relief_rows=guard_relief_clearances(p) if p.aio_guard_relief else []
    if relief_rows and guard_relief_possible(p):
        names=', '.join(name for name,_,_ in relief_rows)
        warnings.append(f'AIO clearance relief: {names}; minimum remaining radial wall {min(r[2] for r in relief_rows):.2f} mm (geometric estimate).')
    elif relief_rows:
        names=', '.join(name for name,_,_ in relief_rows)
        warnings.append(f'AIO clearance relief at {names} would leave insufficient wall. Reduce the safety margins or adjust board / guard dimensions.')
    elif overlaps:
        names=', '.join(name for name,_,_ in overlaps)
        if guard_relief_possible(p):
            warnings.append(f'AIO overlaps {names} guards independently of structural links. Enable local AIO guard relief or adjust board / guard dimensions.')
        else:
            warnings.append(f'AIO overlaps {names} guards; local relief would leave insufficient wall. Adjust board / guard dimensions or mounting height.')
    # Conservative board rectangle vs prop disk if their z envelopes intersect.
    if p.post_h-.2<=p.prop_z<=p.post_h+p.aio_h+.2:
        for mx,my in ms:
            if board_distance(p,mx,my)<p.prop/2+.25: errors.append('AIO board envelope intersects a propeller disc.');break
    if p.battery_enabled:
        if any(s not in BATTERY_REINFORCEMENT_STYLES for s in (p.battery_side_reinforcement,p.battery_bottom_reinforcement)):
            errors.append('Unknown battery holder reinforcement style.')
        if not (.3<=p.battery_side_extra<=5 and .3<=p.battery_bottom_extra<=5 and .3<=p.battery_cross_width<=10 and 0<=p.battery_web_extra<=5):
            errors.append('Invalid battery reinforcement dimensions.')
        if ((p.battery_side_reinforcement!='None' and p.battery_side_extra>p.battery_wall) or
                (p.battery_bottom_reinforcement!='None' and p.battery_bottom_extra>p.battery_wall)):
            warnings.append('Battery reinforcement thickness is limited to the holder wall thickness to keep the reinforcement flush.')
        if p.battery_holder_style not in BATTERY_HOLDER_STYLES:errors.append('Unknown battery holder style.')
        if p.battery_align_motor_pads:
            if battery_mounts(p) and battery_top(p)>_nominal_battery_top(p)+1e-7:
                errors.append('Flat holder alignment leaves insufficient battery / AIO mounting clearance. Lower the motor pads, reduce battery height or screw-head gap, or use Frame ladder without optional AIO connections.')
            if frame_battery_holder(p) and battery_floor(p)>guard_bottom(p)+min(.12,p.guard_height*.04)+1e-7:
                errors.append('Flat holder alignment places the floor above the lower duct anchor. Lower the motor pads or raise the ducts to keep the holder underside coplanar.')
        band=battery_band_width(p);spacing=battery_band_spacing(p)
        if compact_battery_holder(p):
            if not (.5<=band<=20 and 1<=spacing<=100 and .5<=p.battery_ladder_rung<=20):errors.append('Invalid compact ladder dimensions.')
            if p.battery_ladder_middle and p.battery_ladder_rung>=spacing-band:errors.append('Middle rung must fit between the end bands with an open gap on each side.')
            if min(band,p.battery_wall,p.battery_ladder_rung if p.battery_ladder_middle else band)<p.extrusion:warnings.append('Compact ladder has members thinner than one extrusion path.')
        if open_battery_holder(p):
            if not (.5<=band<=20 and 1<=spacing<=100 and p.battery_open_count in (2,3,4,5)):
                errors.append('Invalid open rung cradle dimensions.')
            if spacing<=band*(max(2,p.battery_open_count)-1):
                errors.append('Open rung cradle needs an open gap between every retaining strap.')
            if min(band,p.battery_wall)<p.extrusion:warnings.append('Open rung cradle has members thinner than one extrusion path.')
        if duct_ladder_holder(p):
            if not (.5<=band<=20 and 1<=spacing<=100 and p.battery_frame_count in (2,3,4,5) and 0<=p.battery_frame_lip<=10 and .5<=p.battery_frame_anchor_width<=8 and .5<=p.battery_frame_anchor_height<=12 and 0<=p.battery_frame_anchor_z<=45):errors.append('Invalid frame ladder dimensions.')
            rung_spacing=spacing
            if suspended_battery_holder(p):
                low,high=suspended_step_bounds(p)
                floor_bands=battery_retaining_bands(p)
                rung_spacing=floor_bands[-1][0]-floor_bands[0][0] if low<high else 0.
            if rung_spacing<=band*(max(2,p.battery_frame_count)-1):
                errors.append('Ladder needs a gap between floor rungs. Increase ladder spacing or reduce the crossbar widths/count or step inset.' if suspended_battery_holder(p) else 'Ladder needs a gap between floor rungs. Increase spacing or reduce the floor-rung inset, width or count.')
            if suspended_battery_holder(p):
                if not (0<=p.battery_suspended_inset<=50 and .3<=p.battery_suspended_rail_h<=10):
                    errors.append('Invalid suspended ladder rail height or floor-rung inset.')
                if p.battery_suspended_lower_h!=0 and not .3<=p.battery_suspended_lower_h<=10:
                    errors.append('Lower crossbar height must be 0 (match wall) or 0.3–10 mm.')
                if not .3<=p.battery_suspended_upper_h<=10:
                    errors.append('Upper crossbar height must be 0.3–10 mm.')
                if not 0<=p.battery_suspended_upper_offset<=50:
                    errors.append('Upper crossbar outward offset must be 0–50 mm.')
                if p.battery_frame_top_count and p.battery_suspended_upper_offset>suspended_upper_offset_limit(p)+1e-7:
                    warnings.append(f'Upper crossbar outward offset limited to {suspended_upper_offset_limit(p):.2f} mm to keep the bar on the rail and clear of other bars.')
                fitted=suspended_effective_inset(p)
                if fitted>p.battery_suspended_inset+1e-7:
                    warnings.append(f'Lower step inset automatically increased to {fitted:.2f} mm to keep the specified crossbar widths and rounded rise.')
                if min(battery_floor_thickness(p),suspended_upper_thickness(p) if p.battery_frame_top_count else battery_floor_thickness(p))<p.extrusion:
                    warnings.append('A Suspended ladder crossbar is thinner than one extrusion path.')
                if p.battery_suspended_rail_h<p.extrusion:warnings.append('Stepped ladder rail is thinner than one extrusion path.')
                if p.battery_suspended_rail_h>=battery_top(p)+p.battery_clearance-battery_floor(p):
                    errors.append('Stepped ladder rail thickness must leave a gap between the upper and lower levels.')
            if not (.5<=p.battery_frame_corner_h<=12 and 0<=p.battery_frame_corner_z<=45):errors.append('Invalid corner strut landing dimensions.')
            for slot in range(min(2,max(0,int(p.battery_frame_anchor_count)))):
                h=p.battery_frame_corner_h if slot==0 else p.battery_frame_anchor_height
                z=p.battery_frame_corner_z if slot==0 else p.battery_frame_anchor_z
                limit=frame_ladder_landing_ceiling(p)-h
                if z>limit and limit>=0:
                    name='Corner' if slot==0 else 'Additional'
                    warnings.append(f'{name} strut attachment height is limited to {limit:.2f} mm above the lower rim to clear the duct lip/top. Reduce duct-end thickness for more travel.')
            if p.battery_frame_top_count not in range(6) or not .5<=p.battery_frame_top_width<=20:errors.append('Invalid upper ladder rung dimensions.')
            if p.battery_frame_top_count and p.battery_frame_top_width>spacing+band:errors.append('Upper rung exceeds ladder length.')
            if not suspended_battery_holder(p) and p.battery_frame_top_count>1 and spacing-max(0.,p.battery_frame_top_width-band)<=p.battery_frame_top_width*(p.battery_frame_top_count-1):errors.append('Frame ladder needs a gap between upper rungs.')
            if p.battery_frame_top_count and p.battery_frame_top_width<p.extrusion:warnings.append('Upper ladder rung is thinner than one extrusion path.')
            if frame_battery_holder(p) and p.battery_frame_lip>p.battery_h:errors.append('Frame ladder side lip must not exceed battery height.')
            if min(band,p.battery_wall,p.battery_frame_anchor_width)<p.extrusion:warnings.append('Frame ladder has members thinner than one extrusion path.')
            if not isinstance(p.battery_frame_anchor_count,int) or not 1<=p.battery_frame_anchor_count<=3:
                errors.append('Use one to three duct anchors per motor.')
            else:
                angles=frame_ladder_angles(p)
                if any(not -45<=v<=60 for v in angles):errors.append('Frame ladder duct anchor angles must be between -45 and +60 degrees.')
                elif any(abs(a-b)<1 for i,a in enumerate(angles) for b in angles[i+1:]):errors.append('Frame ladder duct attachment angles must differ by at least 1 degree.')
                else:
                    try:
                        if suspended_battery_holder(p):suspended_step_profile(p)
                        for key,start,end,z,h,slot in frame_ladder_anchors(p):
                            if suspended_battery_holder(p) and p.battery_align_motor_pads and z<battery_floor(p)-1e-7:
                                raise ValueError('Suspended ladder duct landing extends below the aligned holder floor.')
                            frame_ladder_embedded_end(p,key,start,end,z,h,slot)
                        if len(angles)>1 and min(abs(a-b) for i,a in enumerate(angles) for b in angles[i+1:])<math.degrees(p.battery_frame_anchor_width/guard_radii_at(p,guard_bottom(p)+p.guard_height/2)[1]):
                            warnings.append('Some battery duct landings may merge. Increase their angular separation for distinct supports.')
                    except (ValueError,ZeroDivisionError) as exc:errors.append(str(exc))
        if (p.battery_side_reinforcement!='None' or p.battery_bottom_reinforcement!='None') and spacing<=band:
            errors.append('Battery reinforcement needs a gap between the retaining bands.')
        if spacing+band>p.battery_l:errors.append('Battery bands extend beyond battery length.')
        if band<.5:errors.append('Battery band is too narrow.')
        if battery_mounts(p) and p.battery_mount_width<p.post_hole+1:errors.append('Battery mounting tabs need at least 0.5 mm material around the shared AIO hole.')
        if battery_mounts(p) and p.battery_tool_d<p.post_hole:errors.append('Screw access diameter must be at least the AIO mounting hole diameter.')
        if spacing<band:errors.append('Battery bands overlap.')
        for name,(x,y) in battery_mounts(p).items():
            if (not top_fastening(p) or separate_holder_screws(p)) and battery_tool_blocked(p,x,y):warnings.append(f'{name} AIO screw access may be obstructed by a battery band or reinforcement. The holder is not drilled for access. Adjust band spacing, battery position or reinforcement; check with the actual tool.')
        if integrated_battery_holder(p):warnings.append('Integrated battery holder: check supports and bridging in your slicer. '+('AIO posts retain blind top pilots.' if top_fastening(p) else 'AIO mounting through-holes remain open.'))
        if not top_fastening(p):warnings.append('Shared AIO through-holes: use suitable through-fasteners and compatible nuts or existing AIO hardware; do not rely on threads in printed plastic. Verify head clearance, board/grommet stack height, and screw length.')
    if min(p.wall,p.support_width,p.support_tip_width if p.support_taper else p.support_width,p.bridge_width,p.rib_width if p.rib_h and (p.support_ribs or any(row["rib"] for row in p.links)) and p.rib_width>0 else p.wall)<p.extrusion: warnings.append('One or more features are thinner than a single extrusion path.')
    if p.prop>51: warnings.append('Larger fully printed frames need independent rigidity, vibration and impact testing; this is not structural certification.')
    if p.clearance<.8: warnings.append('Small propeller clearance: allow for guard flex and manufacturing tolerances.')
    if any(support_context(p,i).support_width<p.extrusion or (support_context(p,i).support_taper and support_context(p,i).support_tip_width<p.extrusion) for i in range(len(MOTORS)*supports_per_motor(p))) and p.support_overrides:
        warnings.append('An individual motor strut is thinner than a single extrusion path.')
    return tuple(errors),tuple(warnings)

def frame_signature(p):
    """Conservative key for the frame, holder and their clearance envelopes.

    FPV geometry, nominal equipment masses and appearance finishes are
    independent of this stage. Other fields remain in the conservative key.
    Full parameter validation still runs for every cache hit.
    """
    return json.dumps({k:v for k,v in p.to_dict().items()
                       if k != "references" and k not in MASS_FIELDS and k not in APPEARANCE_FIELDS and k not in MASS_ONLY_FIELDS and not k.startswith(('camera_', 'canopy_'))},
                      sort_keys=True,allow_nan=False)


def geometry_signature(p):
    """Equipment masses, appearance and mass-only material properties do not change CAD or optical geometry."""
    return json.dumps({k:v for k,v in p.to_dict().items() if k != "references" and k not in MASS_FIELDS and k not in APPEARANCE_FIELDS and k not in MASS_ONLY_FIELDS},sort_keys=True,allow_nan=False)


def dump(p): return json.dumps({'schema':1,'frame_type':'whoop','parameters':p.to_dict()},indent=2,allow_nan=False)
def load(text):
    obj=json.loads(text)
    if not isinstance(obj,dict) or obj.get('frame_type')!='whoop' or obj.get('schema')!=1: raise ValueError('Not a supported RotorForge Whoop settings file.')
    return Parameters.from_dict(obj['parameters'])
