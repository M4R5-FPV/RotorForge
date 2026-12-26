"""Faceted vented hood and top-loading camera channels. Front is +Y."""
import math
from dataclasses import replace
from . import geometry as g, parameters as m
from .canopy_structure import side_axis, side_bore, point, seat, camera_parts, _local_box, _axis_cyl

SHARED = ('Left','Right','Front')


class Design:
    def __init__(self,p):
        self.p=p
        self.posts=m.posts(p)
        self.x,self.y=p.aio_x,p.aio_y
        self.floor=seat(p)
        self.land=self.floor+p.canopy_cradle_h
        self.top=self.land+p.canopy_tab_h
        self.r=p.canopy_tab_d/2
        self.span=self.posts['Front'][1]-self.y
        self.wall=max(p.canopy_wall,p.canopy_strip_h)
        self.height=p.camera_z-p.canopy_gap
        self.slot=p.camera_w/2+p.canopy_fit
        self.depth=p.camera_d/2+p.canopy_fit+.02
        self.lens=p.camera_lens_d/2+.45
        if abs(p.aio_rotation-45)>1e-5 or self.span<15:
            raise ValueError('Use a diamond AIO at 45° with at least 30 mm between opposing posts.')
        if self.height-math.hypot(p.camera_h/2,p.camera_d/2)<p.canopy_cradle_h+.1:
            raise ValueError('Raise the camera centre to clear the cradle plate.')
        if self.r<p.post_hole/2+.55 or self.slot<2:
            raise ValueError('Check mounting diameter and camera width.')

        # Share the actual wall footprint with the plate and both uprights.
        screws=m.camera_side_fastening(p)
        self.inner=self.slot if screws else self.slot-1.14
        self.outer=self.slot+p.canopy_cradle_wall
        self.rear=-2.3
        if screws:
            lower=replace(p,camera_side_z=m.camera_hole_offsets(p)[0])
            self.rear=min(self.rear,side_axis(lower)[1]-self.y-m.camera_support_width(p)/2-.85)
        if self.outer+abs(p.camera_x)>self.span-4:
            raise ValueError('Camera supports are too close to the side mounting posts.')

    def plate(self):
        # Each segment ends in a straight line or a three-point circular arc.
        a=self.span
        b=a+1.45
        cx=self.p.camera_x
        left,right=cx-self.outer,cx+self.outer
        rear=self.rear
        # The return arcs begin at the two outside corners of the feet.
        mid=(rear-2.35)/2+.625
        return [((-a,-2.35),),((-a-2.32,0),(-b,1.85)),((-1.85,b),),
                ((0,a+2.32),(1.85,b)),((b,1.85),),((a+2.32,0),(a,-2.35)),
                (((a+right)/2,mid),(right,rear)),((cx+self.inner,rear),),((cx+4.5,4.7),),
                ((cx,8.2),(cx-4.5,4.7)),((cx-self.inner,rear),),((left,rear),),
                (((left-a)/2,mid),(-a,-2.35))]

    def rows(self,inside=False):
        p=self.p
        extra=self.height-10.5+(p.camera_h-14)/2+p.canopy_hood_extra-.8
        wide=(p.camera_w-11)/2+p.canopy_cradle_clearance-.18+abs(p.camera_x)
        if m.camera_side_fastening(p) and p.camera_side_pitch:
            wide+=1.75
        lead=p.camera_y-3
        low=max(0.,(30-p.camera_tilt)/30)
        high=max(0.,(p.camera_tilt-30)/35)
        # Ruled octagons preserve the folded shoulder and flat crown.
        for i,(z,w,f,b,h,j) in enumerate((
            (p.canopy_cradle_h,14.65,15.7,-15.6,8.9,8.8),
            (4.1,11.7,15.15,-13.95,5.5,5.85),
            (16.65,9.05,8.63,-6.95,2.35,2.85),
            (20.5,6.2,6.35,-3.35,1.55,1.65))):
            if i<2:
                limit=self.span-m.aio_access_radius(p)-.08
                f=min(f,limit)
                b=max(b,-limit)
            if i>=2:
                z+=extra
                w+=wide
                f+=lead+.85*high+low*(3.7 if i==2 else 4.1)
                if m.camera_side_fastening(p) and p.camera_side_pitch:
                    f+=min(2.,max(0.,p.camera_tilt-30)*.28)
                b+=lead-3.8*high
            if m.camera_side_fastening(p) and p.camera_side_pitch:
                h-=(2.0,2.2,.95,0.)[i]
            if inside:
                z-=(.70,.45,.47,.92)[i]*self.wall
                w-=.94*self.wall
                f-=.85*self.wall
                b+=.88*self.wall
                h-=.45*self.wall
                j-=.45*self.wall
            if w<=max(h,j) or min(h,j)<=0 or f-b<=h+j:
                raise ValueError('Camera or wall dimensions exceed the vented shell profile.')
            yield [(self.x+x,self.y+y,self.floor+z) for x,y in (
                (-w+h,f),(w-h,f),(w,f-h),(w,b+j),(w-j,b),(-w+j,b),(-w,b+j),(-w,f-h))]


def _round(shape,axis,r):
    edges=[e for e in shape.Edges if abs(e.tangentAt(0).dot(axis))>.99999]
    return shape.makeFillet(r,edges)


def _plate(d):
    V,P=g._api()
    def v(pt):return V(d.x+pt[0],d.y+pt[1],d.floor)
    sections=d.plate()
    prev=v(sections[0][0])
    edges=[]
    for seg in sections[1:]:
        end=v(seg[-1])
        edges.append(P.makeLine(prev,end) if len(seg)==1 else P.Arc(prev,v(seg[0]),end).toShape())
        prev=end
    plate=P.Face(P.Wire(edges)).extrude(V(0,0,d.p.canopy_cradle_h))
    end=d.span-3.43
    holes=[([(s*8.4,.15),(s*end,.15),(s*8.4,end-8.15)],.78) for s in (-1,1)]
    holes.append(([(-4.8,10.25),(4.8,10.25),(0,d.span-2.63)],1.03))
    for poly,r in holes:
        tool=g.prism([(d.x+x,d.y+y) for x,y in poly],d.floor-1,d.p.canopy_cradle_h+2)
        plate=plate.cut(_round(tool,V(0,0,1),min(r,(d.span-14)*.3)))
    return plate


def screw_heads(d):
    # Low-profile head envelope, measured outward from the cradle seat.
    p=d.p
    for up in m.camera_hole_offsets(p):
        for sign in (-1,1):
            yield side_bore(replace(p,camera_side_z=up),sign,p.camera_side_hole*.9,d.slot+p.canopy_cradle_wall,1.)

def _screw_channels(d):
    """Two ears attached to the existing L/R/front plate, assembled before the hood."""
    p=d.p
    m.check_camera_axis(p)
    V,P=g._api()
    axes=[replace(p,camera_side_z=up) for up in m.camera_hole_offsets(p)]
    cx,y,z=side_axis(axes[0])
    t=p.canopy_cradle_wall
    r=p.camera_side_hole/2+max(1.1,2*p.extrusion)
    half=m.camera_support_width(p)/2
    rear=d.y+d.rear
    if z-r<=d.land+.4:raise ValueError('Raise the camera screw axis above the cradle plate.')
    # The upper and lower bores rotate as a pair about the optical centre.
    a=cx+d.slot
    def leg(coords):
        points=[V(a,u,v) for u,v in coords]
        return P.Face(P.makePolygon(points+[points[0]])).extrude(V(t,0,0))
    # Run the entire footprint down to the underside. Keep a short vertical
    # rear face above the plate before the support tapers to the lower bore.
    front=y+half+.85
    pieces=[leg([(rear,d.floor),(front,d.floor),(front,d.land),
                 (y+half,z),(y-half,z),(rear,d.land+.45)])]
    if half<=r+1e-6:
        if p.camera_side_pitch:
            pieces.append(_local_box(p,d.slot,p.camera_side_y-r,axes[0].camera_side_z,t,2*r,p.camera_side_pitch))
        pieces.extend(side_bore(axis,1,r,d.slot,t) for axis in axes)
    elif p.camera_side_pitch:
        # Widen perpendicular to the tilted line of screws, without moving
        # the axes or increasing the height above the upper screw.
        strap=_local_box(p,d.slot,p.camera_side_y-half,axes[0].camera_side_z-r,
                         t,2*half,p.camera_side_pitch+2*r)
        pieces.append(_round(strap,V(1,0,0),r))
    else:
        # Keep the vertical clearance of the round pad and broaden its crown.
        end=half-r
        pieces.append(leg([(y-end,z-r),(y+end,z-r),(y+end,z+r),(y-end,z+r)]))
        for shift in (-end,end):
            pieces.append(P.makeCylinder(r,t,V(a,y+shift,z),V(1,0,0)))
    ear=g.fuse(pieces)
    for axis in axes:
        ear=g.refined(ear.cut(side_bore(axis,1,p.camera_side_hole/2,d.slot-.5,t+1)))
    return [ear,ear.mirror(V(cx,0,0),V(1,0,0))],[]


def _channels(d):
    if m.camera_side_fastening(d.p):return _screw_channels(d)
    V,P=g._api()
    p=d.p
    a=d.slot
    t=p.canopy_cradle_wall
    def yz(x,w,pts,r,root=False):
        vs=[V(d.x+p.camera_x+x,d.y+y,d.floor+z) for y,z in pts]
        wall=P.Face(P.makePolygon(vs+[vs[0]])).extrude(V(w,0,0))
        if root:
            # Only the upper transitions are rounded. A fillet across the
            # seating plane would leave an undercut above the plate.
            edges=[e for e in wall.Edges if abs(e.tangentAt(0).x)>.99999
                   and e.BoundBox.ZMin>d.land+1.]
            return wall.makeFillet(r,edges)
        return _round(wall,V(1,0,0),r)
    def corner(y,z):
        # Rotate the upper ends of the guide with the selected camera tilt.
        angle=math.radians(p.camera_tilt-30)
        c,s=math.cos(angle),math.sin(angle)
        return (p.camera_y+c*(y-3)-s*(z-10.5),d.height+s*(y-3)+c*(z-10.5))
    wall=yz(d.inner,d.outer-d.inner,[(d.rear,0),(10.9,0),(10.9,6.15),
                          corner(6.25,14.2),corner(4.4,15.25),corner(-2.16,11.46),(d.rear,p.canopy_cradle_h+.6)],.67,root=True)
    pocket=_local_box(p,-a,-d.depth,-p.camera_h/2-.1,2*a,2*d.depth,p.camera_h+12)
    wall=wall.cut(pocket).cut(_axis_cyl(p,p.camera_lens_d/2+.18,p.camera_d/2-.1,20))
    wall=wall.cut(yz(a-1.6,t+3,[(5.5,2.1),(9.65,2.1),(9.65,4.6)],.4))
    x=d.x+p.camera_x
    sides=[wall,wall.mirror(V(x,0,0),V(1,0,0))]
    # Two flexible contact ribs per side. Only these enter the nominal body.
    axis=V(*point(p,0,0,1))-V(*point(p,0,0,0))
    ribs=[]
    for sign in (-1,1):
        for y in (-1,1):
            start=point(p,sign*(a+.37),y*p.camera_d*.27857,-p.camera_h/2+1)
            ribs.append(P.makeCylinder(.52,p.camera_h*.57143,V(*start),axis))
    return sides,ribs


def _vent(centre,u,v,through,shape,length,width):
    """Extrude a vent along the tool axis, using in-plane unit vectors."""
    V,P=g._api()
    a,b=length/2,width/2
    def pos(x,y):return centre+u*x+v*y
    if shape=='Circles':
        return P.makeCylinder(b,through.Length,centre,through*(1/through.Length))
    if shape=='Ellipses':
        edge=P.Ellipse(pos(a,0),pos(0,b),centre).toShape()
        wire=P.Wire([edge])
    elif shape=='Rounded slots':
        h=a-b
        wire=P.Wire([P.makeLine(pos(-h,b),pos(h,b)),
                     P.Arc(pos(h,b),pos(a,0),pos(h,-b)).toShape(),
                     P.makeLine(pos(h,-b),pos(-h,-b)),
                     P.Arc(pos(-h,-b),pos(-a,0),pos(-h,b)).toShape()])
    else:
        if shape=='Hexagons':
            pts=[(-a,0),(-a*.6,b),(a*.6,b),(a,0),(a*.6,-b),(-a*.6,-b)]
        elif shape=='Rectangles':
            pts=[(-a,-b),(a,-b),(a,b),(-a,b)]
        else:
            raise ValueError('Unknown vent shape.')
        wire=P.makePolygon([pos(x,y) for x,y in pts+[pts[0]]])
    return P.Face(wire).extrude(through)


def side_layout(d,fitted=None):
    """Side elevation in YZ. Return panel polygons or standard vent centres."""
    p=d.p
    k=p.canopy_vent_scale
    if not k or p.canopy_side_shape=='Closed' or not p.canopy_side_count:return []
    lo,hi=list(d.rows())[1:3]
    bottom,top=lo[2][2],hi[2][2]
    web=max(.9,2*p.extrusion)
    count=p.canopy_side_rows
    def limits(z):
        f=(z-bottom)/(top-bottom)
        return tuple(lo[i][1]+f*(hi[i][1]-lo[i][1]) for i in (3,2))
    def clamp(v,a,b):return max(a,min(b,v))
    if p.canopy_side_shape=='Follow panel':
        inset=p.canopy_panel_inset
        available=top-bottom-2*inset
        auto=not p.canopy_panel_height
        if auto:
            while count>1 and (available-(count-1)*web)*k/count<.9:count-=1
        height=min(available,p.canopy_panel_height or (available-(count-1)*web)/count)*k
        if height<.9:return []
        travel=(available-height)/2
        # Only Auto distributes the pattern. Manual height anchors the original row.
        rise=(count-1)*(height+web) if auto else 0.
        shift=clamp(p.canopy_side_z,-travel+rise/2,travel-rise/2)
        dz=shift-rise/2
        zc=(bottom+top)/2+dz
        # Both ends stay inside the sloping facet. Preserve the divider
        # thickness while tapering individual windows with the panel.
        rows=[]
        for z in (zc-height/2,zc+height/2):
            a,b=limits(z)
            rows.append((z,(a+b)/2,(b-a-2*inset)*k))
        for n in range(min(5,p.canopy_side_count),0,-1):
            gaps=(n-1)*web
            capacity=[(width-gaps)/n for z,mid,width in rows]
            if min(capacity)<.95:continue
            length=p.canopy_panel_length*k
            if length>capacity[0]+1e-8 and n>1:continue
            factor=min(1.,length/capacity[0]) if length else 1.
            factor=max(factor,.95/min(capacity))
            sizes=[v*factor for v in capacity]
            room=min((width-gaps-n*size)/2 for (_,_,width),size in zip(rows,sizes))
            dy=clamp(p.canopy_side_y,-max(0.,room),max(0.,room))
            windows=[]
            lengths=[]
            for row in range(count):
                lift=row*(height+web)
                if rows[1][0]+lift>top-inset+1e-8:break
                edges=[]
                for (z,mid,width),size in zip(rows,sizes):
                    a,b=limits(z+lift)
                    # Scale only the open lengths, reserving full-width webs.
                    ratio=min(1.,((b-a-2*inset)*k-gaps)/(width-gaps))
                    if size*ratio<.95-1e-8:break
                    length=size*ratio
                    start=(a+b)/2+dy*ratio-(n*length+gaps)/2
                    edges.append((start,length,z+lift))
                if len(edges)!=2:break
                lengths.append(edges[0][1])
                def ends(i,edge):
                    start,size,z=edge
                    y=start+i*(size+web)
                    return [(y,z),(y+size,z)]
                windows.extend(ends(i,edges[0])+ends(i,edges[1])[::-1] for i in range(n))
            if fitted is not None:
                fitted.update(height=height,length=sizes[0],lengths=lengths,y=dy,z=shift,
                              rows=len(lengths),web=web)
            return windows
        return []
    s,c=math.sin(math.radians(27)),math.cos(math.radians(27))
    w=p.canopy_side_width*k
    zc=d.floor+10.6
    if p.canopy_side_shape=='Circles':
        dy=dz=w/2
        pitch=w+web
    else:
        length=p.canopy_side_length*k
        dy=(s*length+c*w)/2
        dz=(c*length+s*w)/2
        pitch=(w+web)/c
    if bottom+.7+dz>top-.7-dz:return []
    origin=zc
    zc=clamp(origin+p.canopy_side_z,bottom+.7+dz,top-.7-dz)
    lower,upper=limits(zc-dz),limits(zc+dz)
    a,b=max(lower[0],upper[0]),min(lower[1],upper[1])
    a+=dy+.85
    b-=dy+.85
    n=min(5,p.canopy_side_count,1+math.floor((b-a)/pitch))
    if n<1:return []
    step=min(max(3.,pitch),(b-a)/max(1,n-1))
    half=step*(n-1)/2
    neutral=clamp(d.y-1.3,a+half,b-half)
    centre=clamp(neutral+p.canopy_side_y,a+half,b-half)
    windows=[]
    for row in range(count):
        z=zc+row*(2*dz+web)
        if z+dz>top-.7+1e-8:break
        low,high=limits(z-dz),limits(z+dz)
        left,right=max(low[0],high[0])+.85,min(low[1],high[1])-.85
        scale=min(1.,(right-left)/(b-a+2*dy))
        # Keep the original centre spacing for slanted cuts so their webs
        # cannot get thinner when the individual profiles narrow.
        room=(right-left)/2-half-dy*scale
        if room < -1e-8 or w*scale<min(w,p.extrusion):break
        mid=(left+right)/2+clamp((centre-(a+b)/2)*scale,-room,room)
        windows.extend((mid-half+i*step,z,scale) for i in range(n))
    if fitted is not None:fitted.update(y=centre-neutral,z=zc-origin,rows=len(windows)//n,web=web)
    return windows


def fin_profiles(d, fitted=None):
    """Planar side faces of swept fins, shared by the sketch and solid."""
    p=d.p
    if p.canopy_fin_style=='None':return []
    rows=list(d.rows())
    crown=rows[-1]
    z=crown[0][2]
    edge=crown[4][1]
    h=p.canopy_fin_height
    w=p.canopy_fin_thickness
    twin=p.canopy_fin_style=='Twin fins'
    # Keep both ends inside the flat part of the crown in plan.
    room=min(crown[4][0],crown[1][0])-d.x-.18
    rear_w=min(max(.8,p.canopy_fin_rear_width or w),room-.45 if twin else 2*room)
    if min(w,rear_w)<.8 or max(w,rear_w)>(room-.45 if twin else 2*room):
        raise ValueError('Reduce fin thickness or increase roof width.')
    offset=min(3.35,room-max(w,rear_w)/2) if twin else 0.
    tail=offset
    if twin and p.canopy_fin_spacing:
        tail=min(room-rear_w/2,max(rear_w/2+.45,p.canopy_fin_spacing/2))
    overlap=min(.3,d.wall*.5)
    # Interpolate the actual folded shell under the rear end of the fin.
    spine=[(r[4][1],r[4][2]) for r in reversed(rows[1:])]
    def roof(y):
        if y>=edge:return z
        for (a,za),(b,zb) in zip(spine,spine[1:]):
            if b<=y<a:return za+(zb-za)*(a-y)/(a-b)
        return spine[-1][1]
    min_z=d.top+1.
    vents=m.rear_vent_rows(p)
    if vents:
        min_z=max(min_z,d.floor+max(vents)+p.canopy_rear_width*p.canopy_vent_scale/2+.8)
    # Distance above the inclined antenna axis in side elevation. Allow
    # twins to straddle the full bore plus a radial clearance of 0.5 mm.
    guard=0.
    if m.antenna_enabled(p):
        from .canopy_antenna import exit_point,direction
        _,ay,az=exit_point(d)
        _,negcos,sine=direction(p)
        lateral=max(0.,min(offset-w/2,tail-rear_w/2))
        guard=math.sqrt(max(0.,(p.canopy_antenna_bore/2+.5)**2-lateral**2))
    def clear(y,height):
        return not guard or (height-az)*(-negcos)+(y-ay)*sine>=guard
    def safe(y):
        base=roof(y)-overlap
        return base>=min_z and clear(y,base)
    rear=max(edge-p.canopy_fin_extension,spine[-1][0]+.1)
    if not safe(rear):
        low,high=rear,edge+1.
        if not safe(high):raise ValueError('Lower the VTX hole to leave space for the fin.')
        for _ in range(32):
            mid=(low+high)/2
            if safe(mid):high=mid
            else:low=mid
        rear=high
    # Avoid a near-zero edge where a root happens to end on a fold.
    for y,_ in spine[:-1]:
        if 0<y-rear<.02:rear=y
    front=max(crown[0][1]-p.canopy_fin_setback,edge+2.,rear+4.)
    if front>crown[0][1]+1e-7:raise ValueError('Increase roof length for the fins.')
    length=front-rear
    tip=max(rear-min(.28*length,3.2),d.y-d.span+m.aio_access_radius(p)+.25)
    if guard:
        tip=max(tip,ay+(guard+(z+h-az)*negcos)/sine)
    if tip>rear-.4:raise ValueError('Reduce fin extension to clear the antenna or screw.')
    if fitted is not None:
        fitted.update(setback=crown[0][1]-front,extension=edge-rear,width=rear_w,spacing=2*tail)
    profile=[(front,z-overlap),(front-.12*length,z+.28*h),
             (rear+.06*length,z+h),(tip,z+h),(rear,z+.16*h),
             (rear,roof(rear)-overlap)]
    profile.extend((y,height-overlap) for y,height in reversed(spine) if rear<y<front)
    # Locate the visible leading edge at the requested roof coordinate.
    if p.canopy_fin_setback!=.65 or p.canopy_fin_extension!=-.65:
        profile.append(profile[0])
        profile[0]=(front,z)
    def side(sign,hand):
        points=[]
        for y,height in profile:
            f=(front-y)/(front-tip)
            centre=offset+f*(tail-offset)
            width=w+f*(rear_w-w)
            points.append((d.x+sign*centre+hand*width/2,y,height))
        return points
    return [(side(s,-1),side(s,1)) for s in ((-1,1) if twin else (0,))]


def _fins(d):
    V,P=g._api()
    for left,right in fin_profiles(d):
        # Round the side elevation before intersecting it with the plan
        # taper. This keeps the fillet cylindrical even on flared tails.
        a=[V(d.x-20,y,z) for x,y,z in left]
        blank=P.Face(P.makePolygon(a+[a[0]])).extrude(V(40,0,0))
        tips=[e for e in blank.Edges if e.BoundBox.ZMin>a[2].z-.01 and e.BoundBox.XLength>39]
        blank=blank.makeFillet(min(.55,d.p.canopy_fin_height*.14),tips)
        def end(side,i,j):
            x,y,_=side[i]
            u,v,_=side[j]
            return x+.1*(x-u),y+.1*(y-v)
        plan=[end(left,0,3),end(left,3,0),end(right,3,0),end(right,0,3)]
        fin=blank.common(g.prism(plan,d.floor,a[2].z-d.floor+1))
        if not g._valid_solid(fin):raise ValueError('Invalid fin. Check roof dimensions.')
        yield fin


def _openings(d):
    V,P=g._api()
    p=d.p
    if m.antenna_enabled(p):
        from .canopy_antenna import bore
        yield bore(d)
    k=p.canopy_vent_scale
    if k<=0:return
    for z in m.rear_vent_rows(p):
        yield _vent(V(d.x,d.y-22,d.floor+z),V(1,0,0),V(0,0,1),V(0,21,0),
                    p.canopy_rear_shape,p.canopy_rear_length*k,p.canopy_rear_width*k)
    for item in side_layout(d):
        if p.canopy_side_shape=='Follow panel':
            vs=[V(d.x-30,y,z) for y,z in item]
            tool=P.Face(P.makePolygon(vs+[vs[0]])).extrude(V(60,0,0))
            yield _round(tool,V(1,0,0),min(.68,.21*min((a-b).Length for a,b in zip(vs,vs[1:]+vs[:1]))))
        else:
            y,z,scale=item
            s,c=math.sin(math.radians(27)),math.cos(math.radians(27))
            tool=_vent(V(d.x-30,y,z),V(0,s,c),V(0,c,-s),V(60,0,0),
                        p.canopy_side_shape,p.canopy_side_length*k,p.canopy_side_width*k)
            if scale<1.-1e-8:
                import FreeCAD
                matrix=FreeCAD.Matrix()
                matrix.A22=scale
                matrix.A24=y*(1-scale)
                tool=tool.transformGeometry(matrix)
            yield tool


def _tab_gussets(d,angle):
    """Two tapered shoulders, with an open centre for the driver or nut."""
    V,P=g._api()
    # Find this facet's outer edge at the first fold, in tab-local coordinates.
    rows=list(d.rows())
    a=math.radians(angle)
    def reach(row):
        return max((y-d.y)*math.cos(a)-(x-d.x)*math.sin(a) for x,y,z in row)
    root=reach(rows[1])
    crest=rows[1][0][2]
    if crest<d.top+.5:
        # Thick tabs may already cover the fold. Join the next panel instead.
        crest=d.top+.9
        k=(crest-rows[1][0][2])/(rows[2][0][2]-rows[1][0][2])
        root+=(reach(rows[2])-root)*k
    clearance=m.aio_access_radius(d.p)+.06
    inner=max(2.85,clearance+.45)
    outer=max(5.25,inner+1.15)
    toe=max(2.65,clearance+.85)
    for sign in (-1,1):
        def section(v,lo,hi,z):
            pts=[V(d.x+sign*u,d.y+v,h) for u,h in
                 ((lo,d.land),(hi,d.land),(hi,z),(lo,z))]
            return P.makePolygon(pts+[pts[0]])
        # Bury the upper end in the wall and carry the foot to the seating
        # plane so the ramp has no unsupported lip beside the original tab.
        rib=P.makeLoft([section(root-.35,inner,outer,crest+.1),
                        section(d.span-.1,clearance,toe,d.top)],True,True)
        rib.rotate(V(d.x,d.y,0),V(0,0,1),angle)
        yield rib


def _hood(d):
    V,P=g._api()
    p=d.p
    def loft(inside):
        wires=[]
        for row in d.rows(inside):
            wires.append(P.makePolygon([V(*v) for v in row+[row[0]]]))
        return P.makeLoft(wires,True,True)
    parts=[loft(False),_spacer(d,'Rear')]
    for name,angle in zip(('Left','Right','Front','Rear'),(90,-90,0,180)):
        x,y=d.posts[name]
        end=d.span+1.07
        tab=g.prism([(d.x+u,d.y+v) for u,v in [(-4.8,12),(4.8,12),(2.18,end),(-2.18,end)]],d.land,p.canopy_tab_h)
        tab=_round(tab,V(0,0,1),.88)
        tab.rotate(V(d.x,d.y,0),V(0,0,1),angle)
        parts.extend(_tab_gussets(d,angle))
        parts.extend([tab,g.cylinder(x,y,d.land,d.r,p.canopy_tab_h)])
    parts.extend(_fins(d))
    shell=g.fuse(parts).cut(loft(True))
    shell=shell.cut(_axis_cyl(p,d.lens,0,p.camera_lens_l+30))
    for tool in _openings(d):shell=shell.cut(tool)
    return _bore(d,shell,d.posts)


def _bore(d,shape,names):
    p=d.p
    for name in names:
        x,y=d.posts[name]
        shape=shape.cut(g.cylinder(x,y,0,p.post_hole/2,d.top+1))
    return g.refined(shape)


def _spacer(d,name):
    x,y=d.posts[name]
    z=m.canopy_spacer_base(d.p,x,y)
    return g.cylinder(x,y,z,min(d.r,max(d.p.post_hole/2+.45,d.p.post_d/2)),
                      (d.land if name=='Rear' else d.floor)-z+.12)


def build_pair(p):
    d=Design(p)
    sides,ribs=_channels(d)
    base=g.fuse([_plate(d),*sides,*[_spacer(d,k) for k in SHARED]])
    body,lens=camera_parts(p)
    if g._clash(base,body)>1e-5:
        raise ValueError('Camera touches channel walls. Adjust tilt, position or height.')
    cradle=_bore(d,g.fuse([base,*ribs]),SHARED)
    shell=_hood(d)
    if p.canopy_fin_style!='None' and shell.BoundBox.ZMax<list(d.rows())[-1][0][2]+p.canopy_fin_height-.01:
        raise ValueError('Fin did not join the roof. Check fin dimensions.')
    for label,q in [('Cradle',cradle),('Shell',shell)]:
        if not g._valid_solid(q):
            raise ValueError(label+' disconnected or invalid. Check dimensions and camera angle.')
    if g._clash(cradle,lens)>1e-5 or any(g._clash(shell,q)>1e-5 for q in (cradle,body,lens)):
        if m.camera_side_fastening(p) and g._clash(shell,cradle)>1e-5:
            raise ValueError('Camera supports touch the shell. Reduce screw support width or cradle wall thickness.')
        raise ValueError('Camera or channels touch the hood. Check tilt and camera position.')
    if m.camera_side_fastening(p):
        for head in screw_heads(d):
            if g._clash(head,shell)>1e-5:
                raise ValueError('Camera screw head touches the shell. Reduce cradle wall thickness or move the camera.')
    for x,y in d.posts.values():
        tool=g.cylinder(x,y,d.top+.001,m.aio_access_radius(p),d.height+20)
        if any(g._clash(tool,q)>1e-5 for q in (shell,cradle,body,lens)):
            raise ValueError('Screw access blocked. Check AIO pitch and camera placement.')
    return shell,cradle


def build(p):return build_pair(p)[0]


def insertion_clearance(p):
    d=Design(p)
    return [_local_box(p,-d.slot,-d.depth,-p.camera_h/2,2*d.slot,2*d.depth,p.camera_h+15)]


def cradle_paths(p):
    d=Design(p)
    yield [(d.x+x,d.y+y,d.floor) for seg in d.plate() for x,y in seg]


def layout(p):
    d=Design(p)
    paths=[row+[row[0]] for row in d.rows()]
    if m.antenna_enabled(p):
        from .canopy_antenna import outline
        paths.append(outline(d))
    for left,right in fin_profiles(d):
        paths.append(left[:4]+right[:4][::-1]+[left[0]])
    return d.lens,p.camera_d/2+3,paths
