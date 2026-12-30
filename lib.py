import os, re, struct, zlib, xbmc, xbmcaddon, xbmcvfs

import strings_en

ADDON = xbmcaddon.Addon('service.cb1.ppi')
ROOT = xbmcvfs.translatePath(ADDON.getAddonInfo('path'))
TPL = os.path.join(ROOT, 'template', 'cb1')
OUT = os.path.join(ROOT, 'media', 'cb1')

# role -> (default RRGGBB, colours used in the original XML)
TEXT_ROLES = {
    't_main':  ('EEF2F3', ['FFEEF2F3', 'FFF2F5F6', 'FFF0F0F0']),
    't_value': ('C6CED2', ['FFC6CED2']),
    't_label': ('7D8A90', ['FF7D8A90', 'FF77848A', 'FF8C989E', 'FFA3AFB4', 'FFA0A0A0']),
    'accent':  ('65E18D', ['FF65E18D']),
    'warn':    ('F2C46D', ['FFF2C46D']),
}
# separately adjustable panel texts: token (= setting prefix) -> default colour
TEXT_EXTRA = {
    'tx_title':   'F2F5F6',   # column titles (Input / Processing / Output)
    'tx_head1':   'EEF2F3',   # column header, line 1
    'tx_head2':   '8C989E',   # column header, line 2
    'tx_section': 'A3AFB4',   # section titles (VIDEO, AUDIO ...)
    'tx_value':   'EEF2F3',   # values (right-hand column)
}
# background: token -> (setting prefix, default colour, default opacity %)
BACKGROUNDS = {
    'bg_main':  ('bg_main', '101518', 50),
    'bg_card':  ('bg_card', '1C2327', 100),
    'bg_modes': ('bg_modes', '1A2123', 100),
}


# Panel texts taken from the add-on's own wording when the add-on language is Hungarian
# (the build ships its own Hungarian; Felskalazas, Lejatszasi lanc and Kreativ trimmek were taken over by it
# in R2.1.0, so only these two still differ from the build; 49716 is the add-on's own CPU row label)
HU_PANEL = {49731: 'Videobitráta', 49732: 'átlag', 49733: 'Hangbitráta', 41613: 'Pufferek Kép / Hang', 41618: 'Adatfolyam / kép / revízió', 41631: 'Kimeneti felbontás', 41708: 'Jeltovábbítás', 49716: 'CPU-használat',
            41608: 'AI előtt min/max/átlag', 41622: 'DV L1 min/max/átlag', 41623: 'DV L3 min/max/átlag', 41656: 'L1 PQ max/átlag', 41657: 'L1 PQ min/max/átlag', 41658: 'L1 nit max/átlag', 41659: 'L1 nit min/max/átlag', 41665: 'L3 eltolás max/átlag', 41666: 'L3 eltolás min/max/átlag', 41693: 'Kimenet L1 min/max/átlag'}
PANEL_EN = {49716: 'CPU', 49731: 'Video bitrate', 49732: 'avg', 49733: 'Audio bitrate'}


def log(msg, level=xbmc.LOGINFO):
    xbmc.log('[service.cb1.ppi] ' + msg, level)


def _hex(value):
    v = (value or '').strip().lstrip('#').upper()
    return v if re.fullmatch(r'[0-9A-F]{6}|[0-9A-F]{8}', v) else ''


def _argb(rgb_or_argb, alpha=0xFF):
    return rgb_or_argb if len(rgb_or_argb) == 8 else '%02X%s' % (alpha, rgb_or_argb)


def _pick(prefix, default):
    custom = _hex(ADDON.getSetting(prefix + '_custom'))
    if custom:
        return custom
    return _hex(ADDON.getSetting(prefix)) or default


def colour_map():
    m = {}
    for role, (default, originals) in TEXT_ROLES.items():
        v = _pick(role, default)
        for orig in originals:
            m['c_' + orig] = orig if v == default else _argb(v)
    for token, (prefix, default, pct) in BACKGROUNDS.items():
        v = _pick(prefix + '_color', default)
        try:
            p = int(ADDON.getSetting(prefix + '_alpha'))
        except ValueError:
            p = pct
        if token == 'bg_main':
            p += 5  # the main background is 5 % more opaque than the setting, on both panels
            main_colour = v
        m[token] = _argb(v, round(max(0, min(100, p)) * 255 / 100))
    # the strip of the Video Analyzer: the colour of the main panel, its own opacity (same +5 % as the main panel)
    try:
        ap = int(ADDON.getSetting('bg_analyzer_alpha'))
    except ValueError:
        ap = BACKGROUNDS['bg_main'][2]
    m['bg_analyzer'] = _argb(main_colour, round(max(0, min(100, ap + 5)) * 255 / 100))
    # the frame of the panel: one setting for both panels (the extended window has it)
    try:
        bp = int(ADDON.getSetting('x_bg_border_alpha'))
    except ValueError:
        bp = 100
    if ADDON.getSetting('x_show_border') == 'false':
        bp = 0
    m['bg_border'] = _argb(_hex(ADDON.getSetting('x_bg_border_custom')) or _hex(ADDON.getSetting('x_bg_border_color')) or '262A33',
                           round(max(0, min(100, bp)) * 255 / 100))
    m['hl'] = _argb(_pick('hl_color', '12A0C7'))
    # selected button of the extended-info switch: the selection colour of the extended window
    try:
        p = int(ADDON.getSetting('x_bg_sel_alpha'))
    except ValueError:
        p = 90
    m['btn_sel'] = _argb(_hex(ADDON.getSetting('x_bg_sel_custom')) or _hex(ADDON.getSetting('x_bg_sel_color')) or '4FC3F7',
                         round(max(0, min(100, p)) * 255 / 100))
    for token, default in TEXT_EXTRA.items():
        m[token] = _argb(_pick(token, default))
    # the bitrate graphs: on, the Video Analyzer and the Extended button sit in the bottom strip (its meters are
    # pulled together to make room); off, everything is where it always was
    on = ADDON.getSetting('graphs') != 'false'
    m['top_on'], m['bot_on'] = ('false', 'true') if on else ('true', 'false')
    m['rg'] = '282' if on else '0'
    m['meters_left'] = '72' if on else '96'
    m['mw'] = '292'
    m['card_x'] = '66' if on else '72'   # the strip is 6 wider each side with the graphs: the items start at its old edge
    m['mlh'] = '84'   # height of the strip's list: the lowered values must not be clipped
    m['vtop'], m['btop'] = '35', '51'   # values and bars sit low in the (taller) strip, graphs on or off
    m['mw_drop'], m['mwl_drop'] = ('208', '184') if on else ('292', '268')
    m['mw_temp'], m['mwl_temp'] = ('150', '126') if on else ('292', '268')
    for b, spare_top, spare_bot in (('9700', '9790', '9792'), ('9701', '9791', '9793')):
        # one of the two buttons is hidden: it gets another id so the focus can never land on it
        m['b%s_top' % b], m['b%s_bot' % b] = (spare_top, b) if on else (b, spare_bot)
    return m


PANEL_DIR = 'special://profile/addon_data/service.cb1.ppi/'


def _png(w, h, rgba):
    def chunk(t, d):
        c = struct.pack('>I', len(d)) + t + d
        return c + struct.pack('>I', zlib.crc32(t + d) & 0xffffffff)
    raw = b''.join(b'\x00' + rgba[y * w * 4:(y + 1) * w * 4] for y in range(h))
    return (b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', struct.pack('>IIBBBBB', w, h, 8, 6, 0, 0, 0))
            + chunk(b'IDAT', zlib.compress(raw, 9)) + chunk(b'IEND', b''))


def bake_panel(fill, ring, prefix='panel', masks='panel-masks.bin'):
    """One 64x64 nine-patch texture with the fill and the frame in it (fill, ring: AARRGGBB), so the frame
    always has the size of the background (the core resizes the background of the CB1 panel). Returns its path."""
    d = xbmcvfs.translatePath(PANEL_DIR)
    name = '%s-%s-%s.png' % (prefix, fill, ring)
    path = os.path.join(d, name)
    try:
        os.makedirs(d, exist_ok=True)
        if not os.path.exists(path):
            with open(os.path.join(ROOT, 'resources', 'media', masks), 'rb') as f:
                mk = f.read()
            fm, rm = mk[:4096], mk[4096:8192]
            fa, fc = int(fill[:2], 16) / 255.0, [int(fill[i:i + 2], 16) for i in (2, 4, 6)]
            ra, rc = int(ring[:2], 16) / 255.0, [int(ring[i:i + 2], 16) for i in (2, 4, 6)]
            out = bytearray()
            for i in range(4096):
                a1 = fa * fm[i] / 255.0          # fill coverage
                a2 = ra * rm[i] / 255.0          # frame coverage, drawn over the fill
                a = a2 + a1 * (1 - a2)
                if a <= 0:
                    out += b'\x00\x00\x00\x00'
                    continue
                for k in range(3):
                    out.append(int(round((rc[k] * a2 + fc[k] * a1 * (1 - a2)) / a)))
                out.append(int(round(a * 255)))
            tmp = path + '.tmp'
            with open(tmp, 'wb') as f:
                f.write(_png(64, 64, bytes(out)))
            os.replace(tmp, path)
            for old in os.listdir(d):
                if old.startswith(prefix + '-') and old.endswith('.png') and old != name:
                    try:
                        os.remove(os.path.join(d, old))
                    except OSError:
                        pass
        return PANEL_DIR + name
    except Exception as e:
        log('panel texture failed: %s' % e, xbmc.LOGWARNING)
        return ''


def lang():
    """'hu' or 'en': the 'lang' setting (auto = Kodi UI language, Hungarian only if it is Hungarian)."""
    v = ADDON.getSetting('lang')
    if v in ('1', 'en'):
        return 'en'
    if v in ('2', 'hu'):
        return 'hu'
    try:
        return 'hu' if xbmc.getLanguage(xbmc.ISO_639_1) == 'hu' else 'en'
    except Exception:
        return 'en'


def T(text):
    """Label of the mobile-app server in the chosen language (source text is Hungarian)."""
    return strings_en.APP.get(text, text) if lang() == 'en' else text


def generate():
    """Build media/cb1 XML files from template/cb1 using the current settings."""
    if not os.path.isdir(TPL):
        log('template/cb1 is missing: nothing to generate', xbmc.LOGWARNING)
        return
    cm = colour_map()
    cm['panel_tex'] = (bake_panel(cm['bg_main'], cm['bg_border'])
                       or 'special://home/addons/service.cb1.ppi/resources/media/panel-round.png')
    # the core resizes the background of the modes window too: the frame is baked into it
    cm['switch_tex'] = (bake_panel(cm['bg_modes'], cm['bg_border'], 'switch', 'switch-masks.bin')
                        or 'special://xbmc/media/cb1/$INFO[System.CB1Palette]/cb1-switch-panel.png')
    # the Video Analyzer strip of the new build: same frame as the panels, its own opacity
    cm['analyzer_tex'] = (bake_panel(cm['bg_analyzer'], cm['bg_border'], 'analyzer')
                          or 'special://xbmc/media/cb1/$INFO[System.CB1Palette]/cb1-switch-panel.png')
    hu = lang() == 'hu'
    cm['ext_label'] = 'Bővített' if hu else 'Extended'
    os.makedirs(OUT, exist_ok=True)
    for name in os.listdir(TPL):
        with open(os.path.join(TPL, name), encoding='utf-8') as f:
            data = f.read()
        data = re.sub(r'@@([A-Za-z0-9_]+)@@', lambda mo: cm.get(mo.group(1), mo.group(0)), data)
        texts = HU_PANEL if hu else PANEL_EN
        data = re.sub(r'\$LOCALIZE\[(\d+)\]', lambda mo: texts.get(int(mo.group(1)), mo.group(0)), data)
        with open(os.path.join(OUT, name), 'w', encoding='utf-8') as f:
            f.write(data)
    # The core reads its theme colours (CB1Text, CB1Accent ...) from media/cb1/<Theme>.xml.
    # Our bind mount hides those files, so write the same names with the addon's fixed colours
    # (theme independent): otherwise the core's own labels (active tab ...) come out dark.
    g = lambda k, d: cm.get(k, d)
    th = {'CB1Text': g('c_FFF2F5F6', 'FFF2F5F6'), 'CB1Muted': g('c_FF7D8A90', 'FF7D8A90'),
          'CB1Focus': g('btn_sel', g('hl', 'FF244D78')), 'CB1FocusText': 'FF000000',
          'CB1Panel': g('bg_modes', 'FF0F1417'), 'CB1Active': 'FF3A4448',
          'CB1Base': g('bg_modes', 'FF0F1417'), 'CB1Accent': g('c_FF65E18D', 'FF65E18D'),
          'CB1Circuit': g('c_FF65E18D', 'FF65E18D'), 'CB1Track': g('c_FF8C989E', 'FF8C989E'),
          'CB1Tool': g('c_FF65E18D', 'FF65E18D'), 'CB1SurfaceTint': g('c_FF8C989E', 'FF8C989E'),
          'CB1Top': g('bg_modes', 'FF0F1417'), 'CB1Bottom': g('bg_modes', 'FF0F1417'),
          'CB1Rule': 'FF353B3F', 'CB1Edge': 'FF353B3F', 'CB1SheetEdge': 'FF353B3F'}
    body = '<colors>\n' + ''.join('  <color name="%s">%s</color>\n' % kv for kv in sorted(th.items())) + '</colors>\n'
    for theme in ('Altair', 'Boreal', 'Frost', 'Ink', 'Vert'):
        with open(os.path.join(OUT, theme + '.xml'), 'w', encoding='utf-8') as f:
            f.write(body)
    log('generated: ' + ', '.join('%s=%s' % kv for kv in sorted(cm.items()) if not kv[0].startswith('c_')))


PANEL_FILE = 'special://profile/addon_data/service.cb1.ppi/panel.txt'


def panel_get():
    """The panel that opens: 'orig' (the build's panel) or 'ext' (the extended window); the last one used."""
    try:
        f = xbmcvfs.File(PANEL_FILE)
        v = f.read().strip()
        f.close()
        return 'ext' if v == 'ext' else 'orig'
    except Exception:
        return 'orig'


def panel_set(v):
    v = 'ext' if v == 'ext' else 'orig'
    xbmcgui_home().setProperty('cb1.panel', v)
    try:
        d = xbmcvfs.translatePath('special://profile/addon_data/service.cb1.ppi/')
        os.makedirs(d, exist_ok=True)
        f = xbmcvfs.File(PANEL_FILE, 'w')
        f.write(v)
        f.close()
    except Exception as e:
        log('panel memory not saved: %s' % e, xbmc.LOGWARNING)


def xbmcgui_home():
    import xbmcgui
    return xbmcgui.Window(10000)
