# دزاي Agent (Dazai Agent)

نسخة خاصة من [Hermes Agent](https://github.com/NousResearch/hermes-agent) (رخصة MIT) مبنية لحساب **haiderbyte**، بهوية «دزاي» وواجهة عربية أولًا. المشروع الأصلي وترخيصه محفوظان كما هما؛ README الأصلي في [README.md](README.md).

## ما الذي تغيّر؟

- الاسم والهوية: «Dazai Agent» بدل Hermes في هوية تطبيق سطح المكتب (`apps/desktop/product-identity.cjs`)، مع معرّف `com.haiderbyte.dazai-agent` واسم ملف تنفيذي `DazaiAgent`.
- شخصية دزاي في `SOUL.md`: عربية، مباشرة، هادئة، عملية، وتطلب موافقة صريحة قبل أي أمر طرفي أو تعديل ملفات.
- العربية افتراضيًا: `scripts/dazai_setup.py` يكتب إعداد `display.language: ar` فتشتغل واجهة سطح المكتب من اليمين لليسار مع قوائم `locales/ar.yaml` الموجودة مسبقًا (بما فيها موافقات «موافق/رفض»).
- مزوّد إضافي اختياري «dazai» عبر Cloudflare Worker (`plugins/model-providers/dazai/` + `dazai_worker_bridge.py`): جسر محلي بمكتبة بايثون القياسية يحوّل طلبات OpenAI إلى `POST https://dazai-chat.dzarix34.workers.dev/chat` بلا مفتاح. **قائمة مزوّدي Hermes والإعداد الافتراضي `auto` كما هي** — «dazai» خيار إضافي فقط.
- مجلد البيانات: `%APPDATA%\DazaiAgent` على ويندوز و`~/.dazai-agent` على غيرها (في `apps/desktop/electron/data-paths.mjs` ومشغّل `hermes`)، واللغة الافتراضية `ar` عبر `HERMES_LANGUAGE`.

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

## اختبار الجسر

```bash
PYTHONPATH=. python tests/test_dazai_bridge.py
```

## خطوات لاحقة

- أيقونات دزاي وصور الشخصية (`mula7azati/agent/mascot_*.png`) ولوحة «رفيق دزاي».
- تفعيل DPAPI لتخزين الأسرار افتراضيًا في ويندوز.
- اسم الحزمة في `apps/desktop/package.json` إلى Dazai Agent.
- لم يُختبر بناء تطبيق سطح المكتب الكامل هنا (يحتاج Node 26 وpnpm وشبكة).
