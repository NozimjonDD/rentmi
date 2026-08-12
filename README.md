# RentMi Backend

  **RentMi** — ijara ko'chmas mulk boshqaruv platformasining backend qismi. Ijarachilar, uy egalari va rieltorlar mulk e'lonlarini joylashtiradi, ijara so'rovlarini yuboradi, shartnoma tuzadi va real-time chat orqali muloqot
  qiladi.

  ### Asosiy imkoniyatlar

  - **OTP autentifikatsiya** — telefon raqami asosiy identifikator, SMS kod → JWT token
  - **Mulk va e'lonlar** — moderatsiya jarayoni bilan e'lon joylash, PostGIS orqali xarita va geo-qidiruv
  - **Ijara oqimi** — so'rov → tasdiqlash → shartnoma → to'lov kuzatuvi
  - **RentMi Scoring** — ijarachining ishonchliligini baholash (ijara tarixi, to'lov intizomi, MyID va IHamkor integratsiyasi)
  - **Real-time chat** — Django Channels (WebSocket) asosida
  - **Push xabarnomalar** — Firebase FCM
  - **To'lov tizimlari** — Payme, Click, Paynet, Atmos, Uzum
  - **Admin panel API** — RBAC (module × action) asosidagi nozik huquq boshqaruvi
  - **Ko'p tillilik** — o'zbek (default), rus, ingliz

  ### Asosiy imkoniyatlar

  - **OTP autentifikatsiya** — telefon raqami asosiy identifikator, SMS kod → JWT token
  - **Mulk va e'lonlar** — moderatsiya jarayoni bilan e'lon joylash, PostGIS orqali xarita va geo-qidiruv
  - **Ijara oqimi** — so'rov → tasdiqlash → shartnoma → to'lov kuzatuvi
  - **RentMi Scoring** — ijarachining ishonchliligini baholash (ijara tarixi, to'lov intizomi, MyID va IHamkor integratsiyasi)
  - **Real-time chat** — Django Channels (WebSocket) asosida
  - **Push xabarnomalar** — Firebase FCM
  - **To'lov tizimlari** — Payme, Click, Paynet, Atmos, Uzum
  - **Admin panel API** — RBAC (module × action) asosidagi nozik huquq boshqaruvi
  - **Ko'p tillilik** — o'zbek (default), rus, ingliz

  ### Texnologiyalar

  Django 5.2 · Python 3.12 · PostgreSQL + PostGIS · Redis · Celery · Django Channels (Daphne) · DRF + drf-yasg · Docker

  ### API tuzilishi

  Barcha endpointlar `/api/v1/` ostida:

  | Namespace | Prefix | Vazifasi |
  |---|---|---|
  | auth | `/api/v1/auth/` | OTP login, token confirm, JWT refresh |
  | mobile | `/api/v1/mobile/` | Flutter mobil ilova uchun client API |
  | admin | `/api/v1/admin/` | console-ui dashboard uchun boshqaruv API |
  | files | `/api/v1/files/` | Fayl yuklash/serve |

  Xohlasang shu matnni to'g'ridan-to'g'ri README.md ga qo'shib beraman (hozirgi setup bo'limi tagida qoladi).

