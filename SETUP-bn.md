# সেটআপ গাইড

পূর্ণ ধাপে ধাপে গাইড (বাংলায়) চ্যাটে দেওয়া ডকুমেন্টে আছে:
https://claude.ai/artifact/36vvFdWM1vRVSLip5LkVPs

সংক্ষেপে:
1. GitHub-এ প্রাইভেট রিপো বানিয়ে এই ফোল্ডারের সব ফাইল আপলোড করুন।
2. Settings -> Actions -> General -> Workflow permissions -> Read and write।
3. Facebook টোকেন বানিয়ে Settings -> Secrets-এ FB_PAGE_ID ও FB_PAGE_TOKEN বসান। টোকেন কাউকে দেখাবেন না।
4. Actions ট্যাবে "ফিড পরীক্ষা" ও "সেটআপ পরীক্ষা" চালান।
5. Issues-এ কার্ড দেখে approve/reject লেবেল দিন। পরে POST_MODE=auto করা যায়।
