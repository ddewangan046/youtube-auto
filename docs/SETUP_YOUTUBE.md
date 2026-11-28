# YouTube setup (ek baar, free)

## 1. Google Cloud project

1. https://console.cloud.google.com → **New Project** (naam jaise `youtube-auto`).
2. **APIs & Services → Library** → search karo `YouTube Data API v3` → **Enable**.
3. **OAuth consent screen**:
   - User Type: **External**
   - App name, user email, developer email bharo
   - Scopes add karo: `youtube.upload`, `youtube`
   - **Test users** me apna Google account add karo (bahut zaroori)
   - App "Testing" mode me rahe — ye theek hai
4. **Credentials → Create Credentials → OAuth client ID**
   - Application type: **Desktop app**
   - Name kuch bhi
   - **Download JSON** → file ka naam `client_secret.json` karke project root me rakho.

> `client_secret.json` aur `tokens/` git me **never** add karein (`.gitignore` me hain).

## 2. Login

```bash
pip install google-api-python-client google-auth-oauthlib google-auth-httplib2
python run.py --auth usa
python run.py --auth india
python run.py --status
```

Browser khulega → apna account chuno → "Continue" (testing warning ko ignore karke).
Token `tokens/usa.json` me save hota hai aur khud refresh hota hai.

## 3. Upload

Pehle video approve karo (rule: approval ke bina upload nahi):

```bash
python run.py --pending
python run.py --approve <job-id>
python run.py --upload <job-id>
```

Schedule karna ho (UTC time):

```bash
python run.py --upload <job-id> --publish-at "2026-12-01T15:00Z"
```

## 4. Important limits

| Cheez | Limit |
|---|---|
| Quota | 10,000 units/day; ~1600 units/upload ≈ **6 uploads/day** |
| Unverified app | Upload **private** rehte hain; public hone ke liye Google verification |
| AI disclosure | API me field nahi — YouTube Studio me manually set karo: "Altered or synthetic content" |
| Made for kids | Default `false`; badalne ke liye config me `"made_for_kids": true` |
| Description credits | CC BY music credit auto add hota hai (seo.py) |

## 5. Troubleshooting

- **`access_denied`**: consent screen ke Test users me apna email add karo.
- **`quotaExceeded`**: agle din tak wait karo (midnight Pacific time).
- **`upload fail`**: resumable retry 8 baar hota hai; network stable karke dobara `--upload` chalao.
- **Thumbnail set na ho**: file 2MB se chhoti aur JPEG honi chahiye (auto thumbnail 1280x720 JPEG hai).
