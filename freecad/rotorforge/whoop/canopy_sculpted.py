"""Sculpted protective cockpit with integrated camera-side screw seats."""
import math
from . import geometry as g, parameters as m
from .canopy_structure import *
from .canopy_structure import _axis_cyl, _local_box


def _radial_hull(p):
    cx,cy=p.aio_x,p.aio_y
    hull=m.convex_hull([q for x,y in mount_points(p).values() for q in m._disc_points(x,y,p.canopy_tab_d/2,24)])
    def radius(u,v):
        hits=[]
        for (x,y),(xx,yy) in zip(hull,hull[1:]+hull[:1]):
            x-=cx;y-=cy;xx-=cx;yy-=cy
            dx,dy=xx-x,yy-y;den=u*dy-v*dx
            if abs(den)<1e-10:continue
            r=(x*dy-y*dx)/den;t=(x*v-y*u)/den
            if r>0 and -.00001<=t<=1.00001:hits.append(r)
        return min(hits) if hits else 1.
    return radius


def shell_sections(p,inner=False):
    """Horizontal sections form a single flowing shell from the mounting rim
    to the compact rounded crown. Camera tilt drives the crown position."""
    p=nominal_camera(p)
    a,b,w,t=dims(p);land=seat(p)+p.canopy_tab_h;cx=p.aio_x+p.camera_x;cy=p.aio_y+p.camera_y
    pts=camera_outline(p);body=pts[:8];top=max(z for x,y,z in body)+w*1.7+max(.3,p.canopy_hood_extra)
    front=max(y for x,y,z in body)+w*1.6;back=min(y for x,y,z in body)-(p.camera_lens_l+2*max(.03,p.canopy_fit)+.2)*math.cos(math.radians(p.camera_tilt))-1.5*w
    mid=(front+back)/2;ry=max((front-back)/2,p.canopy_hood_l/2);rx=a+t+.9*w
    radius=_radial_hull(p);z0=land-.32;h=top-z0
    # Profile fraction, lower footprint weight, cockpit width scale, and
    # fore-aft scale. The broad lower shoulder merges into the AIO rim.
    stations=[(0,1,1,1),(.12,.82,1,1),(.30,.38,1.08,1.05),(.52,.05,1.04,1.05),(.72,0,1.02,1.04),(.88,0,1,1),(.95,0,.88,.90),(1,0,.62,.65)]
    if inner:
        end=max(.74,1-w/h);last=stations[-1]
        for lo,hi in zip(stations,stations[1:]):
            if lo[0]<=end<=hi[0]:
                f=(end-lo[0])/(hi[0]-lo[0]);last=tuple((1-f)*a+f*b for a,b in zip(lo,hi));break
        stations=[row for row in stations if row[0]<end-1e-6]+[last]
    rows=[]
    for i,(f,k,sx,sy) in enumerate(stations):
        z=z0+h*f
        if inner and i==0:z-=.7
        profile=[]
        for n in range(32):
            ang=math.tau*n/32;u,v=math.cos(ang),math.sin(ang)
            # Lower outline inside bolt pads; continuous blend into upper
            # superellipse. Do not drill vertical tunnels through the shell.
            near=0.
            for mx,my in mount_points(p).values():
                dx,dy=mx-p.aio_x,my-p.aio_y;dist=math.hypot(dx,dy)
                near=max(near,max(0.,(u*dx+v*dy)/dist)**16)
            recess=max(1.0, min(p.canopy_rail*.60,1.8*w))
            rr=radius(u,v)-recess-(p.canopy_tab_d+.7*w-recess)*near
            lx=p.aio_x+u*rr;ly=p.aio_y+v*rr
            exponent=2.8;ux=cx+rx*sx*math.copysign(abs(u)**(2/exponent),u);uy=mid+ry*sy*math.copysign(abs(v)**(2/exponent),v)-.70*math.tan(math.radians(min(45,p.camera_tilt)))*(z-(spacer_base(p)+p.camera_z))
            x=k*lx+(1-k)*ux;y=k*ly+(1-k)*uy
            if inner:
                x-=w*u;y-=w*v
            profile.append((x,y,z))
        rows.append((z,profile))
    return rows


def _shell(p,inner=False):
    V,P=g._api();wires=[]
    for z,profile in shell_sections(p,inner):
        vs=[V(*q) for q in profile];vs.append(vs[0]);wires.append(P.Wire([g._smooth_edge(vs[i:i+9]) for i in range(0,32,8)]))
    return P.makeLoft(wires,True,False)


def insertion_clearance(p):
    # Install from below while canopy is detached: retract lens rearward,
    # then insert vertically. Cut the exact tilted box envelope and its
    # conservative swept installation path, not through the screw pads.
    a,b,w,t=dims(p);fit=max(.03,p.canopy_fit);d=p.camera_d/2+fit;r=p.camera_lens_d/2+fit
    retreat=p.camera_lens_l+2*fit+.20
    body=_local_box(p,-a,-d-retreat,-b,2*a,2*d+retreat,2*b)
    lens=_axis_cyl(p,r,p.camera_d/2-fit-retreat,p.camera_lens_l+2*fit+retreat)
    V,P=g._api();travel=p.camera_z+p.camera_h+p.camera_lens_l+25
    def extr(pts):
        v=[V(*point(p,*pt)) for pt in pts]
        return P.Face(P.makePolygon(v+[v[0]])).extrude(V(0,0,-travel))
    y0=-d-retreat;y1=d-retreat
    sweeps=[extr([(-a,y0,-b),(a,y0,-b),(a,y1,-b),(-a,y1,-b)])]
    if p.camera_tilt>1e-6:sweeps.append(extr([(-a,y0,-b),(a,y0,-b),(a,y0,b),(-a,y0,b)]))
    yy=p.camera_d/2-fit-retreat;zz=[]
    for y in (yy,yy+p.camera_lens_l+2*fit):
        zz.extend(point(p,r/math.cos(math.pi/64)*math.cos(i*math.tau/64),y,r/math.cos(math.pi/64)*math.sin(i*math.tau/64)) for i in range(64))
    xy=m.convex_hull([q[:2] for q in zz]);floor=spacer_base(p)-.2;top=max(q[2] for q in zz)
    sweeps.append(g.prism(xy,floor,max(.01,top-floor)))
    return [body,lens]+sweeps


def build(p):
    if p.canopy_style=='None':return None
    a,b,w,t=dims(p);fit=max(.03,p.canopy_fit);land=seat(p)+p.canopy_tab_h
    skin=_shell(p);out=g.refined(skin.cut(_shell(p,True)))
    # Broad mounting flange follows the actual four AIO holes; the shell
    # and flange share a positive-volume overlap around the full perimeter.
    cx,cy=p.aio_x,p.aio_y;hull=m.convex_hull([q for x,y in mount_points(p).values() for q in m._disc_points(x,y,p.canopy_tab_d/2,32)])
    # Match the flange's inner edge to the lower shell cavity so the rim
    # is not an unrelated thick plate projecting into the camera opening.
    V,P=g._api();inner=shell_sections(p,True)[0][1]
    vs=[V(x,y,seat(p)-.2) for x,y,z in inner];vs.append(vs[0]);wire=P.Wire([g._smooth_edge(vs[i:i+9]) for i in range(0,32,8)])
    void=P.Face(wire).extrude(V(0,0,p.canopy_tab_h+.4))
    foundation=g.prism(hull,seat(p),p.canopy_tab_h).cut(void)
    foundation=g.fuse([foundation]+[mounting_spacer(p,x,y) for x,y in mount_points(p).values()]+[g.cylinder(x,y,seat(p),p.canopy_tab_d/2,p.canopy_tab_h) for x,y in mount_points(p).values()])
    # One clear lens opening; the camera is mounted by its side screws.
    out=g.refined(out.cut(_axis_cyl(p,p.camera_lens_d/2+fit,p.camera_d/2-.2,80)))
    inserts=insertion_clearance(p)
    for cut in inserts:
        out=g.refined(out.cut(cut));foundation=g.refined(foundation.cut(cut))
    # The side fastening boss extends into the curved wall and terminates
    # at a controlled bearing surface; no lens clamping ears.
    if m.camera_side_fastening(p):
        bosses=[side_bore(p,s,p.camera_side_hole/2+max(1.35,w),a,t+2*w).common(skin) for s in (-1,1)]
        out=g.fuse(list(out.Solids)+bosses)
    else:
        from . import canopy_lens
        out=canopy_lens.attach(p,out,inserts)
    return finish(p,out,foundation,inserts,t,side_screws=m.camera_side_fastening(p))


def layout(p):
    return p.camera_lens_d/2+max(.03,p.canopy_fit),p.camera_d/2,[profile+[profile[0]] for z,profile in shell_sections(p)]
