# پیش‌نمایش نشان‌های شخصی در PAWS

در ترمینال PAWS برای بار اول این دو دستور را اجرا کنید.

```bash
git clone --branch feature/discussion-engine-0.6.0 https://github.com/Hosseinronaghi/HRbotWikiComment.git ~/HRbotGallery
python -m pip install -r ~/HRbotGallery/requirements.txt
```

در یک نوت‌بوک تازه این سلول را اجرا و نام کاربری خود را بدون پیشوند وارد کنید.

```python
%cd ~/HRbotGallery
from personal_gallery import preview
text = preview(input("نام کاربری در ویکی‌پدیای فارسی ").strip())
```

برای دیدن ویکی‌کد در سلول بعدی `print(text)` را اجرا کنید. این دفترچه فقط منابع عمومی را می‌خواند و برای نمایش، متن را به ویکی‌پدیای فارسی می‌فرستد. به رمز نیازی ندارد. چیزی در ویکی منتشر نمی‌شود. پیش از کپی، متن و پیوندهای اصلی را بررسی کنید. برای بررسی صفحهٔ بحث بدون بایگانی‌ها از `include_archives=False` استفاده کنید.
