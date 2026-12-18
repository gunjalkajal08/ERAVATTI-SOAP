# Eravatti Handmade Soap

A local full-stack shop using a responsive vanilla HTML/CSS/JavaScript storefront, FastAPI REST API, and SQLite database. The project seeds 12 sample soap products and one local admin account at first startup.

## Requirements

- Windows 10/11
- Python 3.10+
- VS Code (optional)

## Run locally

Open **two PowerShell terminals** in this project folder.

### 1. Backend

```powershell
cd "C:\Users\vikra\OneDrive\Desktop\soap webside\backend"
& 'C:\Users\vikra\AppData\Local\Programs\Python\Python312\python.exe' -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
$env:SECRET_KEY = "replace-this-with-your-own-long-random-secret"
.\.venv\Scripts\python.exe -m uvicorn main:app --reload
```

API: http://127.0.0.1:8000 · Interactive API reference: http://127.0.0.1:8000/docs

### 2. Frontend

```powershell
cd "C:\Users\vikra\OneDrive\Desktop\soap webside\frontend"
..\backend\.venv\Scripts\python.exe -m http.server 5500
```

Open http://127.0.0.1:5500

## Local testing

Admin account: **admin@eravatti.in** / **SoapAdmin123!**. This seeded password is for local development only. Change it before exposing the app to a network.

Create a customer account from **Sign in → Create an account**. Add soaps to the bag, update quantities, enter a 10-digit Indian mobile number and 6-digit PIN code, then place a Cash on Delivery order. Sign in again to see the same account’s wishlist and order history. The owner can use **Admin login** in the footer, or sign in then open the dashboard from the account button. Admin credentials are checked by a separate protected endpoint. The dashboard gets new orders over an authenticated WebSocket, reconnects if disconnected, and keeps notification history in SQLite. The notification sound is a local WAV file. Sound starts enabled; if the browser blocks playback, click **Enable sound** once. The dashboard also rechecks in the background as a fallback.

## API overview

- `POST /api/auth/register`, `POST /api/auth/login`, `GET /api/auth/me`
- `GET /api/products`, `GET /api/products/{id}`
- `GET /api/wishlist`, `POST /api/wishlist/{product_id}` (toggle)
- `GET /api/cart`, `POST /api/cart`, `PATCH /api/cart/{product_id}`, `DELETE /api/cart/{product_id}`
- `POST /api/orders`, `GET /api/orders`, `GET /api/orders/{id}`, `POST /api/orders/{id}/cancel`
- Admin auth: `POST /api/admin/login` (admin role required)
- Admin orders: `GET /api/admin/stats`, `GET /api/admin/orders` (search/status/date filters), `GET /api/admin/orders/{id}`, `PATCH /api/admin/orders/{id}`
- Admin reporting: `GET /api/admin/reports`, `GET /api/admin/notifications`, `POST /api/admin/notifications/{id}/read`, `POST /api/admin/notifications/order/{order_id}/read`, `POST /api/admin/notifications/read-all`, `DELETE /api/admin/notifications`
- Real-time admin events: `ws://127.0.0.1:8000/ws/admin`; the browser sends its signed token as the first WebSocket message, and the server verifies the current admin account before registering the connection. New-order events are broadcast after the database transaction commits.
- Admin catalog/customers: `GET /api/admin/customers`, `POST/PUT/DELETE /api/admin/products`
- `GET /api/health`

Authenticated requests use `Authorization: Bearer <token>`. All checkout prices and stock checks are recalculated server-side. SQLite file `backend/eravatti.db` is created automatically.

## Notes

- Payment is Cash on Delivery only. No online payment is represented as successful.
- Ratings and reviews are explicitly labelled sample data; sample customers/orders are never inserted.
- Product photography currently uses Unsplash image URLs and requires internet connectivity in the browser. Replace these URLs in the database or admin catalog with your own product photographs.
- Contact email/social links are placeholders. Newsletter form confirms locally but does not subscribe to an external mailing service.
- Admin order details include customer contact, split delivery address, item snapshots, prices, totals, payment and timestamp. Admin search, status/date filters, status cards, revenue reporting, printable invoices and real-time WebSocket updates are connected to the database. Customer order pages refresh their saved current status automatically.
- Each placed order creates one unique database notification. Notification history persists until an admin clears it; read state is retained. New orders trigger a popup and local sound once per browser session/order. Existing history is loaded silently.
- Cancelling an order restores stock; reopening a cancelled order checks and deducts available stock again.
- The dashboard has no static or fake orders. Test workflow checks use a temporary database that is removed after the run.
- Product image upload is not configured; the admin form accepts image URLs.


## Automatic WhatsApp order alerts

The backend queues a notification to **+91 7798788806** when an order is saved. It uses the Meta WhatsApp Cloud API. The customer does not need to open WhatsApp when this integration is configured. Without configuration, the confirmation page offers a manual WhatsApp link.

1. Set up a WhatsApp Business Platform sender in Meta and obtain its phone number ID and access token. Use a sender number that can message the owner’s number. Obtain the recipient’s opt-in and ensure the number is eligible for messaging.
2. Create and get approval for a text template with eight positional body parameters in this order. For example, use the body below in WhatsApp Manager.

   `New Eravatti order. ID: {{1}}. Customer: {{2}}. Mobile: {{3}}. Address: {{4}}. Products: {{5}}. Subtotal: {{6}}. Delivery: {{7}}. Total COD: {{8}}.`

3. Copy `backend/.env.example` to `backend/.env` and fill in `WHATSAPP_ACCESS_TOKEN`, `WHATSAPP_PHONE_NUMBER_ID`, `WHATSAPP_GRAPH_VERSION` (for example the supported version shown in your Meta app), `WHATSAPP_TEMPLATE_NAME` and `WHATSAPP_TEMPLATE_LANGUAGE` with the approved template language. Keep the token private. Existing environment variables take precedence over `.env`.
4. Restart FastAPI. Use the admin-authenticated `GET /api/admin/whatsapp-jobs` endpoint to inspect queued, submitted or failed alerts. Submitted means Meta accepted the request; delivery requires Meta status webhooks to verify. A single backend worker is intended for the local SQLite setup.

Meta’s template API reference is at https://www.postman.com/meta/whatsapp-business-platform/request/o65u5m5/send-message-template-text .

## Live hosting and automatic WhatsApp alerts

The website can run from one FastAPI service. It is currently configured for local development until you deploy it and supply your own Meta credentials.

### Hosting

1. Put the project in a private Git repository. Exclude `.env`, `.db`, `.venv` and other local data. Never commit credentials.
2. Create an always-on web service on your hosting provider. For example, on Render choose a paid web service and a persistent PostgreSQL database. Check the plan cost before creating paid resources. Free services can sleep.
3. Set the build command to `pip install -r backend/requirements.txt` and the start command to `uvicorn backend.main:app --host 0.0.0.0 --port $PORT`. Use `/api/health` for the health check. Run one instance for the current notification worker.
4. Set these environment variables in the hosting dashboard. Use a new database for production.

   - `APP_ENV=production`
   - `DATABASE_URL` set to the persistent PostgreSQL connection URL
   - `SECRET_KEY` set to a unique random secret of at least 32 characters
   - `ADMIN_EMAIL` and `ADMIN_PASSWORD` for the first admin account. Use a unique password of at least 16 characters.
   - The five `WHATSAPP_` variables described below

5. Open the HTTPS URL and sign in with the production admin account. Back up the database regularly. The site will be reachable while the hosting service is running.

### Meta setup

1. Sign in to [Meta for Developers](https://developers.facebook.com/) with the business account that owns the WhatsApp Business assets. Complete any required business verification and register a sender phone number.
2. In Business Settings, assign the WhatsApp account to a system user with the required messaging permissions and generate an access token. Use the longest appropriate token lifetime available and plan for rotation. Obtain the sender phone number ID from WhatsApp Manager.
3. Create and obtain approval for the eight-parameter template shown in the Automatic WhatsApp order alerts section. Make sure the recipient +91 7798788806 has opted in and is eligible to receive messages. A sender cannot be assumed to be the same as the recipient.
4. Set `WHATSAPP_ACCESS_TOKEN`, `WHATSAPP_PHONE_NUMBER_ID`, `WHATSAPP_GRAPH_VERSION`, `WHATSAPP_TEMPLATE_NAME` and `WHATSAPP_TEMPLATE_LANGUAGE` in the hosting dashboard. Use the exact approved language code and a supported Graph API version. Store tokens only as secrets. Do not paste them into chat or commit them.
5. Deploy and place a controlled test order. Check the recipient’s WhatsApp and the authenticated `/api/admin/whatsapp-jobs` endpoint. A submitted job means Meta accepted the request. Configure Meta status webhooks if delivery receipts are required.

Render documentation is available at https://render.com/docs/deploy-fastapi and https://render.com/docs/faq . Meta documentation is available at https://developers.facebook.com/documentation/business-messaging/whatsapp/overview .
