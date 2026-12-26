// پنل مدیریت HRBot
;(function () {
    const get = k => mw.config.get(k);
    if (location.hostname !== 'fa.wikipedia.org' || get('wgUserName') !== 'Hosseinronaghi' ||
        get('wgAction') !== 'view' || get('wgDiffNewId') ||
        get('wgRevisionId') !== get('wgCurRevisionId') || window.hrbotPanelRequested) return;
    if (!((get('wgNamespaceNumber') === 2 && get('wgTitle') === 'Hosseinronaghi/HRBot') ||
          (get('wgNamespaceNumber') === 3 && get('wgTitle') === 'Hosseinronaghi'))) return;
    window.hrbotPanelRequested = true;
    mw.loader.load('/w/index.php?title=User:Hosseinronaghi/HRBot.js&action=raw&ctype=text/javascript');
}());
