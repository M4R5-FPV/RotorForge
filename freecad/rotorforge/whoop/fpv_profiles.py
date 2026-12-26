"""Editable hardware starting points; external envelopes, not manufacturer CAD.
Camera lens projection, body depth split and mounting axes are engineering estimates.
"""
from dataclasses import dataclass, replace
import math

@dataclass(frozen=True)
class Camera:
    width: float
    height: float
    depth: float
    lens_d: float
    lens_l: float
    screw: float
    fov: float
    aspect: str
    axes: tuple | None
    style: str
    source: str
    note: str = ''

CAMERAS={
 'Custom camera': Camera(12,12,5,9.8,5,2,160,'4:3',None,'generic','Generic optical estimate'),
 'BETAFPV C03': Camera(11,14,7,10,8,1.4,160,'4:3',None,'micro','https://betafpv.com/products/c03-fpv-micro-camera','No threaded side mounting holes. Published envelope 11 × 15 × 14 mm and front barrel Ø10 mm; body/barrel depth split is estimated. Measure the actual body and barrel before printing.'),
 'BETAFPV C04': Camera(14,14.3,7,10,9,2,160,'4:3',None,'case','https://betafpv.com/products/c04-fpv-camera'),
 'RunCam Racer Nano': Camera(14,14,7,10,9,2,160,'4:3',None,'case','https://www.runcam.com/download/racernano/Racer-Nano-Manual.pdf','1.8 mm lens variant (160°); other lenses differ.'),
 'HDZero ECO': Camera(14,13,6,10,8,2,150,'4:3',(120,98),'bare','https://docs.hd-zero.com/camera-summary'),
 'HDZero Lux': Camera(16,14,7,10,7,2,155,'4:3',(126,94),'lux','https://docs.hd-zero.com/camera-summary'),
 'Walksnail Avatar Lite': Camera(14,14,7,10,9,2,170,'16:9',None,'bare','https://en.caddxfpv.com.cn/support/hd-mini-1s-lite-kit.html','Separate digital VTX required; not modeled by the AIO preset.'),
 'DJI O4 Air Unit': Camera(12.36,16.5,6.44,10,7,2,117.6,'4:3',None,'o4','https://www.dji.com/o4-air-unit/specs','Separate transmission module and compatible camera adapter required; verify physical mounting. FOV depends on video mode.'),
}
CAMERAS['DJI O4 + lens holder']=Camera(14,20,10.36,9.1,3.62,1.65,117.6,'4:3',None,'o4',
    'https://dl.djicdn.com/downloads/DJI_O4_Air_Unit_Series/UM/DJI_O4_Air_Unit_Series_User_Manual_v1.0_en.pdf',
    'O4 with the DJI lens holder. Verify fastener length against the holder and printed wall.')
# Board dimensions: published pitch; estimated envelope/height when not specified.
AIOS={
 'Custom AIO': None,
 'BETAFPV Air 5-in-1': (26,29.5,29.5,2.0,'Solder pads','https://betafpv.com/products/air-brushless-flight-controller'),
 'HDZero AIO5': (25.5,28.5,28.5,3.0,'Solder pads','https://docs.hd-zero.com/aio5-introduction'),
}
# Estimated from the manufacturer side elevations, relative to the
# model housing centre (positive Y toward lens, positive Z toward top).
# C04 excludes the projecting rear cable plug from the rectangular body.
SIDE_MOUNTS={
    'BETAFPV C04': (2.2,1.6,0.),
    'RunCam Racer Nano': (2.2,1.5,0.),
    'DJI O4 + lens holder': (1.8,3.18,0.),
}

def with_camera(p,name):
    s=CAMERAS[name]
    p=replace(p,camera_mount='Auto')
    if name=='Custom camera':return replace(p,camera_profile=name)
    # Keep the lowest body corner above the lower rail and preserve larger user heights.
    a=math.radians(p.camera_tilt)
    minimum=p.canopy_gap+p.canopy_tab_h+.4+s.height/2*math.cos(a)+s.depth/2*math.sin(a)
    z=max(p.camera_z,math.ceil(minimum*2)/2)
    minimum=max(minimum,p.canopy_gap+p.canopy_cradle_h+.2+math.hypot(s.height/2,s.depth/2))
    z=max(z,math.ceil(minimum*2)/2)
    if name in SIDE_MOUNTS:
        # Keep the forward barrel clear of the vertical front AIO tool path.
        from . import parameters as m
        if p.canopy_style==m.SPLIT_CANOPY and p.aio_rotation==45:
            reach=(s.depth/2+s.lens_l)*math.cos(a)+s.lens_d/2*math.sin(a)
            limit=m.posts(p)['Front'][1]-p.aio_y-m.aio_access_radius(p)-.2-reach
            p=replace(p,camera_y=min(p.camera_y,math.floor(limit*20)/20))
    hole,y,up=SIDE_MOUNTS.get(name,(s.screw,0.,0.))
    return replace(p,camera_profile=name,camera_w=s.width,camera_h=s.height,camera_d=s.depth,camera_z=z,
        camera_lens_d=s.lens_d,camera_lens_l=s.lens_l,camera_side_pitch=16. if name=='DJI O4 + lens holder' else 0.,camera_side_hole=hole,camera_side_y=y,camera_side_z=up,detail_camera=True)

def with_aio(p,name):
    s=AIOS[name]
    if s is None:return replace(p,aio_profile=name)
    pitch,w,l,h,connection,_=s
    return replace(p,aio_profile=name,aio_pitch_x=pitch,aio_pitch_y=pitch,aio_w=w,aio_l=l,aio_h=h,aio_motor_connection=connection,detail_aio=True)

def optics(p,aspect='Camera default',override=0.):
    s=CAMERAS[p.camera_profile]; aspect=s.aspect if aspect=='Camera default' else aspect
    if p.camera_profile=='HDZero Lux' and aspect=='16:9':fov,axes=170.,(145.,82.)
    else:fov,axes=s.fov,s.axes if aspect==s.aspect else None
    return (override or fov,aspect,None if override else axes)
