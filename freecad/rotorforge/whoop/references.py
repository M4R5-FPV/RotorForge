"""Generic presentation geometry only; never used as clearance or print solids."""
import math
from typing import NamedTuple
from . import parameters as m, geometry as g
from .finishes import motor_finish, prop_finish, antenna_finish

COLORS={'WhoopMotors':(.38,.40,.44),'WhoopMotorMetal':(.72,.74,.77),'WhoopMotorCopper':(.70,.33,.13),'WhoopPropellers':(.22,.65,.82),'WhoopAIO':(.12,.43,.27),'WhoopAIOComponents':(.12,.13,.15),'WhoopAIOMetal':(.65,.68,.72),'WhoopAIOPads':(.83,.67,.29),'WhoopAIOConnectors':(.88,.87,.82),'WhoopAIOGrommets':(.16,.18,.20),'WhoopFastenerNuts':(.60,.62,.65),'WhoopBattery':(.32,.34,.39),'WhoopBatteryContacts':(.78,.68,.38),'WhoopCamera':(.13,.15,.18),'WhoopCameraLens':(.13,.31,.39),'WhoopCameraPCB':(.12,.32,.22),'WhoopCameraMetal':(.44,.47,.50),'WhoopCameraBarrel':(.075,.085,.10),'WhoopCameraComponents':(.26,.26,.29),'WhoopFasteners':(.68,.70,.74)}

COLORS.update({'WhoopAntenna':(.12,.14,.17),'WhoopAntennaSleeve':(.23,.25,.28),
               'WhoopAntennaWhip':(.45,.46,.48),'WhoopAntennaTip':(.13,.15,.17)})


# Generic pouch pack materials, deliberately not tied to a battery brand.
COLORS.update({'WhoopBatteryWrap':(.09,.19,.32),'WhoopBatteryFoil':(.66,.69,.73),
               'WhoopBatteryLabel':(.86,.88,.90),
               'WhoopBatteryAccent':(.10,.60,.68),'WhoopBatteryConnector':(.13,.15,.18)})


def _rounded_pouch(x,y,z,w,l,h,radius):
    """Rounded XY outline with analytic quarter-circle arcs."""
    V,P=g._api();r=min(radius,w*.24,l*.24);a=x+w;b=y+l
    k=r/math.sqrt(2)
    def v(xx,yy):return V(xx,yy,z)
    edges=[P.makeLine(v(x+r,y),v(a-r,y)),
           P.Arc(v(a-r,y),v(a-r+k,y+r-k),v(a,y+r)).toShape(),
           P.makeLine(v(a,y+r),v(a,b-r)),
           P.Arc(v(a,b-r),v(a-r+k,b-r+k),v(a-r,b)).toShape(),
           P.makeLine(v(a-r,b),v(x+r,b)),
           P.Arc(v(x+r,b),v(x+r-k,b-r+k),v(x,b-r)).toShape(),
           P.makeLine(v(x,b-r),v(x,y+r)),
           P.Arc(v(x,y+r),v(x+r-k,y+r-k),v(x+r,y)).toShape()]
    return P.Face(P.Wire(edges)).extrude(V(0,0,h))


def battery_parts(p,drop=0.):
    """Detailed pouch-pack reference wholly inside the original envelope.

    Rounded shrink-wrapped cells, sealed foil ends, contrasting face labels,
    and a generic flush two-contact termination. These are display shapes,
    never used to determine print mass or mechanical clearance.
    """
    w,l,h=p.battery_w,p.battery_l,p.battery_h
    x=-w/2;y=p.battery_y-l/2;z=m.battery_top(p)-drop-h
    n=max(1,p.battery_cells);pitch=h/n;end=min(l*.075,max(.55,w*.12))
    front=end*.65;rear=end;mid=l-front-rear
    radius=min(w*.10,pitch*.45,1.3)
    skin=min(.07,pitch*.08);gap=min(.045,pitch*.035)
    out=[]
    def pouch(role,xx,yy,zz,ww,ll,hh,rr):
        if min(ww,ll,hh)>1e-5:out.append((role,_rounded_pouch(xx,yy,zz,ww,ll,hh,rr)))
    def box(role,xx,yy,zz,ww,ll,hh):
        if min(ww,ll,hh)>1e-5:out.append((role,g.box(xx,yy,zz,ww,ll,hh)))
    for i in range(n):
        bottom=z+i*pitch+gap/2;cell=pitch-gap
        # Mid-body wrap and exposed laminated foil seams, all inside the
        # original box. Rounded end seals contact the central body.
        pouch('WhoopBatteryWrap',x,y+rear,bottom+skin,w,mid,cell-2*skin,radius)
        foil_w=w*.84;foil_x=-foil_w/2;foil_h=cell*.72;foil_z=bottom+(cell-foil_h)/2
        pouch('WhoopBatteryFoil',foil_x,y+rear*.30,foil_z,foil_w,rear*.70,foil_h,radius*.65)
        pouch('WhoopBatteryFoil',foil_x,y+rear+mid,foil_z,foil_w,front*.88,foil_h,radius*.65)
        # Broad faces have a thin wrap skin, then a smaller printed label
        # and accent panel. Use adjacent pieces, not coplanar overlays.
        for face_z in (bottom,bottom+cell-skin):
            skin_z=face_z if face_z>bottom else bottom+skin*.45
            pouch('WhoopBatteryWrap',x,y+rear,skin_z,w,mid,skin*.55,radius)
            # The label occupies a shallow layer inside the skin allowance.
            # Keep each broad face's visible graphics away from rounded edges.
            lw=w*.76;ll=mid*.70;ly=y+rear+(mid-ll)/2
            if face_z==bottom:
                # Place the decorative layers slightly below the wrap skin,
                # within the cell envelope.
                label_z=bottom;label_h=skin*.45
            else:
                label_z=face_z+skin*.55;label_h=skin*.45
            box('WhoopBatteryLabel',-lw/2,ly,label_z,lw,ll*.76,label_h)
            box('WhoopBatteryAccent',-lw/2,ly+ll*.76,label_z,lw,ll*.24,label_h)
    # Compact generic two-contact end termination (flush, no assumed plug
    # dimensions or cable route). The foil end forms its mounting surface.
    cw=min(w*.57,6.0);ch=min(h*.44,2.4);cl=rear*.30
    cz=z+(h-ch)/2
    box('WhoopBatteryConnector',-cw/2,y+cl*.22,cz,cw,cl*.78,ch)
    for sign in (-1,1):
        tw=cw*.22;tx=sign*cw*.24-tw/2
        box('WhoopBatteryContacts',tx,y,cz+ch*.23,tw,cl*.22,ch*.54)
    return out


def reference_colour(p, role, rotor=False):
    """Resolve only the named material region; never recolour stationary metal."""
    colour=COLORS[role]
    if rotor or role=='WhoopMotors':return motor_finish(p,colour)
    if role=='WhoopPropellers':return prop_finish(p)[0]
    if role=='WhoopAntennaTip':return antenna_finish(p)
    return colour


class DisplayPart(NamedTuple):
    shape: object
    colours: tuple
    material_role: str
    detailed: bool


def build_components(p, drop=0, *, canopy_shape=None):
    """One multicolour compound per physical component, not per material.

    Compounds retain the separate solids and their face colours without
    Boolean fusion (which would alter hardware geometry).
    """
    return build(p, drop, by_component=True, canopy_shape=canopy_shape)


def clockwise(p,name):
    return (name in ('FL','RR')) == (p.prop_direction=='Props in')

def hand(p,name):
    # At +X, high leading edge is -Y for clockwise rotation viewed from above.
    return -1 if clockwise(p,name) else 1

def blades(p,x,y,name='FL'):
    r=p.prop/2;root=max(1.,r*.17);out=[]
    # Generic swept blade outline; reaches no farther than the nominal prop disc.
    raw=[(root,-r*.065),(r*.48,-r*.13),(r*.86,-r*.12),(r*.99,0),(r*.94,r*.09),(r*.6,r*.16),(root,r*.07)]
    for i in range(p.prop_blades):
        a=i*360/p.prop_blades;out.append([(x+u,y+v) for u,v in (m.rotated(u,v*hand(p,name),a) for u,v in raw)])
    return out

def prop_solid(p,x,y,angle,name="FL"):
    """Generic swept, pitched blade loft scaled for micro and cinewhoop props."""
    V,P=g._api();r=p.prop/2;hub=max(.65,p.prop*.075);thick=max(.14,min(.55,p.prop*.006));wires=[]
    for rho,chord,sweep in ((hub*.72,min(hub*.75,r*.085),0),(r*.48,r*.22,r*.04),(r*.84,r*.15,r*.09),(r*.965,r*.025,r*.08)):
        # The local chord twists from a steeper root to a shallow tip.
        pitch=math.atan2(p.prop*.72,math.tau*rho);cx=rho;cy=sweep
        xy=[]
        for u,v in ((-chord/2,-thick/2),(chord/2,-thick/2),(chord/2,thick/2),(-chord/2,thick/2)):
            yy=cy+u*math.cos(pitch)-v*math.sin(pitch);dz=u*math.sin(pitch)+v*math.cos(pitch)
            # Keep blade root and pitched sections inside the hub's axial span
            # when seated. This prevents a thin hub from burying blades in the crown.
            if p.detail_motors:
                extent=chord/2*abs(math.sin(pitch))+thick/2*abs(math.cos(pitch))
                dz*=min(1.,p.prop_hub_h*.45/max(extent,1e-9))
            z=m.reference_prop_z(p)+dz
            xx,yy=m.rotated(cx,yy*hand(p,name),angle);xy.append(V(x+xx,y+yy,z))
        wires.append(P.makePolygon(xy+[xy[0]]))
    return P.makeLoft(wires,True,False)

def board_rect(p,x,y,w,l):
    return [(u+p.aio_x,v+p.aio_y) for u,v in (m.rotated(a,b,p.aio_rotation) for a,b in ((x,y),(x+w,y),(x+w,y+l),(x,y+l)))]

def pcb_outline(p):
    # Chamfer the corners without deleting material around the mounting holes.
    w,l=p.aio_w/2,p.aio_l/2
    c=max(0,min(w*.15,l*.15,w-p.aio_pitch_x/2-p.post_hole/2+.1,l-p.aio_pitch_y/2-p.post_hole/2+.1))
    raw=[(-w+c,-l),(w-c,-l),(w,-l+c),(w,l-c),(w-c,l),(-w+c,l),(-w,l-c),(-w,-l+c)] if c>.01 else [(-w,-l),(w,-l),(w,l),(-w,l)]
    return m.clip_aio_outline(p,[(u+p.aio_x,v+p.aio_y) for u,v in (m.rotated(a,b,p.aio_rotation) for a,b in raw)])

def aio_motor_groups(p):
    """Four groups following the actual motor directions in board coordinates.
    Diamond pattern groups sit towards the lateral wings as on typical 1S AIOs.
    """
    w,l=p.aio_w,p.aio_l;out=[]
    for name,(mx,my) in m.motors(p).items():
        ux,uy=m.rotated(mx-p.aio_x,my-p.aio_y,-p.aio_rotation)
        if abs(ux/w)>=abs(uy/l):nx,ny=(1 if ux>=0 else -1),0
        else:nx,ny=0,(1 if uy>=0 else -1)
        cx=nx*w*.42+(-ny)*max(-w*.22,min(w*.22,-ny*ux*.32));cy=ny*l*.42+nx*max(-l*.22,min(l*.22,nx*uy*.32))
        # For a diamond board, move the phase groups towards the left/right lobes.
        if abs(math.sin(math.radians(p.aio_rotation*2)))>.8:
            sign=-1 if name in ('FL','RL') else 1
            tx,ty=m.rotated(sign,0,-p.aio_rotation)
            if nx:cy=max(-l*.23,min(l*.23,ty*l*.30))
            else:cx=max(-w*.23,min(w*.23,tx*w*.30))
        out.append((name,cx,cy,nx,ny))
    return out

def motor_base(p,name,x,y,seat,height,r):
    """Stationary bearing hub and individual bolt lugs, not a circular plate."""
    _,P=g._api();hs=m.holes(p,name)
    if hs:
        outline=m.motor_base_outline(p,name)
        plate=g.prism([(x+u,y+v) for u,v in outline],seat,height)
        bores=[g.cylinder(x+dx,y+dy,seat-.01,p.motor_hole*.46,height+.02) for dx,dy in hs]
        return plate.cut(P.makeCompound(bores))
    if p.motor_tabs:
        return g.prism([(x+u,y+v) for u,v in m.motor_base_outline(p,name)],seat,height)
    return g.cylinder(x,y,seat,r*.72,height)


def detailed_camera(p):
    """Micro camera housing, rear PCB, stepped barrel and recessed optics."""
    from . import canopy as c, fpv_profiles as fpv
    profile=fpv.CAMERAS.get(p.camera_profile,fpv.CAMERAS['Custom camera'])
    style=profile.style
    V,P=g._api();w,h,d=p.camera_w,p.camera_h,p.camera_d;r=p.camera_lens_d/2;l=p.camera_lens_l
    parts={}
    def add(role,s):parts.setdefault(role,[]).append(s)
    def shell(y,depth,scale=1.):
        a,b=w/2*scale,h/2*scale;k=min(a,b)*.16
        outline=[(-a+k,-b),(a-k,-b),(a,-b+k),(a,b-k),(a-k,b),(-a+k,b),(-a,b-k),(-a,-b+k)]
        pts=[V(*c.point(p,x,y,z)) for x,z in outline];vec=V(*c.point(p,0,depth,0))-V(*c.point(p,0,0,0))
        return P.Face(P.makePolygon(pts+[pts[0]])).extrude(vec)
    pcb=min(.65,d*.18);rear=min(.75 if style=='bare' else .45,d*.18);front=min(.45,d*.16)
    add('WhoopCameraPCB',shell(-d/2+rear,pcb,.96))
    housing=shell(-d/2+rear+pcb,d-rear-pcb-front)
    if m.camera_side_fastening(p):
        # Shallow representation of the matching camera-side threaded holes.
        for sign in (-1,1):
            a=V(*c.point(p,sign*(w/2+.02),p.camera_side_y,p.camera_side_z));b=V(*c.point(p,sign*(w/2-min(1.0,w*.12)),p.camera_side_y,p.camera_side_z));v=b-a
            housing=housing.cut(P.makeCylinder(p.camera_side_hole*.42,v.Length,a,v*(1/v.Length)))
    if style=='bare':
        # Exposed sensor PCB, compact lens carrier and two lateral mounting ears.
        carrier=c._local_box(p,-w*.31,-d/2+rear+pcb,-h*.31,w*.62,d-rear-pcb-front,h*.62)
        ears=[]
        for sign in (-1,1):
            x=w*.31 if sign>0 else -w/2
            ear=c._local_box(p,x,-d/2+rear+pcb,-h*.23,w*.19,d-rear-pcb-front,h*.46)
            if m.camera_side_fastening(p):
                start=V(*c.point(p,sign*(w/2+.02),p.camera_side_y,p.camera_side_z));end=V(*c.point(p,sign*w*.30,p.camera_side_y,p.camera_side_z));v=end-start
                ear=ear.cut(P.makeCylinder(p.camera_side_hole*.42,v.Length,start,v*(1/v.Length)))
            ears.append(ear)
        add('WhoopCamera',carrier)
        for ear in ears:add('WhoopCamera',ear)
        add('WhoopCameraPCB',shell(d/2-front,front,.93))
    else:
        add('WhoopCamera',housing)
        add('WhoopCameraMetal' if style in ('generic','lux','o4') else 'WhoopCamera',shell(d/2-front,front,.96))
        # Separate inset rear-cover fastener caps and a front perimeter lip.
        for x in (-w*.32,w*.32):
            for z in (-h*.32,h*.32):
                add('WhoopCameraMetal',c._axis_cyl(p,min(.42,w*.035),-d/2+.03,max(.06,rear*.18),x,z))

    for x,z,ww,hh in ((-.23*w,-.24*h,.25*w,.23*h),(.12*w,-.22*h,.22*w,.18*h),(-.18*w,.14*h,.36*w,.18*h)):
        add('WhoopCameraComponents',c._local_box(p,x,-d/2+rear*.15,z,ww,rear*.85,hh))
    add('WhoopCameraMetal',c._local_box(p,-w*.22,-d/2,-h*.35,w*.44,rear*.65,h*.13))
    # Camera-specific barrel proportions; all remain within the editable envelope.
    y=d/2; shoulder=l*({'bare':.32,'micro':.28,'lux':.16,'o4':.12}.get(style,.20));bezel=l*({'bare':.20,'micro':.24,'lux':.20,'o4':.24}.get(style,.16));main=l-shoulder-bezel
    add('WhoopCameraBarrel',c._axis_cyl(p,r*.90,y,shoulder))
    add('WhoopCameraBarrel',c._axis_cyl(p,r*(.94 if style in ('bare','micro') else 1),y+shoulder,main))
    if style in ('bare','micro'):
        add('WhoopCameraBarrel',c._axis_cyl(p,r,y+shoulder+main*.15,main*.12))
    nose=y+l-bezel;aperture=r*.70
    ring=c._axis_cyl(p,r,nose,bezel).cut(c._axis_cyl(p,aperture,nose-.01,bezel+.02))
    add('WhoopCameraBarrel',ring)
    add('WhoopCameraLens',c._axis_cyl(p,aperture*.88,nose+bezel*.18,bezel*.22))
    rim=c._axis_cyl(p,aperture,nose+bezel*.05,bezel*.16).cut(c._axis_cyl(p,aperture*.88,nose+bezel*.04,bezel*.18))
    add('WhoopCameraMetal',rim)
    return parts


def antenna_parts(p,canopy_shape=None):
    """Generic 5.8 GHz linear whip, coaxial with the sleeve or shell bore.

    Reference only: dimensions are illustrative, not manufacturer CAD or an
    RF design. The reference follows the applicable passage and angle.
    """
    if not m.antenna_enabled(p):
        return []
    from .canopy_antenna import placement, span, sleeve, closed_reference_start
    V,P=g._api();_,mid,d,_=placement(p)
    L=span(p);axis=V(*d);bottom=V(*mid)-axis*(L/2)
    # Fit the inserted jacket to the chosen bore, with 10% radial clearance.
    radius=p.canopy_antenna_bore*.45
    tail=1.2; shoulder=2.0; whip=12.5; tip=.6
    if canopy_shape is not None and not sleeve(p):
        start=closed_reference_start(p,canopy_shape,-L/2-tail)
        tail=-start-L/2
    def section(role,r,start,length):
        return role,P.makeCylinder(r,length,bottom+axis*start,axis)
    if not p.detail_antenna:
        return [section('WhoopAntenna',radius,-tail,L+tail+shoulder+whip+tip)]
    return [section('WhoopAntenna',radius,-tail,L+tail),
            section('WhoopAntennaSleeve',radius,L,shoulder),
            section('WhoopAntennaWhip',radius*.38,L+shoulder,whip),
            section('WhoopAntennaTip',radius*.46,L+shoulder+whip,tip)]


def build(p,drop=0,*,by_component=False,canopy_shape=None):
    V,P=g._api();groups={};env=g.references(p,drop)
    component=None;parts={};metadata={}
    def select(role, material, detailed=True):
        nonlocal component
        component=role
        if by_component:metadata[role]=(material,detailed)
    def add(role,s,rotor=False):
        if role in ('WhoopAIOComponents','WhoopAIOMetal','WhoopAIOPads','WhoopAIOConnectors') and m.unused_aio_posts(p):
            # Never render an electronic package floating over the absent PCB corner.
            bb=s.BoundBox
            envelope=g.prism(m.board_corners(p),bb.ZMin-.1,bb.ZLength+.2)
            if s.common(envelope).Volume<s.Volume-1e-6:return
        if by_component:
            parts.setdefault(component,[]).append((s,reference_colour(p,role,rotor)))
        else:groups.setdefault(role,[]).append(s)
    def cyl(role,x,y,z,r,h):
        if r>0 and h>0:add(role,g.cylinder(x,y,z,r,h))
    def bx(role,x,y,z,w,l,h):
        if min(w,l,h)>0:add(role,g.box(x,y,z,w,l,h))
    seat=m.pad_bottom(p)+p.motor_pad_h
    hub=max(.65,p.prop*.075);hub_bottom=m.reference_prop_z(p)-p.prop_hub_h/2
    top=max(seat+.15,hub_bottom);height=top-seat;r=(m.motor_reference_dimensions(p)[0] if p.detail_motors else (p.motor_ref_d or p.motor_pad_d))/2
    shaft=(p.motor_shaft_d or (1 if p.prop<=40 else 1.5 if p.prop<63.5 else 3))/2
    shaft=min(shaft,hub*.75,r*.45)
    for name,(x,y) in m.motors(p).items():
        select("WhoopMotor"+name,"WhoopMotors",p.detail_motors)
        if p.detail_motors:
            d,foot_h,neck_h,bell_h,seat,bell_start,bell_top,boss_h=m.motor_reference_dimensions(p)
            if neck_h<.15:raise ValueError('Motor total height must exceed the foot thickness plus bell height by at least 0.15 mm.')
            bell_r=d/2;cap=min(bell_h*.32,max(.16,d*.065));rim=min(bell_h*.18,d*.035)
            # The fixed foot and bearing neck are separate from the rotor. The neck
            # reaches INSIDE the bell, rather than leaving a floating rotor.
            add('WhoopMotorMetal',motor_base(p,name,x,y,seat,foot_h,bell_r))
            neck_r=bell_r*.37
            add('WhoopMotorMetal',g.cylinder(x,y,seat+foot_h,neck_r,neck_h+bell_h*.46).cut(g.cylinder(x,y,seat+foot_h-.01,shaft,neck_h+bell_h*.46+.02)))
            # Stator laminations and copper lie inside the rotating cup.
            stator_r=bell_r*.69;stator_z=bell_start+.05
            stator_h=max(.01,bell_h-cap-.1)
            add('WhoopMotorMetal',g.cylinder(x,y,stator_z,stator_r,stator_h).cut(g.cylinder(x,y,stator_z-.01,neck_r,stator_h+.02)))
            for i in range(9):
                a=math.radians(i*40);cyl('WhoopMotorCopper',x+bell_r*.72*math.cos(a),y+bell_r*.72*math.sin(a),stator_z,bell_r*.09,stator_h)
            # Dark cylindrical rotor skirt, an upper crown with actual ventilation
            # holes, and a raised central shaft boss. No large solid cylinder.
            skirt_h=bell_h-cap
            skirt=g.cylinder(x,y,bell_start+rim,bell_r,skirt_h-rim).cut(g.cylinder(x,y,bell_start+rim-.01,bell_r*.88,skirt_h-rim+.02))
            add('WhoopMotors',skirt)
            crown=g.cylinder(x,y,bell_top-cap,bell_r,cap)
            cuts=[g.cylinder(x,y,bell_top-cap-.01,shaft,cap+.02)]
            for k in range(5):
                a=math.tau*k/5;rho=bell_r*.62
                cuts.append(g.cylinder(x+rho*math.cos(a),y+rho*math.sin(a),bell_top-cap-.01,bell_r*.17,cap+.02))
            add('WhoopMotorMetal',crown.cut(P.makeCompound(cuts)),rotor=True)
            add('WhoopMotorMetal',g.cylinder(x,y,bell_start,bell_r,rim).cut(g.cylinder(x,y,bell_start-.01,bell_r*.88,rim+.02)),rotor=True)
            add('WhoopMotorMetal',g.cylinder(x,y,bell_top,bell_r*.30,boss_h).cut(g.cylinder(x,y,bell_top-.01,shaft,boss_h+.02)),rotor=True)
            # Fixed physical shaft: never stretch to match a propeller plane.
            shaft_end=bell_top+m.motor_shaft_height(p)
            cyl('WhoopMotorMetal',x,y,seat+foot_h,shaft,shaft_end-seat-foot_h)
            # Motor cables intentionally omitted from the presentation model.
        elif p.motor_tabs:
            # Even the simplified reference must expose the same stationary
            # foot; a full cylinder starting at the seat obscures the tabs.
            foot_h=m.motor_reference_dimensions(p)[1]
            add('WhoopMotorMetal',motor_base(p,name,x,y,seat,foot_h,r))
            cyl('WhoopMotors',x,y,seat+foot_h,r,max(.01,height-foot_h))
        else:cyl('WhoopMotors',x,y,seat,r,height)
        select("WhoopPropeller"+name,"WhoopPropellers",p.detail_props)
        if p.detail_props:
            boss=g.cylinder(x,y,hub_bottom,hub,p.prop_hub_h).cut(g.cylinder(x,y,hub_bottom-.01,shaft,p.prop_hub_h+.02))
            add('WhoopPropellers',boss)
            for i in range(p.prop_blades):
                blade=prop_solid(p,x,y,i*360/p.prop_blades,name)
                if shaft>=hub*.60:
                    bb=blade.BoundBox
                    blade=blade.cut(g.cylinder(x,y,bb.ZMin-.1,shaft,bb.ZLength+.2))
                add('WhoopPropellers',blade)
        elif by_component or p.detail_motors:
            cyl('WhoopPropellers',x,y,m.reference_prop_z(p)-.1,p.prop/2,.2)
    if not by_component and not p.detail_props and not p.detail_motors:
        add('WhoopPropellers',env['WhoopPropellers'])
    select('WhoopAIO','WhoopAIO',p.detail_aio)
    if p.detail_aio:
        pcb=min(.8,p.aio_h*.5); underside=min(.45,max(0,(p.aio_h-pcb)*.25));z0=p.post_h+underside
        board=g.prism(pcb_outline(p),z0,pcb)
        # Enlarged holes receive a rubber grommet, which spans the seat to the PCB.
        gr=min(p.post_hole/2+.35,p.post_d*.48);gr=max(p.post_hole/2,gr)
        holes=[g.cylinder(x,y,z0-.05,gr,pcb+.1) for x,y in m.aio_posts(p).values()];board=board.cut(P.makeCompound(holes)) if holes else board;add('WhoopAIO',board)
        for x,y in m.aio_posts(p).values():
            gh=p.aio_h if p.canopy_style!='None' else min(p.aio_h,underside+pcb+.20)
            rubber=g.cylinder(x,y,p.post_h,gr,gh).cut(g.cylinder(x,y,p.post_h-.02,p.post_hole*.46,gh+.04))
            add('WhoopAIOGrommets',rubber)
        w,l=p.aio_w,p.aio_l;z=z0+pcb;h=max(.05,p.post_h+p.aio_h-z)
        for x,y,a,b in ((-.13*w,-.13*l,.26*w,.26*l),(-.34*w,-.13*l,.13*w,.17*l),(.20*w,-.13*l,.13*w,.17*l),(-.11*w,.22*l,.19*w,.13*l),(-.11*w,-.35*l,.18*w,.11*l)):
            add('WhoopAIOComponents',g.prism(board_rect(p,x,y,a,b),z,h*.65))
        if p.aio_profile=='HDZero AIO5':
            # Additional RF / digital video package and coax connector envelope.
            add('WhoopAIOComponents',g.prism(board_rect(p,.16*w,.13*l,.19*w,.16*l),z,h*.85))
            add('WhoopAIOMetal',g.prism(board_rect(p,-.31*w,.12*l,.12*w,.12*l),z,h*.72))
        elif p.aio_profile=='BETAFPV Air 5-in-1':
            add('WhoopAIOComponents',g.prism(board_rect(p,.16*w,.13*l,.14*w,.11*l),z,h*.55))
        # Underside ESC packages placed near their four groups of phase pads.
        if underside>.06:
            for name,cx,cy,nx,ny in aio_motor_groups(p):
                x,y=cx-nx*w*.13,cy-ny*l*.13
                a,b=w*.12,l*.12
                add('WhoopAIOComponents',g.prism(board_rect(p,x-a/2,y-b/2,a,b),z0-underside*.8,underside*.8))
        # Four three-phase groups: choose the PCB edge facing each motor.
        for name,cx,cy,nx,ny in aio_motor_groups(p):
            if p.aio_motor_connection=='Motor connectors':
                a,b=(.12*w,.22*l) if nx else (.22*w,.12*l)
                add('WhoopAIOConnectors',g.prism(board_rect(p,cx-a/2,cy-b/2,a,b),z,min(h,.9)))
            for j in (-1,0,1):
                a,b=(.07*w,.045*l) if nx else (.045*w,.07*l)
                px=cx-ny*j*w*.065;py=cy+nx*j*l*.065
                add('WhoopAIOPads',g.prism(board_rect(p,px-a/2,py-b/2,a,b),z0-.05,.05))
        # Battery pads near the physically rear-most corner, either side of screw.
        rear=min(m.posts(p).values(),key=lambda pt:pt[1]);rx,ry=m.rotated(rear[0]-p.aio_x,rear[1]-p.aio_y,-p.aio_rotation)
        sx=1 if rx>=0 else -1;sy=1 if ry>=0 else -1
        for x,y in ((sx*w*.28,sy*l*.41),(sx*w*.41,sy*l*.28)):
            add('WhoopAIOPads',g.prism(board_rect(p,x-w*.045,y-l*.045,w*.09,l*.09),z,.08))
        # SH-style service connector, on front-facing corner inward of the post.
        front=max(m.posts(p).values(),key=lambda pt:pt[1]);fx,fy=m.rotated(front[0]-p.aio_x,front[1]-p.aio_y,-p.aio_rotation)
        add('WhoopAIOConnectors',g.prism(board_rect(p,fx*.55-w*.09,fy*.55-l*.055,w*.18,l*.11),z,h*.8))
    else:
        board=env['WhoopAIO']
        if m.unused_aio_posts(p):
            holes=[g.cylinder(x,y,p.post_h-.05,p.post_hole/2,p.aio_h+.1) for x,y in m.aio_posts(p).values()]
            if holes:board=board.cut(P.makeCompound(holes))
        add('WhoopAIO',board)
    select('WhoopBattery','WhoopBattery',p.detail_battery)
    if p.battery_enabled:
        if p.detail_battery:
            for role,shape in battery_parts(p,drop):add(role,shape)
        else:add('WhoopBattery',env['WhoopBattery'])
    select('WhoopCamera','WhoopCamera',p.detail_camera)
    if p.canopy_style!='None':
        from . import canopy as c
        if p.detail_camera:
            for role,shapes in detailed_camera(p).items():
                for shape in shapes:add(role,shape)
        else:
            for shape in c.camera_parts(p):add('WhoopCamera',shape)
    select('WhoopAntenna','WhoopAntenna',p.detail_antenna)
    for role,shape in antenna_parts(p,canopy_shape):add(role,shape)
    if p.detail_fasteners:
        select('WhoopCameraScrews','WhoopFasteners')
        if m.camera_side_fastening(p):
            from .canopy_structure import dims, side_bore, side_axis
            a,b,w,t=dims(p);d=p.camera_side_hole
            engagement=min(.8,d*.4,p.camera_w*.12)
            # Keep the original canopy bearing plane and driver bore intact.
            # A taller socket head is visible and accessible within the existing
            # counterbore, without changing any printable canopy geometry.
            bearing=a+t;r=min(d*.95,d/2+max(.65,w*.65),d/2+max(1.1,w*.65)-.12)
            h=d*.9;cx,y,z=side_axis(p);V,P=g._api()
            for sign in (-1,1):
                start=p.camera_w/2-engagement
                shaft=side_bore(p,sign,d*.42,start,bearing-start+.02)
                blank=side_bore(p,sign,r,bearing,h)
                depth=h*.48;tip=cx+sign*(bearing+h);xx=tip-sign*depth
                socket_r=r*.55
                pts=[V(xx,y+socket_r*math.cos(i*math.tau/6),z+socket_r*math.sin(i*math.tau/6)) for i in range(6)]
                socket=P.Face(P.makePolygon(pts+[pts[0]])).extrude(V(sign*(depth+.02),0,0))
                add('WhoopFasteners',g.fuse([shaft,blank.cut(socket)]))
        def head(x,y,z,r,h,up=True):
            # Shallow recessed cross drive; keep visible seating face flat.
            blank=g.cylinder(x,y,z,r,h);depth=h*.45;zz=z+h-depth if up else z-.01
            cuts=[g.box(x-r*.55,y-r*.12,zz,r*1.1,r*.24,depth+.02),g.box(x-r*.12,y-r*.55,zz,r*.24,r*1.1,depth+.02)]
            add('WhoopFasteners',blank.cut(g.fuse(cuts)))
        for name,(x,y) in m.motors(p).items():
            select("WhoopMotorScrews"+name,"WhoopFasteners")
            for dx,dy in m.holes(p,name):
                xx,yy=x+dx,y+dy;z=seat-p.motor_pad_h;hh=min(.6,p.motor_hole*.32)
                rr=min(p.motor_head_d/2*.93,p.motor_hole*.83) if p.motor_screw_protection else p.motor_hole*.83
                head(xx,yy,z-hh,rr,hh,False)
                engagement=min(.45,m.motor_reference_dimensions(p)[1]*.8) if p.detail_motors else min(.45,height*.16)
                cyl('WhoopFasteners',xx,yy,z,p.motor_hole*.44,p.motor_pad_h+engagement)
        select('WhoopAIOFasteners','WhoopFasteners')
        for key,(x,y) in (m.top_fastener_posts(p) if m.top_fastening(p) else m.shared_fastener_posts(p)).items():
            z=m.battery_fastener_bottom(p,key,drop)
            end=p.post_h+p.aio_h if key in m.aio_posts(p) else p.post_h
            if key in m.canopy_mount_posts(p):
                from . import canopy as c
                end=c.seat(p)+p.canopy_tab_h
            rr=p.post_hole*.43;hh=min(.65,p.post_hole*.35)
            if m.top_fastening(p):
                # Nominal outer thread envelope; intentional engagement in the pilot.
                start=p.post_h-p.post_top_depth
                cyl('WhoopFasteners',x,y,start,p.post_hole*.43,end-start)
                head(x,y,end,p.post_hole*.86,hh,True)
                continue
            nut_h=m.aio_nut_height(p);nut_r=m.aio_nut_radius(p)
            cyl('WhoopFasteners',x,y,z,rr,end-z+nut_h+p.aio_thread_extra)
            head(x,y,z-hh,p.post_hole*.86,hh,False)
            hexagon=[(x+nut_r*math.cos(i*math.tau/6),y+nut_r*math.sin(i*math.tau/6)) for i in range(6)]
            nut=g.prism(hexagon,end,nut_h).cut(g.cylinder(x,y,end-.02,rr,nut_h+.04));add('WhoopFastenerNuts',nut)
        if m.separate_holder_screws(p):
            select('WhoopHolderScrews','WhoopFasteners')
            for x,y in m.battery_mounts(p).values():
                z=-p.battery_tab_h-drop;hh=min(.65,p.post_hole*.35)
                head(x,y,z-hh,p.post_hole*.86,hh,False)
                cyl('WhoopFasteners',x,y,z,p.post_hole*.43,p.post_bottom_depth-z)
    if by_component:
        return {role:DisplayPart(P.makeCompound([shape for shape,_ in items]),
                                 tuple(colour for shape,colour in items for _ in shape.Faces),
                                 *metadata[role])
                for role,items in parts.items()}
    return {role:P.makeCompound(shapes) for role,shapes in groups.items()}
