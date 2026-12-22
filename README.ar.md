# دزاي Agent (Dazai Agent)

نسخة خاصة من [Hermes Agent](https://github.com/NousResearch/hermes-agent) (رخصة MIT) مبنية لحساب **haiderbyte**، بهوية «دزاي» وبواجهة عربية أولًا ومزوّد مجاني بلا مفتاح.

المشروع الأصلي وترخيصه محفوظان كما هما. README الأصلي موجود في [README.md](README.md)، وشكرًا لفريق Nous Research على الأساس المفتوح.

## ما الذي تغيّر؟

- **الاسم والهوية**: «Dazai Agent» بدل Hermes في هوية تطبيق سطح المكتب (`apps/desktop/product-identity.cjs`)، مع معرّف `com.haiderbyte.dazai-agent` واسم ملف تنفيذي `DazaiAgent`.
- **شخصية دزاي**: ملف `SOUL.md` صار شخصية عربية خفيفة مستوحاة من أوسامو دزاي: مباشرة، هادئة، عملية، وتطلب موافقة صريحة قبل أي أمر طرفي أو تعديل ملفات.
- **العربية افتراضيًا**: ملف الإعداد الجاهز يضبط `display.language: ar` فتشتغل واجهة سطح المكتب من اليمين لليسار مع قوائم `locales/ar.yaml` الموجودة مسبقًا (بما فيها موافقات «موافق/رفض»).
- **مزوّد دزاي الإضافي (اختياري)**: إ,�X�افة `plugins/model-providers/dazai/` ومعه `dazai_worker_bridge.py` — جسر لحلي صغير (مشكبة بايثون القياسية فقطه) يحوّؑد طلبات أدوات OpenAI القياسية إلى عقد الـWorker:
  `POST https://dazai-chat.dzarix34.workers.dev/chat` مع تمرير الأدوات (tools) وتجربة الأقطاميات الأدوات وتجربة النماذج الامتياطية (`gemma-4-26b` ثم `llama-3.1-8b` ثم `glm-4.7-flash`). لا يحتاج مفتاحًا. يمكن تغيير الرابط أو إضافة توكن عبر `DAZAI_WORKER_URL` و`DAZAI_WORKER_TOKEN`.
  **قائمة المزوّدين في Hermes والإعداد الافتراضي (`auto`) كما هي** — «dazai» مجرد خيار إضافي تختاره من قائمة المزوّدين إن أردت.
- **مجلد البيانات**: `%APPDATA%\DazaiAgent` على ويندوز و`~/.dazai-agent` على أنظمة أخرى (في `apps/desktop/electron/data-paths.mjs` ومشغّل `hermes`)، واللغة الافتراضية `ar` عبر `HERMES_LANGUAGE`.
- **موافقات عربية**: قوائم `approval.*` العربية موجودة أصلًا في `locales/ar.yaml` وتُستخدم تلقائيًا عند ضبط اللغة على `ar`.

## التشغيل على ويندوز

1. ثبّت المتطلبات مثل المشروع الأصلي (Python 3.12+ وNode.js) أو استخدم مثبّت Hermes الرسمي ثم استبدل المستودع بهذا المستودع.
2. من جذر المستودع:

```powershell
python scripts\dazai_setup.py
```

هذا ينشئ `%APPDATA%\DazaiAgent\config.yaml` و`.env` بإعداد الواجهة العربية فقط؛ مزوّدات Hermes وإعداداتها الافتراضية تبقى كما هي.

3. شغّل الطرفية:

```powershell
.\hermes
```

أو تطبيق سطح المكتب:

```powershell
cd apps\desktop
pnpm install --frozen-lockfile
pnpm run dev
```

> لبناء نسخة ويندوز: `pnpm run dist:win` (يتطلب pnpm وأدوات electron-builder كما في `apps/desktop/BUILDING.md`).

## ملاحظات وحدود النسخة الأولى

- جسر الـWorker يُشغَّل داخل عملية Hermes نفسها عند أول طلب (منفذ محلي `127.0.0.1:8790`)، ولا يحتاج تشغيلًا يدويًا. لتشغيله منفصلًا: `python dazai_worker_bridge.py`.
- اختبارات الجسر تعمل بمكتبة بايثون القياسية فقط:

```bash
PYTHONPATH=. python tests/test_dazai_bridge.py
```

- لم يُختبر بناء تطبيق سطح المكتب الكامل في هذه الجولة (يحتاج Node 26 وpnpm وشبكة لتنزيل الحزم).
- الخطوات التالية: استبدال أيقونات التطبيق بأيقونة دزاي وصور الشخصية (`mula7azati/agent/mascot_*.png`)، لوحة «رفيق دزاي» داخل الواجهة وتفعيل تخلين الأسرار عبر DPAPI في وئيندوز بشكل افتراضي، وتعديل الإذمة في `apps/desktop/package.json` إلى Dazai Agent.
