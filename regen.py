import sys

import xbmc, xbmcaddon, xbmcgui

import lib

lib.ADDON = xbmcaddon.Addon('service.cb1.ppi')
PATH = lib.ROOT
arg = sys.argv[1] if len(sys.argv) > 1 else ''

if arg in ('ext', 'window'):
    # the extended window (the key that opens the player information, or the button of the panel of the build)
    import win
    win.show(PATH)
elif arg == 'cb1panel':
    # the window closes first, then the CB1 playback modes menu opens over the video
    import win
    if win.is_open():
        win._home().setProperty(win.KEEP, 'true')
        win._home().setProperty(win.CLOSE, 'true')
    else:
        xbmc.executebuiltin('Action(PlaybackModeMenu)')
elif arg == 'reset':
    import look
    L = lib.ADDON.getLocalizedString
    if xbmcgui.Dialog().yesno('CB1 PPI', L(32064)):
        xbmc.executebuiltin('Dialog.Close(addonsettings,true)')
        look.reset_look(PATH)
        xbmcgui.Dialog().notification('CB1 PPI', L(32063), xbmcgui.NOTIFICATION_INFO, 3000)
else:
    lib.generate()
    xbmc.executebuiltin('ReloadSkin()')
    xbmcgui.Dialog().notification('CB1 PPI', 'Panel regenerated' if lib.lang() == 'en' else 'A panel újragenerálva', xbmcgui.NOTIFICATION_INFO, 3000)
