"""Shared modular appearance palettes, with backward-compatible whoop defaults."""
from ..appearance import PRINTED_COLOURS
from ..prop_palette import PROP_FINISHES, prop_optics
from ..motor_palette import MOTOR_FINISHES
from ..antenna_reference_models_palette import VTX_HEAD_COLOURS

# Preserve the appearance of previously saved Whoops, including their six
# original printed colours. All additional finishes use the modular palette.
LEGACY_PRINTED = {'Magenta':(.77,.15,.45),'Black':(.16,.18,.20),
                  'White':(.88,.89,.90),'Blue':(.18,.45,.82),
                  'Orange':(.95,.43,.12),'Green':(.24,.68,.40)}
PRINTED_FINISHES = {**{name: (tuple(int(h[i:i+2],16)/255 for i in (1,3,5)), 0)
                      for name,h in PRINTED_COLOURS.items()},
                    **{name:value for name,value in PROP_FINISHES.items() if name!='Black'},
                    **{name:(rgb,0) for name,rgb in LEGACY_PRINTED.items()}}
COLOURS = {name:rgb for name,(rgb,_) in PRINTED_FINISHES.items()}
ORIGINAL = 'Original'
MOTOR_CHOICES = (ORIGINAL, *MOTOR_FINISHES)
PROP_CHOICES = (ORIGINAL, *PROP_FINISHES)
ANTENNA_CHOICES = (ORIGINAL, *VTX_HEAD_COLOURS)
HOLDER_CHOICES = ('Match frame', *PRINTED_FINISHES)
APPEARANCE_FIELDS = frozenset(('colour','canopy_colour','holder_colour',
                              'motor_colour','prop_colour','antenna_tip_colour'))


def printed_finish(p, role):
    if role=="WhoopCradle":return (.06,.72,.64),0
    name = p.canopy_colour if role == 'WhoopCanopy' else p.colour
    if role.startswith('WhoopBatteryHolder') and p.holder_colour != 'Match frame':
        name = p.holder_colour
    return PRINTED_FINISHES.get(name, PRINTED_FINISHES['Magenta'])


def motor_finish(p, original=(.38,.40,.44)):
    return MOTOR_FINISHES.get(p.motor_colour, original)


def prop_finish(p):
    return PROP_FINISHES.get(p.prop_colour, ((.22,.65,.82),0))


def prop_render_optics(p):
    return prop_optics(p.prop_colour) if p.detail_props and p.prop_colour in PROP_FINISHES else None


def antenna_finish(p):
    return VTX_HEAD_COLOURS.get(p.antenna_tip_colour, (.13,.15,.17))


def swatch(field, name):
    if field in ('colour','canopy_colour','holder_colour'):
        return COLOURS.get(name)
    if field == 'motor_colour':
        return MOTOR_FINISHES.get(name, (.38,.40,.44))
    if field == 'prop_colour':
        return PROP_FINISHES.get(name, ((.22,.65,.82),0))[0]
    if field == 'antenna_tip_colour':
        return VTX_HEAD_COLOURS.get(name, (.13,.15,.17))
    return None
