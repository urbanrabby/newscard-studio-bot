# Telegram বট ও Gemini AI সেটআপ গাইড (বাংলায়)

দুটোই **১০০% ফ্রি** এবং **ঐচ্ছিক** — এগুলো ছাড়াও আপনার NewsCard Studio বট পুরোপুরি চলে।

---

## ১. Gemini AI ক্যাপশন ও শিরোনাম রিরাইট (ফ্রি)

1. [Google AI Studio](https://aistudio.google.com/app/apikey)-এ গিয়ে **Create API key** চাপুন (কপি করুন)।
2. GitHub রিপো → **Settings → Secrets and variables → Actions → New repository secret**:
   - Name: `GEMINI_API_KEY`
   - Secret: আপনার কপি করা কি *(চ্যাটে কখনো দেবেন না)*
3. ব্যস! এরপর থেকে প্রতিটি কার্ডের **শিরোনাম ও ক্যাপশন** আর্টিকেল পড়ে নিজের ভাষায় বাংলায় রিরাইট হবে। *(কন্ট্রোল প্যানেলের সেটিংস ট্যাব থেকে যেকোনো সময় বন্ধ/চালু করা যায়।)*

---

## ২. Telegram Approve/Reject বট (ফ্রি)

1. Telegram-এ **`@BotFather`**-এ গিয়ে `/newbot` লিখে বট তৈরি করুন → **Bot Token** কপি করুন।
2. আপনার নতুন বটটিকে **`/start`** লিখুন।
3. Telegram-এ **`@userinfobot`**-এ গিয়ে **`/start`** লিখলে আপনার **`Id`** (সংখ্যা) দেখাবে — সেটিই `TELEGRAM_CHAT_ID`।
4. GitHub রিপো → **Settings → Secrets and variables → Actions → Repository secrets**-এ ২টি Secret বসান:
   - `TELEGRAM_BOT_TOKEN`
   - `TELEGRAM_CHAT_ID`
5. কন্ট্রোল প্যানেল → **কন্ট্রোল** ট্যাব → **`📲 Telegram টেস্ট`** চাপুন → ফোনে টেস্ট মেসেজ এলেই কাজ শেষ!

### বাটন ক্লিকের ২টি মোড:
- **ডিফল্ট (কোনো বাড়তি সেটআপ ছাড়া):** প্রতিটি নতুন কার্ড Telegram-এ ছবিসহ **✅ পোস্ট / ❌ বাতিল** বাটনসহ যাবে। বাটনে চাপলে পরবর্তী রানে (বা GitHub Actions-এ **"Telegram সিঙ্ক"** রান করলে) অ্যাকশনটি কার্যকর হবে।
- **ইনস্ট্যান্ট ০.৫ সেকেন্ড (ঐচ্ছিক, ফ্রি Cloudflare Worker):** `bot/cloudflare-telegram-worker.js` ফাইলটি একটি ফ্রি Cloudflare Worker-এ পেস্ট করে Telegram webhook সেট করলে বাটনে চাপার সাথে সাথেই পোস্ট/বাতিল হয়ে যাবে!
