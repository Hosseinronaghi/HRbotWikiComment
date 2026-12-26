// ابزار بایگانی دستی بحث‌ها توسط HRBot
if (mw.config.get('wgPageName') === 'بحث_کاربر:Hosseinronaghi' &&
    mw.config.get('wgAction') === 'view' && !window.hrbotArchiveRequested) {
    window.hrbotArchiveRequested = true;
    mw.loader.load('/w/index.php?title=User:Hosseinronaghi/HRBot-archive.js&action=raw&ctype=text/javascript');
}
