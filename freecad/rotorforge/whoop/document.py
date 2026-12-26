"""Independent document lifecycle. Shapes are stored in native FreeCAD features."""
from . import parameters as model
from .geometry import build_assembly, print_orientation

def printable(role):return role in ('WhoopBody','WhoopCanopy','WhoopCradle') or role.startswith('WhoopBatteryHolder')

from .finishes import COLOURS, printed_finish, motor_finish, prop_finish


def is_whoop(obj):
    return obj is not None and 'WhoopSchema' in getattr(obj,'PropertiesList',()) and obj.WhoopSchema==1 and 'WhoopJSON' in obj.PropertiesList


def selected_whoop(obj):
    if is_whoop(obj):return obj
    for name in ('WhoopSettings','WhoopSource'):
        if name in getattr(obj,'PropertiesList',()):
            target=getattr(obj,name,None)
            if is_whoop(target):return target
    return None


def resolve(selection,doc):
    """Return a Whoop or None (delegate to legacy commands). Never guess in mixed docs."""
    if doc is None:return None
    whoops=[o for o in doc.Objects if is_whoop(o)]
    if not whoops:return None
    from ..document import frame_parameters
    if selection:
        targets=[]
        for obj in selection:
            target=selected_whoop(obj) or frame_parameters(obj)
            if target is not None and target not in targets:targets.append(target)
        if len(targets)>1:raise ValueError('Select parts belonging to only one RotorForge frame.')
        if targets:return targets[0] if is_whoop(targets[0]) else None
        # Legacy fallback is appropriate only with one frame in document.
    legacy=[o for o in doc.Objects if 'GeneratorVersion' in o.PropertiesList]
    if len(whoops)==1 and not legacy:return whoops[0]
    raise ValueError('Select the Whoop or modular frame (or one of its parts) in the model tree.')


def read(settings):return model.load(settings.WhoopJSON)


def components(settings):
    return {o.WhoopRole:o for o in settings.Document.Objects if 'WhoopSource' in o.PropertiesList and o.WhoopSource==settings and 'WhoopRole' in o.PropertiesList}


class SettingsViewProvider:
    def __init__(self,view):view.Proxy=self
    def attach(self,view):pass
    def getIcon(self):
        from ..paths import icon_path
        return icon_path('toolbar-new-whoop.svg')
    def doubleClicked(self,view):
        from .editor import show_editor
        show_editor(view.Object);return True
    def dumps(self):return None
    def loads(self,state):pass
    __getstate__=dumps
    __setstate__=loads


def _group(settings):
    return next((o for o in settings.InList if 'WhoopSettings' in o.PropertiesList and o.WhoopSettings==settings),None)


_POSITIONS={'FL':'front left','FR':'front right','RL':'rear left','RR':'rear right'}


def component_label(role,p):
    for suffix,position in _POSITIONS.items():
        if role=='WhoopMotor'+suffix:return 'Motor — '+position
        if role=='WhoopPropeller'+suffix:return ('Propeller' if p.detail_props else 'Propeller clearance disc')+' — '+position
        if role=='WhoopMotorScrews'+suffix:return 'Motor screws — '+position
    return {'WhoopBody':'Printed frame body','WhoopAIO':'AIO PCB' if p.detail_aio else 'AIO envelope',
            'WhoopBattery':'Battery' if p.detail_battery else 'Battery envelope',
            'WhoopBatteryHolder':'Battery holder — shared AIO mount','WhoopBatteryHolderFront':'Battery holder — front',
            'WhoopBatteryHolderRear':'Battery holder — rear','WhoopCanopy':'FPV camera canopy','WhoopCradle':'Camera cradle — left, right, front',
            'WhoopCamera':'FPV camera','WhoopAntenna':'VTX antenna','WhoopCameraScrews':'Camera mounting screws',
            'WhoopAIOFasteners':'AIO / canopy screws' if model.top_fastening(p) else 'AIO mounting screws and nuts', 'WhoopHolderScrews':'Battery holder screws'}.get(role,role.removeprefix('Whoop'))


def _legacy_visibility_source(role,existing):
    # Old documents used shared material-based features. Migrate the primary
    # feature's visibility to the new physical parts on the first edit.
    if role.startswith('WhoopMotorScrews') or role in ('WhoopCameraScrews','WhoopAIOFasteners'):
        return existing.get('WhoopFasteners')
    if role.startswith('WhoopMotor'):return existing.get('WhoopMotors')
    if role.startswith('WhoopPropeller'):return existing.get('WhoopPropellers')
    return None


_CATEGORIES={'Motors':'WhoopMotor','Motor screws':'WhoopMotorScrews'}


def _category_for(role):
    for label,prefix in _CATEGORIES.items():
        if role in (prefix+suffix for suffix in _POSITIONS):return label
    return None


def _category_groups(settings):
    return {o.WhoopCategory:o for o in settings.Document.Objects
            if 'WhoopCategory' in o.PropertiesList and
            'WhoopSource' in o.PropertiesList and o.WhoopSource==settings}


def _organise_categories(settings,group):
    """Native visibility groups retain independently selectable hardware."""
    existing=_category_groups(settings);parts=components(settings)
    for label in _CATEGORIES:
        members=[o for role,o in parts.items() if _category_for(role)==label]
        folder=existing.get(label)
        if not members:
            if folder is not None:settings.Document.removeObject(folder.Name)
            continue
        created=folder is None
        if created:
            folder=settings.Document.addObject('App::DocumentObjectGroup','Whoop'+label.replace(' ', '')+'Group')
            folder.Label=label
            # In FreeCAD 1.0 an ordinary link on a folder can claim the settings
            # as a second group member. This is only an ownership lookup.
            import FreeCAD as App
            link_type='App::PropertyLinkHidden' if App.Version()[:2]==['1','0'] else 'App::PropertyLink'
            folder.addProperty(link_type,'WhoopSource','RotorForge').WhoopSource=settings
            folder.addProperty('App::PropertyString','WhoopCategory','RotorForge').WhoopCategory=label
            folder.setEditorMode('WhoopSource',1);folder.setEditorMode('WhoopCategory',1)
            group.addObject(folder)
        for obj in members:
            if obj not in folder.Group:
                if obj in group.Group:group.removeObject(obj)
                folder.addObject(obj)
        if created:
            import FreeCAD as App
            if App.GuiUp and not any(o.ViewObject.Visibility for o in members):
                folder.ViewObject.Visibility=False


def _set_shape(settings,group,existing,role,shape,p,display=None,reset_visibility=False):
    obj=existing.get(role)
    new=obj is None
    if new:
        obj=settings.Document.addObject('Part::Feature',role)
        obj.addProperty('App::PropertyLink','WhoopSource','RotorForge').WhoopSource=settings
        obj.addProperty('App::PropertyString','WhoopRole','RotorForge').WhoopRole=role
        obj.setEditorMode('WhoopRole',1);obj.setEditorMode('WhoopSource',1)
        group.addObject(obj)
    obj.Label=component_label(role,p)
    import FreeCAD as App
    visible=None
    if App.GuiUp and display is not None:
        previous=_legacy_visibility_source(role,existing) if new else obj
        visible=(p.references if reset_visibility or previous is None else
                 p.references and previous.ViewObject.Visibility)
    obj.Shape=shape
    if App.GuiUp:
        v=obj.ViewObject
        from .references import COLORS
        material=display.material_role if display is not None else role
        rgb=COLORS.get(material,(.5,.5,.5))
        transparency=0 if display is None or display.detailed else 78
        if printable(role):rgb,transparency=printed_finish(p,role)
        elif material=='WhoopMotors':rgb=motor_finish(p,rgb)
        elif material=='WhoopPropellers':
            rgb,finish_transparency=prop_finish(p)
            if display is not None and display.detailed:transparency=finish_transparency
        v.ShapeColor=rgb
        v.LineColor=(.15,.15,.18)
        v.Transparency=transparency
        if display is not None:
            from ..appearance import set_face_colours
            set_face_colours(v,display.colours,transparency)
        if role=='WhoopBody':
            # Use a finer display mesh for the entire curved duct, even on
            # flat structures. A coarse face mesh and separately drawn BRep
            # edges can otherwise appear to intersect at a narrow landing.
            # This changes the view only, not the printable BRep or exports.
            if hasattr(v,'Deviation'):v.Deviation=0.02
            if hasattr(v,'AngularDeflection'):v.AngularDeflection=3.0
        elif printable(role) and p.structure_profile=='Curved' and p.smooth_struts:
            if hasattr(v,'Deviation'):v.Deviation=0.1
            if hasattr(v,'AngularDeflection'):v.AngularDeflection=10.0
        if visible is not None:v.Visibility=visible
    return obj


def _reference_key(p,drop):
    import hashlib,json
    data=p.to_dict();data.pop('references',None)
    return hashlib.sha256(json.dumps([data,drop],sort_keys=True,allow_nan=False).encode()).hexdigest()


def _reference_cache_valid(settings,p,drop,existing):
    roles={'WhoopAIO'}|{'Whoop'+kind+name for kind in ('Motor','Propeller') for name in _POSITIONS}
    if p.battery_enabled:roles.add('WhoopBattery')
    if p.canopy_style!='None':
        roles.add('WhoopCamera')
        if model.antenna_enabled(p):roles.add('WhoopAntenna')
        if p.detail_fasteners and model.camera_side_fastening(p):roles.add('WhoopCameraScrews')
    if p.detail_fasteners:
        roles.add('WhoopAIOFasteners')
        roles.update('WhoopMotorScrews'+name for name in _POSITIONS if model.holes(p,name))
        if model.separate_holder_screws(p):roles.add('WhoopHolderScrews')
    return (getattr(settings,'WhoopReferenceSignature','')==_reference_key(p,drop)
            and all(role in existing and not existing[role].Shape.isNull() for role in roles))


def _store_reference_key(settings,key):
    if 'WhoopReferenceSignature' not in settings.PropertiesList:
        settings.addProperty('App::PropertyString','WhoopReferenceSignature','RotorForge','Cached presentation model signature');settings.setEditorMode('WhoopReferenceSignature',2)
    settings.WhoopReferenceSignature=key


def _set_reference_visibility(settings,on):
    import FreeCAD as App
    if not App.GuiUp:return
    for folder in _category_groups(settings).values():folder.ViewObject.Visibility=on
    for role,obj in components(settings).items():
        if not printable(role):obj.ViewObject.Visibility=on


def apply(p,settings=None,assembly=None,*,printed_masses=None):
    import FreeCAD as App
    if assembly is None:assembly=build_assembly(p)
    body=assembly.body;holders=assembly.holders
    from .references import build_components as display_refs
    refs=display_refs(p,assembly.battery_drop,canopy_shape=holders.get("WhoopCanopy")) if p.references else {}
    reset_visibility=settings is None or read(settings).references!=p.references
    doc=settings.Document if settings is not None else (App.ActiveDocument or App.newDocument('RotorForgeWhoop'))
    doc.openTransaction('Edit RotorForge Whoop' if settings is not None else 'Create RotorForge Whoop')
    try:
        if settings is None:
            group=doc.addObject('App::DocumentObjectGroup','RotorForgeWhoop')
            settings=doc.addObject('App::FeaturePython','WhoopParameters')
            settings.Label='Whoop Parameters (double-click to edit)'
            settings.addProperty('App::PropertyInteger','WhoopSchema','RotorForge').WhoopSchema=1
            settings.addProperty('App::PropertyString','WhoopJSON','RotorForge')
            settings.addProperty('App::PropertyFloat','FrameMass','RotorForge','Theoretical solid mass in grams')
            settings.addProperty('App::PropertyString','Construction','RotorForge').Construction='Printed unibody'
            for k in ('WhoopSchema','WhoopJSON','FrameMass','Construction'):settings.setEditorMode(k,1)
            group.addObject(settings)
            group.addProperty('App::PropertyLink','WhoopSettings','RotorForge').WhoopSettings=settings
            group.setEditorMode('WhoopSettings',1)
        else:
            group=_group(settings)
            if group is None:raise ValueError('Whoop group is missing; restore its document tree before editing.')
        if App.GuiUp and not isinstance(settings.ViewObject.Proxy,SettingsViewProvider):SettingsViewProvider(settings.ViewObject)
        if 'WhoopBatteryDrop' not in settings.PropertiesList:
            settings.addProperty('App::PropertyFloat','WhoopBatteryDrop','RotorForge','Actual battery offset used by the assembly');settings.setEditorMode('WhoopBatteryDrop',1)
        settings.WhoopBatteryDrop=assembly.battery_drop
        existing=components(settings)
        if reset_visibility and App.GuiUp:
            for folder in _category_groups(settings).values():folder.ViewObject.Visibility=p.references
        _set_shape(settings,group,existing,'WhoopBody',body,p)
        for role,shape in holders.items():_set_shape(settings,group,existing,role,shape,p)
        keep_hidden=not p.references and _reference_cache_valid(settings,p,assembly.battery_drop,existing)
        for role,part in refs.items():_set_shape(settings,group,existing,role,part.shape,p,part,reset_visibility)
        for role,obj in existing.items():
            if role!='WhoopBody' and role not in refs and role not in holders and not (keep_hidden and not printable(role)):doc.removeObject(obj.Name)
        _organise_categories(settings,group)
        if p.references:_store_reference_key(settings,_reference_key(p,assembly.battery_drop))
        elif not keep_hidden:_store_reference_key(settings,'')
        if not p.references:_set_reference_visibility(settings,False)
        from .mass_properties import equipped_mass_properties
        weights=equipped_mass_properties(p,body,holders,printed_masses=printed_masses)
        for key,label,value in (('DryMass','Estimated equipped mass without battery (g)',weights.dry_g),
                                ('AUW','Estimated all-up weight including battery (g)',weights.auw_g)):
            if key not in settings.PropertiesList:
                settings.addProperty('App::PropertyFloat',key,'RotorForge',label);settings.setEditorMode(key,1)
            setattr(settings,key,value)
        settings.WhoopJSON=model.dump(p);settings.FrameMass=weights.printed_g
        group.Label=f'RotorForge Whoop — {p.prop:g} mm props'
        doc.recompute();doc.commitTransaction()
        return settings
    except Exception:
        doc.abortTransaction();raise


def update_print_metadata(settings,p):
    """Apply only weight/printed finish changes to an existing valid assembly.

    Return False for missing/legacy geometry so the caller rebuilds normally.
    No printable shape assignment, reference generation or Boolean operations.
    The existing accepted battery offset and individual visibility are preserved.
    """
    previous=read(settings);before=previous.to_dict();after=p.to_dict()
    changed={k for k in before if before[k]!=after[k]}
    allowed=set(model.MASS_FIELDS)|set(model.MASS_ONLY_FIELDS)|{'colour','holder_colour','canopy_colour'}
    if not changed or not changed<=allowed:return False
    if _group(settings) is None:return False
    errors,_=model.validate(p)
    if errors:raise ValueError('\n'.join(errors))
    existing=components(settings)
    roles={'WhoopBody'}
    if p.canopy_style!='None':roles.add('WhoopCanopy')
    if p.canopy_style==model.SPLIT_CANOPY:roles.add('WhoopCradle')
    if p.battery_enabled and not model.integrated_battery_holder(p):roles.add('WhoopBatteryHolder')
    parts={role:obj for role,obj in existing.items() if printable(role)}
    if set(parts)!=roles:return False
    if any(obj.Shape.isNull() or not obj.Shape.isValid() or len(obj.Shape.Solids)!=1 for obj in parts.values()):return False
    from .mass_properties import equipped_mass_properties
    weights=equipped_mass_properties(p,parts['WhoopBody'].Shape,{k:v.Shape for k,v in parts.items() if k!='WhoopBody'})
    import FreeCAD as App
    doc=settings.Document
    doc.openTransaction('Whoop weight and print finish')
    try:
        if App.GuiUp and changed & {'colour','holder_colour','canopy_colour'}:
            for role,obj in parts.items():
                if printed_finish(previous,role)!=printed_finish(p,role):
                    rgb,transparency=printed_finish(p,role)
                    obj.ViewObject.ShapeColor=rgb;obj.ViewObject.Transparency=transparency
        for key,label,value in (('DryMass','Estimated equipped mass without battery (g)',weights.dry_g),
                                ('AUW','Estimated all-up weight including battery (g)',weights.auw_g)):
            if key not in settings.PropertiesList:
                settings.addProperty('App::PropertyFloat',key,'RotorForge',label);settings.setEditorMode(key,1)
            setattr(settings,key,value)
        settings.FrameMass=weights.printed_g
        # Presentation models do not depend on printed finishes or masses.
        # Migrate the stored signature only if the previous cache was complete.
        drop=getattr(settings,'WhoopBatteryDrop',0.)
        if _reference_cache_valid(settings,previous,drop,existing):
            _store_reference_key(settings,_reference_key(p,drop))
        settings.WhoopJSON=model.dump(p)
        doc.recompute();doc.commitTransaction();return True
    except Exception:
        doc.abortTransaction();raise


def refresh_display_references(settings,p):
    """Change presentation only; use the last built battery offset."""
    from .references import build_components
    doc=settings.Document;existing=components(settings);group=_group(settings)
    if group is None:raise ValueError('Whoop assembly group missing.')
    drop=getattr(settings,'WhoopBatteryDrop',None)
    if drop is None:
        battery=existing.get('WhoopBattery');drop=0.
        if battery is not None and not battery.Shape.isNull():drop=max(0.,model.battery_top(p)-battery.Shape.BoundBox.ZMax)
    previous=read(settings)
    reset_visibility=previous.references!=p.references
    if not p.references or (reset_visibility and _reference_cache_valid(settings,p,drop,existing)):
        doc.openTransaction('Whoop reference visibility')
        try:
            if not p.references and _reference_key(previous,drop)!=_reference_key(p,drop):
                for role,obj in existing.items():
                    if not printable(role):doc.removeObject(obj.Name)
                _organise_categories(settings,group);_store_reference_key(settings,'')
            _set_reference_visibility(settings,p.references)
            settings.WhoopJSON=model.dump(p);doc.commitTransaction();return
        except Exception:doc.abortTransaction();raise
    canopy_obj=existing.get("WhoopCanopy")
    refs=build_components(p,drop,canopy_shape=canopy_obj.Shape if canopy_obj is not None else None)
    doc.openTransaction('Whoop presentation references')
    try:
        import FreeCAD as App
        if reset_visibility and App.GuiUp:
            for folder in _category_groups(settings).values():folder.ViewObject.Visibility=p.references
        for role,part in refs.items():_set_shape(settings,group,existing,role,part.shape,p,part,reset_visibility)
        for role,obj in existing.items():
            if not printable(role) and role not in refs:doc.removeObject(obj.Name)
        _organise_categories(settings,group)
        _store_reference_key(settings,_reference_key(p,drop))
        settings.WhoopJSON=model.dump(p);doc.recompute();doc.commitTransaction()
    except Exception:doc.abortTransaction();raise


def toggle_references(settings):
    p=read(settings);p.references=not p.references
    refresh_display_references(settings,p)


def export(settings,destination,step=True,stl=True,json_file=True):
    from ..export_naming import create_export_folder
    parts=components(settings)
    body=parts.get('WhoopBody')
    if body is None or body.Shape.isNull():raise ValueError('No printable frame body found.')
    folder=create_export_folder(destination,settings.Document)
    for role,obj in parts.items():
        if not printable(role) or obj.Shape.isNull():continue
        shape=print_orientation(obj.Shape) if role.startswith('WhoopBatteryHolder') else obj.Shape
        if role in ('WhoopCanopy','WhoopCradle'):
            import FreeCAD as App
            shape=shape.copy();bb=shape.BoundBox;shape.translate(App.Vector(-bb.XMin,-bb.YMin,-bb.ZMin))
        if step:shape.exportStep(str(folder/(role+'.step')))
        if stl:
            import MeshPart
            mesh=MeshPart.meshFromShape(Shape=shape,LinearDeflection=.025,AngularDeflection=.12,Relative=False)
            mesh.write(str(folder/(role+'.stl')))
    if json_file:(folder/'WhoopSettings.json').write_text(settings.WhoopJSON,encoding='utf-8')
    return folder
