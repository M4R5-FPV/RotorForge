"""Parametric four-point lens mount with paired curved ribs."""
import math
from . import geometry as g, parameters as m
from .canopy_structure import *
from .canopy_structure import _axis_cyl, _local_box


def _lerp(a,b,t): return tuple(x+(y-x)*t for x,y in zip(a,b))
def _bezier(pts,t):
    p=list(pts)
    while len(p)>1:p=[_lerp(a,b,t) for a,b in zip(p,p[1:])]
    return p[0]


def _base_paths(p):
    cx,cy=p.aio_x,p.aio_y
    pts=sorted(mount_points(p).values(),key=lambda q:math.atan2(q[1]-cy,q[0]-cx))
    paths=[]
    for u,v in zip(pts,pts[1:]+pts[:1]):
        mid=_lerp(u,v,.5);q=_lerp(mid,(cx,cy),p.canopy_arch_base_curve*.78)
        paths.append([_bezier((u,q,v),i/40) for i in range(41)])
    return paths


def _base(p,paths):
    width=max(p.canopy_rail,p.post_hole+.65)
    parts=[]
    for x,y in mount_points(p).values():
        parts.extend([g.cylinder(x,y,seat(p),p.canopy_tab_d/2,p.canopy_tab_h),mounting_spacer(p,x,y)])
    for path in paths:
        left=[];right=[]
        for i,(x,y) in enumerate(path):
            a,b=path[max(0,i-1)],path[min(len(path)-1,i+1)];dx,dy=b[0]-a[0],b[1]-a[1];L=math.hypot(dx,dy)
            # Slightly widened attachment at the post, narrow in the middle.
            r=width/2+(max(0,p.canopy_tab_d-width)/2)*abs(2*i/(len(path)-1)-1)**3
            left.append((x-dy/L*r,y+dx/L*r));right.append((x+dy/L*r,y-dx/L*r))
        V,P=g._api();z=seat(p);l=[V(x,y,z) for x,y in left];r=[V(x,y,z) for x,y in right]
        wire=P.Wire([g._smooth_edge(l),P.makeLine(l[-1],r[-1]),g._smooth_edge(r[::-1]),P.makeLine(r[0],l[0])])
        parts.append(P.Face(wire).extrude(V(0,0,p.canopy_tab_h)))
    return g.fuse(parts)


def _root(p,paths,sign,front):
    """Place the rib foot near its end fastener, on the actual curved base.

    Use a fraction of the mount span rather than the lens radius: moving or
    resizing the camera must not pull the feet away from the fasteners.
    For rotated or rectangular patterns use the forward/rear corner on the
    appropriate side, or the shared centreline corner for a diamond.
    """
    cx,cy=p.aio_x,p.aio_y;direction=1 if front else -1
    posts=list(mount_points(p).values())
    extent=max(direction*(y-cy) for x,y in posts)
    width=max(p.canopy_rail,p.post_hole+.65)
    # The front feet lean back toward the collar; the rear pair starts
    # closer to its mounting eye and rises almost vertically.
    inset=max(p.canopy_tab_d/2+p.canopy_arch_depth*.52,
              extent*(.26 if front else .20))
    wanted_y=cy+direction*max(0,extent-inset)
    wanted_x=cx+sign*max(p.canopy_arch_width*.72,p.canopy_arch_split/2+p.canopy_arch_width*.38)
    driver=m.aio_access_radius(p,cut=True)
    foot_w=p.canopy_arch_width*.38
    candidates=[]
    for path in paths:
        for i,(x,y) in enumerate(path):
            if direction*(y-cy)<=0 or sign*(x-cx)<-1e-8:continue
            # The root can sit slightly off the rail centre while remaining
            # embedded in its width. This keeps the two feet distinct at a
            # shared front/rear eye without moving them inward along the base.
            a,b=path[max(0,i-1)],path[min(len(path)-1,i+1)]
            dx,dy=b[0]-a[0],b[1]-a[1];L=math.hypot(dx,dy)
            if L<1e-8:continue
            r=width/2+max(0,p.canopy_tab_d-width)/2*abs(2*i/(len(path)-1)-1)**3
            n=(-dy/L,dx/L)
            limit=max(0,r-min(foot_w,r)*.65)
            for k in (-1,-.5,0,.5,1):
                u=x+k*limit*n[0];v=y+k*limit*n[1]
                if sign*(u-cx)<foot_w*.92:continue
                if any(math.hypot(u-x0,v-y0)<driver+max(foot_w,p.canopy_arch_depth*.58) for x0,y0 in posts):continue
                # Longitudinal position matters most, but maintain a compact
                # pair of feet around the central front/rear mounting eye.
                score=(v-wanted_y)**2*2+(u-wanted_x)**2
                candidates.append((score,u,v))
    if not candidates:
        raise ValueError('Twin-arch rib feet cannot clear the AIO screws. Reduce rib width or increase mounting pitch.')
    _,x,y=min(candidates)
    return (x,y,seat(p)+p.canopy_tab_h+.12)


def _spec(p):
    from . import canopy_lens
    root,end,bore,rad=canopy_lens.spec(p)
    # Collar wall follows the selected wall thickness; use the actual measured lens.
    rad=bore+max(.6,p.canopy_wall)
    paths=_base_paths(p);rear=[];front=[]
    # Attach each rib well inside the annular wall, behind the front face.
    attach_r=bore+(rad-bore)*.42
    xoff=attach_r*.58; zoff=math.sqrt(max(.01,attach_r**2-xoff*xoff))
    ycoll=root+(end-root)*.52;cam=camera_outline(p);top=max(v[2] for v in cam)
    for sign in (-1,1):
        a=_root(p,paths,sign,False);b=point(p,sign*xoff,ycoll,zoff)
        h=max(3,top-a[2]+p.canopy_hood_extra+p.canopy_arch_depth*.75)
        # The rear arch rises almost vertically before sweeping forward into the ring.
        rise=.62+.30*p.canopy_arch_curve
        c=(a[0],a[1]-.5*p.canopy_arch_curve,a[2]+h*rise)
        e=(b[0],b[1]-max(2,abs(b[1]-a[1])*.32),max(b[2]+1.0,top+p.canopy_hood_extra+p.canopy_arch_depth*.9))
        rear.append((a,c,e,b))
        a=_root(p,paths,sign,True);b=point(p,sign*xoff,ycoll,-zoff)
        # Rise out of the flat mounting web before leaning toward the lens.
        # The short vertical tangent prevents a tilted end cap from sticking
        # through the underside or outer edge of the rail.
        c=(a[0],a[1],a[2]+min(2.0,max(.65,(b[2]-a[2])*.27)))
        front.append((a,c,_lerp(a,b,.70),b))
    return paths,rear,front,root,end,bore,rad


def _smoothstep(t):
    t=max(0.,min(1.,t));return t*t*(3-2*t)


def _rib_scale(f):
    # Broad, smoothly tapered shoulders, not exposed constant-section ends.
    return .82+.18*_smoothstep(f/.20)+.13*_smoothstep((f-.72)/.18)


def _rib(p,ctrl,paths,root,end,bore,rad,foundation):
    V,P=g._api();w=p.canopy_arch_width/2;h=p.canopy_arch_depth/2;sections=[]
    # Align the buried foot with its supporting curved rail, rather than
    # cutting the rail edge with an oblique, full-width ellipse.
    x,y,z=ctrl[0];nearest=min(((x-u)**2+(y-v)**2,k,i) for k,path in enumerate(paths) for i,(u,v) in enumerate(path))
    _,k,i=nearest;path=paths[k];a,b=path[max(0,i-1)],path[min(len(path)-1,i+1)]
    rail=V(b[0]-a[0],b[1]-a[1],0);rail=rail*(1/rail.Length)
    if rail.x<0:rail=rail*(-1)
    side=V(-rail.y,rail.x,0)
    rail_width=max(p.canopy_rail,p.post_hole+.65)/2+max(0,p.canopy_tab_d-max(p.canopy_rail,p.post_hole+.65))/2*abs(2*i/(len(path)-1)-1)**3
    off=abs((V(x,y,0)-V(*path[i],0)).dot(side))
    foot_h=max(.18,min(h*.83,rail_width-off-.12));foot_w=min(w*.85,max(.35,rail_width*1.05))
    land=seat(p)+p.canopy_tab_h
    # Verify the actual elliptical footprint against the curved BRep rail,
    # not just the nearest centreline approximation. A short upright root
    # begins inside the web and ends above it before the arch can flare.
    def profile(c,xd,nd,rw,rh):
        pts=[c+xd*(rw*math.cos(j*math.tau/24))+nd*(rh*math.sin(j*math.tau/24)) for j in range(24)]
        pts.append(pts[0])
        return P.Wire([g._smooth_edge(pts[j:j+7]) for j in range(0,24,6)])
    embed=min(.30,p.canopy_tab_h*.45)
    center=V(x,y,land-embed)
    # Test with a small perimeter reserve, to avoid a tangential edge join.
    for _ in range(14):
        test=P.Face(profile(center,rail,side,foot_w+.06,foot_h+.06)).extrude(V(0,0,embed*.8))
        if g._clash(test,foundation)>=test.Volume*.99999:break
        foot_w*=.90;foot_h*=.90
    else:raise ValueError('Twin-arch rib foot does not fit the curved mounting rail. Increase rail width or reduce arch width.')
    if min(foot_w,foot_h)<.15:raise ValueError('Twin-arch rib foot is too narrow for a reliable landing. Increase rail width.')
    # The buried and exposed root have the same planar profile. The root
    # and loft share a face at z=land+.12 (no oblique clipping slivers).
    foot=P.Face(profile(center,rail,side,foot_w,foot_h)).extrude(V(0,0,embed+.12))
    # Last profile lies in the tangent plane of the collar, with its minor
    # axis along the lens barrel. Keep the end cap inside the collar span.
    theta=math.radians(p.camera_tilt);axis=V(0,math.cos(theta),math.sin(theta));up=V(0,-math.sin(theta),math.cos(theta))
    cc=V(*point(p,0,(root+end)/2,0));rv=V(*ctrl[-1])-cc;rv=rv-axis*rv.dot(axis);rv=rv*(1/rv.Length)
    tangent=axis.cross(rv);tangent=tangent*(1/tangent.Length)
    if tangent.x<0:tangent=tangent*(-1)
    end_w=min(w*.80,max(.2,math.sqrt(max(.04,(rad-.10)**2-(bore+(rad-bore)*.42)**2))*.85))
    end_h=min(h*.85,(end-root)*.38)
    # Fix the orientation once at each end. Repeated sign decisions along
    # the curve can twist the spline sections through 180 degrees.
    final=V(*ctrl[-1])-V(*ctrl[-2]);final=final*(1/final.Length)
    final_x=V(1,0,0)-final*final.x;final_x=final_x*(1/max(1e-8,final_x.Length))
    end_axis=axis if axis.dot(final.cross(final_x))>=0 else axis*(-1)
    # Closely spaced end sections constrain the loft and avoid spikes at
    # the rail and lens joins. The middle retains the chosen rib dimensions.
    fs=(0,.035,.075,.12,.19,.27,.36,.45,.54,.63,.72,.81,.88,.94,.975,1)
    for f in fs:
        c=V(*_bezier(ctrl,f));a=V(*_bezier(ctrl,max(0,f-.002)));b=V(*_bezier(ctrl,min(1,f+.002)));v=b-a;v=v*(1/v.Length)
        xx=V(1,0,0)-v*v.x;xx=xx*(1/max(1e-8,xx.Length));nn=v.cross(xx);nn=nn*(1/nn.Length)
        rr=rail;ss=side
        ee=tangent;aa=end_axis
        u=_smoothstep(f/.19);q=_smoothstep((f-.81)/.19)
        xdir=rr*(1-u)+xx*u;ndir=ss*(1-u)+nn*u
        xdir=xdir*(1-q)+ee*q;ndir=ndir*(1-q)+aa*q
        xdir=xdir*(1/xdir.Length);ndir=ndir-xdir*ndir.dot(xdir);ndir=ndir*(1/ndir.Length)
        scale=_rib_scale(f);rw=(foot_w*(1-u)+w*scale*u)*(1-q)+end_w*q;rh=(foot_h*(1-u)+h*scale*u)*(1-q)+end_h*q
        sections.append(profile(c,xdir,ndir,rw,rh))
    arch=P.makeLoft(sections,True,False)
    # Remove any interpolation undershoot below the rail top from the arch
    # itself; the only material entering the base is the fitted upright foot.
    bb=arch.BoundBox
    if bb.ZMin<land:
        keep=g.box(bb.XMin-1,bb.YMin-1,land,bb.XMax-bb.XMin+2,bb.YMax-bb.YMin+2,max(.1,bb.ZMax-land+1))
        arch=g.refined(arch.common(keep))
    rib=g.fuse([foot,arch])
    if not g._valid_solid(rib):raise ValueError('Twin-arch rib could not join its fitted foot.')
    return rib


def insertion_clearance(p):
    # Camera is fitted to the loose flexible mount. Model its installed body
    # clearance, not a rigid vertical sweep that removes the curved ribs.
    a,b,w,t=dims(p);d=p.camera_d/2;fit=max(.03,p.canopy_fit)
    return [_local_box(p,-a,-d-fit,-b,2*a,2*d+fit,2*b)]


def rear_anchor(p):
    paths,rear,*_=_spec(p);q=[_bezier(ctrl,.65) for ctrl in rear]
    return tuple((a+b)/2 for a,b in zip(*q))


def rear_half_width(p):
    _,rear,*_=_spec(p);q=[_bezier(ctrl,.65) for ctrl in rear]
    return abs(q[1][0]-q[0][0])/2+p.canopy_arch_width*.45


def build(p):
    paths,rear,front,root,end,bore,rad=_spec(p)
    if end-root<.3:raise ValueError('Lens projection is too short for the collar.')
    foundation=_base(p,paths)
    # The outer collar and curved supports are generated as native BReps.
    ring=_axis_cyl(p,rad,root,end-root)
    ribs=[_rib(p,q,paths,root,end,bore,rad,foundation) for q in rear+front]
    for rib in ribs:
        if g._clash(rib,foundation)<.025:raise ValueError('Twin-arch rib does not have enough base overlap.')
    upper=g.fuse([ring]+ribs)
    # Clear body and nominal barrel first; final press fit is applied only at bearing.
    inserts=insertion_clearance(p)
    for cut in [camera_envelope(p),*inserts]:
        if g._clash(foundation,cut)>1e-6:
            foundation=g.refined(foundation.cut(cut))
        if g._clash(upper,cut)>1e-6:upper=g.refined(upper.cut(cut))
    if not g._valid_solid(foundation):
        raise ValueError('Camera clearance disconnects the twin-arch base. Reduce base scallop depth or spacer height.')
    cut=_axis_cyl(p,bore,root-.1,end-root+.2)
    if g._clash(upper,cut)>1e-6:upper=g.refined(upper.cut(cut))
    result=finish(p,upper,foundation,inserts,dims(p)[3],side_screws=False)
    return result

def press_fit(p,result):
    _,_,_,root,end,bore,rad=_spec(p)
    target=m.lens_fit_radius(p);lead=min(.2,(end-root)*.2);start=root+lead
    result=g.refined(result.cut(_axis_cyl(p,bore,root-.1,end-root+.2)))
    if target<bore-1e-6:
        liner=_axis_cyl(p,rad-.05,start,end-start).cut(_axis_cyl(p,target,start-.1,end-start+.2))
        result=g.fuse([result,liner])
    if p.canopy_arch_split>0:
        gap=p.canopy_arch_split
        slit=_local_box(p,-gap/2,root-.1,-rad-.5,gap,end-root+.2,rad+.5)
        result=g.refined(result.cut(slit))
    if not g._valid_solid(result):raise ValueError('Twin-arch collar or supports disconnected. Adjust rib dimensions or slot width.')
    if g._clash(result,_axis_cyl(p,target,start,end-start))>1e-5:raise ValueError('Lens bore obstructed.')
    for x,y in mount_points(p).values():
        if g._clash(result,aio_access(p,x,y,result.BoundBox.ZMax))>1e-5:raise ValueError('Lens collar obstructs AIO fastener access.')
    return result


def layout(p):
    paths,rear,front,root,end,bore,rad=_spec(p)
    out=[];width=max(p.canopy_rail,p.post_hole+.65)
    for path in paths:
        l=[];r=[]
        for i,(x,y) in enumerate(path):
            a,b=path[max(0,i-1)],path[min(len(path)-1,i+1)];dx,dy=b[0]-a[0],b[1]-a[1];L=math.hypot(dx,dy)
            w=width/2+(max(0,p.canopy_tab_d-width)/2)*abs(2*i/(len(path)-1)-1)**3
            l.append((x-dy/L*w,y+dx/L*w,seat(p)));r.append((x+dy/L*w,y-dx/L*w,seat(p)))
        out.append(l+r[::-1]+[l[0]])
    for x,y in mount_points(p).values():
        for r in (p.canopy_tab_d/2,p.post_hole/2):out.append([(x+r*math.cos(i*math.tau/32),y+r*math.sin(i*math.tau/32),seat(p)) for i in range(33)])
    for q in rear+front:
        l=[];r=[]
        for i in range(25):
            f=i/24;x,y,z=_bezier(q,f);w=p.canopy_arch_width/2*_rib_scale(f)
            l.append((x-w,y,z));r.append((x+w,y,z))
        out.append(l+r[::-1]+[l[0]])
    for r in (rad,m.lens_fit_radius(p)):
        gap=math.asin(min(.99,p.canopy_arch_split/(2*r))) if p.canopy_arch_split else 0
        start=-math.pi/2+gap;span=math.tau-2*gap
        out.append([point(p,r*math.cos(start+i*span/48),end,r*math.sin(start+i*span/48)) for i in range(49)])
    return 0.,root,out
