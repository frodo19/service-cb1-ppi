import threading

import xbmc
import xbmcaddon
import xbmcgui
import cb1map
import hvars
import lib
import look

ACTION_PREVIOUS_MENU = 10
ACTION_NAV_BACK = 92
PROP = 'cb1_ppi_window.open'
SHOW = 'cb1_ppi_window.show'
KEEP = 'cb1_ppi_window.keeppanel'
TOORIG = 'cb1_ppi_window.toorig'  # set by the title button: back to the panel of the build
CLOSE = 'cb1_ppi_window.close'  # set by the buttons that open a list: the window goes first
STARTING = 'cb1_ppi_window.starting'  # a press is opening the window already (a quick second press is ignored)
# On the CB1 build the values come from cb1map.py (the cb1x.* properties are worked out from the CB1 values).
CHECK = 'cb1_ppi_window.check'
# the keys that open the window close it too: O, and the key of the keymap files that is bound to it.
# The Down arrow is not here: it moves to the buttons below, and closes the window from the last one (see the template).
KEYS = (0xF04F, 0xF06F)

# The window takes the keys while it is shown; the ones the video would use are passed on.
FORWARD = {
    12: 'PlayerControl(Play)', 13: 'PlayerControl(Stop)',
    79: 'PlayerControl(Play)', 229: 'PlayerControl(Play)',
}

CURRENT = None
VARS = None
_logged = 0


def _home():
    return xbmcgui.Window(10000)


class Win(xbmcgui.WindowXMLDialog):
    def onInit(self):
        _home().setProperty(PROP, 'true')

    def onAction(self, action):
        global _logged
        aid = action.getId()
        if _logged < 30:
            _logged += 1
            xbmc.log('service.cb1.ppi: action %s, button %s' % (aid, hex(action.getButtonCode())), xbmc.LOGINFO)
        if aid in (ACTION_PREVIOUS_MENU, ACTION_NAV_BACK) or action.getButtonCode() in KEYS:
            self.close()
        elif aid in FORWARD:
            xbmc.executebuiltin(FORWARD[aid])
        else:
            super().onAction(action)


def close_current():
    if CURRENT is not None:
        try:
            CURRENT.close()
        except Exception:  # the window is already gone
            pass


def is_open():
    return bool(_home().getProperty(PROP))


def _aspect(home):
    # the row "Video aspect" is shown only when it differs from the displayed aspect ratio
    def num(label):
        try:
            return round(float(xbmc.getInfoLabel(label).replace(',', '.')), 2)
        except ValueError:
            return None
    a, b = num('Player.Process(videodar)'), num('VideoPlayer.VideoAspect')
    if b is not None and a != b:
        home.setProperty('cb1v.aspdiff', '1')
    else:
        home.clearProperty('cb1v.aspdiff')


def _speakers(home):
    # cb1v.spk is cb1x.audio.spk; for Atmos / DTS:X (objects, passthrough) the height channels (four, or the first two) are added, if the setting says so
    spk = home.getProperty('cb1x.audio.spk')
    codec = xbmc.getInfoLabel('VideoPlayer.AudioCodec')
    c = look.cfg()
    heights = ('TFL', 'TFR', 'TBL', 'TBR') if c.getSetting('atmos_heights') == 'true' \
        else ('TFL', 'TFR') if c.getSetting('atmos_heights2') == 'true' else ()  # 7.1.4 / 5.1.4, or 7.1.2 / 5.1.2: the first two
    if spk and heights and (codec in ('truehd_atmos', 'eac3_ddp_atmos') or codec.startswith('dtshd_ma_x')):
        for ch in heights:
            if ';%s;' % ch not in spk:
                spk = spk.rstrip(';') + ';%s;' % ch
    if spk:
        home.setProperty('cb1v.spk', spk)
    else:
        home.clearProperty('cb1v.spk')


def _watch(w):
    # the window goes when the video ends
    mon = xbmc.Monitor()
    n = 0
    while not mon.waitForAbort(0.03):
        if CURRENT is not w:
            return
        n += 1
        if xbmc.getCondVisibility('Window.IsActive(seekbar)'):
            # the core opens it on left/right: it only goes away, nothing is seeked
            xbmc.executebuiltin('Dialog.Close(seekbar,true)')
        if n % 16 == 0 and VARS is not None:
            cb1map.publish(_home())
            VARS.publish(_home())  # the variables of the window, twice a second
            _aspect(_home())
            _speakers(_home())
        if _home().getProperty(CLOSE):
            close_current()
            return
        if not xbmc.getCondVisibility('Player.HasVideo'):
            close_current()
            return


def _gpu():
    # AMD (amdgpu): the load and the temperature from sysfs; the core gives them only to its own windows
    import glob
    load = temp = ''
    try:
        for f in glob.glob('/sys/class/drm/card*/device/gpu_busy_percent'):
            load = open(f).read().strip()
            break
        for f in glob.glob('/sys/class/drm/card*/device/hwmon/hwmon*/temp1_input'):
            temp = str(int(open(f).read().strip()) // 1000) + '\u00b0C'
            break
    except Exception:
        pass
    return load, temp


def _gpu_prime(home):
    # the load and temperature are published before the window opens (the loop below only refreshes them)
    load, temp = _gpu()
    if load or temp:
        home.setProperty('cb1x.sys.gpuread', '1')
        home.setProperty('cb1x.sys.gpu', load)
        home.setProperty('cb1x.sys.gputemp', temp)
        try:
            home.setProperty('cb1x.bar.gpu', str(round(float(load) / 5)))
        except ValueError:
            pass


def _gpu_loop(w):
    mon = xbmc.Monitor()
    home = _home()
    first = True
    while first or not mon.waitForAbort(1.0):
        first = False  # the first reading is at once, so the GPU group is there when the window opens
        if CURRENT is not w:
            return
        load, temp = _gpu()
        if load or temp:
            home.setProperty('cb1x.sys.gpuread', '1')
            home.setProperty('cb1x.sys.gpu', load)
            home.setProperty('cb1x.sys.gputemp', temp)
            try:
                home.setProperty('cb1x.bar.gpu', str(round(float(load) / 5)))
            except ValueError:
                pass


def _panel_open():
    """The CB1 core refreshes the DV.* values only while its panel is open. service.cb1.ppi hides the panel
    (cb1.silent), so it is kept open silently under this window (without that service it is left closed)."""
    try:
        if not xbmc.getCondVisibility('System.AddonIsEnabled(service.cb1.ppi)'):
            return False
        _home().setProperty('cb1.silent', '1')
        if xbmc.getCondVisibility('Window.IsActive(playerprocessinfo)'):
            return True  # the panel is already open (the button of the panel): its values are fresh, no waiting
        xbmc.executebuiltin('ActivateWindow(playerprocessinfo)')
        xbmc.sleep(700)
        return True
    except Exception:
        return False


def _panel_close():
    xbmc.executebuiltin('Dialog.Close(playerprocessinfo,true)')
    xbmc.sleep(200)
    _home().clearProperty('cb1.silent')


def show(path):
    global VARS
    """Open the window and keep it until it is closed (blocks)."""
    global CURRENT
    if is_open():
        close_current()
        return
    if _home().getProperty(STARTING):
        return
    _home().setProperty(STARTING, 'true')
    xbmc.log('service.cb1.ppi: extended window opened', xbmc.LOGINFO)
    lib.panel_set('ext')
    w = None
    panel = False
    try:
        panel = _panel_open()
        look.generate(path)
        VARS = hvars.Vars(look.includes_file(path))
        cb1map.publish(_home())
        cb1map.dump()  # the CB1 values into a file, to tune the mapping
        VARS.publish(_home())
        _aspect(_home())
        _speakers(_home())
        _gpu_prime(_home())
        w = Win('PlayerInfo.xml', path, 'Default', '1080i')
        CURRENT = w
        _home().setProperty(CHECK, '1')
        _home().setProperty(SHOW, 'true')
        threading.Thread(target=_watch, args=(w,), daemon=True).start()
        threading.Thread(target=_gpu_loop, args=(w,), daemon=True).start()
        w.doModal()
    finally:
        CURRENT = None
        toorig = bool(_home().getProperty(TOORIG))
        if toorig and panel and xbmc.getCondVisibility('Window.IsActive(playerprocessinfo)'):
            # back to the panel of the build: it is still open under the window, it only has to be shown (no close and reopen)
            _home().clearProperty(TOORIG)
            lib.panel_set('orig')
            _home().clearProperty('cb1.silent')
            xbmc.executebuiltin('SetFocus(9710)')
        else:
            if panel:
                _panel_close()
            if toorig:
                # the title button: the panel of the build opens again, and it is the one that opens next time too
                _home().clearProperty(TOORIG)
                lib.panel_set('orig')
                xbmc.sleep(200)
                xbmc.executebuiltin('ActivateWindow(playerprocessinfo)')
        if not toorig and _home().getProperty(KEEP):
            # the CB1 playback modes menu (DV conversion, upscaler) opens over the video
            _home().clearProperty(KEEP)
            xbmc.sleep(200)
            xbmc.executebuiltin('Action(PlaybackModeMenu)')
        if VARS is not None:
            VARS.clear(_home())
        cb1map.clear(_home())
        for name in (PROP, SHOW, CHECK, STARTING, CLOSE, TOORIG, 'cb1x.sys.gpuread', 'cb1x.sys.gpu', 'cb1x.sys.gputemp', 'cb1v.aspdiff', 'cb1v.spk'):
            _home().clearProperty(name)
        del w
