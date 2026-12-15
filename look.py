"""The colours and the shape of the window: the settings of the add-on go into PlayerInfo.xml.

resources/template/PlayerInfo.tpl.xml has @@tokens@@ where a colour or a rounded texture goes; this makes
resources/skins/Default/1080i/PlayerInfo.xml from it each time the window opens (only when it changed).
"""
import os
import re

import xbmc
import xbmcaddon
import xbmcvfs

ID = 'service.cb1.ppi'
MEDIA = 'special://home/addons/%s/resources/media/' % ID

TEXT = {
    't_main': 'EEF1F6', 't_label': '8C93A1', 't_value': 'B6BDC9', 't_section': 'A9B6CC',
    't_accent': 'FFDEB3', 't_warn': 'F2A23C', 't_spk_on': '0D0E12', 't_spk_off': '6C7482', 't_hgt_on': '0D0E12',
}
# token -> (setting prefix, default RRGGBB)
BACKGROUNDS = {
    'bg_main': ('bg_main', '0D0E12'), 'bg_card': ('bg_card', '1E2128'), 'bg_card2': ('bg_card2', '2A2E37'),
    'bg_box': ('bg_box', '14171C'), 'bg_btn': ('bg_btn', '15181E'), 'bg_sel': ('bg_sel', 'FFDEB3'),
    'bg_tab': ('bg_tab', '20242C'), 'bg_mode': ('bg_mode', '000000'), 'bg_spk_on': ('bg_spk_on', 'FFDEB3'), 'bg_hgt_on': ('bg_hgt_on', '4FC3F7'), 'bg_spk_off': ('bg_spk_off', '0D0E12'),
}
BORDER = ('bg_border', '262A33')


class Cfg:
    """The settings of the extended window: stored in the settings of this add-on with the prefix x_ (the language is shared)."""

    def __init__(self, addon=None):
        self.addon = addon or xbmcaddon.Addon(ID)

    @staticmethod
    def _k(key):
        return key if key == 'lang' else 'x_' + key

    def getSetting(self, key):
        return self.addon.getSetting(self._k(key))

    def setSetting(self, key, value):
        return self.addon.setSetting(self._k(key), value)


def cfg():
    return Cfg()


def _hex(value):
    v = (value or '').strip().lstrip('#').upper()
    return v if re.fullmatch(r'[0-9A-F]{6}|[0-9A-F]{8}', v) else ''


def _argb(v, alpha=0xFF):
    return v if len(v) == 8 else '%02X%s' % (alpha, v)


def colour_map(addon):
    def pick(setting, default, custom_id=None):
        return _hex(addon.getSetting(custom_id or setting + '_custom')) or _hex(addon.getSetting(setting)) or default

    m = {tok: _argb(pick(tok, default)) for tok, default in TEXT.items()}
    for tok, (prefix, default) in BACKGROUNDS.items():
        v = pick(prefix + '_color', default, prefix + '_custom')
        try:
            p = int(addon.getSetting(prefix + '_alpha'))
        except ValueError:
            p = 80 if tok == 'bg_mode' else 100
        m[tok] = _argb(v, max(1, round(max(0, min(100, p)) * 255 / 100)))
    # the background of the panel comes from the CB1 panel (the settings without the x_ prefix), so the two panels look the same
    raw = getattr(addon, 'addon', None)
    if raw is not None:
        v = _hex(raw.getSetting('bg_main_custom')) or _hex(raw.getSetting('bg_main_color'))
        if v:
            try:
                p = int(raw.getSetting('bg_main_alpha'))
            except ValueError:
                p = 50
            p += 5  # 5 % more opaque than the setting, same as the panel of the CB1
            m['bg_main'] = _argb(v, max(1, round(max(0, min(100, p)) * 255 / 100)))
    # the panel sits on the bottom edge like the panel of the CB1 (its glass ends about 8 px above the bottom of the screen)
    m['gtop'] = '319' if addon.getSetting('dock_bottom') == 'true' else '162'
    # always rounded
    m.update(sb=' border="12"', stex=MEDIA + 'round-small.png', pb=' border="24"', ptex=MEDIA + 'panel-round.png',
             hl_l='-24', hl_w='1808', rtex=MEDIA + 'panel-ring.png', rb=' border="24"')
    m.update(ln_top='01000000', ln_a='01000000')  # the top highlight lines are gone (invisible)
    try:
        bp = int(addon.getSetting('bg_border_alpha'))
    except ValueError:
        bp = 100
    if addon.getSetting('show_border') == 'false':
        bp = 0
    m['bg_border'] = _argb(pick(BORDER[0] + '_color', BORDER[1], BORDER[0] + '_custom'), round(max(0, min(100, bp)) * 255 / 100))
    return m


def language(addon=None):
    """'hu' or 'en': the language setting of the add-on (automatic: the language of Kodi); anything but Hungarian is English."""
    v = xbmcaddon.Addon(ID).getSetting('lang')
    if v in ('1', 'en'):
        return 'en'
    if v in ('2', 'hu'):
        return 'hu'
    try:
        return 'hu' if xbmc.getLanguage(xbmc.ISO_639_1).lower().startswith('hu') else 'en'
    except Exception:  # the language of Kodi is not known
        return 'en'


def includes_file(path):
    return os.path.join(path, 'resources', 'skins', 'Default', '1080i',
                        'Includes.en.xml' if language() == 'en' else 'Includes.xml')


def generate(path):
    """Write PlayerInfo.xml from the template and the settings; returns True when it was written."""
    addon = cfg()
    m = colour_map(addon)
    with open(os.path.join(path, 'resources', 'template', 'PlayerInfo.tpl.en.xml' if language() == 'en' else 'PlayerInfo.tpl.xml'), encoding='utf-8') as f:
        text = f.read()
    text = re.sub(r'@@(\w+)@@', lambda g: m.get(g.group(1), ''), text)
    if language() == 'hu':
        import lib
        text = re.sub(r'\$LOCALIZE\[(\d+)\]', lambda g: lib.HU_PANEL.get(int(g.group(1)), g.group(0)), text)
    out = os.path.join(path, 'resources', 'skins', 'Default', '1080i', 'PlayerInfo.xml')
    try:
        with open(out, encoding='utf-8') as f:
            if f.read() == text:
                return False
    except OSError:
        pass
    with open(out, 'w', encoding='utf-8') as f:
        f.write(text)
    return True


def reset_look(path):
    """Colours, opacities, shape and lines of the extended window back to the defaults."""
    with open(os.path.join(path, 'resources', 'settings.xml'), encoding='utf-8') as f:
        xml = f.read()
    addon = xbmcaddon.Addon(ID)
    n = 0
    for sid, default in re.findall(r'<setting id="(x_\w+)" type="(?:string|integer|boolean)" label="\d+"[^>]*>'
                                   r'<level>0</level><default>([^<]*)</default>', xml):
        addon.setSetting(sid, default)
        n += 1
    return n
