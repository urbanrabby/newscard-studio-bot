@echo off
chcp 65001 >nul
cd /d "%~dp0"

echo ========================================
echo   NewsCard Studio - Local News Scraper
echo ========================================

where python >nul 2>&1
if errorlevel 1 (
    echo [!] Python পাওয়া যায়নি। ইনস্টল করার জন্য নিচের কমান্ডটি চালান:
    echo     winget install --id Python.Python.3.12 -e
    echo.
    pause
    exit /b 1
)

python -c "import requests, feedparser, bs4, lxml" >nul 2>&1
if errorlevel 1 (
    echo [*] প্রয়োজনীয় প্যাকেজ ইনস্টল হচ্ছে...
    python -m pip install --quiet requests feedparser beautifulsoup4 lxml
)

echo [*] বাংলাদেশি IP থেকে ব্লকড নিউজ সাইটগুলো স্ক্র্যাপ করা হচ্ছে...
python bot\local_scraper.py --push
echo.
echo [✓] সম্পন্ন হয়েছে!
if "%1"=="--auto" exit /b 0
pause
