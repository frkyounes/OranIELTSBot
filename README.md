# OranIELTSBot — مراقبة مواعيد IELTS في وهران

بوت Telegram يراقب صفحة حجز British Council ويبحث عن بطاقات IELTS Academic بنمط Computer في مركز Imtiyaz el Djazair بمدينة Oran.

## الإعدادات
- المدينة: Oran
- المركز: Imtiyaz el Djazair
- الاختبار: IELTS Academic
- النمط: Computer
- صفحة الحجز: https://ieltsregistration.britishcouncil.org/ors/find-test
- الفحص المستهدف: كل 5 دقائق (يُفعّل بعد تحويل المستودع إلى Public).

## الحالة الحالية
هذا المستودع Private حالياً. لذلك أُضيف سير العمل بوضع التشغيل اليدوي فقط، حتى لا يستهلك رصيد Actions الخاص بالمستودعات الخاصة. قبل التفعيل الدوري المجاني، يجب تغيير Visibility إلى Public بموافقتك؛ عندها ستكون ملفات الكود مرئية للجميع، بينما تبقى أسرار Telegram في GitHub Secrets.

## ملفات المشروع
- `monitor.py`: متصفح Playwright، قراءة بطاقات المواعيد، مقارنة النتائج، وإرسال التنبيهات.
- `requirements.txt`: مكتبات Python.
- `state.json`: آخر قائمة مواعيد تمت قراءتها.
- `scripts/get_chat_id.py`: استخراج رقم محادثة Telegram محلياً دون مشاركة الرمز.
- `.github/workflows/check.yml`: تشغيل الفحص يدوياً الآن؛ سيُفعّل الجدول بعد ضبط Visibility.

## الأمان
1. ألغِ أي Token سبق نشره في محادثة أو مكان عام من خلال `@BotFather` باستخدام `/revoke`.
2. أضف الرمز الجديد إلى GitHub Secrets باسم `TELEGRAM_BOT_TOKEN`.
3. أضف رقم محادثتك إلى GitHub Secrets باسم `TELEGRAM_CHAT_ID`.
4. لا تضع Token أو كلمات مرور British Council في ملفات المستودع.

## حدود مهمة
- بوابة الحجز تعتمد على JavaScript؛ يستخدم المشروع Playwright/Chromium لقراءة النص المعروض بعد تحميل الصفحة.
- لم يتم بعد التحقق من تسلسل اختيارات الصفحة على تشغيل حي من GitHub. أول تشغيل يدوي هو اختبار تشخيصي، وقد ينتج لقطة شاشة وملف نص عند فشل القراءة.
- لا يتجاوز المشروع CAPTCHA أو تسجيل الدخول أو آليات الحماية.
- التنبيه لا يحجز الاختبار ولا يضمن بقاء المقعد متاحاً؛ يجب إتمام الحجز يدوياً لدى British Council.
- قد تتأخر مهام GitHub Actions المجدولة حتى في المستودعات العامة.
