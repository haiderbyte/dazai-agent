<p align="center">
  <img src="apps/desktop/assets/icon.png" alt="أيقونة Dazai Agent" width="120">
</p>

<h1 align="center">Dazai Agent</h1>

<p align="center">وكيل ذكاء اصطناعي عربي لويندوز: شخصية متحركة، أدوات، مهارات، ذاكرة، وربط تطبيقات.</p>

التفاصيل الكاملة عن التعديلات على المشروع الأصلي والإصدارات في [README.ar.md](README.ar.md).

## ما هو

Dazai Agent تطبيق سطح مكتب ووكيل ذكاء اصطناعي يعمل على جهازك: واجهة عربية من اليمين لليسار، شخصية «دزاي» حيّة، وأدوات تنفّذ مهامًا حقيقية على جهازك بعد موافقتك.

يقوم على [Hermes Agent](https://github.com/NousResearch/hermes-agent) مفتوح المصدر (رخصة MIT) مع تعديلات وإضافات خاصة به، منها الشخصية المتحركة «رفيق دزاي» والواجهة العربية والصلاحيات وصندوق الحماية.

## المزايا

- **وكلاء متوازيون**: حتى 4 وكلاء في الخلفية بسياق مصغّر وقائمة أدوات ومهلة، ولوحة «الوكلاء» بحالات يعمل / خلّص / فشل.
- **جلسات خفيفة**: أدوات مؤجلة عبر `load_tools` وسياق يُقرأ عند الحاجة.
- **مهام بثقة متدرجة**: تخميني / محتمل / متحقق جزئيًا / مؤكد، وفحص إضافي عند القفز إلى «مؤكد».
- **أهداف قابلة للتسلّق**: هدف قابل للقياس مع فحص وتتبع للتقدّم.
- **فحص ذاتي**: تشغيل اختبارات المشروع بعد تعديل الملفات وذكر النتيجة.

- **شخصية أنمي متحركة**: «رفيق دزاي» ترمش وتتنفس وتنظر وتتبع مؤشر الفأرة وتحرّك فمها مع الصوت، في لوحة جانبية ونافذة عائمة دائرية صغيرة (140 بكسل بإطار نعناعي رفيع) قابلة للسحب وفوق البرامج دائمًا، مع فقاعة كلام تختفي تلقائيًا بعد ثوانٍ. تعود تلقائيًا لصورة ثابتة إذا لم يتوفر WebGL2، وتحترم تقليل الحركة.
- **شريط النظام**: أيقونة دزاي وقائمة عربية (فتح، محادثة جديدة، كتم/تشغيل الصوت، الإعدادات، خروج) مع تصغير إلى شريط النظام.
- **اختصارات عامة**: `Ctrl+Alt+Shift+V` لتشغيل/إيقاف إدخال الصوت من أي برنامج، و`Ctrl+Alt+;` لفتح إعدادات رفيق دزاي. الاختصارات قابلة للتعديل وتظهر حالتها.
- **صفحة الصلاحيات**: مفتاح مستقل لكل صلاحية (أوامر النظام، المتصفح، الكاميرا، الشاشة، الموقع، النطق، السماع)، والصلاحيات الحساسة معطلة افتراضيًا ما عدا النطق.
- **صندوق حماية للأوامر**: ثلاثة أوضاع (صارم، متوازن، مفتوح) تحدد مجلد العمل والوصول للشبكة والحافظة ومهلة التنفيذ.
- **موافقة قبل أي أمر**: كل أمر طرفية غير محفوظ يعرض طلب موافقة عربيًا بالأمر ومجلد العمل، مع ثلاثة خيارات: سماح مرة واحدة، سماح دائمًا لهذا الأمر، رفض.
- **ذاكرة تتعلم**: يحفظ تفضيلاتك وسياقك ويستدعي المحادثات السابقة، ويضغط السياق الطويل تلقائيًا.
- **مهارات**: إجراءات قابلة لإعادة الاستخدام يبنيها ويحسّنها بعد المهام المعقدة.
- **ابحث عن مهارات**: مهارة مدمجة تبحث عن مهارة تناسب حاجتك وتعرض معاينتها وتثبّتها في `~/.dazai/skills` بعد موافقتك، مع رسالة عربية واضحة إذا انقطع الإنترنت.
- **مهام مجدولة**: جدولة باللغة الطبيعية مع تسليم النتيجة على القناة التي تختارها.
- **تيليجرام وواتساب**: بوابة مراسلة للحديث مع الوكيل من هاتفك ومتابعة المحادثة نفسها.
- **وكلاء فرعيون**: تشغيل مهام متوازية في جلسات معزولة.
- **MCP**: ربط خوادم MCP لتوسيع الأدوات.
- **مزوّدات متعددة**: Nous Portal، OpenRouter، OpenAI، Anthropic، Gemini، Bedrock، xAI، DeepSeek وغيرها، إضافة إلى مزوّد «dazai» المجاني عبر Cloudflare Worker بلا مفتاح. قائمة مزوّدي Hermes وإعداد auto الافتراضي كما هي، و«dazai» خيار إضافي.

## التثبيت على ويندوز

التطبيق يُوزَّع كنسخة محمولة (portable) لا تحتاج تثبيتًا:

1. افتح آخر تشغيل ناجح لـ workflow «Dazai Desktop (Windows)»: [تشغيل 0.3.0](https://github.com/haiderbyte/dazai-agent/actions/runs/51260292237) أو صفحة [الـ workflow](https://github.com/haiderbyte/dazai-agent/actions/workflows/dazai-desktop-build.yml) لاختيار أحدث تشغيل.
2. من قسم **Artifacts** نزّل `DazaiAgent-win-x64.zip` (يتطلب تسجيل دخول GitHub، والـ artifacts تنتهي بعد 90 يومًا).
3. فكّ الضغط وشغّل `win-unpacked\DazaiAgent.exe`.

الإصدار الحالي 0.5.0. وللتشغيل من الطرفية (CLI) بدل تطبيق سطح المكتب:

```powershell
python scripts\dazai_setup.py
.\hermes
```

## الإعداد السريع

- شغّل `hermes setup` للمعالج الكامل، أو `hermes model` لتغيير المزوّد والموديل.
- اختر المزوّد وأدخل المفتاح المطلوب، أو اختر «dazai» فلا يحتاج مفتاحًا.
- بيانات التطبيق والجلسات في `%APPDATA%\DazaiAgent` على ويندوز، و`~/.dazai-agent` على غيرها.
- `hermes doctor` يفحص الإعداد ويشخّص المشاكل.

## الأوامر

- `/new` أو `/reset`: محادثة جديدة.
- `/model [provider:model]`: تغيير المزوّد أو الموديل.
- `/personality [name]`: تغيير الشخصية.
- `/skills` أو `/<اسم-المهارة>`: استعراض المهارات أو تشغيلها.
- `/compress`: ضغط سياق المحادثة.
- `/usage`: عرض الاستخدام.
- `/retry` و`/undo`: إعادة أو تراجع آخر دور.
- `/stop`: إيقاف العمل الجاري في قنوات المراسلة.
- من الطرفية: `hermes`، `hermes model`، `hermes tools`، `hermes gateway`، `hermes setup`، `hermes doctor`.

## الخصوصية والأمان

- الملفات والجلسات محفوظة محليًا في مجلد بيانات التطبيق، ولا يُرسل إلى مزوّد الذكاء الاصطناعي إلا ما تحتاجه المحادثة.
- مفاتيح API والأسرار مشفّرة على ويندوز عبر DPAPI.
- صلاحيات shell والمتصفح والكاميرا والشاشة والموقع والميكروفون معطلة افتراضيًا، وتُفعّل فرادى من تبويب الصلاحيات.
- صندوق الحماية يقيّد مجلد العمل والشبكة والحافظة ومدة التنفيذ حسب الوضع المختار، وأي أمر غير محفوظ ينتظر موافقتك.

## البناء من المصدر

المتطلبات: Windows، Python 3.12، Node.js 26، وpnpm 12.15.0.

```powershell
python .github\scripts\dazai_prepare.py
cd apps\desktop
pnpm install --frozen-lockfile
pnpm run dev
```

ولإنشاء نسخة Windows محمولة شغّل workflow «Dazai Desktop (Windows)» من تبويب Actions (أو ادفع تعديلًا على `main` في مسارات `apps/desktop/**`)، وسيُنتج artifact باسم `DazaiAgent-win-x64`.

## الترخيص

MIT، راجع [LICENSE](LICENSE). يحتفظ الملف بحقوق Nous Research وتنبيه عدم إعادة استخدام بيانات OAuth الخاصة بهم في أي نسخة.

---

## English

Dazai Agent is an Arabic-first AI agent for Windows: an animated companion, tools, skills, memory, and app integrations. Full Arabic change notes are in [README.ar.md](README.ar.md).

### What it is

Dazai Agent is a desktop app and AI agent that runs on your machine, with an Arabic right-to-left interface, a live Dazai companion, and tools that carry out real tasks on your device after your approval. It is built on the open-source [Hermes Agent](https://github.com/NousResearch/hermes-agent) (MIT) with its own modifications.

### Features

- **Animated anime companion**: «رفيق دزاي» blinks, breathes, looks around, follows the mouse pointer, and moves her mouth with speech in a side panel and a small round floating always-on-top window (140px, thin mint ring, draggable) whose speech bubble fades away after a few seconds. Falls back to a static image when WebGL2 is unavailable and respects reduced motion.
- **System tray**: Dazai icon with an Arabic menu (open, new chat, mute/unmute, settings, quit) and minimize-to-tray.
- **Global hotkeys**: `Ctrl+Alt+Shift+V` toggles voice input from any app, `Ctrl+Alt+;` opens companion settings.
- **Permissions page**: an independent switch per permission (shell, browser, camera, screen, location, speech output, microphone input). Sensitive ones are off by default; speech output is on.
- **Command guardbox**: three modes (strict, balanced, open) controlling the working folder, network, clipboard, and timeout.
- **Approval before every command**: any non-allowlisted terminal command opens an Arabic approval prompt with the exact command and folder, offering allow once, always allow this command, or deny.
- **Memory that learns**: remembers your preferences and context, recalls past conversations, and compresses long context automatically.
- **Skills**: reusable procedures built and improved after complex tasks.
- **Find Skills**: a built-in skill that searches for a skill matching your need, previews it, and installs it into `~/.dazai/skills` with your approval, with a clear Arabic message when offline.
- **Scheduled tasks**: natural-language scheduling with results delivered to the channel you choose.
- **Telegram and WhatsApp**: a messaging gateway to talk to the agent from your phone and continue the same conversation.
- **Subagents**: parallel work in isolated sessions.
- **MCP**: connect MCP servers to extend the toolset.
- **Many providers**: Nous Portal, OpenRouter, OpenAI, Anthropic, Gemini, Bedrock, xAI, DeepSeek, and more, plus the free keyless «dazai» provider through a Cloudflare Worker. The Hermes provider list and its `auto` default are unchanged; «dazai» is an additional option.


### Dazai 0.5 orchestration (ideas from jcode, MIT)

- **Parallel sub-agents**: up to 4 background workers, each with a mini-context, a tool whitelist, a timeout and progress updates; the «الوكلاء» panel shows each one as يعمل / خلّص / فشل with its result.
- **Lightweight sessions**: rare tool definitions stay deferred behind `load_tools`, big context files load on demand, and the panel shows session count and status.
- **Confidence-stepped todos**: every task carries تخميني / محتمل / متحقق جزئيًا / مؤكد; a jump straight to «مؤكد» asks for one extra self-check before it closes.
- **Hill-climbable goals**: open-ended goals are checked for measurability; when they are not, the agent proposes a concrete objective with a check (command, test or metric) and tracks progress.
- **Self-check pass**: before finalizing an answer after file edits, the project's tests run when present and their result is reported.


### Dazai 0.5.2 single-file Windows installer

- **DazaiAgent-Setup-0.5.2.exe**: one file to download and run; installs to `%LOCALAPPDATA%\Programs\DazaiAgent` with Start menu and desktop shortcuts (Dazai icon), an uninstaller, and an option to launch the app at the end.
- **DazaiAgent-win-x64.zip**: the portable build is still published beside it.

### Dazai 0.5.1 engine wiring

- **Sub-agents really run**: each sub-agent runs a real model call on the main chat's provider/model with its own small message list, whitelisted tools (shell/web/file read) and the same approval policy; its summary returns to the main conversation as a ready note.
- **Live «الوكلاء» panel**: the Electron bridge tails `v050-state.json`, pushes it to the renderer, and the panel falls back to polling.
- **Self-check in the normal answer**: editing files makes the final reply run the project tests and include their result.

### Install on Windows

The app ships as a portable build with no installer:

1. Open the latest successful «Dazai Desktop (Windows)» run: [0.3.0 run](https://github.com/haiderbyte/dazai-agent/actions/runs/51260292237), or the [workflow page](https://github.com/haiderbyte/dazai-agent/actions/workflows/dazai-desktop-build.yml) for the newest run.
2. Download `DazaiAgent-win-x64.zip` from the **Artifacts** section (requires a GitHub sign-in; artifacts expire after 90 days).
3. Unzip it and run `win-unpacked\DazaiAgent.exe`.

Current version: 0.5.2. To run the CLI instead of the desktop app:

```powershell
python scripts\dazai_setup.py
.\hermes
```

### Quick setup

- Run `hermes setup` for the full wizard, or `hermes model` to change provider and model.
- Pick a provider and enter its API key, or pick «dazai», which needs no key.
- App data and sessions live in `%APPDATA%\DazaiAgent` on Windows and `~/.dazai-agent` elsewhere.
- `hermes doctor` checks the setup and diagnoses problems.

### Commands

- `/new` or `/reset`: start a fresh conversation.
- `/model [provider:model]`: change provider or model.
- `/personality [name]`: change personality.
- `/skills` or `/<skill-name>`: list or run skills.
- `/compress`: compress the conversation context.
- `/usage`: show usage.
- `/retry` and `/undo`: retry or undo the last turn.
- `/stop`: stop current work on messaging channels.
- From the terminal: `hermes`, `hermes model`, `hermes tools`, `hermes gateway`, `hermes setup`, `hermes doctor`.

### Privacy and security

- Files and sessions are stored locally in the app data folder; only what the conversation needs is sent to the AI provider.
- API keys and secrets are encrypted on Windows with DPAPI.
- Shell, browser, camera, screen, location, and microphone permissions are off by default and enabled one by one from the permissions tab.
- The guardbox limits the working folder, network, clipboard, and execution time according to the chosen mode, and every non-allowlisted command waits for your approval.

### Build from source

Requirements: Windows, Python 3.12, Node.js 26, and pnpm 12.15.0.

```powershell
python .github\scripts\dazai_prepare.py
cd apps\desktop
pnpm install --frozen-lockfile
pnpm run dev
```

To build the portable Windows zip, run the «Dazai Desktop (Windows)» workflow from the Actions tab (or push a change to `main` under `apps/desktop/**`); it produces the `DazaiAgent-win-x64` artifact.

### License

MIT, see [LICENSE](LICENSE). The file keeps Nous Research's copyright and the notice against reusing their OAuth client credentials.

---

## الإسناد / Attribution

- بُني هذا المشروع على [Hermes Agent](https://github.com/NousResearch/hermes-agent) مفتوح المصدر (رخصة MIT، من Nous Research) مع تعديلات. ويستخدم [Iki](https://github.com/zeikar/iki) (`@ikijs/engine`، رخصة MIT) للشخصية المتحركة. الشكر والتراخيص الكاملة في [CREDITS.md](CREDITS.md).
- Built on the open-source [Hermes Agent](https://github.com/NousResearch/hermes-agent) (MIT, Nous Research) with modifications, and uses [Iki](https://github.com/zeikar/iki) (`@ikijs/engine`, MIT) for the animated avatar. Full credits and licenses are in [CREDITS.md](CREDITS.md).
