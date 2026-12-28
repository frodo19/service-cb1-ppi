"""Live video bitrate for the panel: the last minute as a small graph, the current value and the average since the start.

Sampled once a second from Player.Process(videolivebitrate); the graph is a PNG drawn here (no extra packages) and
only while the panel is open. Window(Home) properties: cb1.vbr* (video) and cb1.abr* (audio): value, unit, avg, img."""
import collections, glob, json, math, os, re, struct, urllib.parse, zlib
import xbmc, xbmcaddon, xbmcvfs
import lib

PAST = 60                      # seconds shown
W, H = 266, 144                # pixels (shown at 133 x 72)
BLUE = (0x4F, 0xC3, 0xF7)
WHITE = (0xFF, 0xFF, 0xFF)
KEEP = 4                       # newest images kept on disk; every image has its own name, Kodi would show an older
                               # cached copy of a changed file
RATE = re.compile(r'\s*([0-9][0-9., \u00a0\u202f]*?)\s*([KkMm])b')


def live_rate(label, whole=False):
    """Mb/s from '14.9 Mb/s' or '768 Kb/s'; 0 when unknown. whole: the number is an integer that may carry a
    thousands separator ('6,765 Kb/s', '6 765 Kb/s' - the audio label), not a decimal."""
    m = RATE.match(xbmc.getInfoLabel(label) or '')
    if not m:
        return 0.0
    num = m.group(1)
    try:
        v = float(re.sub(r'\D', '', num)) if whole else float(num.replace(',', '.').replace(' ', ''))
    except ValueError:
        return 0.0
    return v / 1000.0 if m.group(2) in 'Kk' else v


def _png(w, h, px):
    """px: premultiplied RGBA floats (0..1), row after row; returns the bytes of a straight-alpha PNG."""
    raw = bytearray()
    for y in range(h):
        raw.append(0)
        for x in range(w):
            r, g, b, a = px[y * w + x]
            if a <= 0.0:
                raw += b'\x00\x00\x00\x00'
            else:
                raw += bytes((min(255, int(r / a * 255 + 0.5)), min(255, int(g / a * 255 + 0.5)),
                              min(255, int(b / a * 255 + 0.5)), min(255, int(a * 255 + 0.5))))

    def chunk(tag, data):
        c = struct.pack('>I', len(data)) + tag + data
        return c + struct.pack('>I', zlib.crc32(tag + data) & 0xFFFFFFFF)
    return (b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', struct.pack('>IIBBBBB', w, h, 8, 6, 0, 0, 0))
            + chunk(b'IDAT', zlib.compress(bytes(raw), 1)) + chunk(b'IEND', b''))


def _over(px, w, x, y, col, a):
    if a <= 0.0 or x < 0 or y < 0 or x >= w or y >= H:
        return
    a = min(1.0, a)
    i = y * w + x
    r, g, b, d = px[i]
    k = 1.0 - a
    px[i] = (col[0] / 255.0 * a + r * k, col[1] / 255.0 * a + g * k, col[2] / 255.0 * a + b * k, a + d * k)


def tint():
    """The graph takes the colour of the section titles (the blue), whatever the settings say now."""
    try:
        a = xbmcaddon.Addon('service.cb1.ppi')
        v = lib._hex(a.getSetting('tx_section_custom')) or lib._hex(a.getSetting('tx_section'))
        return tuple(int(v[-6:][i:i + 2], 16) for i in (0, 2, 4)) if v else BLUE
    except Exception:
        return BLUE


def draw(rates, mean, blue=BLUE):
    """The graph as PNG bytes: the line with its area, the dashed mean, a dot on the newest value."""
    px = [(0.0, 0.0, 0.0, 0.0)] * (W * H)
    n = len(rates)
    most = 1.12 * max(max(rates), mean, 0.1)
    step = (W - 10) / float(PAST)
    pts = [(W - 5 - (n - 1 - k) * step, (H - 4) - (H - 10) * v / most) for k, v in enumerate(rates)]
    # the area under the line, each column once
    seen = set()
    for seg in range(n - 1):
        (x0, y0), (x1, y1) = pts[seg], pts[seg + 1]
        for x in range(int(math.ceil(x0)), int(math.ceil(x1))):
            if x in seen:
                continue
            seen.add(x)
            t = (x - x0) / (x1 - x0) if x1 > x0 else 0.0
            for y in range(max(0, int(y0 + (y1 - y0) * t)), H):
                _over(px, W, x, y, blue, 0.20)
    # the mean, dashed
    ym = int((H - 4) - (H - 10) * mean / most)
    for x in range(0, W):
        if (x // 8) % 2 == 0:
            for y in (ym, ym + 1):
                _over(px, W, x, y, WHITE, 0.55)
    # the line, anti-aliased: the nearer to the segment, the stronger
    half = 1.6
    cover = {}
    for seg in range(n - 1):
        (x0, y0), (x1, y1) = pts[seg], pts[seg + 1]
        dx, dy = x1 - x0, y1 - y0
        ln = dx * dx + dy * dy or 1.0
        for x in range(int(min(x0, x1)) - 3, int(max(x0, x1)) + 4):
            for y in range(int(min(y0, y1)) - 3, int(max(y0, y1)) + 4):
                t = max(0.0, min(1.0, ((x + 0.5 - x0) * dx + (y + 0.5 - y0) * dy) / ln))
                d = math.hypot(x + 0.5 - (x0 + dx * t), y + 0.5 - (y0 + dy * t))
                c = half + 0.5 - d
                if c > 0.0 and c > cover.get((x, y), 0.0):
                    cover[(x, y)] = min(1.0, c)
    for (x, y), c in cover.items():
        _over(px, W, x, y, blue, c)
    # the dot
    cx, cy = pts[-1]
    for x in range(int(cx) - 7, int(cx) + 8):
        for y in range(int(cy) - 7, int(cy) + 8):
            c = 5.0 + 0.5 - math.hypot(x + 0.5 - cx, y + 0.5 - cy)
            if c > 0.0:
                _over(px, W, x, y, blue, min(1.0, c))
    return _png(W, H, px)


class Meter:
    """One live rate (video or audio): the last minute as a graph, the value and the average since the start."""

    def __init__(self, tag, infolabel, video, home_dir):
        self.tag, self.infolabel, self.video, self.dir = tag, infolabel, video, home_dir
        self.props = tuple('cb1.%s%s' % (tag, k) for k in ('', 'unit', 'avg', 'img'))
        for f in glob.glob(os.path.join(self.dir, tag + '*.png')):
            try:
                os.remove(f)
            except OSError:
                pass
        self.rates = collections.deque(maxlen=PAST + 1)
        self.total, self.count, self.file, self.n, self.key = 0.0, 0, None, 0, ''
        self.purge(1 << 60)

    def purge(self, keep_from):
        """Takes the graph images older than number keep_from out of Kodi's texture cache."""
        try:
            got = json.loads(xbmc.executeJSONRPC(json.dumps({'jsonrpc': '2.0', 'id': 1, 'method': 'Textures.GetTextures', 'params': {
                'filter': {'field': 'url', 'operator': 'contains', 'value': self.tag}, 'properties': ['url']}})))
            for t in got.get('result', {}).get('textures', []):
                m = re.search(r'service\.cb1\.ppi/%s(\d+)\.png' % self.tag, urllib.parse.unquote(t.get('url', '')))
                if m and int(m.group(1)) < keep_from:
                    xbmc.executeJSONRPC(json.dumps({'jsonrpc': '2.0', 'id': 1, 'method': 'Textures.RemoveTexture',
                                                    'params': {'textureid': t['textureid']}}))
        except Exception as e:
            lib.log('texture cache not cleaned: %s' % e, xbmc.LOGWARNING)

    def reset(self):
        self.rates.clear()
        self.total, self.count = 0.0, 0

    def clear(self, home):
        for k in self.props:
            home.clearProperty(k)

    def tick(self, home, playing):
        """Once a second; playing: something is playing (and the graphs are switched on)."""
        if not playing:
            self.key = ''
            if self.rates:
                self.reset()
            self.clear(home)
            return
        try:
            f = xbmc.Player().getPlayingFile()
        except Exception:
            f = None
        if not self.video:  # another audio track / codec chosen during playback: start the audio graph over
            k = '|'.join(xbmc.getInfoLabel(i) for i in (
                'Player.Process(audiodecoder)', 'VideoPlayer.AudioCodec', 'VideoPlayer.AudioChannels',
                'Player.Process(audiosamplerate)', 'Player.Process(audiobitspersample)',
                'VideoPlayer.AudioLanguage'))
            if self.key and k != self.key and f == self.file:
                self.reset()
            self.key = k
        if f != self.file:
            self.file = f
            self.reset()
        if not xbmc.getCondVisibility('Player.Paused'):
            v = live_rate(self.infolabel, not self.video)
            if v > 0.0:
                self.rates.append(round(v, 3))
                self.total += v
                self.count += 1
        if not self.rates:
            self.clear(home)
            return
        mean = self.total / self.count
        comma = lib.lang() == 'hu'
        last = self.rates[-1]
        if self.video or last >= 1.0:
            unit, k, dec = 'Mb/s', 1.0, '%.1f'
        else:
            unit, k, dec = 'Kb/s', 1000.0, '%.0f'

        def fmt(v):
            s = dec % (v * k)
            return s.replace('.', ',') if comma else s
        home.setProperty(self.props[0], fmt(last))
        home.setProperty(self.props[1], unit)
        home.setProperty(self.props[2], fmt(mean))
        if len(self.rates) > 1 and xbmc.getCondVisibility('Window.IsActive(playerprocessinfo)'):
            self.n += 1
            name = '%s%d.png' % (self.tag, self.n)
            try:
                tmp = os.path.join(self.dir, name + '.tmp')
                with open(tmp, 'wb') as out:
                    out.write(draw(list(self.rates), mean, tint()))
                os.replace(tmp, os.path.join(self.dir, name))
                home.setProperty(self.props[3], lib.PANEL_DIR + name)
                old = os.path.join(self.dir, '%s%d.png' % (self.tag, self.n - KEEP))
                if os.path.exists(old):
                    os.remove(old)
                if self.n % 20 == 0:
                    self.purge(self.n - KEEP)
            except Exception as e:
                lib.log('bitrate graph not drawn: %s' % e, xbmc.LOGWARNING)


class Bitrate:
    """The video and the audio meter; nothing is sampled while the graphs are switched off."""

    def __init__(self):
        d = xbmcvfs.translatePath(lib.PANEL_DIR)
        self.meters = (Meter('vbr', 'Player.Process(videolivebitrate)', True, d),
                       Meter('abr', 'Player.Process(audiolivebitrate)', False, d))

    def clear(self, home):
        for m in self.meters:
            m.clear(home)

    def tick(self, home):
        on = lib.ADDON.getSetting('graphs') != 'false' and xbmc.Player().isPlayingVideo()
        for m in self.meters:
            m.tick(home, on)
