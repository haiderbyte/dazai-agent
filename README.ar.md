# دزاي Agent (Dazai Agent)

نسخة خاصة من [Hermes Agent](https://github.com/NousResearch/hermes-agent) (رخصة MIT) مبنية لحساب **haiderbyte**، بهوية «دزاي» وواجهة عربية أولًا. المشروع الأصلي وترخيصه محفوظان كما هما؛ README الأصلي في [README.md](README.md).

## ما الذي تغيّر؟

- الاسم والهوية: «Dazai Agent» بدل Hermes في هوية تطبيق سطح المكتب (`apps/desktop/product-identity.cjs`)، مع معرّف `com.haiderbyte.dazai-agent` واسم ملف تنفيذي `DazaiAgent`.
- شخصية دزاي في `SOUL.md`: عربية، مباشرة، هادئة، عملية، وتطلب موافقة صريحة قبل أي أمر طرفي أو تعديل ملفات.
- العربية افتراضيًا: `scripts/dazai_setup.py` يكتب إعداد `display.language: ar` فتشتغل واجهة سطح المكتب من اليمين لليسار مع قوائم `locales/ar.yaml` الموجودة مسبقًا (بما فيها موافقات «موافق/رفض»).
- مزوّد إضافي اختياري «dazai» عبر Cloudflare Worker (`plugins/model-providers/dazai/` + `dazai_worker_bridge.py`): جسر محلي بمكتبة بايثون القياسية يحوّل طلبات OpenAI إلى `POST https://dazai-chat.dzarix34.workers.dev/chat` بلا مفتاح. **قائمة مزوّدي Hermes والإعداد الافتراضي `auto` كما هي** — «dazai» خيار إضافي فقط.
- مجلد البيانات: `%APPDATA%\DazaiAgent` على ويندوز و`~/.dazai-agent` على غيرها (في `apps/desktop/electron/data-paths.mjs` ومشغّل `hermes`)، واللغة الافتراضية `ar` عبر `HERMES_LANGUAGE`.
- لوحة «رفيق دزاي» (7 ملامح `mascot_*.jpg` وفقاعة عربية) ونافذة رفيق عائمة دائمة الظهور فوق البرامج.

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
cd apps\desktop
pnpm install --frozen-lockfile
pnpm run dev
```

أو استخدم ملف `DazaiAgent-win-x64.zip` من GitHub Actions (workflow «Dazai Desktop (Windows)»)، وفكّه وشغّل `DazaiAgent.exe` (محمول بلا تثبيت).

## الاختبارات

```bash
PYTHONPATH=. python tests/test_dazai_bridge.py
python tests/test_dazai_policy.py
cd apps/desktop && pnpm vitest run electron/dazai-guardbox.test.ts electron/dazai-hotkeys.test.ts electron/dazai-companion-config.test.ts
```

## خطوات لاحقة

- مسار التثبيت/التحديث الحقيقي (electron-builder msix) معطّل حاليًا بسبب نقص ذاكرة CI، والبناء الحالي محمول (portable).
- تجربة النسخة 0.2.0 على ويندوز والتأكد من شريط النظام والاختصارات ونافذة الموافقة على جهاز حقيقي.
- مساعد سطح المكتب القديم DazaiDesktop متوقف لصالح هذه النسخة من Hermes.
