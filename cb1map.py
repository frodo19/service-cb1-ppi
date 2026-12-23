"""The CB1 build -> the values the extended window reads.

The window (template, looks, settings) is the one of the extended info window. It reads cb1x.* properties
of the Home window; the CB1 build publishes other values (Window(playerprocessinfo) DV.* properties and
Player.Process labels). This module works the cb1x.* values out from the CB1 ones. A value that has no
CB1 source is left empty, and the row of the window that needs it stays hidden or reads "not known".
"""
import os
import re

import xbmc
import xbmcvfs

CB = 'Window(playerprocessinfo).Property(%s)'
DV_NAMES = ['DV.AIL1', 'DV.AIL3', 'DV.AIModel', 'DV.AdmissionReason', 'DV.AppliedBlocks', 'DV.AtomicResult', 'DV.BL', 'DV.BeforeAI', 'DV.CLL', 'DV.CM', 'DV.CPU', 'DV.Circuit', 'DV.Committed', 'DV.CreativeTrims', 'DV.DecodedHLG', 'DV.Display', 'DV.DisplayBlack', 'DV.DroppedSkipped', 'DV.EL', 'DV.Engine', 'DV.Enhanced', 'DV.FEL', 'DV.FELUpscaling', 'DV.Fallback', 'DV.GPUAvailable', 'DV.GPURender', 'DV.HDR10PlusAverage', 'DV.HDR10PlusCurve', 'DV.HDR10PlusMaxSCL', 'DV.HDR10PlusSaturation', 'DV.HDR10PlusSection', 'DV.HDR10PlusTarget', 'DV.HDR10Target', 'DV.HDR10TargetLabel', 'DV.HDR10TargetOrigin', 'DV.HdmiFormat', 'DV.L10', 'DV.L11', 'DV.L1Nits', 'DV.L1PQ', 'DV.L254', 'DV.L255', 'DV.L3', 'DV.L4', 'DV.L5', 'DV.L9', 'DV.Layers', 'DV.Level', 'DV.LldvBlue', 'DV.LldvGreen', 'DV.LldvRed', 'DV.LocalCM4', 'DV.Mastering', 'DV.Memory', 'DV.MinimumLinkBits', 'DV.Mode', 'DV.OutputL1', 'DV.OutputL2Targets', 'DV.OutputL8Targets', 'DV.OutputStage', 'DV.ParsedBlocks', 'DV.Precision', 'DV.ProcessingVisible', 'DV.Profile', 'DV.ProfileDetail', 'DV.RPU', 'DV.Reconstruction', 'DV.ReferenceWarning', 'DV.RequestedPolicy', 'DV.SDROutputGamut', 'DV.SignalDisplay', 'DV.SignalIntent', 'DV.SourceBits', 'DV.SourceColour', 'DV.SourceLight', 'DV.SourceMastering', 'DV.SourcePixelFormat', 'DV.TVProfile', 'DV.ToneCurve', 'DV.TransmittedBlocks', 'DV.Transport', 'DV.UsedHDR10PlusAverage', 'DV.UsedHDR10PlusAvg', 'DV.UsedHDR10PlusMax', 'DV.UsedHDR10PlusMaxRGB', 'DV.UsedHDRCLL', 'DV.UsedHDRMax', 'DV.UsedHDRMin', 'DV.UsedHDRStatic', 'DV.UsedL1Nits', 'DV.UsedL1PQ', 'DV.UsedL3', 'DV.UsedL6Max', 'DV.Version', 'DV.VideoUpscaler']
PP_NAMES = ['audiobedobjects', 'audiobedobjectslabel', 'audiodecoder', 'audiodialnorm', 'audiooutputchannels', 'audiooutputcodec', 'audiooutputdata', 'audiooutputtransport', 'audioqueuedatalevel', 'audioqueuelevel', 'audiosourcebitrate', 'audiosourcechannels', 'audiosourceformat', 'audiosourcetitle', 'deintmethod', 'pixformat', 'videodar', 'videodecoder', 'videofps', 'videoheight', 'videolivebitrate', 'videooutputhdrtype', 'videoqueuedatalevel', 'videoqueuelevel', 'videoscantype', 'videowidth']
BOOLISH = ('RPU', 'DecodedHLG', 'Committed', 'Fallback', 'LocalCM4', 'Enhanced', 'GPUAvailable', 'ProcessingVisible')
EXTRA = ('VideoPlayer.HdrType', 'VideoPlayer.AudioCodec', 'VideoPlayer.AudioChannels', 'VideoPlayer.VideoResolution',
         'VideoPlayer.VideoCodec', 'VideoPlayer.VideoAspect', 'System.CpuUsage', 'System.Memory(used.percent)')
DUMP = 'special://temp/cb1_ppi_window_values.txt'
_PUBLISHED = set()


def cb(name):
    return xbmc.getInfoLabel(CB % name)


def pp(name):
    return xbmc.getInfoLabel('Player.Process(%s)' % name)


def _num(text):
    m = re.search(r'\d+(?:[.,]\d+)?', text or '')
    return float(m.group(0).replace(',', '.')) if m else None


def _spk(layout):
    """Speaker codes (;FL;FR;...) from a layout label such as 5.1, 7.1, 2.0, 7.1.4."""
    low = (layout or '').lower()
    if 'stereo' in low:
        return ';FL;FR;'
    if 'mono' in low:
        return ';FC;'
    m = re.match(r'\s*(\d+)\.(\d)(?:\.(\d))?', layout or '')
    if not m:
        n = _num(layout)
        if n is None:
            return ''
        n = int(n)
        m = {1: (1, 0, 0), 2: (2, 0, 0), 3: (2, 1, 0), 4: (4, 0, 0), 6: (5, 1, 0), 8: (7, 1, 0)}.get(n)
        if m is None:
            return ''
        main, lfe, hgt = m
    else:
        main, lfe, hgt = int(m.group(1)), int(m.group(2)), int(m.group(3) or 0)
    ch = {1: ['FC'], 2: ['FL', 'FR'], 3: ['FL', 'FR', 'FC'], 4: ['FL', 'FR', 'BL', 'BR'],
          5: ['FL', 'FR', 'FC', 'BL', 'BR'], 6: ['FL', 'FR', 'FC', 'BL', 'BR', 'BC'],
          7: ['FL', 'FR', 'FC', 'BL', 'BR', 'SL', 'SR']}.get(main)
    if ch is None:
        return ''
    ch = list(ch)
    if lfe:
        ch.insert(3 if main >= 3 else len(ch), 'LFE')
    if hgt == 2:
        ch += ['TFL', 'TFR']
    elif hgt == 4:
        ch += ['TFL', 'TFR', 'TBL', 'TBR']
    return ';' + ';'.join(ch) + ';'


def _audio_format(codec):
    c = (codec or '').lower()
    for pre, val in (('truehd', 'truehd'), ('eac3', 'eac3'), ('ac3', 'ac3'), ('dtshd_ma', 'dtshd_ma'),
                     ('dtshd_hra', 'dtshd'), ('dtshd', 'dtshd'), ('dts', 'dts'), ('mlp', 'mlp')):
        if c.startswith(pre):
            return val
    return ''


def _hdr(label):
    c = (label or '').lower().replace(' ', '').replace('-', '').replace('+', 'plus')
    if 'dolby' in c or c in ('dv', 'dolbyvision'):
        return 'dv'
    if 'hdr10plus' in c:
        return 'hdr10plus'
    if 'hdr10' in c or c == 'hdr':
        return 'hdr10'
    if 'hlg' in c:
        return 'hlg'
    return 'sdr' if c else ''


LEVELS = (1, 2, 3, 4, 5, 6, 8, 9, 10, 11, 254, 255)
# the three rows of the Dolby Vision page: in the file / used by the player / sent to the TV
LEVEL_ROWS = (('lvfile', 'DV.ParsedBlocks'), ('lvused', 'DV.AppliedBlocks'), ('lvsent', 'DV.TransmittedBlocks'))


def _levels(v, force=False):
    """dv.lvfile / lvused / lvsent (+ .N per level: 1 = present, - = absent) from the CB1 block lists.
    force (the output is Dolby Vision): the three rows are always there, hollow when nothing is known."""
    any_row = False
    first = None
    for key, name in LEVEL_ROWS:
        text = cb(name).strip()
        have = set(int(x) for x in re.findall(r'L(\d+)', text))
        if not have and first and re.search(r'eredeti|original', text.lower()):
            text, have = first
        if not have and not force:
            continue
        if first is None and have:
            first = (text, have)
        v['dv.' + key] = text if have else '-'
        for n in LEVELS:
            v['dv.%s.%d' % (key, n)] = '1' if n in have else '-'
        any_row = True
    if any_row:
        v['dv.lvhead'] = '1'

_STATIC = {}


def _static():
    """Values that do not change during playback (versions), read once."""
    if _STATIC:
        return _STATIC
    _STATIC['x'] = ''
    try:
        osr = {}
        with open('/etc/os-release', encoding='utf-8') as f:
            for line in f:
                if '=' in line:
                    k, val = line.rstrip().split('=', 1)
                    osr[k] = val.strip('"')
        _STATIC['build'] = osr.get('BUILD_ID') or osr.get('LIBREELEC_BUILD') or osr.get('VERSION_ID') or ''
        _STATIC['os'] = osr.get('VERSION_ID') or osr.get('VERSION') or ''
    except OSError:
        pass
    try:
        _STATIC['kernel'] = os.uname().release
    except Exception:
        pass
    try:
        _STATIC['driver'] = os.path.basename(os.readlink('/sys/class/drm/card0/device/driver'))
    except OSError:
        pass
    try:
        base = '/sys/class/drm'
        for d in sorted(os.listdir(base)):
            if '-' not in d or not d.startswith('card'):
                continue
            with open(os.path.join(base, d, 'status')) as f:
                if f.read().strip() != 'connected':
                    continue
            _STATIC['conn'] = d.split('-', 1)[1]
            try:
                with open(os.path.join(base, d, 'edid'), 'rb') as f:
                    e = f.read()
                for i in range(54, 126, 18):
                    if e[i:i + 3] == b'\x00\x00\x00' and e[i + 3] == 0xFC:
                        _STATIC['edid'] = e[i + 5:i + 18].split(b'\n')[0].decode('ascii', 'ignore').strip()
                        break
            except OSError:
                pass
            break
    except OSError:
        pass
    return _STATIC



def _cpu_mhz():
    import glob
    vals = []
    for f in glob.glob('/sys/devices/system/cpu/cpu[0-9]*/cpufreq/scaling_cur_freq'):
        try:
            with open(f) as fh:
                vals.append(int(fh.read().strip()))
        except (OSError, ValueError):
            pass
    return '%d MHz' % round(sum(vals) / len(vals) / 1000) if vals else ''


def _gpu_mhz():
    import glob
    for f in glob.glob('/sys/class/drm/card*/device/pp_dpm_sclk'):
        try:
            with open(f) as fh:
                for line in fh:
                    m = re.search(r'(\d+)\s*[Mm][Hh][Zz]\s*\*', line)
                    if m:
                        return '%s MHz' % m.group(1)
        except OSError:
            pass
    return ''


def _known(text):
    text = (text or '').strip()
    return text if text and text.upper() != 'N/A' and any(c.isalnum() for c in text) else ''


def _nits(text):
    return re.sub(r'\s*nits\s*$', '', _known(text)).replace('|', '/').strip()


def _extra(v):
    """Versions, Dolby Vision / HDR10+ source values from the CB1 properties."""
    st = _static()
    eng = _known(cb('DV.Engine'))
    # the release of the CB1 build is in System.OSVersionInfo (the skins read it there); DV.Engine is the engine's own version,
    # which does not always change with the release
    rel = re.search(r'CB1[\s_-]*R?\s*(\d+(?:\.\d+)+)', xbmc.getInfoLabel('System.OSVersionInfo') or '', re.I)
    if rel:
        v['sys.osname'] = rel.group(1)
    elif eng or st.get('os'):
        v['sys.osname'] = (eng.replace('CB1', '').strip() or st.get('os', ''))
    if st.get('build'):
        v['sys.build'] = st['build']
    if st.get('kernel'):
        v['sys.kernel'] = st['kernel']
    if st.get('driver'):
        v['out.driver'] = st['driver']
    mast = _nits(cb('DV.SourceMastering')) or _nits(cb('DV.Mastering'))
    if mast:
        v['src.mastering'] = mast
    cll = _known(cb('DV.SourceLight')) or _known(cb('DV.CLL'))
    if cll:
        v['src.cll'] = cll
    l1 = cb('DV.OutputL1') or cb('DV.AIL1')
    if re.search(r'\d', l1 or ''):
        v['dv.l1'] = l1.replace('|', '/').strip()
    l3 = cb('DV.AIL3') or cb('DV.UsedL3')
    if re.search(r'\d', l3 or ''):
        v['dv.l3'] = l3.replace('|', '/').strip()
    if _known(cb('DV.L1PQ')):
        v['dv.l1pq'] = cb('DV.L1PQ')
    for key, name in (('dv.fel', 'DV.FEL'), ('dv.blocks', 'DV.ParsedBlocks'),
                      ('dv.trims', 'DV.CreativeTrims'), ('dv.cmsent', 'DV.CM'), ('dv.l4', 'DV.L4'), ('dv.l5', 'DV.L5'),
                      ('dv.l9', 'DV.L9'), ('dv.l10', 'DV.L10'), ('dv.l11', 'DV.L11'), ('dv.l254', 'DV.L254'),
                      ('dv.l255', 'DV.L255')):
        val = _known(cb(name))
        if key == 'dv.blocks' and not re.search(r'L\d', val):
            val = ''
        if key == 'dv.cmsent' and not re.search(r'\d', val):
            val = ''
        if val:
            v[key] = val
    lay = (cb('DV.Layers') + ' ' + cb('DV.FEL')).upper()
    if 'FEL' in lay and 'FEL NÉLKÜL' not in lay and 'NO FEL' not in lay:
        v['dv.layers'] = 'FEL'
    elif 'MEL' in lay:
        v['dv.layers'] = 'MEL'
    elif _known(cb('DV.Layers')):
        v['dv.layers'] = 'BL'
    rec = cb('DV.Reconstruction').lower()
    if 'hdr10+' in rec or 'hdr10plus' in rec:
        v['dv.origin'] = 'hdr10pluscurve' if ('görbe' in rec or 'curve' in rec) else 'hdr10plus'
    elif 'mért' in rec or 'measured' in rec:
        v['dv.origin'] = 'measured'


def _hdr_values(v, out):
    """Mastering / MaxCLL of the video, and what the display is sent in the HDR10 modes."""
    mast = _nits(cb('DV.SourceMastering')) or _nits(cb('DV.Mastering'))
    if mast:
        v['src.mastering'] = mast
    cll = _known(cb('DV.SourceLight')) or _known(cb('DV.CLL'))
    if cll:
        v['src.cll'] = cll
    if out not in ('hdr10', 'hdr10plus'):
        return
    mx, mn = _nits(cb('DV.UsedHDRMax')), _nits(cb('DV.UsedHDRMin'))
    sm = '%s / %s' % (mx, mn) if mx and mn else (mx or '')
    sc = _known(cb('DV.UsedHDRCLL')).replace('|', '/')
    if not sm:
        sm = mast or _nits(cb('DV.HDR10Target'))
    if not sc:
        sc = cll.replace('|', '/') if cll else ''
    if sm:
        v['out.mastering'] = sm
        v['out.cll'] = sc or 'none'
    elif sc:
        v['out.cll'] = sc


def compute():
    """The cb1x.* values (name without the prefix -> text) from the CB1 build."""
    v = {}
    playing = xbmc.getCondVisibility('Player.HasVideo')
    if not playing:
        return v
    w, h = pp('videowidth'), pp('videoheight')
    if w and h:
        v['video.size'] = '%s x %s' % (w, h)
    dec = (pp('videodecoder') + ' ' + pp('pixformat')).lower()
    if dec.strip():
        hw = any(k in dec for k in ('vaapi', 'vdpau', 'drm', 'v4l2', 'nvdec', 'cuda', 'dxva', 'd3d11', 'qsv', 'mediacodec', 'hw'))
        v['video.decoding'] = 'hw' if hw else 'sw'
        if hw:
            api = pp('pixformat').strip() or pp('videodecoder').rsplit('-', 1)[-1]
            v['video.api'] = api.upper() if api.islower() else api
    tvh = xbmc.getInfoLabel('System.SupportedHDRTypes').strip()
    if tvh:
        v['tv.hdr'] = tvh
    src = _hdr(xbmc.getInfoLabel('VideoPlayer.HdrType'))
    out = _hdr(pp('videooutputhdrtype'))
    sig = (cb('DV.SignalIntent') + ' ' + cb('DV.SignalDisplay')).lower()
    if out != 'dv' and ('tv-led' in sig or 'lldv' in sig):
        out = 'dv'
    if not out:
        md = cb('DV.Mode').lower()
        if 'dolby' in md and 'native' not in md and 'natív' not in md:
            out = 'dv'
        elif 'hdr10' in md:
            out = 'hdr10'
        elif 'sdr' in md:
            out = 'sdr'
    if src in ('hdr10', '') and _known(cb('DV.HDR10PlusTarget')):
        src = 'hdr10plus'
    if src and src != 'sdr':
        v['src.hdrtype'] = src
    if out:
        v['out.signal'] = 'pq' if out == 'hdr10' else out
    if src == 'dv':
        v['dv.state'] = 'native' if out == 'dv' else ('hdr10' if out in ('hdr10', 'hdr10plus') else 'sdr')
    if 'low' in cb('DV.Transport').lower():
        v['dv.transport'] = 'lowlatency'
    codec = xbmc.getInfoLabel('VideoPlayer.AudioCodec')
    fmt = _audio_format(codec)
    if fmt:
        v['audio.format'] = fmt
    trans = (pp('audiooutputtransport') + ' ' + pp('audiooutputdata')).lower()
    if trans.strip():
        v['audio.path'] = 'bitstream' if any(k in trans for k in ('iec', 'bitstream', 'passthrough', 'hdmi')) and 'pcm' not in trans else 'pcm'
    n = _num(pp('audiooutputchannels'))
    if n:
        v['audio.channels'] = str(int(n)) if '.' not in pp('audiooutputchannels') else str(int(n) + int(_num(pp('audiooutputchannels').split('.', 1)[1]) or 0))
    spk = _spk(pp('audiosourcechannels')) or _spk(xbmc.getInfoLabel('VideoPlayer.AudioChannels'))
    if spk:
        v['audio.spk'] = spk
        v['audio.layout'] = ', '.join(x for x in spk.split(';') if x)
    lbl = (pp('audiosourcechannels') or xbmc.getInfoLabel('VideoPlayer.AudioChannels') or '').strip()
    m = re.match(r'(\d+\.\d(?:\.\d)?)', lbl)
    if m:
        v['audio.chlabel'] = m.group(1)
    elif lbl.lower().startswith('stereo'):
        v['audio.chlabel'] = '2.0'
    elif lbl.lower().startswith('mono'):
        v['audio.chlabel'] = '1.0'
    elif _num(lbl) and int(_num(lbl)) in (1, 2, 6, 8):
        v['audio.chlabel'] = {1: '1.0', 2: '2.0', 6: '5.1', 8: '7.1'}[int(_num(lbl))]
    cpu = [float(x) for x in re.findall(r'#\d+:\s*([\d.]+)%', xbmc.getInfoLabel('System.CpuUsage'))]
    if cpu:
        v['sys.cpu'] = str(round(sum(cpu) / len(cpu)))
    mem = _num(xbmc.getInfoLabel('System.Memory(used.percent)'))
    if mem is not None:
        v['sys.memorypct'] = str(round(mem))
    _hdr_values(v, out)
    if src == 'dv' or out == 'dv':
        _levels(v, out == 'dv')
        _extra(v)
    else:
        st = _static()
        for k, key in (('sys.build', 'build'), ('sys.kernel', 'kernel'), ('out.driver', 'driver')):
            if st.get(key):
                v[k] = st[key]
    prec = _known(cb('DV.Precision'))
    if prec:
        if re.search(r'f(?:p|loat)?\s*16|16\s*f', prec.lower()):
            v['out.fbdepth'] = '16f'
        elif _num(prec):
            v['out.fbdepth'] = str(int(_num(prec)))
    trans = _known(cb('DV.Transport'))
    if trans and out != 'dv':
        v['out.transport'] = trans
    scr = re.split(r'\s+-\s+', xbmc.getInfoLabel('System.ScreenResolution').strip())[0].strip()
    if scr:
        v['out.mode'] = scr
        v['out.modeplain'] = scr
    for key, label in (('play.vdata', 'videoqueuedatalevel'), ('play.adata', 'audioqueuedatalevel')):
        num = _num(pp(label))
        if num is not None and '-' not in pp(label):
            v[key] = str(round(num))
    st = _static()
    disp = _known(cb('DV.Display')) or st.get('edid', '')
    if disp:
        v['out.display'] = disp
    elif st.get('conn'):
        v['out.display'] = st['conn']
    if scr and not _same_mode(scr, v.get('out.display', '')):
        v['out.modediff'] = '1'
    hf = _known(cb('DV.HdmiFormat'))
    if hf:
        v['out.colorspace'] = hf
    sc = re.sub(r'\s*\((?:feltételezett|assumed)\)', '', cb('DV.SourceColour')).strip()
    if _known(sc):
        v['cb1.srccolour'] = sc
    mhz = _cpu_mhz()
    if mhz:
        v['sys.cpumhz'] = mhz
    gm = _gpu_mhz()
    if gm:
        v['sys.gpumhz'] = gm
    mu = re.sub(r'\s*([A-Za-z]+)$', r' \1', xbmc.getInfoLabel('System.Memory(used)').strip())
    if mu:
        v['sys.memused'] = mu
    cl = _num(xbmc.getInfoLabel('Player.CacheLevel'))
    if cl is not None:
        v['play.cache'] = str(round(cl))
        v['bar.cache'] = str(round(cl / 5))
    if v.get('sys.cpu'):
        v['bar.cpu'] = str(round(float(v['sys.cpu']) / 5))
    if v.get('sys.memorypct'):
        v['bar.mem'] = str(round(float(v['sys.memorypct']) / 5))
    yn = {'yes': 'Igen', 'true': 'Igen', 'on': 'Igen', 'no': 'Nem', 'false': 'Nem', 'off': 'Nem'}
    for name in BOOLISH:
        raw = cb('DV.' + name).strip()
        if raw:
            v['cb1.' + name] = yn.get(raw.lower(), raw)
    # the Output section of the new build: what was asked for the HDMI link (same rule as the original panel)
    if _known(cb('DV.HdmiFormat')):
        req = '%s \u00b7 %s' % (cb('DV.HdmiFormat').strip(), cb('DV.Precision').strip())
    elif cb('DV.LinkMinimum').strip().lower() == 'true':
        req = '%s \u00b7 \u2265 %s' % (xbmc.getLocalizedString(40984), cb('DV.MinimumLinkBits').strip())
    else:
        req = cb('DV.LinkRequest').strip()
    if _known(req):
        v['cb1.LinkRequest'] = req
    si, sd = cb('DV.SignalIntent').strip(), cb('DV.SignalDisplay').strip()
    if si and si.lower() != 'n/a' and si.lower() != sd.lower():
        v['cb1.SignalIntent'] = si  # the original panel has the one row "Signal"; this one only when it differs
    m = re.match(r'\s*(\d+)\s*/\s*(\d+)', cb('DV.DroppedSkipped'))
    if m:
        v['play.dropped'], v['play.skipped'] = m.group(1), m.group(2)
    return v


def _mode_key(text):
    """(width, height, refresh) of a text like '1920x1080 @ 23.98 Hz'; None if it cannot be read."""
    m = re.search(r'(\d{3,5})\s*[x\u00d7]\s*(\d{3,5}).*?(\d+(?:[.,]\d+)?)\s*hz', text or '', re.I)
    if not m:
        return None
    return (int(m.group(1)), int(m.group(2)), round(float(m.group(3).replace(',', '.')), 2))


def _same_mode(a, b):
    """True when the output mode and the display line describe the same resolution and refresh rate."""
    ka, kb = _mode_key(a), _mode_key(b)
    return ka is not None and ka == kb


def publish(home):
    """Set the cb1x.* properties; the ones that are no longer known are cleared."""
    vals = compute()
    for k, val in vals.items():
        if home.getProperty('cb1x.' + k) != val:
            home.setProperty('cb1x.' + k, val)
    for k in list(_PUBLISHED - set(vals)):
        home.clearProperty('cb1x.' + k)
    _PUBLISHED.clear()
    _PUBLISHED.update(vals)


def clear(home):
    for k in list(_PUBLISHED):
        home.clearProperty('cb1x.' + k)
    _PUBLISHED.clear()


def dump():
    """All CB1 values the window could use, into a file (for tuning the mapping with real values)."""
    lines = ['# CB1 values seen by script.cb1.ppi.window', '']
    lines.append('## Window(playerprocessinfo) properties (DV.*)')
    for n in DV_NAMES:
        lines.append('%s = %s' % (n, cb(n)))
    lines += ['', '## Player.Process labels']
    for n in PP_NAMES:
        lines.append('%s = %s' % (n, pp(n)))
    lines += ['', '## other labels']
    for n in EXTRA:
        lines.append('%s = %s' % (n, xbmc.getInfoLabel(n)))
    lines += ['', '## System.OSVersionInfo = %s' % xbmc.getInfoLabel('System.OSVersionInfo')]
    lines += ['', '## the cb1x.* values worked out from them']
    for k, val in sorted(compute().items()):
        lines.append('cb1x.%s = %s' % (k, val))
    try:
        with open(xbmcvfs.translatePath(DUMP), 'w', encoding='utf-8') as f:
            f.write('\n'.join(lines) + '\n')
    except OSError:
        pass
