"""Exact FreeCAD solids for a printed unibody. No modular geometry imports."""
import math
from dataclasses import replace, dataclass
from . import parameters as model


def _api():
    import FreeCAD as App
    import Part
    return App.Vector,Part


def prism(points,z,height):
    V,P=_api();vs=[V(x,y,z) for x,y in points];vs.append(vs[0]);return P.Face(P.makePolygon(vs)).extrude(V(0,0,height))


def cylinder(x,y,z,r,h):
    V,P=_api();return P.makeCylinder(r,h,V(x,y,z))


def box(x,y,z,w,l,h):
    V,P=_api();return P.makeBox(w,l,h,V(x,y,z))


def fuse(shapes):
    if not shapes:raise ValueError('No printable geometry.')
    out=shapes[0].multiFuse(shapes[1:]) if len(shapes)>1 else shapes[0]
    return refined(out)


def refined(shape):
    """Keep valid input if Open Cascade's refinement creates bad topology."""
    try:
        clean=shape.removeSplitter()
        if clean.isValid():return clean
        if shape.isValid():return shape
        return clean
    except Exception:
        if shape.isValid():return shape
        raise


def guard_profile(p):
    return model.guard_profile(p)


def guard(p,x,y):
    V,P=_api();profile=guard_profile(p)
    points=[V(x+r,y,z) for z,_,r in profile]+[V(x+r,y,z) for z,r,_ in reversed(profile)]
    points.append(points[0]);return P.Face(P.makePolygon(points)).revolve(V(x,y,0),V(0,0,1),360)


def relieve_guard(p,shape):
    """Only remove the external upper wall, with a conservative thickness bound."""
    if not p.aio_guard_relief or not model.guard_aio_clearances(p,.2):return shape
    if not model.guard_relief_possible(p):
        raise ValueError('Local AIO guard relief would leave less than two extrusion widths or 0.8 mm of radial wall. Adjust board or guard dimensions, or disable relief.')
    z=max(model.guard_bottom(p),p.post_h-.2)
    cutter=prism(model.board_corners(p,.2),z,model.guard_bottom(p)+p.guard_height-z+.2)
    if _clash(shape,cutter)<=1e-7:return shape
    result=refined(shape.cut(cutter))
    if not _valid_solid(result):raise ValueError('AIO guard relief did not preserve a valid connected guard.')
    return result


def _valid_solid(shape):
    return not shape.isNull() and shape.isValid() and len(shape.Solids)==1 and shape.Volume>0


def _clash(a,b):
    # Strictly separated bounding boxes cannot have a positive intersection
    # volume. Keep near-contact cases on the original exact Boolean path.
    try:
        aa,bb=a.BoundBox,b.BoundBox
        if any(getattr(aa,axis+'Max')+1e-5<getattr(bb,axis+'Min') or
               getattr(bb,axis+'Max')+1e-5<getattr(aa,axis+'Min') for axis in 'XYZ'):
            return 0.
    except (AttributeError,RuntimeError,ValueError):
        pass
    common=a.common(b)
    return 0. if common.isNull() else common.Volume


def _battery_holder(p, drop=0., body=None, integrated=False):
    """Build bands as single U-section extrusions, then join the web.

    The mounting axes are always the AIO axes. If the web needs to sit
    lower, collars span the difference, not new holes in the frame.
    """
    V,P=_api()
    a=p.battery_w/2+p.battery_clearance;t=p.battery_wall;b=p.battery_band
    flange=-drop;floor=model.battery_top(p)-drop-p.battery_h-p.battery_clearance-t
    # Positive-volume joins between bands, webs and mounting collars.
    pieces=[]
    for cy in model.battery_stations(p):
        y=cy-b/2
        profile=[(-a-t,flange),(-a-t,floor),(a+t,floor),(a+t,flange),
                 (a,flange),(a,floor+t),(-a,floor+t),(-a,flange)]
        vs=[V(x,y,z) for x,z in profile];vs.append(vs[0])
        pieces.append(P.Face(P.makePolygon(vs)).extrude(V(0,b,0)))
    # Web ends stop at the retaining bands and existing AIO tabs.
    for aa,bb,width in model.battery_web(p):
        pieces.append(prism(model.beam_polygon(aa,bb,width,width),flange-p.battery_tab_h,p.battery_tab_h))
    for x,y in model.battery_mounts(p).values():
        # Full flange pad, narrower collar aligned to the existing post.
        pieces.append(cylinder(x,y,flange-p.battery_tab_h,p.battery_mount_width/2,p.battery_tab_h))
        collar_r=min(p.battery_mount_width,p.post_d)/2
        top=.18 if integrated else 0.
        if top>flange:
            collar=cylinder(x,y,flange-p.battery_tab_h/2,collar_r,top-flange+p.battery_tab_h/2)
            if body is not None and not integrated:
                # Relieve only the mounting collar where a non-planar link
                # extends below the seat; do not modify the frame or axes.
                if _clash(collar,body)>1e-5:collar=refined(collar.cut(body))
            pieces.append(collar)
    shape=fuse(pieces)
    # Bore each holder before integration. Coincident face-only unions
    # and long motor cutters across unrelated holder geometry are avoided.
    cuts=[cylinder(x,y,floor-.2,p.post_hole/2,-floor+.5) for x,y in model.battery_mounts(p).values()]
    shape=refined(shape.cut(fuse(cuts)))
    if not _valid_solid(shape):raise ValueError('Battery holder geometry is invalid or disconnected. Check band spacing, wall thickness and AIO mounting tab diameter.')
    return shape


@dataclass
class Assembly:
    body: object
    holders: dict
    refs: dict
    battery_drop: float=0.


def _holder_drop(p,body,holder):
    """Only lower the holder if the nominal holder or battery intersects.
    Use the actual frame underside within the combined holder/battery XY
    footprint, rather than the lowest motor anywhere on the frame.
    """
    battery=_battery_reference(p)
    if (p.battery_mount=='Integrated' or _clash(body,holder)<=1e-5) and _clash(body,battery)<=1e-5:return 0.
    # Project actual holder members, not a rectangle around all four tabs.
    # This avoids unnecessarily dropping the holder due to a distant motor pad.
    f=body.BoundBox;z=f.ZMin-.1;height=max(.2,.1-z)
    a=p.battery_w/2+p.battery_clearance+p.battery_wall
    probes=[box(-p.battery_w/2-.05,p.battery_y-p.battery_l/2-.05,z,p.battery_w+.1,p.battery_l+.1,height)]
    for cy in model.battery_stations(p):
        probes.append(box(-a-.05,cy-p.battery_band/2-.05,z,2*a+.1,p.battery_band+.1,height))
    for aa,bb,width in model.battery_web(p):
        probes.append(prism(model.beam_polygon(aa,bb,width+.1,width+.1),z,height))
    for x,y in model.battery_mounts(p).values():
        probes.append(cylinder(x,y,z,p.battery_mount_width/2+.05,height))
    # Integrated holder material is allowed to merge with the frame. Only
    # actual battery clearance can force it down; ignore flange overlap.
    if p.battery_mount=='Integrated':
        probes=probes[:1]
        # Battery top is already below the central datum; measure the
        # required drop from that top, not from Z=0.
        occupied=body.common(probes[0])
        lowest=occupied.BoundBox.ZMin if not occupied.isNull() and occupied.Volume>1e-5 else f.ZMin
        return max(.0,math.ceil((model.battery_top(p)-lowest+.2)*100-1e-8)/100)
    occupied=body.common(fuse(probes))
    lowest=occupied.BoundBox.ZMin if not occupied.isNull() and occupied.Volume>1e-5 else f.ZMin
    return max(.2,math.ceil((-lowest+.2)*100-1e-8)/100)


def battery_parts(p):
    # Compatibility helper for nominal / legacy callers. Production uses
    # build_assembly so the validated holder and references are reused.
    if not p.battery_enabled or p.battery_mount=='Integrated':return {}
    return {k:v for k,v in build_assembly(p).holders.items() if k.startswith("WhoopBatteryHolder")}

def print_orientation(shape):
    # Flat mounting face on the bed; the short bottom spans bridge the U bands.
    V,_=_api();out=shape.copy();out.rotate(V(0,0,0),V(1,0,0),180)
    bb=out.BoundBox;out.translate(V(-bb.XMin,-bb.YMin,-bb.ZMin));return out


def _smooth_edge(points):
    V,P=_api()
    # Interpolate the actual profile stations as a continuous curve.
    if len(points)==2:return P.makeLine(*points)
    curve=P.BSplineCurve()
    curve.interpolate(points)
    return curve.toShape()


def _smooth_face(left,right,flat_landing=False):
    V,P=_api()
    if flat_landing:
        # The spline starts inside the motor pad and the separate planar
        # landing is buried in it. Never interpolate a long flat section
        # together with the curved section (which can introduce ripples).
        edges=[P.makeLine(left[0],left[1]),_smooth_edge(left[1:]),
               P.makeLine(left[-1],right[-1]),_smooth_edge(right[:0:-1]),
               P.makeLine(right[1],right[0]),P.makeLine(right[0],left[0])]
    else:
        edges=[_smooth_edge(left),P.makeLine(left[-1],right[-1]),
               _smooth_edge(right[::-1]),P.makeLine(right[0],left[0])]
    return P.Face(P.Wire(edges))


def _straight_smooth_beam(p,beam,sections,uniform=False):
    """Two orthogonal smooth profiles, rather than a many-section solid loft.

    This is exact CAD curvature (extruded spline faces). The width envelope
    clips the radial side extrusion and preserves adjustable taper. The rim
    and motor seating checks still run on the resulting solid.
    """
    V,P=_api();a,b=beam[:2];length=math.dist(a,b)
    ux,uy=(b[0]-a[0])/length,(b[1]-a[1])/length
    nx,ny=-uy,ux
    def radial(pt):return (pt[0]-a[0])*ux+(pt[1]-a[1])*uy
    def center(f,i,j):return tuple((f[i][k]+f[j][k])/2 for k in range(3))
    low=[center(f,0,1) for f in sections];high=[center(f,2,3) for f in sections]
    widths=[math.dist(f[0],f[1]) for f in sections]
    constant_width=max(widths)-min(widths)<1e-8
    span=widths[0]/2 if constant_width else max(widths)+.2
    def vec(x,y,z):return V(a[0]+x*ux+y*nx,a[1]+x*uy+y*ny,z)
    side=_smooth_face([vec(radial(q),-span,q[2]) for q in low],
                      [vec(radial(q),-span,q[2]) for q in high],flat_landing=uniform).extrude(V(2*span*nx,2*span*ny,0))
    if constant_width:return refined(side)
    xs=[(radial(l)+radial(h))/2 for l,h in zip(low,high)]
    z=min(q[2] for q in low+high)-2
    dz=max(q[2] for q in low+high)-z+2
    # The plan clip extends beyond both caps; the radial face determines
    # their position. Preserve the final rim width across the rotated cap.
    samples=[(min(radial(q) for q in low+high)-.5,widths[0])]+list(zip(xs,widths))+[(max(radial(q) for q in low+high)+.5,widths[-1])]
    plan=_smooth_face([vec(x,w/2,z) for x,w in samples],
                      [vec(x,-w/2,z) for x,w in samples]).extrude(V(0,0,dz))
    return refined(side.common(plan))


def _fit_uniform_rim(p,beam,shape):
    """Trim only the concealed penetration above the lower rim plane.

    Never taper, narrow or cut away a strip of the exposed support. Where a
    full-size support is thicker than the ring, the portion below the ring
    retains its selected section and the excess inside the guard is removed.
    """
    bb=shape.BoundBox;lo=model.guard_bottom(p)
    if bb.ZMax<=lo+1e-8:return shape
    upper=box(bb.XMin-.1,bb.YMin-.1,lo,bb.XLength+.2,bb.YLength+.2,bb.ZMax-lo+.1)
    ring=guard(p,*beam[0])
    excess=upper.cut(ring)
    if _clash(shape,excess)<=1e-7:return shape
    result=refined(shape.cut(excess))
    if not _valid_solid(result):raise ValueError('Uniform support could not join the lower guard rim. Check support and rim dimensions.')
    return result


def raised_beam(p,beam,z1,z2,h2,rib=False):
    V,P=_api();wires=[]
    uniform=model.uniform_recessed_spoke(p,beam,z1,z2,h2)
    profiles=model.underside_profiles(p,beam,z1,z2,h2,rib)
    if not profiles:
        stations=list(model.beam_sections(p,beam,z1,z2,h2))
        # Horizontal links: smooth the plan outline directly, with no
        # expensive 3D spline loft. Straight links keep their simple prism.
        if not any(model.underside_ends(p,beam,z1,z2,h2)) and all(abs(st[4]-z1)<1e-8 and abs(st[5]-h2)<1e-8 for st in stations):
            pts=[];other=[]
            for x,y,ox,oy,z,h,w in stations:
                if rib:w=min(w,p.rib_width)
                pts.append((x+ox*w/2,y+oy*w/2));other.append((x-ox*w/2,y-oy*w/2))
            z=z1+(h2-.05 if rib else 0);height=p.rib_h+.05 if rib else h2
            if p.structure_profile=='Curved' and p.smooth_struts and abs(beam[4])>.001:
                return _smooth_face([V(x,y,z) for x,y in pts],[V(x,y,z) for x,y in other]).extrude(V(0,0,height))
            return prism(pts+other[::-1],z,height)
        profiles=[]
        for st in stations:
            x,y,ox,oy,z,h,w=st
            if rib:
                w=min(w,p.rib_width);z=z+h-.05;h=model.rib_extra_height(p,beam,z1,z2,h2,st)+.05
            profiles.append(((x+ox*w/2,y+oy*w/2,z),(x-ox*w/2,y-oy*w/2,z),
                             (x-ox*w/2,y-oy*w/2,z+h),(x+ox*w/2,y+oy*w/2,z+h)))
    if p.structure_profile=='Curved' and p.smooth_struts and abs(beam[4])<1e-8:
        result=_straight_smooth_beam(p,beam,profiles,uniform=uniform)
        if not _valid_solid(result):raise ValueError('Smooth strut could not form a valid solid. Check support dimensions or disable Smooth curved strut surfaces in Layout.')
        return _fit_uniform_rim(p,beam,result) if uniform else result
    for face in profiles:
        points=[V(*pt) for pt in face];wires.append(P.makePolygon(points+[points[0]]))
    result=P.makeLoft(wires,True,True)
    return _fit_uniform_rim(p,beam,result) if uniform else result


class AIOClearanceError(ValueError):
    """An exact clash, with an optional verified-parameter seat suggestion."""
    def __init__(self, volume, height, reason, parts, relief=False):
        self.volume=volume
        self.height=height
        self.relief=relief
        detail=f'Printable frame intersects AIO envelope ({volume:.3f} mm³).'
        if parts:detail+=' Interference: '+', '.join(parts)+'.'
        if relief:detail+=' Local outer guard clearance relief is available without raising the AIO.'
        if height is not None:
            detail+=f' Alternatively, raise the AIO mounting post height to {height:.2f} mm, or adjust the guard / structure.'
        elif reason:detail+=' '+reason
        super().__init__(detail)


def aio_clearance_error(p,body,overlap):
    """Only called on a real solid clash. Find the topmost material under
    the actual rotated board footprint; never change motor/guard dimensions.
    The suggested height is explicit and must pass a fresh exact build.
    """
    top=body.BoundBox.ZMax
    probe=prism(model.board_corners(p),p.post_h,max(.1,top-p.post_h+.1))
    occupied=body.common(probe)
    highest=occupied.BoundBox.ZMax if not occupied.isNull() and occupied.Volume>1e-5 else overlap.BoundBox.ZMax
    height=math.ceil((highest+.20)*100-1e-8)/100
    parts=[]
    aio=references(p)['WhoopAIO']
    for name,(x,y) in model.motors(p).items():
        if relieve_guard(p,guard(p,x,y)).common(aio).Volume>1e-5:parts.append(name+' guard')
    relief=bool(parts) and not p.aio_guard_relief and model.guard_relief_possible(p)
    if not parts:parts.append('structural links / motor supports')
    candidate=replace(p,post_h=height)
    errors,_=model.validate(candidate)
    if height>30 or height<=p.post_h or errors:
        reason='Adjust guard height / lift, board placement or structural links manually.'
        if errors:reason+=' Raising the AIO would cause: '+errors[0]
        return AIOClearanceError(overlap.Volume,None,reason,parts,relief)
    return AIOClearanceError(overlap.Volume,height,'',parts,relief)


def infill_parts(p):
    """Create selected local web panels; keep the propeller throats and
    component envelopes clear without altering any existing structure."""
    out=[];z=p.fill_z;h=p.fill_h
    for label,pts in model.infill_polygons(p):
        if len(pts)<3:raise ValueError(f'{label} reinforcement panel has no area.')
        panel=prism(pts,z,h)
        # Use the largest inner radius across the panel height, including flare.
        radii=[model.inner_radius(p)]
        radii.extend(ri for zz,ri,_ in model.guard_profile(p) if z<=zz<=z+h)
        for zz in (z,z+h):
            if model.guard_bottom(p)<=zz<=model.guard_bottom(p)+p.guard_height:
                radii.append(model.guard_radii_at(p,zz)[0])
        r=max(radii)+.015
        for x,y in model.motors(p).values():
            panel=panel.cut(cylinder(x,y,z-.1,r,h+.2))
        # Respect the nominal battery and the board. Only new material is cut.
        for role,ref in references(p).items():
            if role!='WhoopPropellers' and _clash(panel,ref)>1e-7:panel=panel.cut(ref)
        panel=refined(panel)
        if not _valid_solid(panel):raise ValueError(f'{label} reinforcement panel is empty or disconnected at the selected Z. Adjust panel height or placement.')
        out.append((label,panel))
    return out


def _build_frame_assembly(p):
    errors,_=model.validate(p)
    if errors:raise ValueError('\n'.join(errors))
    ms=model.motors(p);ps=model.posts(p)
    pieces=[relieve_guard(p,guard(p,x,y)) for x,y in ms.values()]
    # Keep struts out of the flat motor seating face and screw-head face.
    # The pads themselves and optional tabs/feet are added after trimming.
    base=model.pad_bottom(p);seat=base+p.motor_pad_h
    pad_clearances=[]
    zlo=min(base,model.guard_bottom(p),0.)-max(p.rib_h,p.motor_pad_h,1.)-1.
    zhi=max(p.prop_z,p.post_h,seat,model.guard_bottom(p)+p.guard_height)+p.rib_h+2.
    for x,y in ms.values():
        pad_clearances.extend((cylinder(x,y,seat,p.motor_pad_d/2,zhi-seat),
                               cylinder(x,y,zlo,p.motor_pad_d/2,base-zlo)))
    def add_strut(shape):
        bb=shape.BoundBox
        for cutter in pad_clearances:
            cb=cutter.BoundBox
            if (bb.XMax<=cb.XMin+1e-7 or bb.XMin>=cb.XMax-1e-7 or
                bb.YMax<=cb.YMin+1e-7 or bb.YMin>=cb.YMax-1e-7 or
                bb.ZMax<=cb.ZMin+1e-7 or bb.ZMin>=cb.ZMax-1e-7):continue
            if _clash(shape,cutter)>1e-7:shape=refined(shape.cut(cutter))
        if not shape.isNull() and shape.Volume>1e-8:pieces.append(shape)
    for beam,z1,z2,h2 in model.beam_specs(p):
        a,b,w1,w2,bend,h,rib=beam
        if p.structure_profile=='Flat':
            add_strut(prism(model.beam_polygon(a,b,w1,w2,bend),0,h))
            if rib and p.rib_width>0 and p.rib_h>0:
                add_strut(prism(model.beam_polygon(a,b,min(w1,p.rib_width),min(w2,p.rib_width),bend),h-.05,p.rib_h+.05))
        else:
            add_strut(raised_beam(p,beam,z1,z2,h2))
            if rib and p.rib_width>0 and p.rib_h>0:add_strut(raised_beam(p,beam,z1,z2,h2,True))
    for name,(x,y) in ms.items():
        if p.motor_pad_shape=='Round':pieces.append(cylinder(x,y,base,p.motor_pad_d/2,p.motor_pad_h))
        else:pieces.append(prism([(x+u,y+v) for u,v in model.pad_outline(p,name)],base,p.motor_pad_h))
    pieces += [cylinder(x,y,0,p.post_d/2,p.post_h) for x,y in ps.values()]
    # Optional alignment tabs extend above the platform, and protective feet
    # surround screw heads below it. Neither changes the AIO mounting axes.
    base=model.pad_bottom(p)
    for motor,(x,y) in ms.items():
        if p.motor_tabs:
            for pts in model.motor_tab_polygons(p,motor):pieces.append(prism(pts,base+p.motor_pad_h-.05,p.motor_tab_h+.05))
        if p.motor_screw_protection:
            for dx,dy in model.holes(p,motor):
                radius=p.motor_head_d/2
                foot=cylinder(x+dx,y+dy,base-p.motor_foot_h,radius+p.motor_foot_wall,p.motor_foot_h+.08)
                foot=foot.cut(cylinder(x+dx,y+dy,base-p.motor_foot_h-.1,radius,p.motor_foot_h+.2))
                pieces.append(foot)
    cuts=[]
    body=fuse(pieces)
    for label,panel in infill_parts(p):
        if _clash(body,panel)<=1e-7:raise ValueError(f'{label} reinforcement panel does not overlap the structure. Adjust panel Z or add connecting braces.')
        candidate=fuse([body,panel])
        if not _valid_solid(candidate):raise ValueError(f'{label} reinforcement panel cannot form one valid frame solid.')
        body=candidate
    top=max(p.prop_z,p.post_h,p.motor_pad_h,p.bridge_h+p.rib_h,p.support_h+p.rib_h)+2
    bottom=min(-.1,base-.1,model.guard_bottom(p)-.1)
    if p.motor_screw_protection:bottom=min(bottom,base-p.motor_foot_h-.1)
    for motor,(x,y) in ms.items():
        if p.motor_bore>0:cuts.append(cylinder(x,y,bottom,p.motor_bore/2,top-bottom-.1))
        for dx,dy in model.holes(p,motor):cuts.append(cylinder(x+dx,y+dy,bottom,p.motor_hole/2,top-bottom-.1))
        if p.motor_screw_protection:
            for dx,dy in model.holes(p,motor):
                cuts.append(cylinder(x+dx,y+dy,base-p.motor_foot_h-.1,p.motor_head_d/2,p.motor_foot_h+.1))
    if any(getattr(p,k) for k,_ in model.INFILL_FIELDS):
        bottom=min(bottom,p.fill_z-.1)
    aio_bottom=bottom
    for x,y in ps.values():cuts.append(cylinder(x,y,aio_bottom,p.post_hole/2,max(p.post_h,p.fill_z+p.fill_h if any(getattr(p,k) for k,_ in model.INFILL_FIELDS) else p.post_h)-aio_bottom+.1))
    if cuts:body=refined(body.cut(fuse(cuts)))
    if not _valid_solid(body):
        detail='invalid topology' if len(body.Solids)==1 else f'{len(body.Solids)} disconnected solids'
        raise ValueError(f'Main frame (without battery holder) has {detail}. Check structural links and guard flares.')
    # Validate the unmodified main frame independently of battery mounting.
    refs=references(p)
    for role,ref in refs.items():
        if role=='WhoopBattery':continue
        overlap=body.common(ref)
        if not overlap.isNull() and overlap.Volume>1e-5:
            if role=='WhoopAIO':raise aio_clearance_error(p,body,overlap)
            raise ValueError(f'Printable frame intersects propeller clearance discs ({overlap.Volume:.3f} mm³). Adjust mounting or structural geometry.')
    if not p.battery_enabled:return Assembly(body,{},refs)
    integrated=p.battery_mount=='Integrated'
    nominal=_battery_holder(p,integrated=integrated)
    # Detachable version: attempt a local relief at the real frame surface
    # rather than translating the entire holder for a flange intersection.
    if not integrated and _clash(body,nominal)>1e-5 and _clash(body,refs['WhoopBattery'])<=1e-5:
        relieved=refined(nominal.cut(body))
        if _valid_solid(relieved):
            # Preserve the complete lower fastening face and a continuous
            # load-bearing annulus. Allow upper-face relief to mate to a
            # curved frame locally, rather than lowering the whole holder.
            protected_height=min(p.battery_tab_h,max(.4,p.battery_tab_h*.5))
            seats=[cylinder(x,y,-p.battery_tab_h,p.battery_mount_width/2,protected_height)
                   for x,y in ps.values()]
            seat_loss=sum(_clash(body,seat) for seat in seats)
            if seat_loss<=1e-5:nominal=relieved
    drop=_holder_drop(p,body,nominal)
    if drop:refs['WhoopBattery']=_battery_reference(p,drop)
    holder=_battery_holder(p,drop,body,integrated) if drop else nominal
    # Keep every clearance check active, with the exact interfering part.
    for role,ref in refs.items():
        overlap=_clash(holder,ref)
        if overlap>1e-5:
            raise ValueError(f'Battery holder intersects {role.removeprefix("Whoop")} envelope ({overlap:.3f} mm³). Check battery position, band spacing and shared AIO mounts.')
    if _clash(body,refs['WhoopBattery'])>1e-5:
        raise ValueError('Battery intersects the main frame even after underside clearance adjustment.')
    if integrated:
        combined=fuse([body,holder])
        if not _valid_solid(combined):
            # Refine after the two independently valid parts have been
            # fused. Never return an invalid or disconnected result.
            raise ValueError('Integrated battery holder cannot form one valid solid with the main frame. Check shared mounting tab / post overlap; the main frame and holder are valid separately.')
        for role,ref in refs.items():
            overlap=_clash(combined,ref)
            if overlap>1e-5:raise ValueError(f'Integrated frame intersects {role.removeprefix("Whoop")} envelope ({overlap:.3f} mm³).')
        return Assembly(combined,{},refs,drop)
    overlap=_clash(body,holder)
    if overlap>1e-5:raise ValueError(f'Screw-on holder intersects main frame ({overlap:.3f} mm³) after underside clearance adjustment. Check AIO mounting post / tab dimensions.')
    return Assembly(body,{'WhoopBatteryHolder':holder},refs,drop)


class FrameCache:
    """One validated frame per editor; never stores canopy or camera solids."""
    def __init__(self):
        self.key=None
        self.frame=None

    def get(self,p):
        key=model.frame_signature(p)
        if self.frame is None or key!=self.key:
            frame=_build_frame_assembly(p)
            self.frame=frame;self.key=key
        else:
            errors,_=model.validate(p)
            if errors:raise ValueError('\n'.join(errors))
        frame=self.frame
        # Canopy assembly mutates these dictionaries, not the CAD shapes.
        return Assembly(frame.body,dict(frame.holders),dict(frame.refs),frame.battery_drop)


def build_assembly(p,frame_cache=None):
    with model.evaluation_scope(p):
        return _build_assembly(p,frame_cache)


def _build_assembly(p,frame_cache):
    assembly=_build_frame_assembly(p) if frame_cache is None else frame_cache.get(p)
    if p.canopy_style!='None':
        from . import canopy as c
        canopy=c.build(p)
        camera=c.camera_envelope(p)
        for role,shape in {'frame':assembly.body,**assembly.holders,**assembly.refs}.items():
            if _clash(canopy,shape)>1e-5:raise ValueError(f'Canopy intersects {role}. Adjust canopy / camera height and placement.')
            if _clash(camera,shape)>1e-5:raise ValueError(f'Camera intersects {role}. Adjust camera position or tilt.')
        assembly.holders['WhoopCanopy']=canopy
        assembly.refs['WhoopCamera']=camera
    return assembly


def build(p):
    return build_assembly(p).body

def _battery_reference(p,drop=0.):
    return box(-p.battery_w/2,p.battery_y-p.battery_l/2,model.battery_top(p)-drop-p.battery_h,p.battery_w,p.battery_l,p.battery_h)


def references(p,drop=0.):
    V,P=_api();ms=model.motors(p)
    props=P.makeCompound([cylinder(x,y,p.prop_z-.1,p.prop/2,.2) for x,y in ms.values()])
    aio=prism(model.board_corners(p),p.post_h,p.aio_h)
    result={'WhoopPropellers':props,'WhoopAIO':aio}
    if p.battery_enabled:
        result['WhoopBattery']=_battery_reference(p,drop)
    return result
