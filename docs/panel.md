# پنل مدیریت HRBot

این نسخه وظایف ۴، ۵ و ۶ را پشتیبانی می‌کند. کنترل‌های پنل و پیوند مدیریت در صفحهٔ بحث فقط برای حساب Hosseinronaghi در ویکی‌پدیای فارسی بارگذاری می‌شوند. نام حساب و شناسهٔ محلی 530840 در مرورگر و در کارگر Toolforge کنترل می‌شوند. صفحه‌ها و تاریخچهٔ آن‌ها عمومی‌اند. هیچ اطلاعات محرمانه‌ای در آن‌ها ننویسید.

## نصب روی ویکی‌پدیای فارسی

۱. متن خام [HRBot.wiki](../HRBot.wiki) را در [صفحهٔ پنل](https://fa.wikipedia.org/w/index.php?title=User:Hosseinronaghi/HRBot&action=edit) ذخیره کنید.

۲. تمام محتوای [HRBot.js](../HRBot.js) را در [اسکریپت پنل](https://fa.wikipedia.org/w/index.php?title=User:Hosseinronaghi/HRBot.js&action=edit) قرار دهید.

۳. [HRBot-loader.js](../HRBot-loader.js) را فقط یک بار به انتهای [common.js](https://fa.wikipedia.org/w/index.php?title=User:Hosseinronaghi/common.js&action=edit) اضافه کنید. کد بایگانی تک‌بحث و فراخوانی ابزارهای دیگر را حفظ کنید.

۴. ربات هنگام راه‌اندازی صفحهٔ عمومی کاربر:HRBot/Panel-status را می‌سازد. آن را با حساب خودتان نسازید. نخستین فرمان، کاربر:Hosseinronaghi/HRBot-requests.json را با حساب شما می‌سازد. صف بایگانی تک‌بحث همان کاربر:Hosseinronaghi/HRBot-archive.json است.

## راه‌اندازی روی Toolforge

با حساب ابزار hrbot-wikicomment و پس از پایان کارهای در حال اجرا، وضعیت را بررسی کنید. نسخهٔ فعلی از همان محیط مجازی و متغیرهای ورود چرخهٔ روزانه استفاده می‌کند. برای انتشار گزارش به مجوز ساخت صفحه نیاز دارد.

```bash
cd ~/HRbotWikiComment
toolforge jobs list
toolforge jobs show hrbot-cycle
git status --short
git branch --show-current
```

در شاخهٔ feature/discussion-engine-0.6.0 و برای نصب نخست، بلوک زیر را اجرا کنید. زمان‌بندی hrbot-cycle را دوباره نسازید.

```bash
cd ~/HRbotWikiComment &&
test "$(git branch --show-current)" = feature/discussion-engine-0.6.0 &&
git pull --ff-only origin feature/discussion-engine-0.6.0 &&
toolforge jobs run hrbot-panel --continuous --image python3.11 --mount all --filelog \
  --command "bash HRbotWikiComment/panel_start.sh"
```

برای نسخه‌های بعدی پس از پایان اجرای دستی، کد را به‌روز کنید و به جای ایجاد دوبارهٔ کار، دستور زیر را اجرا کنید.

```bash
toolforge jobs restart hrbot-panel
```

## آزمون و بررسی خطا

```bash
toolforge jobs show hrbot-panel
tail -n 40 ~/hrbot-panel.out ~/hrbot-panel.err
```

پس از مشاهدهٔ PANEL CHECK OK، انتشار [گزارش وضعیت](https://fa.wikipedia.org/wiki/User:HRBot/Panel-status) را بررسی و [پنل](https://fa.wikipedia.org/wiki/User:Hosseinronaghi/HRBot) را با Ctrl+F5 تازه کنید. پیش‌نمایش را بزنید. پیش‌نمایش فرمان و گزارش را ثبت می‌کند و صفحهٔ بحث و مقصدها را تغییر نمی‌دهد. پس از بررسی شمارش‌ها می‌توانید اجرای کامل را بزنید. اجرای کامل انتقال واقعی را انجام می‌دهد. هدیهٔ امضاشده با عنوان و نشانه‌های مشخص، همراه پاسخ‌ها در وظیفهٔ ۴ به گالری می‌رود. موارد مبهم تابع بررسی و قواعد عادی‌اند.

- کارگر حدود هر دقیقه یک فرمان جدید را بررسی می‌کند. پنل در زبانهٔ فعال هر ۲۰ ثانیه وضعیت را می‌خواند. هنگام کار، فرمان دوم ثبت نکنید. فرمان اجرا‌نشده پس از ۳۰ دقیقه منقضی می‌شود.
- داده‌ها برای هر سه وظیفه یکجا گردآوری می‌شوند. انتشار فقط برای وظایف انتخاب‌شده است. وظیفهٔ ۶ به صفحهٔ بحث دست نمی‌زند. وظایف ۴ و ۵ پس از تأیید کپی کامل، مبدأ را پاک‌سازی می‌کنند.
- توقف روزانه از نوبت بعدی اثر دارد و اجرای در جریان را قطع نمی‌کند. اجرای دستی حتی برای وظیفهٔ متوقف‌شده در دسترس است. زمان نوبت روزانه محاسبه‌شده از first-slot است. برای بررسی زمان‌بندی واقعی از toolforge jobs show hrbot-cycle استفاده کنید.
- در صورت قطع ناگهانی، فرمان قبلی خودکار تکرار نمی‌شود. گزارش و مقصدها را پیش از ثبت فرمان تازه بررسی کنید. آخرین گزارش محلی فرمان در output/publication/panel-result.json ذخیره می‌شود. در صورت شکست ممکن است این فایل متعلق به اجرای موفق قبلی باشد.
- برای کنارگذاشتن پنل ابتدا وظایف روزانهٔ مورد نظر را فعال کنید. در زمان بیکاری کارگر، دستور `toolforge jobs delete hrbot-panel` را اجرا کنید و فراخوانی پنل را از common.js بردارید. فایل تنظیمات توقف روزانه در output/publication/panel-paused.json باقی می‌ماند.
