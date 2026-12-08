# مرسال

تطبيق تواصل اجتماعي عربي (RTL) بمقاس الجوال: محادثات فورية بحالات الإرسال والاستلام والقراءة،
حالات شخصية تختفي بعد ٢٤ ساعة، مجموعات بإدارة مشرفين، مكالمات صوتية ومرئية، مشاركة ملفات
ومواقع وتسجيلات صوتية، مع تفعيل خيارات الخصوصية والأمان والتخزين والنسخ الاحتياطي.

التسجيل برقم الهاتف فقط (رمز تحقق)، وباسم اختياري. التطبيق لا يحتوي على بيانات أو حسابات تجريبية.

## المتطلبات المسبقة

- **Docker Engine + Docker Compose v2** — كافٍ لتشغيل التطبيق واختباراته بالكامل.
- **Node 22** و**Python 3.12** — اختياريان، فقط إذا أردت تشغيل الواجهة أو الخادم خارج الحاويات.
  كل الاعتماديات تثبَّت داخل الحاويات، فلا حاجة لتثبيتها على جهازك.

## البدء السريع

```bash
git clone <repository-url> && cd <repository>

# ١) تشغيل كل الخدمات (db + api + web)
docker compose -f docker-compose.base44.yml up -d --build

# ٢) التأكد من الإقلاع
docker compose -f docker-compose.base44.yml ps          # الثلاث خدمات: healthy
curl -s localhost:3000/api/health                       # {"status":"ok","app":"مرسال"}
```

- الواجهة: `http://localhost:3000`
- الـ API والتوثيق التفاعلي: `http://localhost:8000/docs`
- في بيئة المعاينة يظهر رمز التحقق على الشاشة (لا بوابة SMS)؛ لتشغيل SMS حقيقي عبّئ
  `TWILIO_ACCOUNT_SID` و`TWILIO_AUTH_TOKEN` و`TWILIO_FROM_NUMBER`.

الخدمات: `db` (PostgreSQL 16) → `api` (uvicorn --reload) → `web` (Vite dev server).
الكود مُربوط من المستودع عبر bind mount، فأي تعديل يظهر فورًا دون إعادة بناء.

## تثبيت المتطلبات

التثبيت يتم تلقائيًا عند الإقلاع أو عند بناء الصورة، وفق الهيكلية الحالية:

| الجزء | كيف تُثبَّت | يدويًا |
| --- | --- | --- |
| الواجهة | خدمة `web` تشغّل `npm ci` من `frontend/package-lock.json` قبل `vite` | `docker compose -f docker-compose.base44.yml exec web npm ci` |
| الخادم | `backend/Dockerfile.dev` يثبّت `backend/requirements-dev.txt` (يشمل `requirements.txt` + `pytest`) | `docker compose -f docker-compose.base44.yml exec api pip install -r requirements-dev.txt` |

أضف اعتمادية جديدة إلى `frontend/package.json` أو `backend/requirements.txt` ثم أعد البناء:
`docker compose -f docker-compose.base44.yml up -d --build`.

## متغيرات البيئة

عند التشغيل عبر Docker لا تحتاج ملف `.env`: القيم المحلية مضبوطة في `docker-compose.base44.yml`،
والأسرار تصل من `/run/base44/app.env` (خارج المستودع)، و`.env.base44-defaults` يحمل قيمًا بديلة غير سرية.
لتشغيل الخادم مباشرة على جهازك انسخ `.env.example` إلى `.env` وعبّئ القيم.

`.env.example` يوثّق كل متغير يقرأه الكود فعلًا، بلا أي قيم سرية:

| المتغير | مطلوب | الافتراضي | الوصف |
| --- | --- | --- | --- |
| `DATABASE_URL` | نعم | `postgresql+psycopg://mersal:mersal@db:5432/mersal` | اتصال PostgreSQL |
| `SECRET_KEY` | نعم في الإنتاج | مفتاح تطوير مضمّن | توقيع رموز الجلسة وأكواد التحقق |
| `BASE44_PREVIEW_MODE` | لا | فارغ | `1` يعيد `dev_code` للتطوير فقط |
| `MEDIA_DIR` | لا | `/data/media` | مجلد تخزين الوسائط |
| `MAX_UPLOAD_BYTES` | لا | `26214400` (25 م.ب) | حد حجم الملف المرفوع |
| `CORS_ORIGINS` | لا | فارغ | أصول مسموحة، مفصولة بفواصل |
| `TWILIO_ACCOUNT_SID` / `TWILIO_AUTH_TOKEN` / `TWILIO_FROM_NUMBER` | لا | فارغ | إرسال SMS حقيقي |
| `BASE44_SANDBOX_HOST_DOMAIN` / `__VITE_ADDITIONAL_SERVER_ALLOWED_HOSTS` | لا | — | توفّرها منصة المعاينة تلقائيًا |

## البنية

- `frontend/` React 18 + Vite + Tailwind — واجهة عربية RTL بعرض أقصى 480px.
- `backend/` FastAPI + SQLAlchemy + PostgreSQL + WebSocket.
- `docker-compose.base44.yml` بيئة قاعدة البيانات والـ API والواجهة (وخدمة اختبارات اختيارية).
- `.github/workflows/ci.yml` سير عمل CI يشغّل نفس الاختبارات على كل PR.

### كيف يعمل الكود

1. **طلب واحد لأصل واحد**: المتصفح لا يعرف عنوان الـ API. Vite يمرّر `/api` و`/ws` إلى
   `http://api:8000` (انظر `frontend/vite.config.js`)، لذلك تُستخدم المسارات النسبية `/api/...` فقط.
2. **الجلسة**: `POST /api/auth/request-code` يُنشئ رمزًا مربوطًا بالهاتف (HMAC-SHA256، صلاحية ٥ دقائق)،
   ثم `POST /api/auth/verify` يعيد JWT (HS256، ٣٠ يومًا). الواجهة تحفظه في `localStorage` وترسله
   كـ `Authorization: Bearer`. في وضع المعاينة فقط يُعاد الرمز في الاستجابة (`dev_code`) لعرضه على الشاشة.
3. **البيانات**: الجداول تُنشأ عند الإقلاع عبر `Base.metadata.create_all` (لا يوجد Alembic)،
   والوسائط تُخزَّن في volume `media-data` على `/data/media` وتُقدَّم عبر `/api/media/{id}?token=...`
   مع تحقق من صلاحية الوصول.
4. **التحديثات الفورية**: WebSocket على `/ws` يحمل الرسائل و«يكتب الآن» وحضور المستخدمين وإشارات
   المكالمات (WebRTC، STUN عام) — الإشارات تمر عبر نفس الاتصال.

## المكتبات

| الواجهة | الخادم |
| --- | --- |
| `react` / `react-dom` 18.3 | `fastapi` 0.115 + `starlette` |
| `react-router-dom` 6.30 | `uvicorn[standard]` 0.34 |
| `vite` 6.4 + `@vitejs/plugin-react` | `sqlalchemy` 2.0.36 |
| `tailwindcss` 3.4 + `postcss` + `autoprefixer` | `psycopg[binary]` 3.2.3 |
| | `pydantic` 2.10, `python-multipart`, `PyJWT` 2.10, `httpx` 0.28 |

الاختبارات: `pytest` (في `backend/requirements-dev.txt`) وNode test runner المدمج في الواجهة
(لا يحتاج أي اعتمادية إضافية).

## الاختبارات

### اختبارات التكامل والخادم (pytest)

تعمل في خدمة `tests` المقيّدة بالملف `test`، أي أنها لا تُقلع مع `up -d` العادي.
لا تحتاج أي إعداد يدوي: `backend/tests/conftest.py` يعيد كتابة `DATABASE_URL` إلى قاعدة
`<db>_test` تُنشأ تلقائيًا وتُفرَّغ بعد كل اختبار، فلا تُلمس قاعدة التطبيق أبدًا.

```bash
# ١) تأكد أن قاعدة البيانات تعمل
docker compose -f docker-compose.base44.yml up -d db

# ٢) كل الاختبارات: وحدات + تكامل + أداء
docker compose -f docker-compose.base44.yml --profile test run --rm tests

# ٣) اختبارات التكامل وحدها (المسار الرئيسي)
docker compose -f docker-compose.base44.yml --profile test run --rm tests \
  python -m pytest -q tests/test_integration_flow.py

# ٤) مع تفاصيل كل اختبار
docker compose -f docker-compose.base44.yml --profile test run --rm tests \
  python -m pytest -v tests/test_integration_flow.py
```

تغطي اختبارات التكامل (`backend/tests/test_integration_flow.py`): تسجيل برقم الهاتف → محادثة مباشرة
→ إرسال رسالة وقراءتها → قائمة المحادثات، ومسار الإعدادات والمجموعات، ورفض الطلبات بلا جلسة (401).
اختبارات الوحدة في `backend/tests/test_security.py` تغطي تطبيع الهاتف وتوليد/تجزئة الأكواد ورموز JWT.

### اختبار الأداء

`backend/tests/test_performance.py` يُقلع الـ API الحقيقي على منفذ داخلي ويدفع المسار الرئيسي
(تسجيل → محادثة → رسالة → قراءة) من ٨ عمال متزامنين، ويفشل إذا تجاوز p95 ميزانية ٣٠٠٠ مللي ثانية:

```bash
docker compose -f docker-compose.base44.yml --profile test run --rm tests \
  python -m pytest -q -s tests/test_performance.py
```

### اختبارات الواجهة والبناء

```bash
docker compose -f docker-compose.base44.yml exec -T web npm test        # Node test runner
docker compose -f docker-compose.base44.yml exec -T web npx vite build  # فحص البناء
```

### CI

`.github/workflows/ci.yml` يشغّل على كل `pull_request` وظيفتين: **Backend tests** (مع Postgres 16)
و**Frontend tests and build**. نفس الأوامر أعلاه تعمل محليًا، فما ينجح على جهازك ينجح في CI.

## الميزات

- محادثات فردية ومجموعات، رسائل نصية ووسائط وملفات وتسجيلات صوتية ومواقع، حالات ✓ / ✓✓ / ✓✓ مقروءة.
- صفحات: المحادثات، الحالات، المكالمات، المجموعات، الإعدادات، الملف الشخصي، الخصوصية والأمان،
  الإشعارات، التخزين والنسخ الاحتياطي، وجهات الاتصال.
- خصوصية مطبقة خادميًا: الظهور، آخر ظهور، صورة الملف، من يراسلك، من يتصل بك، من يضيفك للمجموعات،
  إشعارات القراءة، الحظر، وقفل التطبيق برمز.
- تخزين: تفصيل استهلاك الوسائط، مسح التخزين المؤقت، نسخ احتياطي وتنزيله.

## استكشاف الأخطاء

```bash
docker compose -f docker-compose.base44.yml ps                     # حالة الخدمات
docker compose -f docker-compose.base44.yml logs --tail 60 api web # سجلات الإقلاع
```

- **المنفذ 3000 أو 8000 مشغول**: أوقف العملية المستخدمة له أو عدّل `ports` في ملف compose.
- **`SECRET_KEY` مفقود**: مطلوب في الإنتاج؛ في بيئة المعاينة يصل من `/run/base44/app.env`.
- **إعادة ضبط البيانات محليًا**: `docker compose -f docker-compose.base44.yml down -v` (يحذف كل الجداول والوسائط).
