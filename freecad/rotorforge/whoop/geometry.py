"""Exact FreeCAD solids for a printed unibody. No modular geometry imports."""
import math
from contextvars import ContextVar
from collections import OrderedDict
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


_shape_checks=ContextVar('whoop_shape_checks',default=None)


def _cached_check(shape,kind,fn):
    """Reuse a property of the identical, unchanged BRep during a single build.

    Boolean results are new shapes. Hold the original object to prevent id
    reuse; cap the cache to avoid retaining a large construction history.
    """
    cache=_shape_checks.get()
    if cache is None:return fn(shape)
    key=(id(shape),kind)
    if key in cache:
        cache.move_to_end(key)
        return cache[key][1]
    value=fn(shape);cache[key]=(shape,value)
    if len(cache)>256:cache.popitem(last=False)
    return value


def _shape_valid(shape):return _cached_check(shape,'valid',lambda s:s.isValid())
def _shape_volume(shape):return _cached_check(shape,'volume',lambda s:s.Volume)
def _shape_bounds(shape):return _cached_check(shape,'bounds',lambda s:s.BoundBox)


def refined(shape):
    """Keep valid input if Open Cascade's refinement creates bad topology."""
    if shape.isNull():return shape
    try:
        clean=shape.removeSplitter()
        if _shape_valid(clean):return clean
        if _shape_valid(shape):return shape
        return clean
    except Exception:
        if _shape_valid(shape):return shape
        raise


def guard_profile(p):
    return model.guard_profile(p)


def guard(p,x,y):
    V,P=_api();profile=guard_profile(p)
    points=[V(x+r,y,z) for z,_,r in profile]+[V(x+r,y,z) for z,r,_ in reversed(profile)]
    points.append(points[0]);return P.Face(P.makePolygon(points)).revolve(V(x,y,0),V(0,0,1),360)


def relieve_guard(p,shape):
    """Only remove the external upper wall, with a conservative thickness bound."""
    if not p.aio_guard_relief or not model.guard_relief_clearances(p):return shape
    if not model.guard_relief_possible(p):
        raise ValueError('Local AIO guard relief would leave less than two extrusion widths or 0.8 mm of radial wall. Adjust board or guard dimensions, or disable relief.')
    z=max(model.guard_bottom(p),p.post_h-p.aio_guard_clearance_z)
    cutter=prism(model.board_corners(p,p.aio_guard_clearance_xy),z,model.guard_bottom(p)+p.guard_height-z+.2)
    if _clash(shape,cutter)<=1e-7:return shape
    result=refined(shape.cut(cutter))
    if not _valid_solid(result):raise ValueError('AIO guard relief did not preserve a valid connected guard.')
    return result


def _valid_solid(shape):
    return not shape.isNull() and _shape_valid(shape) and len(shape.Solids)==1 and _shape_volume(shape)>0


def _bounds_separated(a,b):
    # Strictly separated bounding boxes cannot have a positive intersection
    # volume. Keep near-contact cases on the original exact Boolean path.
    try:
        aa,bb=_shape_bounds(a),_shape_bounds(b)
        return any(getattr(aa,axis+'Max')+1e-5<getattr(bb,axis+'Min') or
                   getattr(bb,axis+'Max')+1e-5<getattr(aa,axis+'Min') for axis in 'XYZ')
    except (AttributeError,RuntimeError,ValueError):
        return False


def _clash(a,b):
    if _bounds_separated(a,b):return 0.
    common=a.common(b)
    return 0. if common.isNull() else _shape_volume(common)


def _battery_holder_cavity(p,drop=0.):
    """Full open channel bounded by the U-band inner faces and floor.

    Extend to both ends of the holder or battery fit space, whichever is
    longer. The opening is at the mounting flange, not the battery top;
    preserve the entire wall thickness and material below the inner floor.
    """
    a=p.battery_w/2+p.battery_clearance
    lo,hi=model.battery_stations(p)
    band=model.battery_band_width(p)
    y0=min(lo-band/2,p.battery_y-p.battery_l/2-p.battery_clearance)
    y1=max(hi+band/2,p.battery_y+p.battery_l/2+p.battery_clearance)
    floor=model.battery_floor(p)+model.battery_floor_thickness(p)-drop
    top=max(0.,model.battery_top(p)+p.battery_clearance) if p.battery_align_motor_pads else 0.
    return box(-a,y0,floor,2*a,y1-y0,top-drop-floor)


def _cut_strut_at_stop(shape,stop):
    if _clash(shape,stop)<=1e-8:return shape
    cut=shape.cut(stop)
    if cut.isNull() or _shape_volume(cut)<=1e-8:return None
    cut=refined(cut)
    if not _shape_valid(cut) or _clash(cut,stop)>1e-5:
        raise ValueError('Motor strut LiPo holder stop cut could not be constructed. Check individual strut dimensions.')
    return cut


def _trim_motor_group(shapes,cavity,p,beam):
    """Trim a spoke and all its optional ribs/blends using one stop.

    Keep the portion anchored at the motor pad. Discard distal islands
    even if they could later fuse to another frame member: they no longer
    serve as that motor's support. No change to uncut supports.
    """
    if not any(_clash(s,cavity)>1e-8 for s in shapes):return shapes
    cb=_shape_bounds(cavity)
    z0=min([cb.ZMin]+[_shape_bounds(s).ZMin-.1 for s in shapes])
    z1=max([cb.ZMax]+[_shape_bounds(s).ZMax+.1 for s in shapes])
    stop=box(cb.XMin,cb.YMin,z0,cb.XLength,cb.YLength,z1-z0)
    x,y=model.support_motor_center(p,beam)
    # The complete pad envelope identifies the inboard root independent of
    # the selected pad outline or root angle. Do not select by volume.
    root=cylinder(x,y,model.pad_bottom(p)-.01,p.motor_pad_d/2+.01,p.motor_pad_h+.02)
    parts=[]
    for s in shapes:
        c=_cut_strut_at_stop(s,stop)
        if c is None:continue
        parts.extend(c.Solids if len(c.Solids)>1 else [c])
    keep=[s for s in parts if _clash(s,root)>1e-7]
    pending=[s for s in parts if not any(s is k for k in keep)]
    # Ribs and blends that overlap a retained spoke are structural too.
    while pending and keep:
        joined=[s for s in pending if any(_clash(s,k)>1e-7 for k in keep)]
        if not joined:break
        keep.extend(joined);pending=[s for s in pending if not any(s is k for k in joined)]
    if not keep:
        raise ValueError('LiPo holder stop removes the motor-side strut root. Check strut angle or holder width.')
    return keep


def _integrated_union(body,holder):
    """Try exact union first, then a small kernel tolerance for coincident faces.

    Do not remove intersecting holder material or add a bridge to hide a
    disconnected design. Retain the raw result if refinement is defective.
    """
    for tolerance in (None,1e-6,1e-5):
        try:
            raw=body.multiFuse([holder]) if tolerance is None else body.multiFuse([holder],tolerance)
            if _valid_solid(raw):
                clean=refined(raw)
                return clean if _valid_solid(clean) else raw
            clean=refined(raw)
            if _valid_solid(clean):return clean
        except Exception:
            continue
    raise ValueError('Integrated battery holder cannot form one valid solid with the main frame. Check mounting tab/post overlap and individual strut intersections.')


def _ladder_ramp(root,outer,bands,approach,end,z0,z1,h1,width,normal):
    """One constant plan-width strip, without per-upright height changes.

    The last two sections are level at the requested duct landing height;
    their embedded material is subsequently clipped to the actual bore.
    """
    V,P=_api();nx,ny=normal
    l,r,_,_,height=bands[0]
    def wire(pts):return P.makePolygon(pts+[pts[0]])
    # The two rail sections retain the full original embedded footprint.
    wires=[wire([V(x,l,z0),V(x,r,z0),V(x,r,z0+height),V(x,l,z0+height)]) for x in (root,outer)]
    for cx,cy in (approach,end):
        wires.append(wire([V(cx+nx*width*u,cy+ny*width*u,z1+h1*v)
                           for u,v in ((-.5,0),(.5,0),(.5,1),(-.5,1))]))
    ramp=P.makeLoft(wires,True,True)
    if not _valid_solid(ramp):raise ValueError('Frame ladder transition cannot form a valid solid. Check anchor dimensions.')
    return ramp


def _ladder_bore_shields(p,floor):
    """Protect the actual duct bore AND the projected prop clearance below it.

    Unlike the motor-support shield this extends over the entire holder
    strut Z range. A long rising strut cannot leave a spur below the rim.
    Only battery supports are cut; motor pads, spokes and ducts are untouched.
    """
    V,P=_api();profile=guard_profile(p)
    margin=min(.16,p.wall*.30)
    lo,ri0,_=profile[0];hi,ri1,_=profile[-1]
    bottom=min(floor,lo)-.1
    top=max(hi,model.battery_top(p)+p.battery_clearance+p.battery_wall,floor+p.battery_wall+p.battery_frame_lip,model.ladder_root_z(p)+max(p.battery_suspended_rail_h,model.suspended_upper_thickness(p)) if model.suspended_battery_holder(p) else floor)+.1
    # Below the lower rim reserve the entire lower opening, rather than
    # allowing an exposed terminal tip to enter the projected prop space.
    rows=[(bottom,ri0+margin)]+[(z,ri+margin) for z,ri,_ in profile]+[(top,ri1+margin)]
    out=[]
    for x,y in model.motors(p).values():
        pts=[V(x,y,bottom)]+[V(x+r,y,z) for z,r in rows]+[V(x,y,top),V(x,y,bottom)]
        out.append(P.Face(P.makePolygon(pts)).revolve(V(x,y,0),V(0,0,1),360))
    return out


def _frame_ladder(p,drop=0.,body=None):
    """Independent lower rails, upper retaining bars and separate duct anchors."""
    a=p.battery_w/2+p.battery_clearance;t=p.battery_wall
    lo,hi=model.battery_stations(p);b=model.battery_band_width(p)
    floor=model.battery_floor(p)-drop
    roof=model.battery_top(p)-drop+p.battery_clearance
    floor_h=model.battery_floor_thickness(p)
    anchors=model.frame_ladder_anchors(p)
    corner_plans={}
    arch_clearance=None
    if model.suspended_battery_holder(p):
        # Each side is one continuous stepped strip; upper material exists
        # only at the two ends. Lower bars have a flat battery-contact face.
        rail_h=p.battery_suspended_rail_h
        V,P=_api()
        profile=model.suspended_step_profile(p,drop)
        parts=[]
        low=p.post_h-.04
        high=max(p.guard_height+model.guard_bottom(p),roof+max(rail_h,model.suspended_upper_thickness(p)),p.post_h+p.aio_h)+1.
        arch_clearance=prism(model.board_corners(p,.02),low,high-low)
        outer_ends={'L':{},'R':{}}
        for key,start,end,z,h,slot in anchors:
            if slot:continue
            original,embed=model.suspended_corner_sections(p,key,start,end,z,h,drop)
            rows,shelf_rows=model.suspended_corner_arch(p,key,original,drop)
            corner_plans[key]=(original,rows,embed)
            if shelf_rows:
                outer_ends[key[-1]][1 if key.startswith('F') else -1]=[(row[2][1],row[2][2]) for row in shelf_rows]
        def profile_face(segments,x):
            edges=[]
            for seg in segments:
                pts=[V(x,y,z) for y,z in seg]
                if len(pts)==4:
                    curve=P.BezierCurve()
                    curve.setPoles(pts)
                    edges.append(curve.toShape())
                elif len(pts)>4:
                    curve=P.BSplineCurve()
                    curve.interpolate(pts)
                    edges.append(curve.toShape())
                else:
                    edges.append(P.Arc(*pts).toShape() if len(pts)==3 else P.makeLine(*pts))
            return P.Face(P.Wire(edges))
        def extrude_profile(segments,x,width):
            return profile_face(segments,x).extrude(V(width,0,0))
        masks=[]
        for side,x in (('L',-a-t),('R',a)):
            ends=outer_ends[side]
            rail_profile=model.suspended_step_profile(p,drop,ends) if ends else profile
            original_rail=extrude_profile(profile,x,t)
            rail=extrude_profile(rail_profile,x,t) if ends else original_rail
            # Project both exact side-rail silhouettes onto a common
            # transverse plane for alignment and edge-only trimming.
            masks.append(profile_face(rail_profile,-a-t))
            if ends and _clash(rail,arch_clearance)>1e-7 and _clash(original_rail,arch_clearance)<=1e-7:
                rail=refined(rail.cut(arch_clearance))
            if not _valid_solid(rail):raise ValueError('Suspended ladder reinforced side rail is invalid.')
            parts.append(rail)
        # The lower rungs start in the bottom bend and share its exact
        # outside curve. No extra block, sharp lip or battery intrusion.
        parts.extend(extrude_profile(model.suspended_lower_bar_profile(p,y,w,drop),
                                     -a-t,2*(a+t))
                     for y,w in model.battery_retaining_bands(p))
        # Locate zero offset from the intersection of the actual
        # reinforced rail silhouette at the bar's battery-facing plane,
        # not from a guessed fraction of its radius or the stock height.
        xx=-a-t; span=2*(a+t)
        reaches={}
        if p.battery_frame_top_count:
            for f in (-1,1):
                line=P.makeLine(V(xx,p.battery_y,roof),V(xx,model.suspended_end_face(p,f)+f,roof))
                limits=[]
                for mask in masks:
                    sec=mask.common(line)
                    if sec.isNull() or not sec.Edges:
                        raise ValueError('Upper crossbar could not find a side rail at the battery-facing height.')
                    bb=sec.BoundBox
                    inner=bb.YMin if f>0 else bb.YMax
                    limits.append(f*(model.suspended_end_inner(p,f)-inner))
                reaches[f]=min(limits)
        top=roof+model.suspended_upper_thickness(p)
        def rect_face(y0,y1,z0,z1):
            pts=[(y0,z0),(y1,z0),(y1,z1),(y0,z1),(y0,z0)]
            return profile_face(list(zip(pts,pts[1:])),xx)
        for y,w in model.frame_ladder_top_bars(p,reaches):
            f=1 if y>p.battery_y else -1
            upper=model.suspended_end_inner(p,f)
            y0,y1=y-w/2,y+w/2
            stock=profile_face(model.suspended_upper_bar_profile(p,y,w,drop),xx)
            # Retain the full flat stock on the shelf. Only the portion
            # projecting inward into the descending rail is cut to its
            # exact envelope. This leaves the requested flat top where
            # supported and removes the protruding square inner corner.
            inward=f*(y-f*w/2-upper)<-1e-7
            if inward:
                # Build a planar cutting mask that is unlimited above the
                # flat shelf; the actual rail profile governs the bend.
                out_edge=model.suspended_end_face(p,f)+f
                shelf=rect_face(min(upper,out_edge),max(upper,out_edge),roof,top)
                for mask in masks:
                    allowed=mask.fuse(shelf)
                    stock=stock.common(allowed)
                if stock.isNull() or not stock.Faces or stock.Area<=1e-8:
                    raise ValueError('Upper crossbar has no remaining section after matching the descending rail.')
                stock=refined(stock)
            for face in stock.Faces:
                parts.append(face.extrude(V(span,0,0)))
    else:
        rail_h=t+p.battery_frame_lip
        parts=[box(x,lo-b/2,floor,t,hi-lo+b,rail_h) for x in (-a-t,a)]
        parts.extend(box(-a-t,y-w/2,floor,2*(a+t),w,t) for y,w in model.battery_retaining_bands(p))
        # Upper bars are above the full fit envelope, not in the battery channel.
        # Their short side uprights overlap the lower rails over their full width.
        for y,w in model.frame_ladder_top_bars(p):
            parts.append(box(-a-t,y-w/2,roof,2*(a+t),w,t))
            for x in (-a-t,a):
                parts.append(box(x,y-w/2,floor,t,w,roof+t-floor))
    # Each constant-width ramp extends directly into its duct wall.
    # Protect the inner surface, not the exterior: a positive-volume
    # overlap with the actual wall is necessary for the final union.
    cage=fuse(parts)
    parts=[cage]
    shields=_ladder_bore_shields(p,floor)
    guards={key:relieve_guard(p,guard(p,*xy)) for key,xy in model.motors(p).items()}
    for key,start,end,z,h,slot in anchors:
        if model.suspended_battery_holder(p) and slot==0:
            original,rows,embed=corner_plans[key]
            V,P=_api()
            def wire(row):
                pts=[V(*q) for q in row]
                return P.makePolygon(pts+[pts[0]])
            def smooth_sections(sections):
                try:
                    solid=P.makeLoft([wire(row) for row in sections],True,False)
                except Exception:
                    solid=None
                return solid if solid is not None and _valid_solid(solid) else _ordered_support_loft(sections)
            def corner_ramp(sections):
                wires=[wire(row) for row in sections]
                bend=smooth_sections(sections[1:-1])
                return fuse([P.makeLoft(wires[:2],True,True),bend,P.makeLoft(wires[-2:],True,True)])
            ramp=corner_ramp(rows)
            # If a raised arch approaches the AIO, remove only newly-added
            # material in its clearance volume. Preserve the original
            # root, bottom, terminal and any already-valid user setting.
            def clip_added(solid,base):
                if _clash(solid,arch_clearance)<=1e-7:return solid
                trimmed=refined(solid.cut(arch_clearance))
                # Each surviving reinforcing volume must have a positive
                # landing inside the original material.
                kept=[q for q in trimmed.Solids if _clash(q,base)>1e-7]
                return fuse([base]+kept)
            if _clash(ramp,arch_clearance)>1e-7:
                ramp=clip_added(ramp,corner_ramp(original))
            expected=embed*t*p.battery_suspended_rail_h
        else:
            root,outer,normal,bands=model.frame_ladder_transition(p,key,start,end,slot)
            root_z=model.ladder_root_z(p,slot)-drop
            approach,buried=model.frame_ladder_terminal(p,key,start,end,z,h,root_z,slot)
            width=model.frame_ladder_width(p,key,start,end,slot)
            ramp=_ladder_ramp(root,outer,bands,approach,buried,root_z,z,h,width,normal)
            area=sum((r-l)*height for l,r,_,_,height in bands)
            expected=abs(outer-root)*area
        ramp=_clip_to_guard_shields(ramp,shields,f'Frame ladder {key} direct transition')
        # The root is constructed entirely inside the rail/upright outline.
        # Verify the full cross-section, without trimming an already valid root.
        if _clash(ramp,cage)<expected*.98:
            raise ValueError(f'Frame ladder {key} transition loses its full rail landing. Adjust anchor width or rung spacing.')
        contact=ramp.common(guards[key])
        if contact.isNull() or _shape_volume(contact)<1e-6 or (body is not None and _clash(contact,body)<1e-6):
            raise ValueError(f'Frame ladder {key} transition does not meet the duct wall. Adjust duct angle, anchor width or rung spacing.')
        cb=_shape_bounds(contact)
        if abs(cb.ZMin-z)>.05 or abs(cb.ZMax-(z+h))>.05:
            raise ValueError(f'Frame ladder {key} cannot reach the requested duct landing height across its full thickness. Adjust attachment height, angle or rung spacing.')
        parts.append(ramp)
    for aa,bb,width in model.battery_web(p):
        flange=-drop;web_z=flange-p.battery_tab_h
        # Optional post links only; rise outside the battery side before
        # crossing toward the AIO axis above the battery envelope.
        parts.append(prism(model.beam_polygon(aa,bb,width,width),web_z,p.battery_tab_h))
        x,y=bb
        if model.suspended_battery_holder(p):
            # Optional AIO links join whichever level their rail station
            # occupies. Only these explicitly enabled links add a riser.
            sl,sr=model.suspended_step_bounds(p)
            y0,y1=model.suspended_end_face(p,-1),model.suspended_end_face(p,1)
            lower_step=model.suspended_end_inner(p,-1);upper_step=model.suspended_end_inner(p,1)
            rail_z=roof if y<=lower_step or y>=upper_step else floor
            lower=min(rail_z,web_z);upper=max(roof+rail_h,flange)
            end_width=min(t,y1-y0)
            parts.append(box(x-t/2,max(y0,min(y-end_width/2,y1-end_width)),lower,t,end_width,upper-lower))
        else:
            parts.append(box(x-t/2,y-t/2,floor,t,t,flange-floor))
    for x,y in model.battery_mounts(p).values():
        parts.append(cylinder(x,y,-drop-p.battery_tab_h,p.battery_mount_width/2,p.battery_tab_h))
        parts.append(cylinder(x,y,-drop-p.battery_tab_h/2,min(p.battery_mount_width,p.post_d)/2,drop+p.battery_tab_h/2+.18))
    result=fuse(parts)
    # Maintain battery clearance even where a wide inclined rail would
    # otherwise enter the wrapper space, without changing its floor.
    cavity=box(-a,p.battery_y-p.battery_l/2-p.battery_clearance,floor+floor_h,2*a,p.battery_l+2*p.battery_clearance,p.battery_h+2*p.battery_clearance)
    if _clash(result,cavity)>1e-7:result=refined(result.cut(cavity))
    if not model.top_fastening(p) and model.battery_mounts(p):
        result=refined(result.cut(fuse([cylinder(x,y,-drop-p.battery_tab_h,p.post_hole/2,drop+p.battery_tab_h+.28) for x,y in model.battery_mounts(p).values()])))
    if not _valid_solid(result):raise ValueError('Frame ladder is disconnected. Adjust rail or anchor dimensions.')
    return result


def _battery_holder(p, drop=0., body=None, integrated=False):
    """Build bands as single U-section extrusions, then join the web.

    The mounting axes are always the AIO axes. If the web needs to sit
    lower, collars span the difference, not new holes in the frame.
    """
    if model.duct_ladder_holder(p):return _frame_ladder(p,drop,body)
    V,P=_api()
    a=p.battery_w/2+p.battery_clearance;t=p.battery_wall;b=model.battery_band_width(p)
    flange=-drop;floor=model.battery_floor(p)-drop
    # Positive-volume joins between bands, webs and mounting collars.
    pieces=[]
    for cy,b in model.battery_retaining_bands(p):
        y=cy-b/2
        profile=[(-a-t,flange),(-a-t,floor),(a+t,floor),(a+t,flange),
                 (a,flange),(a,floor+t),(-a,floor+t),(-a,flange)]
        if model.compact_battery_holder(p) or model.open_battery_holder(p):
            # Break the exposed lower corners without reducing the cell cavity.
            k=t*(.55 if model.open_battery_holder(p) else .35)
            profile=[(-a-t,flange),(-a-t,floor+k),(-a-t+k,floor),
                     (a+t-k,floor),(a+t,floor+k),(a+t,flange),
                     (a,flange),(a,floor+t),(-a,floor+t),(-a,flange)]
        vs=[V(x,y,z) for x,z in profile];vs.append(vs[0])
        pieces.append(P.Face(P.makePolygon(vs)).extrude(V(0,b,0)))
    for pts in model.battery_ladder_footprints(p):
        pieces.append(prism(pts,floor,t))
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
    # Fill the original side/floor wall bays without expanding the holder.
    # The retaining bands and reinforcement below the mounting web are
    # structural material, not part of the shared AIO fastener stack.
    for plane,pts,start,depth in model.battery_reinforcement_layers(p):
        if plane=='XY':pieces.append(prism(pts,start-drop,depth))
        else:
            vs=[V(start,y,z-drop) for y,z in pts];vs.append(vs[0])
            pieces.append(P.Face(P.makePolygon(vs)).extrude(V(depth,0,0)))
    shape=fuse(pieces)
    # A screw head seats on the underside of the mounting web, not on the
    # LiPo floor. Cut only the web and any raised collar. In particular,
    # do not drill a shaft or a driver-access tunnel through the bands or
    # reinforcement. Obstructed tool access is reported by validation.
    if not (model.top_fastening(p) and integrated):
        bore_start=flange-p.battery_tab_h
        bore_end=.28 if integrated else .1
        cuts=[cylinder(x,y,bore_start,p.post_hole/2,bore_end-bore_start)
              for x,y in model.battery_mounts(p).values()]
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
    if (model.integrated_battery_holder(p) or _clash(body,holder)<=1e-5) and _clash(body,battery)<=1e-5:return 0.
    # Project actual holder members, not a rectangle around all four tabs.
    # This avoids unnecessarily dropping the holder due to a distant motor pad.
    f=body.BoundBox;z=f.ZMin-.1;height=max(.2,.1-z)
    a=p.battery_w/2+p.battery_clearance+p.battery_wall
    probes=[box(-p.battery_w/2-.05,p.battery_y-p.battery_l/2-.05,z,p.battery_w+.1,p.battery_l+.1,height)]
    for cy,b in model.battery_retaining_bands(p):
        probes.append(box(-a-.05,cy-b/2-.05,z,2*a+.1,b+.1,height))
    for pts in model.battery_ladder_footprints(p):
        probes.append(prism(pts,z,height))
    for aa,bb,width in model.battery_web(p):
        probes.append(prism(model.beam_polygon(aa,bb,width+.1,width+.1),z,height))
    for x,y in model.battery_mounts(p).values():
        probes.append(cylinder(x,y,z,p.battery_mount_width/2+.05,height))
    for pts in model.battery_reinforcement_footprints(p):
        probes.append(prism(pts,z,height))
    # Integrated holder material is allowed to merge with the frame. Only
    # actual battery clearance can force it down; ignore flange overlap.
    if model.integrated_battery_holder(p):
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
    if not p.battery_enabled or model.integrated_battery_holder(p):return {}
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
    # Preserve the exact flat seating segment in the side spline, without
    # dropping any width/junction stations from the separate plan profile.
    side_low,side_high=low,high
    flat_landing=uniform
    if not uniform and beam in model.support_beams(p):
        landing=0
        for j,(lo,hi) in enumerate(zip(low[1:],high[1:]),1):
            if abs(lo[2]-low[0][2])>1e-7 or abs(hi[2]-high[0][2])>1e-7:break
            landing=j
        if landing and landing<len(low)-1:
            side_low=[low[0]]+low[landing:];side_high=[high[0]]+high[landing:]
            flat_landing=True
    side=_smooth_face([vec(radial(q),-span,q[2]) for q in side_low],
                      [vec(radial(q),-span,q[2]) for q in side_high],flat_landing=flat_landing).extrude(V(2*span*nx,2*span*ny,0))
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


def _duct_bore(p,x,y,inner=0.,start_z=None,margin=0.,end_extension=0.):
    """Exact revolved air passage, bounded by the original guard profile."""
    V,P=_api();profile=model.guard_profile(p)
    lo=profile[0][0] if start_z is None else max(profile[0][0],start_z)
    hi=profile[-1][0]
    stations=[(lo,*model.guard_radii_at(p,lo))]+[row for row in profile if row[0]>lo]
    if end_extension>0:
        stations.append((hi+end_extension,*stations[-1][1:]))
        hi+=end_extension
    pts=[V(x+inner,y,lo)]+[V(x+ri+margin,y,z) for z,ri,_ in stations]+[V(x+inner,y,hi),V(x+inner,y,lo)]
    return P.Face(P.makePolygon(pts)).revolve(V(x,y,0),V(0,0,1),360)


def _recessed_outer_guard_shields(p):
    """Protect the original inside skin before fusing any non-guard parts.

    Extend the cutter axially beyond the top, and just below the lower rim,
    so that support caps cannot leave coincident faces on the bore or rim.
    The intact guard fills the sacrificial radial allowance afterwards.
    """
    V,P=_api();profile=guard_profile(p)
    allowance=min(.16,p.wall*.30)
    zlo,ri0,_=profile[0];zhi,ri1,_=profile[-1]
    result=[]
    for x,y in model.motors(p).values():
        rows=[(zlo-.025,ri0+allowance)]+[(z,ri+allowance) for z,ri,_ in profile]+[(zhi+.04,ri1+allowance)]
        pts=[V(x,y,rows[0][0])]+[V(x+r,y,z) for z,r in rows]+[V(x,y,rows[-1][0]),V(x,y,rows[0][0])]
        result.append(P.Face(P.makePolygon(pts)).revolve(V(x,y,0),V(0,0,1),360))
    return result


def _remove_guard_covered_fragments(shape,guard):
    """Ignore disconnected fragments that add no material to the intact wall.

    A narrowing bore can expose a second tiny corner of a bent link's cap
    above the main landing. It is already entirely contained by the guard
    that will be fused with the link. Never choose by size or discard any
    fragment extending outside that actual (possibly relieved) guard.
    """
    retained=[]
    for solid in shape.Solids:
        volume=_shape_volume(solid)
        # Exact common, with a small relative tolerance for kernel volume
        # integration. Require positive overlap even for very small solids.
        covered=_clash(solid,guard)
        if covered<=0 or abs(volume-covered)>max(1e-12,volume*1e-7):
            retained.append(solid)
    if len(retained)==1 and _valid_solid(retained[0]):
        return retained[0]
    return shape


def _clip_to_guard_shields(shape,shields,label,allow_disconnected=False,covered_by=None):
    """Clip components individually, never the analytic guard itself.

    Exterior link caps alone may contain redundant disconnected pieces
    hidden in the corresponding intact guard. All real link disconnections
    remain errors, and other clearance operations retain their original
    strict behavior.
    """
    for index,tool in enumerate(shields):
        bb=_shape_bounds(shape);cb=_shape_bounds(tool)
        if (bb.XMax<=cb.XMin or bb.XMin>=cb.XMax or bb.YMax<=cb.YMin or bb.YMin>=cb.YMax or bb.ZMax<=cb.ZMin or bb.ZMin>=cb.ZMax):continue
        try:
            cut=shape.cut(tool)
            if cut.isNull():raise ValueError('empty result')
            cut=refined(cut)
            if covered_by is not None and not allow_disconnected and _shape_valid(cut) and len(cut.Solids)>1:
                cut=_remove_guard_covered_fragments(cut,covered_by[index])
            if not (not cut.isNull() and _shape_valid(cut) and _shape_volume(cut)>1e-8 and (allow_disconnected or len(cut.Solids)==1)):raise ValueError('disconnected or invalid result')
        except Exception as exc:
            raise ValueError(f'{label}: duct inner-wall clearance would remove or disconnect this part. Check support or link dimensions ({exc}).') from exc
        shape=cut
    return shape


def _clean_exterior_ducts(p,body):
    """Restore the full inner wall after every structural member is fused.

    Recessed pads and supports belong below the duct. For non-recessed
    builds preserve intentionally raised spokes and only clear above them.
    No material outside the specified inner radius is removed.
    """
    lo=model.guard_bottom(p);hi=lo+p.guard_height
    if model.underside_joint(p):return body  # intact guards and pre-trimmed structural components
    else:
        tops=[model.pad_bottom(p)+p.motor_pad_h]
        for i,(beam,z1,z2,h2) in enumerate(model.beam_specs(p)):
            q=model.support_context(p,i)
            tops.append(max(z1+beam[5],z2+h2)+(q.rib_h if beam[-1] else 0.))
        start=max(lo,*tops)
    if start>=hi-1e-6:return body
    # Rebuild the inner surface from the original analytic guard, instead
    # of cutting exactly on a coincident cylindrical/conical face. Remove
    # a small sacrificial skin, then restore it with positive-volume overlap.
    # This leaves the specified guard diameter and wall thickness unchanged.
    margin=min(.04,p.wall*.12)
    bores=[_duct_bore(p,x,y,start_z=start,margin=margin) for x,y in model.motors(p).values()]
    V,P=_api()
    result=refined(body.cut(P.makeCompound(bores)))
    if result.isNull() or not _shape_valid(result):
        raise ValueError('Cleaning the duct openings produced invalid topology.')
    # Retain AIO relief and the original inner/outer flare surfaces.
    rings=[]
    for x,y in model.motors(p).values():
        skin=relieve_guard(p,guard(p,x,y)).common(_duct_bore(p,x,y,start_z=start,margin=2*margin))
        if not skin.isNull() and skin.Volume>1e-8:rings.append(skin)
    result=fuse([result]+rings)
    if not _valid_solid(result):
        raise ValueError('Cleaning the duct openings would disconnect the frame. Check structural link attachment and duct dimensions.')
    return result


def _trim_exterior_cap(p,beam,shape,sections):
    """Use a single revolved terminal taper with its tip buried in the duct.

    Avoid nearly tangent intersections at the upper rim. Only the brace
    is clipped; the analytic duct stays intact.
    """
    V,P=_api();x,y=model.support_motor_center(p,beam);lo=model.guard_bottom(p)
    height=p.support_outer_height or p.guard_height
    hi=lo+height;taper=min(.7,height*.35)
    start=max(lo+height*.12,hi-1.8*taper);end=hi-.5*taper
    if end<=start+1e-6:return shape
    bb=_shape_bounds(shape)
    far=max(math.hypot(xx-x,yy-y) for xx in (bb.XMin,bb.XMax)
            for yy in (bb.YMin,bb.YMax))+1.
    ri,ro=model.guard_radii_at(p,end);_,ros=model.guard_radii_at(p,start)
    near=[max(math.hypot(v[0]-x,v[1]-y) for v in row)
          for row in sections[26:] if abs(row[0][2]-start)<taper*.45]
    rstart=min(far,max([ros+p.support_outer_depth+.15]+[r+.05 for r in near]))
    rend=ro-min(.24,(ro-ri)*.35)
    zend=min(hi,end+.02);_,roend=model.guard_radii_at(p,zend)
    rend=min(rend,roend-min(.20,(ro-ri)*.30))
    pts=[V(x,y,bb.ZMin-1),V(x+far,y,bb.ZMin-1),
         V(x+far,y,start),V(x+rstart,y,start),V(x+rend,y,end),
         V(x+rend,y,zend),V(x,y,zend),V(x,y,bb.ZMin-1)]
    envelope=P.Face(P.makePolygon(pts)).revolve(V(x,y,0),V(0,0,1),360)
    out=refined(shape.common(envelope))
    if not _valid_solid(out):raise ValueError('Exterior brace radial cap could not form a connected solid.')
    return out


def _ordered_support_loft(profiles):
    """Build a ruled support with fixed corner correspondence.

    A generic loft is allowed to rotate/reverse wire correspondence when
    its section orientations change. Motor supports already supply four
    consistently indexed corners, so explicitly connect those edges.
    Non-planar panels are bilinear ruled patches (not triangulated facets).
    """
    V,P=_api()
    rows=[]
    for row in profiles:
        if not rows or max(math.dist(a,b) for a,b in zip(rows[-1],row))>1e-8:
            rows.append(row)
    if len(rows)<2:raise ValueError('Motor support has fewer than two distinct sections.')
    # Fast path: ordinary ruled lofts are usually correct. Verify every
    # longitudinal corner connection before accepting the kernel result.
    # Only use the explicitly sewn panels if correspondence is wrong.
    def key(q):return tuple(round(float(c),6) for c in q)
    def edge_key(a,b):return tuple(sorted((key(a),key(b))))
    expected={edge_key(a,b) for prev,nxt in zip(rows,rows[1:])
              for a,b in zip(prev,nxt) if math.dist(a,b)>1e-7}
    rows=[[V(*q) for q in row] for row in rows]
    try:
        candidate=P.makeLoft([P.makePolygon(row+[row[0]]) for row in rows],True,True)
        if _valid_solid(candidate):
            actual=set()
            for edge in candidate.Edges:
                vs=edge.Vertexes
                if len(vs)!=2:continue
                a,b=(v.Point for v in vs)
                actual.add(edge_key((a.x,a.y,a.z),(b.x,b.y,b.z)))
            if expected<=actual:return candidate
    except Exception:
        pass  # construct the exact ordered panels below
    faces=[]
    def face(points):
        pts=[]
        for v in points:
            if not any((v-u).Length<=1e-8 for u in pts):pts.append(v)
        if len(pts)<3:return
        if len(pts)==3:
            if (pts[1]-pts[0]).cross(pts[2]-pts[0]).Length<=1e-10:return
            faces.append(P.Face(P.makePolygon(pts+[pts[0]])));return
        a,b,c,d=pts
        normal=(b-a).cross(c-a)
        if normal.Length>1e-10 and abs(normal.dot(d-a))/normal.Length<=1e-8:
            faces.append(P.Face(P.makePolygon(pts+[pts[0]])));return
        # First surface parameter advances along the support; the second
        # runs along the corresponding section edge. No wire reordering.
        surf=P.BSplineSurface()
        surf.buildFromPolesMultsKnots([[a,d],[b,c]],[2,2],[2,2],
                                    [0.,1.],[0.,1.],False,False,1,1)
        faces.append(surf.toShape())
    face(rows[0]);face(rows[-1][::-1])
    for prev,nxt in zip(rows,rows[1:]):
        for j in range(4):
            k=(j+1)%4
            face([prev[j],nxt[j],nxt[k],prev[k]])
    result=P.makeSolid(P.makeShell(faces))
    if result.Volume<0:result.reverse()
    if not _valid_solid(result):
        raise ValueError('Motor support sections cannot form one valid solid. Check sweep, support width and attachment height.')
    return result


def outer_support_brace(p,beam,rib=False):
    V,P=_api();sections=model.outer_support_sections(p,beam,rib)
    widths=[math.dist(f[0],f[1]) for f in sections]
    if not rib and not model.paired_support(p) and p.smooth_struts and abs(beam[4])<1e-8 and max(widths)-min(widths)<1e-8:
        low=[V(*f[0]) for f in sections];high=[V(*f[3]) for f in sections]
        # A continuous exterior spline from the motor landing through the
        # shoulder blend avoids a visible seam/facet at the bottom rim.
        blend_top=model.outer_support_blend_top(p,p.support_end_h if p.support_taper else beam[5])
        blend_i=min(range(26,len(low)),key=lambda i:abs(low[i].z-blend_top))
        edges=[P.makeLine(low[0],low[1]),_smooth_edge(low[1:blend_i+1])]
        edges.extend(P.makeLine(x,y) for x,y in zip(low[blend_i:],low[blend_i+1:]))
        edges.append(P.makeLine(low[-1],high[-1]))
        edges.extend(P.makeLine(high[i],high[i-1]) for i in range(len(high)-1,25,-1))
        edges.extend([_smooth_edge(high[1:26][::-1]),P.makeLine(high[1],high[0]),P.makeLine(high[0],low[0])])
        shape=P.Face(P.Wire(edges)).extrude(V(*[sections[0][1][i]-sections[0][0][i] for i in range(3)]))
    else:
        shape=_ordered_support_loft(sections)
    if not _valid_solid(shape):raise ValueError('Outer motor brace could not form a valid solid. Check brace thickness, sweep and duct dimensions.')
    if not rib and not model.paired_support(p):shape=_trim_exterior_cap(p,beam,shape,sections)
    # Use the actual revolved duct bore, including inlet/outlet flare.
    # This is deliberately limited to the duct height: the spoke beneath
    # the duct is required and must not be clipped out of the prop throat.
    x,y=model.support_motor_center(p,beam)
    profile=model.guard_profile(p)
    # Flat platforms can lie inside the duct height, so preserve the
    # intentional inboard spoke. Clean a band along the inner wall only.
    inner=max(0.,min(ri for _,ri,_ in profile)-max(2.,p.support_h,p.support_outer_depth)) if model.pad_bottom(p)+p.motor_pad_h>=profile[0][0] else 0.
    if not model.underside_joint(p):
        bore=_duct_bore(p,x,y,inner=inner,margin=min(.025,p.wall*.08))
        shape=refined(shape.cut(bore))
        if not _valid_solid(shape):raise ValueError('Outer motor brace cannot retain a connected shape outside the duct bore.')
    # Relieve only this brace if the taller exterior stem meets the PCB.
    if shape.BoundBox.ZMax>p.post_h-.025 and shape.BoundBox.ZMin<p.post_h+p.aio_h+.025:
        pcb=prism(model.board_corners(p,.025),p.post_h-.025,p.aio_h+.05)
        if _clash(shape,pcb)>1e-8:
            candidate=refined(shape.cut(pcb))
            if not _valid_solid(candidate):raise ValueError('AIO clearance would disconnect the exterior motor brace.')
            shape=candidate
    return refined(shape)


def outer_pad_fillets(p,beam):
    # Exact circular plan fillets, extruded only to the brace landing height.
    V,P=_api();z=model.pad_bottom(p);h=p.motor_pad_h
    for arc,tail in model.outer_root_fillets(p,beam):
        v=[V(x,y,z) for x,y in arc];t=[V(x,y,z) for x,y in tail]
        # FreeCAD Arc provides a true circular edge. The polyline fallback
        # supports lightweight geometry adapters used by off-platform tests.
        if hasattr(P,'Arc'):
            edges=[P.Arc(v[0],v[len(v)//2],v[-1]).toShape()]
        else:edges=[P.makeLine(a,b) for a,b in zip(v,v[1:])]
        pts=[v[-1]]+t+[v[0]]
        edges.extend(P.makeLine(a,b) for a,b in zip(pts,pts[1:]))
        shape=P.Face(P.Wire(edges)).extrude(V(0,0,h))
        if not _valid_solid(shape):raise ValueError('Motor pad root fillet could not form a valid solid.')
        yield shape


def _fit_uniform_rim(p,beam,shape):
    """Bury the concealed strut end inside both surfaces of the duct.

    Trimming to the exact guard used to leave coincident cylindrical or
    conical faces. When a ladder saddle joins the same wall, those faces
    can split into thin wedges. Keep the exposed strut outside a short
    lead-in unchanged, and use the original intact guard to restore
    the complete nominal wall at the final union.
    """
    return _fit_paired_rim(p,beam,shape,uniform=True)


def _fit_paired_rim(p,beam,shape,uniform=False):
    """Keep a spoke landing inside the lower rim with noncoincident buried faces."""
    bb=_shape_bounds(shape);lo=model.guard_bottom(p);hi=lo+p.guard_height
    if bb.ZMax<=lo+1e-8:return shape
    V,P=_api();x,y=model.support_motor_center(p,beam)
    prof=model.guard_profile(p);margin=min(.065,p.wall*.12) if uniform else min(.025,p.wall*.08)
    # Clip the concealed landing using a flared lead-in BELOW the rim.
    # The former horizontal step at lo exposed two wafer-thin shelves on
    # each side of a wide spoke. Transition into the protected wall before
    # crossing that plane; never subtract from the guard itself.
    ri0,ro0=prof[0][1:]
    blend=min(.35,max(.12,beam[5]*.22))
    start=lo-blend
    far=max(math.hypot(xx-x,yy-y) for xx in (bb.XMin,bb.XMax) for yy in (bb.YMin,bb.YMax))+1.
    # The whole original spoke is retained below the lead-in; the annular
    # landing is inset radially above the rim with positive-volume overlap.
    inner0=max(0.,ri0+margin-max(beam[5],beam[2],beam[3]))
    outer0=min(far,ro0-margin+max(beam[5],beam[2],beam[3]))
    inside=[V(x+inner0,y,start)]+[V(x+ri+margin,y,z) for z,ri,ro in prof]
    outside=[V(x+ro-margin,y,z) for z,ri,ro in reversed(prof)]+[V(x+outer0,y,start)]
    points=inside+outside;points.append(points[0])
    ring=P.Face(P.makePolygon(points)).revolve(V(x,y,0),V(0,0,1),360)
    upper=box(bb.XMin-.1,bb.YMin-.1,start,bb.XLength+.2,bb.YLength+.2,max(bb.ZMax,hi)-start+.1)
    out=refined(shape.cut(upper.cut(ring)))
    if not _valid_solid(out):raise ValueError('Motor support cannot form a connected lower-rim landing. Check support height, width and guard thickness.')
    if _clash(out,guard(p,x,y))<=1e-8:raise ValueError('Motor support does not overlap its lower-rim landing.')
    return out


def straight_motor_beam(p,beam,z1,z2,h2,rib=False):
    """Straight ruled solid, capped inside the original duct envelope."""
    V,P=_api()
    shape=_ordered_support_loft(model.straight_support_sections(p,beam,z1,z2,h2,rib))
    x,y=model.support_motor_center(p,beam)
    profile=model.guard_profile(p)
    # Clip only the beam, never the guard. Use a small radial inset so
    # the concealed cap cannot leave coincident exterior faces.
    bottom=min(_shape_bounds(shape).ZMin,profile[0][0])-.1
    top=max(_shape_bounds(shape).ZMax,profile[-1][0])+.1
    rows=[(bottom,profile[0][2])]+[(z,ro) for z,_,ro in profile]+[(top,profile[-1][2])]
    margin=min(.015,p.wall*.04)
    pts=[V(x,y,bottom)]+[V(x+ro-margin,y,z) for z,ro in rows]+[V(x,y,top),V(x,y,bottom)]
    envelope=P.Face(P.makePolygon(pts)).revolve(V(x,y,0),V(0,0,1),360)
    shape=refined(shape.common(envelope))
    if not _valid_solid(shape):raise ValueError('Straight motor support cannot form one valid solid.')
    return shape


def raised_beam(p,beam,z1,z2,h2,rib=False):
    V,P=_api();wires=[]
    is_pair=model.paired_support(p) and beam in model.support_beams(p)
    uniform=model.uniform_recessed_spoke(p,beam,z1,z2,h2) and not is_pair
    pair_rim=is_pair and model.underside_ends(p,beam,z1,z2,h2)[1]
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
    if p.structure_profile=='Curved' and p.smooth_struts and abs(beam[4])<1e-8 and not is_pair:
        result=_straight_smooth_beam(p,beam,profiles,uniform=uniform)
        if not _valid_solid(result):raise ValueError('Smooth strut could not form a valid solid. Check support dimensions or disable Smooth curved strut surfaces in Layout.')
        return _fit_uniform_rim(p,beam,result) if uniform else result
    if beam in model.support_beams(p):
        result=_ordered_support_loft(profiles)
    else:
        for face in profiles:
            points=[V(*pt) for pt in face];wires.append(P.makePolygon(points+[points[0]]))
        result=P.makeLoft(wires,True,True)
    if pair_rim:return _fit_paired_rim(p,beam,result)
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
    """Build the selected reinforcements, clipping only their new material."""
    if not any(getattr(p,k) for k,_ in model.INFILL_FIELDS):return []
    out=[];refs=references(p);profile=model.guard_profile(p)
    for label,layers in model.infill_layers(p):
        pieces=[]
        for pts,z,h in layers:
            if len(pts)<3:raise ValueError(f'{label} reinforcement has no area.')
            panel=prism(pts,z,h)
            radii=[model.inner_radius(p)]
            radii.extend(ri for zz,ri,_ in profile if z<=zz<=z+h)
            for zz in (z,z+h):
                if model.guard_bottom(p)<=zz<=model.guard_bottom(p)+p.guard_height:
                    radii.append(model.guard_radii_at(p,zz)[0])
            r=max(radii)+.015
            for x,y in model.motors(p).values():
                cut=cylinder(x,y,z-.1,r,h+.2)
                if _clash(panel,cut)>1e-7:panel=panel.cut(cut)
            for role,ref in refs.items():
                if role!='WhoopPropellers' and _clash(panel,ref)>1e-7:panel=panel.cut(ref)
            if not panel.isNull() and _shape_volume(panel)>1e-8:pieces.append(refined(panel))
        if not pieces:raise ValueError(f'{label} reinforcement is empty at the selected Z. Adjust its height or placement.')
        panel=fuse(pieces)
        if panel.isNull() or not _shape_valid(panel):raise ValueError(f'{label} reinforcement could not be constructed.')
        # A clipped web may consist of several solids, each connected to the
        # existing frame. The final union is checked for a single valid solid.
        out.append((label,panel))
    return out


def _aio_platforms(p):
    """Flat flanges at Z=0, clipped against the full tilted duct bore."""
    if not model.aio_platform_posts(p):return []
    V,P=_api()
    h=p.aio_platform_height
    # Continue each end radius past the platform to avoid ledges on
    # elevated ducts and keep the original guard wall intact.
    profile=model.guard_profile(p)
    low=min(0.,profile[0][0])-.1
    high=max(h,profile[-1][0])+.1
    rows=[(low,profile[0][1])]+[(z,ri) for z,ri,_ in profile]+[(high,profile[-1][1])]
    cutters=[]
    for x,y in model.motors(p).values():
        pts=[V(x,y,low)]+[V(x+r+.015,y,z) for z,r in rows]+[V(x,y,high),V(x,y,low)]
        cutters.append(P.Face(P.makePolygon(pts)).revolve(V(x,y,0),V(0,0,1),360))
    result=[]
    for name,((x,y),paths) in model.aio_platform_outlines(p).items():
        flange=fuse([cylinder(x,y,0,p.post_d/2+p.aio_platform_width,h)]+
                     [prism(pts,0,h) for pts in paths])
        flange=_clip_to_guard_shields(flange,cutters,name+' AIO platform')
        if not _valid_solid(flange):raise ValueError(name+' AIO platform is disconnected. Reduce its width or adjust the link bend.')
        result.append(flange)
    return result


def _build_frame_assembly(p):
    errors,_=model.validate(p)
    if errors:raise ValueError('\n'.join(errors))
    ms=model.motors(p);ps=model.posts(p)
    guards=[relieve_guard(p,guard(p,x,y)) for x,y in ms.values()]
    shields=_recessed_outer_guard_shields(p) if model.outer_support(p) and model.underside_joint(p) else []
    pieces=[]
    # Exterior duct connections can run up to the upper rim. Cut their
    # concealed end with the actual revolved duct profile before fusion;
    # do not change the analytic guard or clip the inboard motor supports.
    exterior_bores=None
    tie_bridges={}
    tie_specs=list(model.bridge_tie_specs(p))
    tie_indices={idx for _,idx,_ in tie_specs}
    def add_exterior_link(shape):
        nonlocal exterior_bores
        if exterior_bores is None:
            exterior_bores=[_duct_bore(p,x,y,margin=min(.015,p.wall*.04),end_extension=p.rib_h+.1) for x,y in ms.values()]
        return add_strut(_clip_to_guard_shields(shape,exterior_bores,'Exterior structural link',covered_by=guards))
    # Keep struts out of the flat motor seating face and screw-head face.
    # The pads themselves and optional tabs/feet are added after trimming.
    base=model.pad_bottom(p);seat=base+p.motor_pad_h
    pad_clearances=[]
    local_rib=max([p.rib_h]+[model.support_context(p,i).rib_h for i in range(len(ms)*model.supports_per_motor(p))])
    zlo=min(base,model.guard_bottom(p),0.)-max(local_rib,p.motor_pad_h,1.)-1.
    zhi=max(p.prop_z,p.post_h,seat,model.guard_bottom(p)+p.guard_height)+local_rib+2.
    for x,y in ms.values():
        pad_clearances.extend((cylinder(x,y,seat,p.motor_pad_d/2,zhi-seat),
                               cylinder(x,y,zlo,p.motor_pad_d/2,base-zlo)))
    # Trim only edited motor supports (including their root blends and ribs),
    # never the AIO posts, holder, motor pads, or unrelated structural links.
    battery_cutter=_battery_holder_cavity(p) if p.battery_enabled and model.integrated_battery_holder(p) and p.support_overrides else None
    trim_motor=False
    cavity_split_ids=set()
    def add_strut(shape):
        bb=_shape_bounds(shape)
        for cutter in pad_clearances:
            cb=_shape_bounds(cutter)
            if (bb.XMax<=cb.XMin+1e-7 or bb.XMin>=cb.XMax-1e-7 or
                bb.YMax<=cb.YMin+1e-7 or bb.YMin>=cb.YMax-1e-7 or
                bb.ZMax<=cb.ZMin+1e-7 or bb.ZMin>=cb.ZMax-1e-7):continue
            if _clash(shape,cutter)>1e-7:shape=refined(shape.cut(cutter))
        if not shape.isNull() and _shape_volume(shape)>1e-8:
            pieces.append(shape)
            if trim_motor and len(shape.Solids)>1:cavity_split_ids.add(id(shape))
            return shape
        return None
    for i,(beam,z1,z2,h2) in enumerate(model.beam_specs(p)):
        q=model.support_context(p,i)
        trim_motor=(battery_cutter is not None and i<len(ms)*model.supports_per_motor(p) and q is not p)
        a,b,w1,w2,bend,h,rib=beam
        outside=model.outer_support(p) and i<len(ms)*model.supports_per_motor(p)
        if model.straight_support(p) and i<len(ms)*model.supports_per_motor(p):
            # Keep the complete direct connection; do not silently reroute
            # or cut it at the holder. Existing exact clearance checks apply.
            trim_motor=False
            try:
                main=add_strut(straight_motor_beam(q,beam,z1,z2,h2))
                x,y=model.support_motor_center(q,beam)
                motor=list(ms)[i//model.supports_per_motor(p)]
                pad=(cylinder(x,y,base,p.motor_pad_d/2,p.motor_pad_h) if p.motor_pad_shape=='Round'
                     else prism([(x+u,y+v) for u,v in model.pad_outline(p,motor)],base,p.motor_pad_h))
                if main is None or not _valid_solid(main) or _clash(main,pad)<=1e-7 or _clash(main,guards[i//model.supports_per_motor(p)])<=1e-7:
                    raise ValueError('Straight support must retain positive overlap with both pad and duct after seating clearance.')
                if rib and q.rib_width>0 and q.rib_h>0:add_strut(straight_motor_beam(q,beam,z1,z2,h2,True))
            except Exception as exc:
                motor=list(ms)[i//model.supports_per_motor(p)]
                raise ValueError(f'{motor} straight support {i%model.supports_per_motor(p)+1}: {exc}') from exc
            continue
        if trim_motor:
            try:
                group=[]
                if outside:
                    group.append(outer_support_brace(q,beam))
                    group.extend(outer_pad_fillets(q,beam))
                    if rib and q.rib_width>0 and q.rib_h>0:group.append(outer_support_brace(q,beam,True))
                else:
                    if model.paired_support(p):group.extend(outer_pad_fillets(q,beam))
                    if p.structure_profile=='Flat' and abs(h-p.motor_pad_h)<1e-8:
                        group.append(prism(model.beam_polygon(a,b,w1,w2,bend),0,h))
                        if rib and q.rib_width>0 and q.rib_h>0:
                            group.append(prism(model.beam_polygon(a,b,min(w1,q.rib_width),min(w2,q.rib_width),bend),h-.05,q.rib_h+.05))
                    else:
                        group.append(raised_beam(q,beam,z1,z2,h2))
                        if rib and q.rib_width>0 and q.rib_h>0:group.append(raised_beam(q,beam,z1,z2,h2,True))
                for shape in _trim_motor_group(group,battery_cutter,q,beam):add_strut(shape)
            except Exception as exc:
                motor=list(ms)[i//model.supports_per_motor(p)]
                raise ValueError(f'{motor} support {i%model.supports_per_motor(p)+1}: {exc}') from exc
            continue
        if outside:
            try:
                add_strut(outer_support_brace(q,beam))
                for blend in outer_pad_fillets(q,beam):add_strut(blend)
                if rib and q.rib_width>0 and q.rib_h>0:add_strut(outer_support_brace(q,beam,True))
            except Exception as exc:
                motor=list(ms)[i//model.supports_per_motor(p)]
                raise ValueError(f'{motor} exterior support {i%model.supports_per_motor(p)+1}: could not construct the selected brace (height {q.support_outer_height:g} mm, depth {q.support_outer_depth:g} mm). {exc}') from exc
            continue
        if model.paired_support(p) and i<len(ms)*model.supports_per_motor(p):
            for blend in outer_pad_fillets(q,beam):add_strut(blend)
        n=len(ms)*model.supports_per_motor(p)
        if i>=n and model.exterior_duct_link(p.links[i-n]):
            # Flat and raised profiles share the flush lower-rim rule.
            # A horizontal link uses a simple prism; a sloped link uses the
            # existing section builder. The rib follows the same bore trim.
            if p.structure_profile=='Flat' and abs(z1-z2)<1e-8:
                parent=add_exterior_link(prism(model.beam_polygon(a,b,w1,w2,bend),z1,h))
                if rib and q.rib_width>0 and q.rib_h>0:
                    add_exterior_link(prism(model.beam_polygon(a,b,min(w1,q.rib_width),min(w2,q.rib_width),bend),z1+h-.05,q.rib_h+.05))
            else:
                parent=add_exterior_link(raised_beam(q,beam,z1,z2,h2))
                if rib and q.rib_width>0 and q.rib_h>0:add_exterior_link(raised_beam(q,beam,z1,z2,h2,True))
            if i-n in tie_indices:tie_bridges[i-n]=parent
            continue
        motor_landing=(i<n or any(k in model.MOTORS for k in (p.links[i-n]['start'],p.links[i-n]['end'])))
        if p.structure_profile=='Flat' and (not motor_landing or abs(h-p.motor_pad_h)<1e-8):
            add_strut(prism(model.beam_polygon(a,b,w1,w2,bend),0,h))
            if rib and q.rib_width>0 and q.rib_h>0:
                add_strut(prism(model.beam_polygon(a,b,min(w1,q.rib_width),min(w2,q.rib_width),bend),h-.05,q.rib_h+.05))
        else:
            add_strut(raised_beam(q,beam,z1,z2,h2))
            if rib and q.rib_width>0 and q.rib_h>0:add_strut(raised_beam(q,beam,z1,z2,h2,True))
    for name,(x,y) in ms.items():
        if p.motor_pad_shape=='Round':pieces.append(cylinder(x,y,base,p.motor_pad_d/2,p.motor_pad_h))
        else:pieces.append(prism([(x+u,y+v) for u,v in model.pad_outline(p,name)],base,p.motor_pad_h))
    pieces += [cylinder(x,y,0,p.post_d/2,p.post_h) for x,y in ps.values()]
    pieces.extend(_aio_platforms(p))
    base=model.pad_bottom(p)
    for motor,(x,y) in ms.items():
        if p.motor_screw_protection:
            for dx,dy in model.holes(p,motor):
                radius=p.motor_head_d/2
                foot=cylinder(x+dx,y+dy,base-p.motor_foot_h,radius+p.motor_foot_wall,p.motor_foot_h+.08)
                foot=foot.cut(cylinder(x+dx,y+dy,base-p.motor_foot_h-.1,radius,p.motor_foot_h+.2))
                pieces.append(foot)
    cuts=[]
    if shields:
        pieces=[_clip_to_guard_shields(shape,shields,'Frame structural component',
                                       allow_disconnected=id(shape) in cavity_split_ids) for shape in pieces]
    body=fuse(guards+pieces)
    # The tie is an independent loft with deliberately widened ends. Check
    # each landing against its actual solid, not only the fused frame.
    tie_top=None;tie_bottom=None
    if tie_specs:
        V,P=_api()
        bores=exterior_bores or [_duct_bore(p,x,y,margin=min(.015,p.wall*.04),end_extension=p.rib_h+.1) for x,y in ms.values()]
        for label,idx,sections in tie_specs:
            if all(abs(q[0][2]-sections[0][0][2])<1e-8 and abs(q[2][2]-sections[0][2][2])<1e-8 for q in sections):
                tie=prism(model.bridge_tie_outline(sections),sections[0][0][2],sections[0][2][2]-sections[0][0][2])
            else:
                wires=[]
                for section in sections:
                    vs=[V(*q) for q in section];wires.append(P.makePolygon(vs+[vs[0]]))
                tie=P.makeLoft(wires,True,True)
            tie=refined(tie)
            if not _valid_solid(tie):raise ValueError(label+' bridge tie is not a valid solid.')
            # Preserve the duct opening and the original motor supports.
            tie=_clip_to_guard_shields(tie,bores,label+' bridge tie')
            if shields:tie=_clip_to_guard_shields(tie,shields,label+' bridge tie')
            parent=tie_bridges.get(idx)
            if shields and parent is not None:parent=_clip_to_guard_shields(parent,shields,label+' bridge')
            post=cylinder(*ps[label],0,p.post_d/2,p.post_h)
            if parent is None or _clash(tie,parent)<=1e-7 or _clash(tie,post)<=1e-7:
                raise ValueError(label+' bridge tie must overlap both the existing duct bridge and AIO post. Adjust tie or bridge dimensions.')
            body=fuse([body,tie])
            bb=_shape_bounds(tie)
            tie_top=bb.ZMax if tie_top is None else max(tie_top,bb.ZMax)
            tie_bottom=bb.ZMin if tie_bottom is None else min(tie_bottom,bb.ZMin)
    for label,panel in infill_parts(p):
        if shields:panel=_clip_to_guard_shields(panel,shields,label,allow_disconnected=True)
        if _clash(body,panel)<=1e-7:raise ValueError(f'{label} reinforcement panel does not overlap the structure. Adjust panel Z or add connecting braces.')
        candidate=fuse([body,panel])
        if not _valid_solid(candidate):raise ValueError(f'{label} reinforcement panel cannot form one valid frame solid.')
        body=candidate
    top=max(p.prop_z,p.post_h,p.motor_pad_h,p.bridge_h+p.rib_h,p.support_h+p.rib_h)+2
    bottom=min(-.1,base-.1,model.guard_bottom(p)-.1)
    if p.support_overrides:
        bb=_shape_bounds(body);top=max(top,bb.ZMax+.2);bottom=min(bottom,bb.ZMin-.1)
    fill_bounds=model.infill_bounds(p)
    if tie_top is not None:
        # Include tie material in all existing screw and motor bore cuts.
        fill_bounds=(min(fill_bounds[0],tie_bottom),max(fill_bounds[1],tie_top)) if fill_bounds else (tie_bottom,tie_top)
    if fill_bounds:
        bottom=min(bottom,fill_bounds[0]-.1);top=max(top,fill_bounds[1]+.2)
    if p.motor_screw_protection:bottom=min(bottom,base-p.motor_foot_h-.1)
    for motor,(x,y) in ms.items():
        if model.lobed_bore(p):
            V,P=_api()
            edges=[P.Arc(*(V(x+u,y+v,bottom) for u,v in arc)).toShape()
                   for arc in model.bore_arcs(p,motor)]
            cuts.append(P.Face(P.Wire(edges)).extrude(V(0,0,top-bottom-.1)))
        elif p.motor_bore>0:cuts.append(cylinder(x,y,bottom,p.motor_bore/2,top-bottom-.1))
        for dx,dy in model.holes(p,motor):cuts.append(cylinder(x+dx,y+dy,bottom,p.motor_hole/2,top-bottom-.1))
        if p.motor_screw_protection:
            for dx,dy in model.holes(p,motor):
                cuts.append(cylinder(x+dx,y+dy,base-p.motor_foot_h-.1,p.motor_head_d/2,p.motor_foot_h+.1))
    aio_bottom=bottom
    for x,y in ps.values():
        if model.top_fastening(p):
            # Keep a solid web between opposed pilots; no nut or lower
            # through hole is needed for the AIO/canopy stack.
            top=max(p.post_h,fill_bounds[1] if fill_bounds else p.post_h)
            cuts.append(cylinder(x,y,p.post_h-p.post_top_depth,p.post_pilot_d/2,top-p.post_h+p.post_top_depth+.1))
            if model.separate_holder_screws(p):
                cuts.append(cylinder(x,y,aio_bottom,p.post_pilot_d/2,p.post_bottom_depth-aio_bottom))
        else:
            cuts.append(cylinder(x,y,aio_bottom,p.post_hole/2,max(p.post_h,fill_bounds[1] if fill_bounds else p.post_h)-aio_bottom+.1))
    if cuts:body=refined(body.cut(fuse(cuts)))
    if model.outer_support(p):body=_clean_exterior_ducts(p,body)
    if not _valid_solid(body):
        detail='invalid topology' if len(body.Solids)==1 else f'{len(body.Solids)} disconnected solids'
        raise ValueError(f'Main frame (without battery holder) has {detail}. Check structural links and guard flares.')
    # Validate the unmodified main frame independently of battery mounting.
    refs=references(p)
    for role,ref in refs.items():
        if role=='WhoopBattery' or _bounds_separated(body,ref):continue
        overlap=body.common(ref)
        if not overlap.isNull() and _shape_volume(overlap)>1e-5:
            if role=='WhoopAIO':raise aio_clearance_error(p,body,overlap)
            raise ValueError(f'Printable frame intersects propeller clearance discs ({_shape_volume(overlap):.3f} mm³). Adjust mounting or structural geometry.')
    if not p.battery_enabled:return Assembly(body,{},refs)
    integrated=model.integrated_battery_holder(p)
    nominal=body if model.duct_ladder_holder(p) else _battery_holder(p,integrated=integrated)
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
    if p.battery_align_motor_pads:
        if _clash(body,refs['WhoopBattery'])>1e-5:
            raise ValueError('Flat holder alignment: battery intersects the main frame. Adjust motor-pad height, battery dimensions or interfering links.')
        if not integrated and _clash(body,nominal)>1e-5:
            raise ValueError('Flat holder alignment: screw-on holder intersects the frame. Adjust the holder or frame; automatic lowering is disabled in this mode.')
        drop=0.
    else:drop=_holder_drop(p,body,nominal)
    if drop:refs['WhoopBattery']=_battery_reference(p,drop)
    holder=_battery_holder(p,drop,body,integrated) if drop or model.duct_ladder_holder(p) else nominal
    if p.battery_align_motor_pads and abs(holder.BoundBox.ZMin-model.pad_bottom(p))>1e-5:
        raise ValueError('Flat holder alignment: a holder attachment extends below the motor-pad plane. Adjust duct or AIO attachment geometry.')
    # Keep every clearance check active, with the exact interfering part.
    for role,ref in refs.items():
        overlap=_clash(holder,ref)
        if overlap>1e-5:
            raise ValueError(f'Battery holder intersects {role.removeprefix("Whoop")} envelope ({overlap:.3f} mm³). Check battery position, band spacing and shared AIO mounts.')
    if _clash(body,refs['WhoopBattery'])>1e-5:
        raise ValueError('Battery intersects the main frame even after underside clearance adjustment.')
    if integrated:
        if shields and (not model.duct_ladder_holder(p) or any(_clash(holder,shield)>1e-7 for shield in shields)):
            holder=_clip_to_guard_shields(holder,shields,'Integrated battery holder')
        combined=_integrated_union(body,holder)
        if model.outer_support(p):combined=_clean_exterior_ducts(p,combined)
        if not _valid_solid(combined):
            raise ValueError('Integrated frame lost its connected solid during duct clearance cleanup.')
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
    token=_shape_checks.set(OrderedDict())
    try:
        with model.evaluation_scope(p):
            return _build_assembly(p,frame_cache)
    finally:_shape_checks.reset(token)


def _build_assembly(p,frame_cache):
    assembly=_build_frame_assembly(p) if frame_cache is None else frame_cache.get(p)
    if p.canopy_style!='None':
        from . import canopy as c
        if p.canopy_style==model.SPLIT_CANOPY:
            canopy,cradle=c.teardrop.build_pair(p)
            for role,shape in {'frame':assembly.body,**assembly.holders,**assembly.refs}.items():
                if _clash(cradle,shape)>1e-5:raise ValueError(f'Cradle intersects {role}. Check camera height and AIO clearance.')
        else:raise ValueError("Unsupported canopy style. Reload the design.")
        camera=c.camera_envelope(p)
        for role,shape in {'frame':assembly.body,**assembly.holders,**assembly.refs}.items():
            if _clash(canopy,shape)>1e-5:raise ValueError(f'Canopy intersects {role}. Adjust canopy / camera height and placement.')
            if _clash(camera,shape)>1e-5:raise ValueError(f'Camera intersects {role}. Adjust camera position or tilt.')
        assembly.holders['WhoopCanopy']=canopy
        if p.canopy_style==model.SPLIT_CANOPY:assembly.holders['WhoopCradle']=cradle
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
