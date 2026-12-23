# دزاي Agent (Dazai Agent)

نسخة خاصة من [Hermes Agent](https://github.com/NousResearch/hermes-agent) (رخصة MIT) مبنية لحساب **haiderbyte**، بهوية «دزاي» وواجهة عربية أولًا. المشروع الأصلي وترخيصه محفوظان كما هما؛ النظرة العامة في [README.md](README.md)، وقائمة الشكر والتراخيص في [CREDITS.md](CREDITS.md).

## ما الذي تغيّر؟

- الاسم والهوية: «Dazai Agent» بدل Hermes في هوية تطبيق سطح المكتب (`apps/desktop/product-identity.cjs`)، مع معرّف `com.haiderbyte.dazai-agent` واسم ملف تنفيذي `DazaiAgent`.
- شخصية دزاي في `SOUL.md`: عربية، مباشرة، هادئة، عملية، وتطلب موافقة صريحة قبل أي أمر طرفي أو تعديل ملفات.
- العربية افتراضيًا: `scripts/dazai_setup.py` يكتب إعداد `display.language: ar` فتشتغل واجهة سطح المكتب من اليمين لليسار مع قوائم `locales/ar.yaml` الموجودة مسبقًا (بما فيها موافقات «موافق/رفض»).
- مزوّد إضافي اختياري «dazai» عبر Cloudflare Worker (`plugins/model-providers/dazai/` + `dazai_worker_bridge.py`): جسر محلي بمكتبة بايثون القياسية يحوّل طلبات OpenAI إلى `POST https://dazai-chat.dzarix34.workers.dev/chat` بلا مفتاح. **قائمة مزوّدي Hermes والإعداد الافتراضي `auto` كما هي** — «dazai» خيار إضافي فقط.
- مجلد البيانات: `%APPDATA%\DazaiAgent` على ويندوز و`~/.dazai-agent` على غيرها (في `apps/desktop/electron/data-paths.mjs` ومشغّل `hermes`)، واللغة الافتراضية `ar` عبر `HERMES_LANGUAGE`.
- لوحة «رفيق دزاي» (7 ملامح `mascot_*.jpg` وفقاعة عربية) ونافذة رفيق عائمة دائمة الظهور فوق البرامج، مع **شخصية متحركة حقيقية** في 0.3.0.

## رفيق دزاي — الشخصية المتحركة (0.3.0، Iki)

منذ 0.3.0 لم تعد اللوحة صورة ثابتة: لوحة «رفيق دزاي» والنافذة العائمة كلتاهما تعرضان شخصية أنمي متحركة مرسومة على canvas بخط WebGL2 بخلفية شفافة، عبر مكتبة [Iki](https://github.com/zeikar/iki) المفتوحة (MIT، بديل Live2D):

- **الحركة**: ترمش وتتنفس وتحرّك شعرها وتبحث بعينيها ورأسها مع مؤشر الفأرة (وفي نافذة سطح المكتب تتبع المؤشر حيثما تحرّك).
- **حركة الفم مع الصوت**: أثناء تشغيل TTS (قراءة الردود أو المحادثة الصوتية) يتحرك فم الشخصية بسعة صوتية تقريبية، وكذلك مع `speechSynthesis` (أحداث الكلام). حالة الكلام تنتقل من النافذة الرئيسية إلى النافذة العائمة عبر قناة النوافذ في Electron، لذا تتحرك الشخصية في النافذتين.
- **المشاعر**: أحداث `dazai-mood` الحالية (happy / sad / cry / angry / think / surprised / laugh) مرتبطة بتعبيرات النموذج: smile / sad / angry / nervous / surprised / laugh، و«think» يستخدم حلقة Thinking، مع حركات قصيرة مثل Droop عند البكاء وBounce عند الضحك.
- **الرجوع التلقائي**: إذا لم يتوفر WebGL2 أو تعذّر تحميل النموذج أو صوره، تعود اللوحة تلقائيًا إلى الصور السابقة مع حركات CSS، وتكتب نافذة الإعدادات سطرًا عربيًا قصيرًا يشرح السبب (مثل «المتصفح أو الجهاز لا يدعم WebGL2»).
- **توفير المعالج**: الرسم مخفّض إلى نحو 30 إطارًا في الثانية في وضع الخمول، ويتوقف عند إخفاء النافذة أو تصغيرها (visibilitychange)، ويحترم `prefers-reduced-motion` (وضع ثابت بلا حركة خمول مستمرة).
- **النموذج**: شخصية `stella.iki` التجريبية من مستودع Iki (رخصة MIT، مثبتة على كوميت محدد وتُنزَّل في البناء عبر `.github/scripts/dazai_prepare.py`) — الشكر والترخيص في [CREDITS.md](CREDITS.md) و`apps/desktop/src/assets/dazai/IKI-LICENSE.txt`.

## رفيق دزاي — سلوكيات 0.2.0 (شبيهة بـ openclaw/openclaw-windows-node، MIT)

### 1) شريط النظام والنافذة العائمة
- أيقونة دزاي في شريط النظام (`apps/desktop/assets/icon.ico`) مع قائمة عربية: **فتح، محادثة جديدة، كتم/تشغيل الصوت، الإعدادات، خروج**.
- التصغير إلى شريط النظام (يُطفأ من الإعدادات) والاستعادة من «فتح».
- نافذة رفيق عائمة صغيرة دائمة الظهور (`?win=dazai-companion`) تعرض شخصية دزاي مع لوحة «رفيق دزاي»، ويمكن إخفاؤها أو تثبيت وضعها من الإعدادات.

### 2) اختصارات عامة
- `Ctrl+Alt+Shift+V`: تشغيل/إيقاف إدخال الصوت (الميكروفون) من أي برنامج — يستعيد النافذة الرئيسية ثم يضغط زر الميكروفون في التطبيق.
- `Ctrl+Alt+;`: فتح إعدادات رفيق دزاي.
- يُسجَّلان في Electron `globalShortcut` عبر `electron/dazai-hotkeys.ts`، وقابلان للتعديل من تبويب «الاختصارات»، وتظهر حالة كل اختصار (مسجّل / غير صالح / مستخدم من تطبيق آخر).

### 3) صفحة الصلاحيات (عربية RTL)
- تبويب «الصلاحيات» في نافذة الإعدادات: مفتاح مستقل لكل صلاحية: أوامر النظام (shell)، التحكم بالمتصفح، الكاميرا، الشاشة (لقطات)، الموقع، النطق (TTS)، السماع (STT/ميكروفون).
- الصلاحيات الحساسة **معطّلة افتراضيًا** (shell, browser, camera, screen, location, stt) وTTS فقط مفعّل افتراضيًا.
- تُحفظ في `dazai-companion.json` داخل مجلد Hermes، ويقرأها `dazai_policy.py` في الخلفية: أي أداة تحتاج صلاحية معطّلة تُرفض قبل التنفيذ برسالة عربية قصيرة.

### 4) صندوق الحماية وموافقة تنفيذ الأوامر
- ثلاثة أوضاع في تبويب «صندوق الحماية»: **صارم** (داخل مجلد المشروع فقط، بلا شبكة أو حافظة، مهلة 15 ثانية) / **متوازن** (الافتراضي: المشروع + مجلد المستخدم، موافقة لأوامر الشبكة والحافظة، مهلة 60 ثانية) / **مفتوح** (أي مجلد، شبكة وحافظة مسموحتان، مهلة 5 دقائق).
- قبل أي أمر طرفية غير محفوظ يظهر طلب موافقة عربي في نافذة مستقلة يعرض الأمر الحرفي ومجلد العمل مقترحًا ثلاثة خيارات: **سماح مرة واحدة / سماح دائمًا لهذا الأمر / رفض**.
- الاختيارات تُحفظ كنمط أمر (مثل `npm install`) في قائمتي السماح والرفض، ويمكن إدارتها أو تجربة أمر من التبويب نفسه.
- جسر الموافقة: `dazai_policy.py` يكتب طلبًا في `dazai-approvals/pending` داخل Hermes home، وتكتب النافذة القرار في الملف نفسه؛ في تشغيل الطرفية بدون سطح المكتب تُترك الموافقة لبوابة موافقات Hermes الأصلية بدل انتظار نافذة غير موجودة.

### 5) لوحة التشخيص
- تبويب «التشخيص»: إصدار التطبيق، المزوّد والموديل من `config.yaml`، إصدار Node/Electron، حالة البوابة، وأحدث الأخطاء المسجّلة، مع زر **نسخ التقرير**.

### الملفات الجديدة
- `apps/desktop/src/dazai-companion/DazaiAvatar.tsx` — شخصية Iki المتحركة (WebGL2، 30 إطارًا/ثانية، إيقاف عند الإخفاء، تقليل الحركة، مزامنة الفم، تتبّع المؤشر، رجوع تلقائي).
- `apps/desktop/src/dazai-companion/avatar-status.ts` — حالة المتحرّك وسبب الرجوع الثابت (تقرأها الإعدادات).
- `apps/desktop/src/dazai-companion/speech-bridge.ts` — تمرير حالة الكلام بين نوافذ Electron (TTS و`speechSynthesis`).
- `apps/desktop/src/app/dazai-settings/AvatarStatusBanner.tsx` + `avatar-status-banner.css` — سطر حالة الشخصية المتحركة في الإعدادات.
- `apps/desktop/scripts/check-dazai-model.mjs` — تحقق من نموذج `.iki` قبل البناء.
- `CREDITS.md` و`apps/desktop/src/assets/dazai/IKI-LICENSE.txt` — ترخيص Iki وشكر النموذج التجريبي.
- `apps/desktop/electron/dazai-companion-config.ts` — الإعدادات الافتراضية والتحقق منها ودمج التعديلات وحفظ قرارات الموافقة.
- `apps/desktop/electron/dazai-guardbox.ts` — منطق صندوق الحماية وأنماط الأوامر.
- `apps/desktop/electron/dazai-hotkeys.ts` — التحقق من الاختصارات وتسجيلها.
- `apps/desktop/electron/dazai-companion-bridge.ts` — شريط النظام والنوافذ وIPC وجسر الموافقة والتشخيص.
- `apps/desktop/src/app/dazai-settings/` و`dazai-approval/` و`dazai-companion/` — واجهات الإعدادات والموافقة والنافذة العائمة.
- `apps/desktop/src/dazai-companion/hotkeys.ts` — استقبال أوامر الاختصارات في النافذة الرئيسية.
- `dazai_policy.py` — بوابة الصلاحيات وصندوق الحماية وجسر الموافقة في الخلفية (بايثون قياسي فقط)، مربوط في `tools/calls.py` عند مدخل `handle_function_call`.

## التشغيل على ويندوز

```powershell
python scripts\dazai_setup.py
.\hermes
```

ولتطبيق سطح المكتب:

```powershell
python .github\scripts\dazai_prepare.py
cd apps\desktop
pnpm install --frozen-lockfile
pnpm run dev
```

أو استخدم ملف `DazaiAgent-win-x64.zip` من GitHub Actions (workflow «Dazai Desktop (Windows)»)، وفكّه وشغّل `DazaiAgent.exe` (محمول بلا تثبيت، الإصدار 0.3.0).

## الاختبارات

```bash
PYTHONPATH=. python tests/test_dazai_bridge.py
python tests/test_dazai_policy.py
cd apps/desktop && pnpm vitest run electron/dazai-guardbox.test.ts electron/dazai-hotkeys.test.ts electron/dazai-companion-config.test.ts
```

## خطوات لاحقة

- مسار التثبيت/التحديث الحقيقي (electron-builder msix) معطّل حاليًا بسبب نقص ذاكرة CI، والبناء الحالي محمول (portable).
- تجربة النسخة 0.3.0 على ويندوز والتأكد من الشخصية المتحركة وحركة الفم والتبديل للمزاج والرجوع الثابت على جهاز حقيقي.
- استبدال نموذج `stella.iki` التجريبي بنموذج `.iki` مرسوم لدزاي عند توفره، عبر استبدال `apps/desktop/src/assets/dazai/dazai.iki` وحده.
- مساعد سطح المكتب القديم DazaiDesktop متوقف لصالح هذه النسخة من Hermes.
