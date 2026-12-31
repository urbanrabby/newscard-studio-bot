# NewsCard Studio Bot (Template)

Automated Bangladeshi news card generator & Facebook Page poster powered by **GitHub Actions** (৳0/month, no server required).

## Features
- 37 popular Bangladeshi TV channels, dailies & online news portals (+ Google News RSS backup)
- Universal clean high-res article image picker (avoids branded `og:image` banners)
- URL-first automatic category tagging with safe fallback
- Optional Gemini AI Bengali headline & caption rewriting (emoji-free, link-free, Newsroom Safe-Language)
- Sensitive news Safety Guard + language filter (`bn`/`all`/`en`) + blocked words + triple-layer deduplication
- Bangladesh peak-time smart scheduler + anti-spam gap
- Optional Telegram bot approve/reject notifications
- One-click URL-to-card (`make-card.yml`) + Photo crop/replace (`recard.yml`)
- Optional IP-safe local scraper (`START-LOCAL-SCRAPER.bat`)

## Quick Setup (1-Click Wizard)
Open **NewsCard Studio Panel**, follow the guided 5-step Setup Wizard, and it will automatically create your own private copy of this repository, encrypt & save your secrets directly from your browser via `libsodium`, configure permissions, and run verification.

## Security
- Never share your Facebook Page Token, App Secret, Gemini API Key, Telegram Bot Token, or GitHub Token in chat or screenshots.
- All secrets are encrypted client-side in your browser and stored strictly inside your own private GitHub repository Secrets.
