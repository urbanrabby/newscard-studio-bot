# লোকাল স্ক্র্যাপার সেটআপ গাইড (সব নিউজ সাইট থেকে আসল ছবিসহ)

এই সিস্টেমটি **হাইব্রিড** — আপনার পিসি চালু থাকলে **সব ১৬টি সাইট** থেকে আসল ছবিসহ খবর নেবে, আর পিসি বন্ধ থাকলেও GitHub থেকে `প্রথম আলো`, `ঢাকা পোস্ট`, `জাগো নিউজ`, `bdnews24` চলতেই থাকবে!

## একই খবর দুইবার না যাওয়ার নিশ্চয়তা (৩-স্তরের ডুপ্লিকেট প্রোটেকশন)
1. **লোকাল স্ক্র্যাপার কখনোই সরাসরি Facebook-এ পোস্ট করে না** — এটি শুধু `data/local_feed.json` ফাইলে খবর জমা করে।
2. `local_scraper.py` নিজেই **`state.json` (seen/pending/posted)** + আগের `local_feed.json` + চলতি ব্যাচের সাথে URL ও শিরোনাম মিলিয়ে ডুপ্লিকেট বাদ দেয়।
3. **GitHub বট (`bot/main.py`)** আবার সব RSS + `local_feed.json` একসাথে মিলিয়ে **URL নরমালাইজেশন (`norm_url`) + Jaccard + সাবসেট শিরোনাম ম্যাচিং** দিয়ে ফাইনাল চেক করে তবেই কার্ড বানায়।

---

## সেটআপ (মাত্র ২ মিনিট, একবারই করতে হবে)

### ধাপ ১: Python ইনস্টল (যদি না থাকে)
Windows PowerShell খুলে চালান:
```powershell
winget install --id Python.Python.3.12 -e
```
*(ইনস্টল শেষে টার্মিনাল/পিসি একবার রিস্টার্ট দিন।)*

### ধাপ ২: চালু করে টেস্ট করুন
ফোল্ডারের ভেতরের **`START-LOCAL-SCRAPER.bat`** ফাইলটিতে ডাবল-ক্লিক করুন!
এটি অটো প্যাকেজ ইনস্টল করে ব্লকড সাইটগুলো স্ক্র্যাপ করবে এবং `data/local_feed.json` GitHub-এ পুশ করে দেবে।

### ধাপ ৩ (ঐচ্ছিক): প্রতি ১ ঘণ্টায় অটো চালানো (Windows Task Scheduler)
PowerShell-এ একবার চালিয়ে দিন (পিসি চালু থাকলেই নীরবে প্রতি ঘণ্টায় চলবে):
```powershell
$action = New-ScheduledTaskAction -Execute "c:\Users\UseR\Downloads\news-card-bot\START-LOCAL-SCRAPER.bat" -Argument "--auto"
$trigger = New-ScheduledTaskTrigger -Once -At (Get-Date).AddMinutes(2) -RepetitionInterval (New-TimeSpan -Hours 1)
Register-ScheduledTask -TaskName "NewsCardStudioScraper" -Action $action -Trigger $trigger -Description "NewsCard Studio BD IP local news scraper"
```
বন্ধ করতে চাইলে:
```powershell
Unregister-ScheduledTask -TaskName "NewsCardStudioScraper" -Confirm:$false
```
