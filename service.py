import glob, math, os, re, subprocess, time, xbmc, xbmcaddon, xbmcgui, xbmcvfs
import lib, web, media, bitrate

ADDON = xbmcaddon.Addon()
SRC = os.path.join(lib.ROOT, 'media')
DST = '/usr/share/kodi/media'
log = lib.log


def mounted(path):
    try:
        with open('/proc/mounts') as f:
            return any(l.split()[1] == path for l in f)
    except OSError:
        return False


def bind(src, dst):
    while mounted(dst):
        subprocess.call(['umount', '-l', dst])
    r = subprocess.run(['mount', '--bind', src, dst], capture_output=True, text=True)
    if r.returncode:
        log('bind failed %s -> %s: %s' % (src, dst, r.stderr.strip()), xbmc.LOGERROR)
        return False
    log('bind ok: %s -> %s' % (src, dst))
    return True


def unbind(dst):
    while mounted(dst):
        if subprocess.call(['umount', '-l', dst]):
            break
    log('unmounted: ' + dst)


WEB = web.Web()

# Colours of the per-core values published for skins (AARRGGBB, Kodi [COLOR] tags).
CPU_VALUE_COLOUR = 'FFFFFFFF'   # busy cores
CPU_ZERO_COLOUR = 'FF808080'    # idle cores (00)
CPU_SEP_COLOUR = '80FFFFFF'     # separator of the compact line (white, 50 % opaque)
_CORE = re.compile(r'#(\d+):\s*([^%\s]+)%')
_last = {}


def core_loads(raw):
    """Per-core load from System.CpuUsage; a nan core keeps its last value."""
    out = []
    for core, val in _CORE.findall(raw or ''):
        try:
            v = float(val)
        except ValueError:
            continue
        i = int(core)
        if math.isfinite(v):
            v = max(0.0, min(v, 100.0))
            _last[i] = v
        elif i in _last:
            v = _last[i]
        else:
            continue
        out.append(v)
    return out


def publish_cpu(home):
    """Window(Home) properties for skins: cb1.cores = '| 18 | 24 | 02 |', cb1.coresc = '18|24|02' (compact), cb1.cpu = '14%'."""
    loads = core_loads(xbmc.getInfoLabel('System.CpuUsage'))
    if not loads:
        home.clearProperty('cb1.cores')
        home.clearProperty('cb1.cpu')
        home.clearProperty('cb1.coresc')
        return
    two = []
    for v in loads:
        t = '%02d' % min(int(v), 99)
        col = CPU_ZERO_COLOUR if t == '00' else CPU_VALUE_COLOUR
        two.append('[COLOR %s]%s[/COLOR]' % (col, t))
    home.setProperty('cb1.cores', '| ' + ' | '.join(two) + ' |')
    home.setProperty('cb1.coresc', ('[COLOR %s]|[/COLOR]' % CPU_SEP_COLOUR).join(two))
    home.setProperty('cb1.cpu', '%d%%' % round(sum(loads) / len(loads)))


_GPU_SCLK = sorted(glob.glob('/sys/class/drm/card[0-9]/device/pp_dpm_sclk'))
_GPU_HWMON = sorted(glob.glob('/sys/class/drm/card[0-9]/device/hwmon/hwmon*/freq1_input'))
_CPU_FREQ = sorted(glob.glob('/sys/devices/system/cpu/cpu[0-9]*/cpufreq/scaling_cur_freq'))


def _read(path):
    with open(path, 'r') as f:
        return f.read()


def gpu_mhz():
    """Current GPU shader clock (amdgpu): the starred line of pp_dpm_sclk, else hwmon freq1_input."""
    for path in _GPU_SCLK:
        try:
            for line in _read(path).splitlines():
                m = re.search(r'(\d+)\s*[Mm][Hh][Zz]\s*\*', line)
                if m:
                    return int(m.group(1))
        except OSError:
            pass
    for path in _GPU_HWMON:
        try:
            return int(int(_read(path).strip()) / 1000000)
        except (OSError, ValueError):
            pass
    return 0


def cpu_mhz():
    """Average current CPU clock over all cores."""
    vals = []
    for path in _CPU_FREQ:
        try:
            vals.append(int(_read(path).strip()))
        except (OSError, ValueError):
            pass
    return int(sum(vals) / len(vals) / 1000) if vals else 0


def used_mb():
    """Used memory in MB: MemTotal - MemAvailable from /proc/meminfo."""
    try:
        info = dict(re.findall(r'^(MemTotal|MemAvailable):\s+(\d+)', _read('/proc/meminfo'), re.M))
        return (int(info['MemTotal']) - int(info['MemAvailable'])) // 1024
    except (OSError, KeyError, ValueError):
        return 0


def publish_clocks(home):
    """Window(Home) properties cb1.gpumhz / cb1.cpumhz ('2600 MHz') and cb1.memmb ('2682 MB'), empty when unknown."""
    mb = used_mb()
    if mb > 0:
        home.setProperty('cb1.memmb', '%d MB' % mb)
    else:
        home.clearProperty('cb1.memmb')
    for key, mhz in (('cb1.gpumhz', gpu_mhz()), ('cb1.cpumhz', cpu_mhz())):
        if mhz > 0:
            home.setProperty(key, '%d MHz' % (round(mhz / 10.0) * 10 if key == 'cb1.cpumhz' else mhz))
        else:
            home.clearProperty(key)


class Mon(xbmc.Monitor):
    def onNotification(self, sender, method, data):
        if method.startswith('VideoLibrary.On'):
            media.bump()

    def onSettingsChanged(self):
        lib.ADDON = xbmcaddon.Addon('service.cb1.ppi')  # fresh settings
        WEB.apply()
        lib.generate()
        if lib.ADDON.getSetting('reload_after') != 'false':
            xbmc.executebuiltin('ReloadSkin()')


class Ply(xbmc.Player):
    """The fork refreshes the DV.* window properties only while the panel is open,
    so at playback start the panel is opened and closed invisibly."""
    def onAVStarted(self):
        try:
            if xbmcaddon.Addon('service.cb1.ppi').getSetting('refresh_on_start') == 'false':
                return
            if not self.isPlayingVideo():
                return
            home = xbmcgui.Window(10000)
            home.setProperty('cb1.silent', '1')
            xbmc.executebuiltin('ActivateWindow(playerprocessinfo)')
            xbmc.sleep(1200)
            xbmc.executebuiltin('Dialog.Close(playerprocessinfo,true)')
            xbmc.sleep(300)
            home.clearProperty('cb1.silent')
            log('DV data refreshed (silent panel open)')
        except Exception as e:
            log('silent refresh error: %s' % e, xbmc.LOGWARNING)
            xbmcgui.Window(10000).clearProperty('cb1.silent')


MARK = '/run/service.cb1.ppi.bound'  # written by bin/cb1ppi-mount when it has bound the files


def bound_before_kodi():
    """True when the boot unit bound the files before this Kodi process started (the panel then already uses them)."""
    try:
        with open('/proc/uptime') as f:
            up = float(f.read().split()[0])
        with open('/proc/self/stat') as f:
            start = float(f.read().rsplit(')', 1)[1].split()[19]) / os.sysconf('SC_CLK_TCK')
        return time.time() - os.stat(MARK).st_mtime > up - start
    except Exception as e:
        log('boot unit check failed: %s' % e, xbmc.LOGWARNING)
        return False


PANEL_LOADED = b'Loading skin file: special://xbmc/media/cb1/DialogPlayerProcessInfo.xml'


def reload_panel():
    """Newer builds load the panel window at GUI init, before this service binds. Reload the skin so our files
    are used, and check in kodi.log that the window was really loaded again (early requests may be dropped)."""
    path = xbmcvfs.translatePath('special://logpath/kodi.log')
    mon = xbmc.Monitor()
    if mon.waitForAbort(1.5):
        return
    for attempt in range(1, 7):
        try:
            pos = os.path.getsize(path)
        except Exception:
            pos = None
        log('reloading skin after bind (try %d)' % attempt)
        xbmc.executebuiltin('ReloadSkin()')
        if pos is None:
            return
        for _ in range(10):
            if mon.waitForAbort(1.0):
                return
            try:
                with open(path, 'rb') as f:
                    f.seek(pos)
                    if PANEL_LOADED in f.read():
                        log('panel reloaded on try %d' % attempt)
                        return
            except Exception:
                pass
        if xbmc.Player().isPlaying():
            return
    log('panel reload not confirmed', xbmc.LOGWARNING)


def _outsum():
    import hashlib
    h = hashlib.md5()
    try:
        for n in sorted(os.listdir(lib.OUT)):
            with open(os.path.join(lib.OUT, n), 'rb') as f:
                h.update(n.encode() + f.read())
    except Exception:
        pass
    return h.hexdigest()


def main():
    xbmcgui.Window(10000).setProperty('cb1.panel', lib.panel_get())  # the panel that opens: the last one used
    before = _outsum()
    lib.generate()
    changed = _outsum() != before  # e.g. the language was changed: the window Kodi loaded at start has the old texts
    bound = []
    early = os.path.exists(MARK)
    if early:
        log('files already bound by the boot unit')
    elif os.path.isdir(DST):
        for name in sorted(os.listdir(SRC)):
            dst = os.path.join(DST, name)
            if not os.path.exists(dst):
                log('not present on this system, skipped: ' + name, xbmc.LOGWARNING)
                continue
            if bind(os.path.join(SRC, name), dst):
                bound.append(dst)
    else:
        log('%s missing, skipped' % DST, xbmc.LOGWARNING)
    if changed and early:
        log('panel files changed since the last run, reloading the panel')
    if (bound or changed or (early and not bound_before_kodi())) and not xbmc.Player().isPlaying():
        reload_panel()
    ply = Ply()  # noqa: F841 (must be kept alive)
    WEB.apply()
    mon = Mon()
    home = xbmcgui.Window(10000)
    rate = bitrate.Bitrate()
    while not mon.waitForAbort(1.0):
        try:
            publish_cpu(home)
            publish_clocks(home)
            rate.tick(home)
        except Exception as e:
            log('cpu property error: %s' % e, xbmc.LOGWARNING)
    rate.clear(home)
    for k in ('cb1.cores', 'cb1.coresc', 'cb1.cpu', 'cb1.gpumhz', 'cb1.cpumhz', 'cb1.memmb'):
        home.clearProperty(k)
    WEB.stop()
    for dst in reversed(bound):
        unbind(dst)


main()
